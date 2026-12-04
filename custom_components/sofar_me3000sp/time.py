"""Time entities for Sofar ME3000SP Time-of-Use schedule."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time

from homeassistant.components.time import TimeEntity, TimeEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SofarME3000SPCoordinator


@dataclass(frozen=True, kw_only=True)
class SofarTimeDescription(TimeEntityDescription):
    """Describe a Sofar ME3000SP time control entity."""

    attr_name: str


TIMES: tuple[SofarTimeDescription, ...] = (
    SofarTimeDescription(
        key="tou_start",
        name="TOU Inizio Carica",
        attr_name="tou_start",
        icon="mdi:clock-start",
    ),
    SofarTimeDescription(
        key="tou_end",
        name="TOU Fine Carica",
        attr_name="tou_end",
        icon="mdi:clock-end",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sofar ME3000SP time entities."""
    coordinator: SofarME3000SPCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(SofarControlTime(coordinator, desc) for desc in TIMES)


class SofarControlTime(
    CoordinatorEntity[SofarME3000SPCoordinator], RestoreEntity, TimeEntity
):
    """Time picker for Sofar ME3000SP Time-of-Use window."""

    _attr_has_entity_name = True
    entity_description: SofarTimeDescription

    def __init__(
        self,
        coordinator: SofarME3000SPCoordinator,
        description: SofarTimeDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.serial_number}_{description.key}"
        self._attr_device_info = coordinator.device_info

    async def async_added_to_hass(self) -> None:
        """Restore previous time on Home Assistant restart."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state and last_state.state not in ("unknown", "unavailable", ""):
            try:
                parts = [int(p) for p in last_state.state.split(":")]
                restored = time(parts[0], parts[1], parts[2] if len(parts) > 2 else 0)
                setattr(self.coordinator, self.entity_description.attr_name, restored)
                self.async_write_ha_state()
            except (ValueError, IndexError):
                pass

    @property
    def native_value(self) -> time:
        return getattr(self.coordinator, self.entity_description.attr_name)

    async def async_set_value(self, value: time) -> None:
        setattr(self.coordinator, self.entity_description.attr_name, value)
        self.async_write_ha_state()
        await self.coordinator.async_apply_control_now()
