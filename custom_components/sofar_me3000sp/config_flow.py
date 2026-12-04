"""Config flow and Options flow for Sofar ME3000SP / ZCS Azzurro 3000SP."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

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
)
from .modbus_client import SofarModbusClient, SofarModbusError


class SofarME3000SPConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Sofar ME3000SP."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            slave_id = int(user_input[CONF_SLAVE_ID])
            spacing_ms = int(user_input[CONF_MESSAGE_SPACING_MS])

            client = SofarModbusClient(
                host=host,
                port=port,
                slave_id=slave_id,
                timeout=4.0,
                spacing_ms=spacing_ms,
            )
            try:
                info = await client.read_device_info()
            except SofarModbusError:
                errors["base"] = "cannot_connect"
            except Exception:
                errors["base"] = "unknown"
            else:
                serial = info.get("serial_number", host)
                await self.async_set_unique_id(serial)
                self._abort_if_unique_id_configured()

                data = {
                    CONF_HOST: host,
                    CONF_PORT: port,
                    CONF_SLAVE_ID: slave_id,
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_MESSAGE_SPACING_MS: spacing_ms,
                    CONF_EXTERNAL_GRID_SENSOR: user_input.get(CONF_EXTERNAL_GRID_SENSOR, ""),
                    CONF_EXTERNAL_GRID_INVERT: bool(
                        user_input.get(CONF_EXTERNAL_GRID_INVERT, False)
                    ),
                }
                return self.async_create_entry(
                    title=f"Sofar ME3000SP ({serial})",
                    data=data,
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default="192.168.1.219"): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Required(CONF_SLAVE_ID, default=DEFAULT_SLAVE_ID): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=247)
                ),
                vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
                    vol.Coerce(int), vol.Range(min=5, max=45)
                ),
                vol.Required(
                    CONF_MESSAGE_SPACING_MS, default=DEFAULT_MESSAGE_SPACING_MS
                ): vol.All(vol.Coerce(int), vol.Range(min=50, max=1000)),
                vol.Optional(CONF_EXTERNAL_GRID_SENSOR): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional(CONF_EXTERNAL_GRID_INVERT, default=False): bool,
            }
        )

        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        return SofarME3000SPOptionsFlow()


class SofarME3000SPOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow for Sofar ME3000SP."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        cfg = {**self.config_entry.data, **self.config_entry.options}
        ext_sensor = cfg.get(CONF_EXTERNAL_GRID_SENSOR) or None
        ext_field = (
            vol.Optional(CONF_EXTERNAL_GRID_SENSOR, description={"suggested_value": ext_sensor})
            if ext_sensor
            else vol.Optional(CONF_EXTERNAL_GRID_SENSOR)
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=cfg.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): vol.All(vol.Coerce(int), vol.Range(min=5, max=45)),
                vol.Required(
                    CONF_MESSAGE_SPACING_MS,
                    default=cfg.get(CONF_MESSAGE_SPACING_MS, DEFAULT_MESSAGE_SPACING_MS),
                ): vol.All(vol.Coerce(int), vol.Range(min=50, max=1000)),
                ext_field: selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional(
                    CONF_EXTERNAL_GRID_INVERT,
                    default=cfg.get(CONF_EXTERNAL_GRID_INVERT, False),
                ): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
