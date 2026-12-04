"""DataUpdateCoordinator and Modbus 0x10 controller for Sofar ME3000SP / ZCS 3000SP."""

from __future__ import annotations

import logging
from datetime import time, timedelta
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


class SofarME3000SPCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator managing polling and Modbus 0x10 control for Sofar ME3000SP."""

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
        self.static_info = device_static_info

        # Control state (restored by select/number/time entities on startup)
        self.mode: str = MODE_READ_ONLY
        self.target_power_w: int = 1000
        self.max_charge_soc: int = 100
        self.min_discharge_soc: int = 20
        self.tou_start: time = time(23, 0)
        self.tou_end: time = time(7, 0)

        self.last_command_ack: str = "In attesa del primo comando..."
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
        """Write to inverter 0x1200..0x120F ONLY when state differs (protects EEPROM)."""
        soc = int(live_data.get("battery_soc_pct", 50))
        batt_w = float(live_data.get("battery_power_w", 0))
        hw_mode = live_data.get("hw_work_mode_code")
        max_w = int(self.target_power_w)

        if self.mode == MODE_READ_ONLY:
            self.effective_action = "Solo Lettura (nessun comando inviato)"
            return

        if self.mode == MODE_AUTO:
            self.effective_action = "Auto (Autoconsumo CT nativo)"
            sig = ("mode", 0)
            if force_write or hw_mode != 0 or self._last_written_sig != sig:
                ok, ack = await self.client.write_work_mode(0, "Auto (0x1200=0)")
                self.last_command_ack = ack
                if ok:
                    self._last_written_sig = sig
            return

        if self.mode == MODE_STANDBY:
            self.effective_action = "Standby (Bloccato)"
            sig = ("mode", 3)
            if force_write or hw_mode != 3 or self._last_written_sig != sig:
                ok, ack = await self.client.write_work_mode(3, "Standby (0x1200=3)")
                self.last_command_ack = ack
                if ok:
                    self._last_written_sig = sig
            return

        if self.mode == MODE_TIME_OF_USE:
            self.effective_action = (
                f"Time of Use ({self.tou_start.strftime('%H:%M')}-"
                f"{self.tou_end.strftime('%H:%M')} @ {max_w}W, max {self.max_charge_soc}%)"
            )
            sig = ("tou", self.tou_start, self.tou_end, self.max_charge_soc, max_w)
            if force_write or hw_mode != 1 or self._last_written_sig != sig:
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
            return

        if self.mode == MODE_FORCE_CHARGE:
            if soc >= self.max_charge_soc:
                self.effective_action = f"Standby (SOC {soc}% >= limite {self.max_charge_soc}%)"
                sig = ("mode", 3)
                if force_write or hw_mode != 3 or self._last_written_sig != sig:
                    ok, ack = await self.client.write_work_mode(3, f"Standby (SOC {soc}%)")
                    self.last_command_ack = ack
                    if ok:
                        self._last_written_sig = sig
                return

            self.effective_action = f"Carica Forzata ({max_w} W, limite {self.max_charge_soc}%)"
            sig = ("timing_charge", max_w)
            if force_write or hw_mode != 2 or self._last_written_sig != sig:
                ok, ack = await self.client.write_timing_and_activate(
                    charge_start=time(0, 0),
                    charge_end=time(23, 59),
                    discharge_start=time(0, 0),
                    discharge_end=time(0, 0),
                    charge_w=max_w,
                    discharge_w=0,
                    label=f"Carica Forzata {max_w}W",
                )
                self.last_command_ack = ack
                if ok:
                    self._last_written_sig = sig
            return

        if self.mode == MODE_FORCE_DISCHARGE:
            if soc <= self.min_discharge_soc:
                self.effective_action = f"Standby (SOC {soc}% <= limite {self.min_discharge_soc}%)"
                sig = ("mode", 3)
                if force_write or hw_mode != 3 or self._last_written_sig != sig:
                    ok, ack = await self.client.write_work_mode(3, f"Standby (SOC {soc}%)")
                    self.last_command_ack = ack
                    if ok:
                        self._last_written_sig = sig
                return

            self.effective_action = f"Scarica Forzata ({max_w} W, min {self.min_discharge_soc}%)"
            sig = ("timing_discharge", max_w)
            if force_write or hw_mode != 2 or self._last_written_sig != sig:
                ok, ack = await self.client.write_timing_and_activate(
                    charge_start=time(0, 0),
                    charge_end=time(0, 0),
                    discharge_start=time(0, 0),
                    discharge_end=time(23, 59),
                    charge_w=0,
                    discharge_w=max_w,
                    label=f"Scarica Forzata {max_w}W",
                )
                self.last_command_ack = ack
                if ok:
                    self._last_written_sig = sig
            return

        if self.mode == MODE_SURPLUS_ONLY:
            if soc >= self.max_charge_soc:
                self.effective_action = f"Standby (Batteria al {soc}%)"
                sig = ("mode", 3)
                if force_write or hw_mode != 3 or self._last_written_sig != sig:
                    ok, ack = await self.client.write_work_mode(3, f"Standby (SOC {soc}%)")
                    self.last_command_ack = ack
                    if ok:
                        self._last_written_sig = sig
                return

            grid_export_w = self._get_grid_export_watts(live_data)

            if not self.external_grid_sensor:
                # Uses inverter's own CT1: switch cleanly between Auto (charges surplus) and Standby (blocks discharge)
                if hw_mode == 0:
                    # Stay in Auto while charging or exporting; drop to Standby if battery starts discharging
                    if batt_w < -50 or (grid_export_w < -120 and batt_w <= 20):
                        self.effective_action = "Standby (Fine esubero — blocco scarica)"
                        ok, ack = await self.client.write_work_mode(3, "Standby (Fine esubero)")
                        self.last_command_ack = ack
                        if ok:
                            self._last_written_sig = ("mode", 3)
                    else:
                        self.effective_action = f"Carica da Esubero CT1 (Auto, export {int(grid_export_w)}W)"
                else:
                    if grid_export_w >= 150:
                        self.effective_action = f"Carica da Esubero CT1 (export {int(grid_export_w)}W)"
                        ok, ack = await self.client.write_work_mode(0, f"Auto Esubero ({int(grid_export_w)}W)")
                        self.last_command_ack = ack
                        if ok:
                            self._last_written_sig = ("mode", 0)
                    else:
                        self.effective_action = f"Standby (Attesa esubero, rete {int(grid_export_w)}W)"
                        if force_write or hw_mode != 3:
                            ok, ack = await self.client.write_work_mode(3, "Standby (Attesa esubero)")
                            self.last_command_ack = ack
                            if ok:
                                self._last_written_sig = ("mode", 3)
            else:
                # External grid sensor mode: step charge power in 200W increments to limit EEPROM writes
                available_w = grid_export_w + (batt_w if batt_w > 0 else 0.0) - 80.0
                stepped_w = int(max(0, min(max_w, (int(available_w) // 200) * 200)))
                if stepped_w >= 200:
                    self.effective_action = f"Carica da Esubero Esterno ({stepped_w} W)"
                    sig = ("timing_charge", stepped_w)
                    if force_write or hw_mode != 2 or self._last_written_sig != sig:
                        ok, ack = await self.client.write_timing_and_activate(
                            charge_start=time(0, 0),
                            charge_end=time(23, 59),
                            discharge_start=time(0, 0),
                            discharge_end=time(0, 0),
                            charge_w=stepped_w,
                            discharge_w=0,
                            label=f"Carica Esubero {stepped_w}W",
                        )
                        self.last_command_ack = ack
                        if ok:
                            self._last_written_sig = sig
                else:
                    self.effective_action = "Standby (Nessun esubero su sensore esterno)"
                    sig = ("mode", 3)
                    if force_write or hw_mode != 3 or self._last_written_sig != sig:
                        ok, ack = await self.client.write_work_mode(3, "Standby (Nessun esubero)")
                        self.last_command_ack = ack
                        if ok:
                            self._last_written_sig = sig

    async def _async_update_data(self) -> dict[str, Any]:
        """Poll inverter registers and reconcile desired mode if needed."""
        try:
            live = await self.client.poll_telemetry()
            live.update(self.static_info)

            await self._reconcile_control(live, force_write=False)

            live["last_command_ack"] = self.last_command_ack
            live["effective_action"] = self.effective_action
            live["selected_mode"] = self.mode
            return live
        except SofarModbusError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:
            raise UpdateFailed(f"Errore imprevisto polling Sofar ME3000SP: {err}") from err

    async def async_apply_control_now(self) -> None:
        """Immediately write the selected mode/parameters and refresh telemetry."""
        current_data = dict(self.data or {})
        self._last_written_sig = None
        await self._reconcile_control(current_data, force_write=True)
        await self.async_request_refresh()
