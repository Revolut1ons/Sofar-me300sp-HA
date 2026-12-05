"""DataUpdateCoordinator and Modbus 0x10 controller for Sofar ME3000SP / ZCS 3000SP."""

from __future__ import annotations

import logging
from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_EXTERNAL_GRID_INVERT,
    CONF_EXTERNAL_GRID_SENSOR,
    CONF_HOST,
    CONF_MESSAGE_SPACING_MS,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_SLAVE_ID,
    DEFAULT_MESSAGE_SPACING_MS,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE_ID,
    DOMAIN,
    MODE_AUTO,
    MODE_FORCE_CHARGE,
    MODE_FORCE_DISCHARGE,
    MODE_READ_ONLY,
    MODE_STANDBY,
    MODE_SURPLUS_ONLY,
    MODE_TIME_OF_USE,
)
from .modbus_client import SofarModbusClient, SofarModbusError

_LOGGER = logging.getLogger(__name__)


def _decode_time_reg(raw: int, fallback: time) -> time:
    """Decode Sofar HHMM 16-bit register safely to datetime.time."""
    h = (raw >> 8) & 0xFF
    m = raw & 0xFF
    if 0 <= h <= 23 and 0 <= m <= 59:
        return time(h, m)
    return fallback


class SofarME3000SPCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator managing polling, Read/Write sync, and Modbus 0x10 control."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        device_static_info: dict[str, Any],
    ) -> None:
        self.entry = entry
        cfg = {**entry.data, **entry.options}
        self.host: str = cfg[CONF_HOST]
        self.port: int = cfg.get(CONF_PORT, DEFAULT_PORT)
        self.slave_id: int = cfg.get(CONF_SLAVE_ID, DEFAULT_SLAVE_ID)
        self.scan_interval: int = cfg.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        self.spacing_ms: int = cfg.get(CONF_MESSAGE_SPACING_MS, DEFAULT_MESSAGE_SPACING_MS)
        self.external_grid_sensor: str = (cfg.get(CONF_EXTERNAL_GRID_SENSOR) or "").strip()
        self.external_grid_invert: bool = bool(cfg.get(CONF_EXTERNAL_GRID_INVERT, False))

        self.client = SofarModbusClient(
            host=self.host,
            port=self.port,
            slave_id=self.slave_id,
            timeout=4.0,
            spacing_ms=self.spacing_ms,
        )
        self.static_info = dict(device_static_info)

        # Staged control state (restored by select/number/time entities on startup)
        self.mode: str = MODE_READ_ONLY
        self.target_power_w: int = 1000
        self.max_charge_soc: int = 100
        self.min_discharge_soc: int = 20
        self.tou_start: time = time(23, 0)
        self.tou_end: time = time(7, 0)

        self.pending_changes: bool = False
        self.last_command_ack: str = "Pronto — usa Leggi o Scrivi"
        self.effective_action: str = "Inizializzazione"
        self._last_written_sig: tuple[Any, ...] | None = None

        super().__init__(
            hass,
            _LOGGER,
            name=f"Sofar ME3000SP ({self.host})",
            update_interval=timedelta(seconds=self.scan_interval),
        )

    @property
    def serial_number(self) -> str:
        return self.static_info.get("serial_number", self.host.replace(".", "_"))

    @property
    def device_info(self) -> DeviceInfo:
        fw_m = self.static_info.get("fw_master", "")
        fw_a = self.static_info.get("fw_arm", "")
        sw = f"{fw_m} / ARM {fw_a}".strip(" /") if (fw_m or fw_a) else None
        model = (
            "ZCS Azzurro 3000SP (ME3000SP)"
            if self.serial_number.startswith("ZE1")
            else "Sofar ME3000SP"
        )
        return DeviceInfo(
            identifiers={(DOMAIN, self.serial_number)},
            name="Sofar ME3000SP",
            manufacturer="Sofar Solar / ZCS Azzurro",
            model=model,
            serial_number=self.serial_number,
            sw_version=sw,
            hw_version=self.static_info.get("hw_version"),
        )

    def mark_pending_changes(self) -> None:
        """Stage UI edits without writing to Modbus until user presses 'Scrivi su Inverter'."""
        self.pending_changes = True
        self.effective_action = f"Bozza: {self.mode} ({self.target_power_w} W) — premi Scrivi"
        self.last_command_ack = "Modifiche pronte — premi Scrivi su Inverter"
        current = dict(self.data or {})
        current["pending_changes"] = "Da scrivere"
        current["effective_action"] = self.effective_action
        current["last_command_ack"] = self.last_command_ack
        current["selected_mode"] = self.mode
        self.async_set_updated_data(current)

    def _get_grid_export_watts(self, live_data: dict[str, Any]) -> float:
        """Return net grid power in Watts (positive = exporting to grid, negative = importing)."""
        if self.external_grid_sensor:
            state = self.hass.states.get(self.external_grid_sensor)
            if state and state.state not in ("unknown", "unavailable", ""):
                try:
                    val = float(state.state)
                    unit = (state.attributes.get("unit_of_measurement") or "").lower()
                    if unit == "kw":
                        val *= 1000.0
                    if self.external_grid_invert:
                        val = -val
                    return val
                except (ValueError, TypeError):
                    _LOGGER.warning(
                        "Valore non numerico sul sensore rete esterno %s: %s",
                        self.external_grid_sensor,
                        state.state,
                    )
        return float(live_data.get("ct1_grid_power_w", 0))

    async def _reconcile_control(
        self, live_data: dict[str, Any], force_write: bool = False
    ) -> None:
        """Write to inverter 0x1200..0x120F ONLY when explicitly requested or for active rules."""
        if self.pending_changes and not force_write:
            self.effective_action = f"Bozza: {self.mode} ({self.target_power_w} W) — premi Scrivi"
            return

        soc = int(live_data.get("battery_soc_pct", 50))
        batt_w = float(live_data.get("battery_power_w", 0))
        hw_mode = live_data.get("hw_work_mode_code")
        max_w = int(self.target_power_w)

        if self.mode == MODE_READ_ONLY:
            self.effective_action = "Solo Lettura (nessun comando inviato)"
            if force_write:
                now = datetime.now().strftime("%H:%M:%S")
                self.last_command_ack = f"OK -> Solo Lettura ({now})"
                self.pending_changes = False
            return

        if self.mode == MODE_AUTO:
            self.effective_action = "Auto (Autoconsumo CT nativo)"
            sig = ("mode", 0)
            if force_write or (self._last_written_sig == sig and hw_mode != 0):
                ok, ack = await self.client.write_work_mode(0, "Auto (0x1200=0)")
                self.last_command_ack = ack
                if ok:
                    self._last_written_sig = sig
                    self.pending_changes = False
            return

        if self.mode == MODE_STANDBY:
            self.effective_action = "Standby (Bloccato)"
            sig = ("mode", 3)
            if force_write or (self._last_written_sig == sig and hw_mode != 3):
                ok, ack = await self.client.write_work_mode(3, "Standby (0x1200=3)")
                self.last_command_ack = ack
                if ok:
                    self._last_written_sig = sig
                    self.pending_changes = False
            return

        if self.mode == MODE_TIME_OF_USE:
            self.effective_action = (
                f"Time of Use ({self.tou_start.strftime('%H:%M')}-"
                f"{self.tou_end.strftime('%H:%M')} @ {max_w}W, max {self.max_charge_soc}%)"
            )
            sig = ("tou", self.tou_start, self.tou_end, self.max_charge_soc, max_w)
            if force_write:
                ok, ack = await self.client.write_tou_and_activate(
                    tou_start=self.tou_start,
                    tou_end=self.tou_end,
                    target_soc=self.max_charge_soc,
                    charge_w=max_w,
                    label=f"Time of Use {self.tou_start.strftime('%H:%M')}-{self.tou_end.strftime('%H:%M')} {max_w}W",
                )
                self.last_command_ack = ack
                if ok:
                    self._last_written_sig = sig
                    self.pending_changes = False
            return

        if self.mode == MODE_FORCE_CHARGE:
            if soc >= self.max_charge_soc:
                self.effective_action = f"Standby (SOC {soc}% >= limite {self.max_charge_soc}%)"
                sig = ("mode", 3)
                if force_write or hw_mode != 3:
                    ok, ack = await self.client.write_work_mode(3, f"Standby (SOC {soc}%)")
                    self.last_command_ack = ack
                    if ok:
                        self._last_written_sig = sig
                        self.pending_changes = False
                return

            self.effective_action = f"Carica Forzata ({max_w} W, limite {self.max_charge_soc}%)"
            sig = ("force_charge_tou", max_w, self.max_charge_soc)
            if force_write:
                ok, ack = await self.client.write_tou_and_activate(
                    tou_start=time(0, 0),
                    tou_end=time(23, 59),
                    target_soc=self.max_charge_soc,
                    charge_w=max_w,
                    label=f"Carica Forzata {max_w}W (max {self.max_charge_soc}%)",
                )
                self.last_command_ack = ack
                if ok:
                    self._last_written_sig = sig
                    self.pending_changes = False
            return

        if self.mode == MODE_FORCE_DISCHARGE:
            if soc <= self.min_discharge_soc:
                self.effective_action = f"Standby (SOC {soc}% <= limite {self.min_discharge_soc}%)"
                sig = ("mode", 3)
                if force_write or hw_mode != 3:
                    ok, ack = await self.client.write_work_mode(3, f"Standby (SOC {soc}%)")
                    self.last_command_ack = ack
                    if ok:
                        self._last_written_sig = sig
                        self.pending_changes = False
                return

            self.effective_action = f"Scarica sui Carichi (min {self.min_discharge_soc}%)"
            sig = ("discharge_auto", self.min_discharge_soc)
            if force_write:
                ok, ack = await self.client.write_work_mode(
                    0, f"Scarica Carichi/Auto (stop {self.min_discharge_soc}%)"
                )
                self.last_command_ack = ack
                if ok:
                    self._last_written_sig = sig
                    self.pending_changes = False
            return

        if self.mode == MODE_SURPLUS_ONLY:
            if soc >= self.max_charge_soc:
                self.effective_action = f"Standby (Batteria al {soc}%)"
                if force_write or hw_mode != 3:
                    ok, ack = await self.client.write_work_mode(3, f"Standby (SOC {soc}%)")
                    self.last_command_ack = ack
                    if ok:
                        self._last_written_sig = ("mode", 3)
                        self.pending_changes = False
                return

            grid_export_w = self._get_grid_export_watts(live_data)

            if not self.external_grid_sensor:
                if hw_mode == 0:
                    if batt_w < -50 or (grid_export_w < -120 and batt_w <= 20):
                        self.effective_action = "Standby (Fine esubero — blocco scarica)"
                        ok, ack = await self.client.write_work_mode(3, "Standby (Fine esubero)")
                        self.last_command_ack = ack
                        if ok:
                            self._last_written_sig = ("mode", 3)
                            self.pending_changes = False
                    else:
                        self.effective_action = f"Carica da Esubero CT1 (Auto, export {int(grid_export_w)}W)"
                        if force_write:
                            ok, ack = await self.client.write_work_mode(0, "Auto Esubero")
                            self.last_command_ack = ack
                            if ok:
                                self.pending_changes = False
                else:
                    if grid_export_w >= 150:
                        self.effective_action = f"Carica da Esubero CT1 (export {int(grid_export_w)}W)"
                        ok, ack = await self.client.write_work_mode(0, f"Auto Esubero ({int(grid_export_w)}W)")
                        self.last_command_ack = ack
                        if ok:
                            self._last_written_sig = ("mode", 0)
                            self.pending_changes = False
                    else:
                        self.effective_action = f"Standby (Attesa esubero, rete {int(grid_export_w)}W)"
                        if force_write or hw_mode != 3:
                            ok, ack = await self.client.write_work_mode(3, "Standby (Attesa esubero)")
                            self.last_command_ack = ack
                            if ok:
                                self._last_written_sig = ("mode", 3)
                                self.pending_changes = False
            else:
                available_w = grid_export_w + (batt_w if batt_w > 0 else 0.0) - 80.0
                stepped_w = int(max(0, min(max_w, (int(available_w) // 200) * 200)))
                if stepped_w >= 200:
                    self.effective_action = f"Carica da Esubero Esterno ({stepped_w} W)"
                    sig = ("tou_surplus_charge", stepped_w, self.max_charge_soc)
                    if force_write or hw_mode != 1 or self._last_written_sig != sig:
                        ok, ack = await self.client.write_tou_and_activate(
                            tou_start=time(0, 0),
                            tou_end=time(23, 59),
                            target_soc=self.max_charge_soc,
                            charge_w=stepped_w,
                            label=f"Carica Esubero {stepped_w}W",
                        )
                        self.last_command_ack = ack
                        if ok:
                            self._last_written_sig = sig
                            self.pending_changes = False
                else:
                    self.effective_action = "Standby (Nessun esubero su sensore esterno)"
                    sig = ("mode", 3)
                    if force_write or hw_mode != 3:
                        ok, ack = await self.client.write_work_mode(3, "Standby (Nessun esubero)")
                        self.last_command_ack = ack
                        if ok:
                            self._last_written_sig = sig
                            self.pending_changes = False

    async def _async_update_data(self) -> dict[str, Any]:
        """Poll inverter registers and reconcile active automatic rules if no draft is pending."""
        try:
            live = await self.client.poll_telemetry()
            live.update(self.static_info)

            await self._reconcile_control(live, force_write=False)

            live["last_command_ack"] = self.last_command_ack
            live["effective_action"] = self.effective_action
            live["selected_mode"] = self.mode
            live["pending_changes"] = "Da scrivere" if self.pending_changes else "Sincronizzato"
            return live
        except SofarModbusError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:
            raise UpdateFailed(f"Errore imprevisto polling Sofar ME3000SP: {err}") from err

    async def async_read_all_from_inverter(self) -> None:
        """Read live telemetry + 0x10B0 battery params + 0x1200..0x120F and sync UI controls."""
        now = datetime.now().strftime("%H:%M:%S")
        try:
            batt_params = await self.client.read_battery_params()
            self.static_info.update(batt_params)
            live = await self.client.poll_telemetry()
            live.update(self.static_info)

            # Sync editable UI controls to match actual inverter registers 0x1200..0x120F
            hw_code = live.get("hw_work_mode_code")
            tou_start_raw = live.get("hw_tou_start_raw")
            tou_end_raw = live.get("hw_tou_end_raw")
            tou_soc = live.get("hw_tou_soc_pct")
            tou_pwr = live.get("hw_tou_power_w")

            if tou_start_raw is not None:
                self.tou_start = _decode_time_reg(tou_start_raw, self.tou_start)
            if tou_end_raw is not None:
                self.tou_end = _decode_time_reg(tou_end_raw, self.tou_end)
            if isinstance(tou_soc, int) and 20 <= tou_soc <= 100:
                self.max_charge_soc = (tou_soc // 5) * 5
            if isinstance(tou_pwr, int) and 100 <= tou_pwr <= 3000:
                self.target_power_w = max(100, min(3000, round(tou_pwr / 100) * 100))

            if hw_code == 0:
                self.mode = MODE_AUTO
            elif hw_code == 1:
                if self.tou_start == time(0, 0) and self.tou_end == time(23, 59):
                    self.mode = MODE_FORCE_CHARGE
                else:
                    self.mode = MODE_TIME_OF_USE
            elif hw_code == 3:
                self.mode = MODE_STANDBY

            self.pending_changes = False
            self._last_written_sig = None
            self.effective_action = f"Letto da inverter: {live.get('hw_work_mode', self.mode)}"
            self.last_command_ack = f"Lettura OK ({now})"

            live["last_command_ack"] = self.last_command_ack
            live["effective_action"] = self.effective_action
            live["selected_mode"] = self.mode
            live["pending_changes"] = "Sincronizzato"
            self.async_set_updated_data(live)
        except Exception as err:
            self.last_command_ack = f"ERR lettura: {err} ({now})"
            current = dict(self.data or {})
            current["last_command_ack"] = self.last_command_ack
            self.async_set_updated_data(current)

    async def async_apply_control_now(self) -> None:
        """Explicitly write the staged mode/parameters to the inverter and read back."""
        current_data = dict(self.data or {})
        self._last_written_sig = None
        await self._reconcile_control(current_data, force_write=True)
        await self.async_request_refresh()
