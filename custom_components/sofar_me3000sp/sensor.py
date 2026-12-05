"""Sensor entities for Sofar ME3000SP / ZCS Azzurro 3000SP."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SofarME3000SPCoordinator


@dataclass(frozen=True, kw_only=True)
class SofarSensorDescription(SensorEntityDescription):
    """Describe a Sofar ME3000SP sensor."""


SENSORS: tuple[SofarSensorDescription, ...] = (
    # --- STATO & CONTROLLO IN TEMPO REALE ---
    SofarSensorDescription(
        key="live_activity",
        name="Stato Attuale",
        icon="mdi:battery-heart-variant",
    ),
    SofarSensorDescription(
        key="effective_action",
        name="Azione Attiva",
        icon="mdi:play-circle-outline",
    ),
    SofarSensorDescription(
        key="last_command_ack",
        name="Conferma Inverter ACK",
        icon="mdi:check-network-outline",
    ),
    SofarSensorDescription(
        key="pending_changes",
        name="Stato Modifiche",
        icon="mdi:sync-alert",
    ),
    SofarSensorDescription(
        key="run_mode",
        name="Stato Hardware Inverter",
        icon="mdi:state-machine",
    ),
    SofarSensorDescription(
        key="hw_work_mode",
        name="Modalità Hardware Inverter",
        icon="mdi:cog-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="hw_timing_charge_window",
        name="Fascia Timing Carica Hardware",
        icon="mdi:calendar-clock",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="hw_timing_discharge_window",
        name="Fascia Timing Scarica Hardware",
        icon="mdi:calendar-clock-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="hw_tou_charge_window",
        name="Fascia Time of Use Hardware",
        icon="mdi:clock-check-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="fault_status",
        name="Stato Allarmi",
        icon="mdi:alert-circle-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    # --- BATTERIA CONNESSA ---
    SofarSensorDescription(
        key="battery_soc_pct",
        name="Batteria SOC",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SofarSensorDescription(
        key="battery_power_w",
        name="Batteria Potenza",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:battery-charging",
    ),
    SofarSensorDescription(
        key="battery_charge_power_w",
        name="Batteria Potenza Carica",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:battery-arrow-up",
    ),
    SofarSensorDescription(
        key="battery_discharge_power_w",
        name="Batteria Potenza Scarica",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:battery-arrow-down",
    ),
    SofarSensorDescription(
        key="battery_voltage_v",
        name="Batteria Voltaggio",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SofarSensorDescription(
        key="battery_current_a",
        name="Batteria Corrente",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SofarSensorDescription(
        key="battery_temp_c",
        name="Batteria Temperatura",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SofarSensorDescription(
        key="battery_cycles",
        name="Batteria Cicli",
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:counter",
    ),
    SofarSensorDescription(
        key="battery_type",
        name="Batteria Tipo Configurato",
        icon="mdi:battery-settings",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_capacity_ah",
        name="Batteria Capacità Configurata",
        native_unit_of_measurement="Ah",
        icon="mdi:battery-high",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_max_charge_v",
        name="Batteria Tensione Max Carica",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        icon="mdi:battery-charging-100",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_max_charge_a",
        name="Batteria Corrente Max Carica",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        icon="mdi:current-dc",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_overvoltage_v",
        name="Batteria Protezione Sovratensione",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        icon="mdi:flash-alert",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_min_discharge_v",
        name="Batteria Tensione Min Scarica",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        icon="mdi:battery-20",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_max_discharge_a",
        name="Batteria Corrente Max Scarica",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        icon="mdi:current-dc",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_undervoltage_v",
        name="Batteria Protezione Sottotensione",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        icon="mdi:battery-alert",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_dod_pct",
        name="Batteria DOD Configurato",
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:battery-low",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_eps_dod_pct",
        name="Batteria DOD EPS Configurato",
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:battery-heart-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_empty_v",
        name="Batteria Tensione Scarica Empty",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        icon="mdi:battery-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="battery_full_v",
        name="Batteria Tensione Piena Full",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        icon="mdi:battery",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    # --- CT (PINZE AMPEROMETRICHE) & RETE ---
    SofarSensorDescription(
        key="ct1_grid_power_w",
        name="CT1 Rete Potenza Netta",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:transmission-tower",
    ),
    SofarSensorDescription(
        key="grid_import_w",
        name="CT1 Prelievo da Rete",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:transmission-tower-import",
    ),
    SofarSensorDescription(
        key="grid_export_w",
        name="CT1 Esportazione in Rete",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:transmission-tower-export",
    ),
    SofarSensorDescription(
        key="ct2_pv_power_w",
        name="CT2 Fotovoltaico Potenza",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:solar-power",
    ),
    SofarSensorDescription(
        key="house_load_w",
        name="Carichi Casa Potenza",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:home-lightning-bolt",
    ),
    SofarSensorDescription(
        key="inverter_io_w",
        name="Inverter Potenza AC",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:current-ac",
    ),
    SofarSensorDescription(
        key="grid_voltage_v",
        name="Tensione Rete",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SofarSensorDescription(
        key="grid_frequency_hz",
        name="Frequenza Rete",
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- TEMPERATURE INVERTER ---
    SofarSensorDescription(
        key="inverter_inner_temp_c",
        name="Inverter Temperatura Interna",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SofarSensorDescription(
        key="inverter_heatsink_temp_c",
        name="Inverter Temperatura Dissipatore",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    # --- ENERGIE GIORNALIERE (per Plancia Energia) ---
    SofarSensorDescription(
        key="pv_energy_today_kwh",
        name="Energia FV Oggi",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    SofarSensorDescription(
        key="export_energy_today_kwh",
        name="Energia Immessa Oggi",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    SofarSensorDescription(
        key="import_energy_today_kwh",
        name="Energia Prelevata Oggi",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    SofarSensorDescription(
        key="load_energy_today_kwh",
        name="Energia Carichi Oggi",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    SofarSensorDescription(
        key="battery_charge_today_kwh",
        name="Energia Carica Batteria Oggi",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    SofarSensorDescription(
        key="battery_discharge_today_kwh",
        name="Energia Scarica Batteria Oggi",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sofar ME3000SP sensors."""
    coordinator: SofarME3000SPCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(SofarME3000SPSensor(coordinator, desc) for desc in SENSORS)


class SofarME3000SPSensor(CoordinatorEntity[SofarME3000SPCoordinator], SensorEntity):
    """Representation of a Sofar ME3000SP sensor."""

    _attr_has_entity_name = True
    entity_description: SofarSensorDescription

    def __init__(
        self,
        coordinator: SofarME3000SPCoordinator,
        description: SofarSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.serial_number}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get(self.entity_description.key)
