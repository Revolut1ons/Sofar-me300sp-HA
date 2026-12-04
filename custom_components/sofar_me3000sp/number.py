"""Number entities for Sofar ME3000SP power and SOC limits."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SofarME3000SPCoordinator


@dataclass(frozen=True, kw_only=True)
class SofarNumberDescription(NumberEntityDescription):
    """Describe a Sofar ME3000SP control number."""

    attr_name: str


NUMBERS: tuple[SofarNumberDescription, ...] = (
    SofarNumberDescription(
        key="target_power_w",
        name="Potenza Target Carica/Scarica",
        attr_name="target_power_w",
        native_min_value=100,
        native_max_value=3000,
        native_step=100,
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=NumberDeviceClass.POWER,
        mode=NumberMode.SLIDER,
        icon="mdi:flash",
    ),
    SofarNumberDescription(
        key="max_charge_soc",
        name="Limite Massimo SOC Carica",
        attr_name="max_charge_soc",
        native_min_value=20,
        native_max_value=100,
        native_step=5,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.SLIDER,
        icon="mdi:battery-charging-high",
    ),
    SofarNumberDescription(
        key="min_discharge_soc",
        name="Limite Minimo SOC Scarica",
        attr_name="min_discharge_soc",
        native_min_value=10,
        native_max_value=90,
        native_step=5,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.SLIDER,
        icon="mdi:battery-low",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sofar ME3000SP number entities."""
    coordinator: SofarME3000SPCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(SofarControlNumber(coordinator, desc) for desc in NUMBERS)


class SofarControlNumber(
    CoordinatorEntity[SofarME3000SPCoordinator], RestoreEntity, NumberEntity
):
    """Control slider for Sofar ME3000SP."""

    _attr_has_entity_name = True
    entity_description: SofarNumberDescription

    def __init__(
        self,
        coordinator: SofarME3000SPCoordinator,
        description: SofarNumberDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.serial_number}_{description.key}"
        self._attr_device_info = coordinator.device_info

    async def async_added_to_hass(self) -> None:
        """Restore previous slider value on Home Assistant restart."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state and last_state.state not in ("unknown", "unavailable", ""):
            try:
                val = int(float(last_state.state))
                min_v = int(self.entity_description.native_min_value or 0)
                max_v = int(self.entity_description.native_max_value or 3000)
                if min_v <= val <= max_v:
                    setattr(self.coordinator, self.entity_description.attr_name, val)
                    self.async_write_ha_state()
            except (ValueError, TypeError):
                pass

    @property
    def native_value(self) -> float:
        return float(getattr(self.coordinator, self.entity_description.attr_name))

    async def async_set_native_value(self, value: float) -> None:
        setattr(self.coordinator, self.entity_description.attr_name, int(round(value)))
        self.async_write_ha_state()
        await self.coordinator.async_apply_control_now()
