"""Sofar ME3000SP / ZCS Azzurro 3000SP Control integration + built-in Lovelace card."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import (
    CONF_HOST,
    CONF_MESSAGE_SPACING_MS,
    CONF_PORT,
    CONF_SLAVE_ID,
    DEFAULT_MESSAGE_SPACING_MS,
    DEFAULT_PORT,
    DEFAULT_SLAVE_ID,
    DOMAIN,
)
from .coordinator import SofarME3000SPCoordinator
from .modbus_client import SofarModbusClient, SofarModbusError

_LOGGER = logging.getLogger(__name__)

CARD_URL_PATH = "/sofar_me3000sp/sofar-me3000sp-card.js"
CARD_VERSION = "1.2.0"

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.TIME,
    Platform.BUTTON,
]


async def _async_register_frontend_card(hass: HomeAssistant) -> None:
    """Register the built-in Lovelace card once per Home Assistant session."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("_frontend_registered"):
        return

    card_file = Path(__file__).parent / "frontend" / "sofar-me3000sp-card.js"
    if not card_file.exists():
        _LOGGER.warning("File card frontend non trovato: %s", card_file)
        return

    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARD_URL_PATH, str(card_file), cache_headers=False)]
        )
        add_extra_js_url(hass, f"{CARD_URL_PATH}?v={CARD_VERSION}")
        domain_data["_frontend_registered"] = True
        _LOGGER.info("Registrata Lovelace card integrata: %s", CARD_URL_PATH)
    except Exception as err:
        _LOGGER.warning("Impossibile registrare la card Lovelace integrata: %s", err)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Sofar ME3000SP from a config entry."""
    await _async_register_frontend_card(hass)

    cfg = {**entry.data, **entry.options}
    client = SofarModbusClient(
        host=cfg[CONF_HOST],
        port=cfg.get(CONF_PORT, DEFAULT_PORT),
        slave_id=cfg.get(CONF_SLAVE_ID, DEFAULT_SLAVE_ID),
        timeout=4.0,
        spacing_ms=cfg.get(CONF_MESSAGE_SPACING_MS, DEFAULT_MESSAGE_SPACING_MS),
    )

    try:
        static_info = await client.read_device_info()
    except SofarModbusError as err:
        raise ConfigEntryNotReady(f"Inverter non raggiungibile: {err}") from err

    coordinator = SofarME3000SPCoordinator(hass, entry, static_info)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload integration when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
