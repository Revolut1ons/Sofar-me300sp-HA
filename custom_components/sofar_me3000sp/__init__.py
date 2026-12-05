"""Sofar ME3000SP / ZCS Azzurro 3000SP Control integration + built-in Lovelace card."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, Platform
from homeassistant.core import CoreState, Event, HomeAssistant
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

STATIC_URL_BASE = "/sofar_me3000sp"
CARD_FILENAME = "sofar-me3000sp-card.js"
CARD_VERSION = "1.3.2"
CARD_URL_BASE = f"{STATIC_URL_BASE}/{CARD_FILENAME}"
CARD_URL_VERSIONED = f"{CARD_URL_BASE}?v={CARD_VERSION}"

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.TIME,
    Platform.BUTTON,
]


async def _async_register_lovelace_resource(hass: HomeAssistant) -> None:
    """Register or update the card JS module in Lovelace storage resources."""
    lovelace = hass.data.get("lovelace")
    resources = None
    if lovelace is not None:
        if hasattr(lovelace, "resources"):
            resources = lovelace.resources
        elif isinstance(lovelace, dict):
            resources = lovelace.get("resources")

    if resources is None or not hasattr(resources, "async_create_item"):
        _LOGGER.debug("Lovelace in modalità YAML o non in storage mode; uso add_extra_js_url")
        return

    try:
        if hasattr(resources, "loaded") and not resources.loaded:
            await resources.async_load()

        existing = list(resources.async_items())
        for item in existing:
            url = item.get("url", "")
            if url == CARD_URL_VERSIONED:
                return
            if url.startswith(CARD_URL_BASE):
                await resources.async_update_item(
                    item["id"],
                    {"res_type": "module", "url": CARD_URL_VERSIONED},
                )
                _LOGGER.info("Aggiornata risorsa Lovelace: %s", CARD_URL_VERSIONED)
                return

        await resources.async_create_item(
            {"res_type": "module", "url": CARD_URL_VERSIONED}
        )
        _LOGGER.info("Creata risorsa Lovelace: %s", CARD_URL_VERSIONED)
    except Exception as err:
        _LOGGER.warning("Registrazione risorsa Lovelace non riuscita: %s", err)


async def _async_register_frontend_card(hass: HomeAssistant) -> None:
    """Serve frontend/ directory and register the built-in Lovelace card."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("_frontend_registered"):
        return

    frontend_dir = Path(__file__).parent / "frontend"
    card_file = frontend_dir / CARD_FILENAME
    if not card_file.exists():
        _LOGGER.warning("File card frontend non trovato: %s", card_file)
        return

    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL_BASE, str(frontend_dir), cache_headers=False)]
        )
        add_extra_js_url(hass, CARD_URL_VERSIONED)

        if hass.state == CoreState.running:
            await _async_register_lovelace_resource(hass)
        else:
            async def _on_started(_event: Event) -> None:
                await _async_register_lovelace_resource(hass)

            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _on_started)

        domain_data["_frontend_registered"] = True
        _LOGGER.info("Card frontend esposta su %s", CARD_URL_VERSIONED)
    except Exception as err:
        _LOGGER.warning("Impossibile registrare la card Lovelace integrata: %s", err)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up static frontend path early during Home Assistant startup."""
    await _async_register_frontend_card(hass)
    return True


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
