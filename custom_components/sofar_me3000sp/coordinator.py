"""DataUpdateCoordinator and Passive Mode controller for Sofar ME3000SP."""

from __future__ import annotations

import logging
from datetime import time, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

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
    """Coordinator managing polling and Passive Mode control for Sofar ME3000SP."""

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
        self.mode: str = MODE_AUTO
        self.target_power_w: int = 1000
        self.max_charge_soc: int = 100
        self.min_discharge_soc: int = 20
        self.tou_start: time = time(23, 0)
        self.tou_end: time = time(7, 0)

        self.last_command_ack: str = "In attesa del primo comando..."
        self.effective_action: str = "Inizializzazione"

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
        # Fallback to inverter's own CT1 (already in W, + export / - import)
        return float(live_data.get("ct1_grid_power_w", 0))

    def _is_in_tou_window(self) -> bool:
        """Check if current local time is within the TOU charge window."""
        now_t = dt_util.now().time().replace(second=0, microsecond=0)
        start = self.tou_start.replace(second=0, microsecond=0)
        end = self.tou_end.replace(second=0, microsecond=0)
        if start <= end:
            return start <= now_t < end
        return now_t >= start or now_t < end

    def compute_passive_action(self, live_data: dict[str, Any]) -> tuple[str, int] | None:
        """Determine the Passive Mode command (action_type, watts) to send."""
        soc = int(live_data.get("battery_soc_pct", 50))
        batt_w = float(live_data.get("battery_power_w", 0))
        max_w = int(self.target_power_w)

        if self.mode == MODE_READ_ONLY:
            self.effective_action = "Solo Lettura (nessun comando inviato)"
            return None

        if self.mode == MODE_AUTO:
            self.effective_action = "Auto (Autoconsumo CT)"
            return ("auto", 0)

        if self.mode == MODE_STANDBY:
            self.effective_action = "Standby (Bloccato)"
            return ("standby", 0)

        if self.mode == MODE_FORCE_CHARGE:
            if soc >= self.max_charge_soc:
                self.effective_action = f"Standby (SOC {soc}% >= limite {self.max_charge_soc}%)"
                return ("standby", 0)
            self.effective_action = f"Carica Forzata ({max_w} W)"
            return ("charge", max_w)

        if self.mode == MODE_FORCE_DISCHARGE:
            if soc <= self.min_discharge_soc:
                self.effective_action = f"Standby (SOC {soc}% <= limite {self.min_discharge_soc}%)"
                return ("standby", 0)
            self.effective_action = f"Scarica Forzata ({max_w} W)"
            return ("discharge", max_w)

        if self.mode == MODE_SURPLUS_ONLY:
            if soc >= self.max_charge_soc:
                self.effective_action = f"Standby (Batteria al {soc}%)"
                return ("standby", 0)
            grid_export_w = self._get_grid_export_watts(live_data)
            # Closed-loop surplus: net export + current charging power - 50W safety buffer
            available_w = grid_export_w + (batt_w if batt_w > 0 else 0.0) - 50.0
            target_w = int(max(0, min(max_w, round(available_w / 10.0) * 10)))
            if target_w >= 100:
                self.effective_action = f"Carica da Esubero ({target_w} W)"
                return ("charge", target_w)
            self.effective_action = "Standby (Nessun esubero sufficiente)"
            return ("standby", 0)

        if self.mode == MODE_TIME_OF_USE:
            if self._is_in_tou_window():
                if soc >= self.max_charge_soc:
                    self.effective_action = f"TOU Standby (SOC {soc}% >= {self.max_charge_soc}%)"
                    return ("standby", 0)
                self.effective_action = f"TOU Fascia Carica ({max_w} W)"
                return ("charge", max_w)
            self.effective_action = "TOU Fuori Fascia -> Auto"
            return ("auto", 0)

        return ("standby", 0)

    async def _async_update_data(self) -> dict[str, Any]:
        """Poll inverter registers and execute Passive Mode keep-alive/control."""
        try:
            # Step 1: read live registers first (needed for SOC and surplus calculation)
            live = await self.client.poll_and_control(passive_action=None)
            # Merge static battery config info
            live.update(self.static_info)

            # Step 2: compute and send passive control command
            action = self.compute_passive_action(live)
            if action is not None:
                ack = await self.client.send_passive_command_only(action[0], action[1])
                self.last_command_ack = ack
            else:
                self.last_command_ack = "Solo Lettura (comandi disabilitati)"

            live["last_command_ack"] = self.last_command_ack
            live["effective_action"] = self.effective_action
            live["selected_mode"] = self.mode
            return live
        except SofarModbusError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:
            raise UpdateFailed(f"Errore imprevisto polling Sofar ME3000SP: {err}") from err

    async def async_apply_control_now(self) -> None:
        """Immediately apply the current control mode/power without waiting for next poll."""
        current_data = dict(self.data or {})
        action = self.compute_passive_action(current_data)
        if action is not None:
            ack = await self.client.send_passive_command_only(action[0], action[1])
            self.last_command_ack = ack
        else:
            self.last_command_ack = "Solo Lettura (comandi disabilitati)"

        current_data["last_command_ack"] = self.last_command_ack
        current_data["effective_action"] = self.effective_action
        current_data["selected_mode"] = self.mode
        self.async_set_updated_data(current_data)
