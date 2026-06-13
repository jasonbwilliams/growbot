"""Plant sensors for miflora devices detected by growbot proxies.

The advertisement/poll data is parsed by ``xiaomi-ble`` into ``SensorUpdate``
objects; the converter below maps those to Home Assistant sensor entities. The
mapping is intentionally scoped to the Flower Care / miflora measurement set but
unknown measurements are skipped rather than raising, so the parser can evolve.
"""

from __future__ import annotations

from functools import partial
from typing import cast

from xiaomi_ble import DeviceClass, SensorUpdate, Units

from homeassistant.components.bluetooth.passive_update_processor import (
    PassiveBluetoothDataProcessor,
    PassiveBluetoothDataUpdate,
    PassiveBluetoothEntityKey,
    PassiveBluetoothProcessorEntity,
)
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    LIGHT_LUX,
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfConductivity,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.sensor import sensor_device_info_to_hass_device_info

from . import GrowbotConfigEntry
from .const import DOMAIN

# The plant-sensor set: soil moisture, temperature, conductivity (fertility),
# illuminance, battery, plus diagnostic signal strength.
SENSOR_DESCRIPTIONS: dict[tuple, SensorEntityDescription] = {
    (DeviceClass.BATTERY, Units.PERCENTAGE): SensorEntityDescription(
        key=f"{DeviceClass.BATTERY}_{Units.PERCENTAGE}",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    (DeviceClass.CONDUCTIVITY, Units.CONDUCTIVITY): SensorEntityDescription(
        key=str(Units.CONDUCTIVITY),
        device_class=SensorDeviceClass.CONDUCTIVITY,
        native_unit_of_measurement=UnitOfConductivity.MICROSIEMENS_PER_CM,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    (DeviceClass.ILLUMINANCE, Units.LIGHT_LUX): SensorEntityDescription(
        key=f"{DeviceClass.ILLUMINANCE}_{Units.LIGHT_LUX}",
        device_class=SensorDeviceClass.ILLUMINANCE,
        native_unit_of_measurement=LIGHT_LUX,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    (DeviceClass.MOISTURE, Units.PERCENTAGE): SensorEntityDescription(
        key=f"{DeviceClass.MOISTURE}_{Units.PERCENTAGE}",
        device_class=SensorDeviceClass.MOISTURE,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    (DeviceClass.TEMPERATURE, Units.TEMP_CELSIUS): SensorEntityDescription(
        key=f"{DeviceClass.TEMPERATURE}_{Units.TEMP_CELSIUS}",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    (
        DeviceClass.SIGNAL_STRENGTH,
        Units.SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    ): SensorEntityDescription(
        key=f"{DeviceClass.SIGNAL_STRENGTH}_{Units.SIGNAL_STRENGTH_DECIBELS_MILLIWATT}",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
}


def _device_key_to_entity_key(device_key) -> PassiveBluetoothEntityKey:
    """Convert a sensor_state_data DeviceKey into a HA entity key."""
    return PassiveBluetoothEntityKey(device_key.key, device_key.device_id)


def sensor_update_to_bluetooth_data_update(
    sensor_update: SensorUpdate, *, via_device: tuple[str, str] | None = None
) -> PassiveBluetoothDataUpdate[float | None]:
    """Convert a xiaomi-ble sensor update into a HA bluetooth data update.

    ``via_device`` nests each miflora device beneath the growbot proxy that
    detected it.
    """
    entity_descriptions: dict[PassiveBluetoothEntityKey, SensorEntityDescription] = {}
    for device_key, description in sensor_update.entity_descriptions.items():
        if not description.device_class:
            continue
        mapped = SENSOR_DESCRIPTIONS.get(
            (description.device_class, description.native_unit_of_measurement)
        )
        if mapped is None:
            continue
        entity_descriptions[_device_key_to_entity_key(device_key)] = mapped

    devices = {}
    for device_id, device_info in sensor_update.devices.items():
        hass_device_info = sensor_device_info_to_hass_device_info(device_info)
        if via_device is not None:
            hass_device_info["via_device"] = via_device
        devices[device_id] = hass_device_info

    return PassiveBluetoothDataUpdate(
        devices=devices,
        entity_descriptions=entity_descriptions,
        entity_data={
            _device_key_to_entity_key(device_key): cast(
                "float | None", sensor_values.native_value
            )
            for device_key, sensor_values in sensor_update.entity_values.items()
        },
        entity_names={
            _device_key_to_entity_key(device_key): sensor_values.name
            for device_key, sensor_values in sensor_update.entity_values.items()
            if (
                description := entity_descriptions.get(
                    _device_key_to_entity_key(device_key)
                )
            )
            is None
            or (description.translation_key is None and description.device_class is None)
        },
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GrowbotConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Growbot miflora sensors for a config entry."""
    for miflora in entry.runtime_data.miflora:
        via_device = (DOMAIN, miflora.scanner_source)
        processor: PassiveBluetoothDataProcessor[float | None] = (
            PassiveBluetoothDataProcessor(
                partial(
                    sensor_update_to_bluetooth_data_update, via_device=via_device
                )
            )
        )
        entry.async_on_unload(
            processor.async_add_entities_listener(
                GrowbotSensorEntity, async_add_entities
            )
        )
        entry.async_on_unload(
            miflora.coordinator.async_register_processor(
                processor, SensorEntityDescription
            )
        )


class GrowbotSensorEntity(
    PassiveBluetoothProcessorEntity[PassiveBluetoothDataProcessor[float | None]],
    SensorEntity,
):
    """A miflora plant sensor."""

    @property
    def native_value(self) -> int | float | None:
        """Return the native value."""
        return self.processor.entity_data.get(self.entity_key)
