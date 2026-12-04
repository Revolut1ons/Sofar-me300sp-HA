"""Select entity for Sofar ME3000SP operating mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, SELECTABLE_MODES
from .coordinator import SofarME3000SPCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sofar ME3000SP select entity."""
    coordinator: SofarME3000SPCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SofarModeSelect(coordinator)])


class SofarModeSelect(
    CoordinatorEntity[SofarME3000SPCoordinator], RestoreEntity, SelectEntity
):
    """Select operating mode for Sofar ME3000SP in Passive Mode."""

    _attr_has_entity_name = True
    _attr_name = "Modalità Operativa"
    _attr_icon = "mdi:battery-sync"
    _attr_options = SELECTABLE_MODES

    def __init__(self, coordinator: SofarME3000SPCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.serial_number}_operating_mode"
        self._attr_device_info = coordinator.device_info

    async def async_added_to_hass(self) -> None:
        """Restore last selected mode on Home Assistant restart."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state and last_state.state in SELECTABLE_MODES:
            self.coordinator.mode = last_state.state
            self.async_write_ha_state()

    @property
    def current_option(self) -> str:
        return self.coordinator.mode

    async def async_select_option(self, option: str) -> None:
        if option not in SELECTABLE_MODES:
            return
        self.coordinator.mode = option
        self.async_write_ha_state()
        await self.coordinator.async_apply_control_now()
