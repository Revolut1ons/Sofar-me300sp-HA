"""Button entities for explicit Read and Write synchronization with Sofar ME3000SP."""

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
    """Set up Sofar ME3000SP read/write button entities."""
    coordinator: SofarME3000SPCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            SofarReadNowButton(coordinator),
            SofarWriteNowButton(coordinator),
        ]
    )


class SofarReadNowButton(CoordinatorEntity[SofarME3000SPCoordinator], ButtonEntity):
    """Button to read live telemetry, 0x10B0 battery params, and 0x1200 settings."""

    _attr_has_entity_name = True
    _attr_name = "Leggi da Inverter"
    _attr_icon = "mdi:download-network-outline"

    def __init__(self, coordinator: SofarME3000SPCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.serial_number}_read_from_inverter"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        """Read all parameters from inverter and sync UI controls."""
        await self.coordinator.async_read_all_from_inverter()


class SofarWriteNowButton(CoordinatorEntity[SofarME3000SPCoordinator], ButtonEntity):
    """Button to write staged mode/power/TOU settings to inverter via Modbus 0x10."""

    _attr_has_entity_name = True
    _attr_name = "Scrivi su Inverter"
    _attr_icon = "mdi:upload-network-outline"

    def __init__(self, coordinator: SofarME3000SPCoordinator) -> None:
        super().__init__(coordinator)
        # Keep unique_id compatible with existing v1.2.0 installs
        self._attr_unique_id = f"{coordinator.serial_number}_send_command_now"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        """Explicitly write staged control settings to inverter."""
        await self.coordinator.async_apply_control_now()
