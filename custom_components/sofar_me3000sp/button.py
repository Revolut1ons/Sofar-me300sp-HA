"""Button entity to force immediate command dispatch to Sofar ME3000SP."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SofarME3000SPCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sofar ME3000SP button entities."""
    coordinator: SofarME3000SPCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SofarSendNowButton(coordinator)])


class SofarSendNowButton(CoordinatorEntity[SofarME3000SPCoordinator], ButtonEntity):
    """Button to immediately re-send Passive Mode command and refresh data."""

    _attr_has_entity_name = True
    _attr_name = "Invia Comando Ora"
    _attr_icon = "mdi:send-check"

    def __init__(self, coordinator: SofarME3000SPCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.serial_number}_send_command_now"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        """Immediately apply control and refresh telemetry."""
        await self.coordinator.async_apply_control_now()
