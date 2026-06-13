"""The Growbot integration.

Bridges ESPHome ``growbot*`` Bluetooth proxies to the ``miflora*`` plant sensors
they detect. Each config entry holds one or more growbot proxies; each proxy
holds the set of miflora devices the user selected during the config flow.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging

from xiaomi_ble import SensorUpdate

from homeassistant.components.bluetooth.active_update_processor import (
    ActiveBluetoothProcessorCoordinator,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import CONF_GROWBOTS, CONF_MIFLORA, CONF_SCANNER_SOURCE, DOMAIN
from .coordinator import build_growbot_coordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]


@dataclass
class GrowbotMiflora:
    """A single miflora device tracked via a specific growbot proxy."""

    coordinator: ActiveBluetoothProcessorCoordinator[SensorUpdate]
    address: str
    growbot_name: str
    scanner_source: str


@dataclass
class GrowbotRuntimeData:
    """Runtime data stored on the config entry."""

    miflora: list[GrowbotMiflora] = field(default_factory=list)


type GrowbotConfigEntry = ConfigEntry[GrowbotRuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: GrowbotConfigEntry) -> bool:
    """Set up Growbot from a config entry."""
    growbots: dict[str, dict] = entry.data[CONF_GROWBOTS]
    device_registry = dr.async_get(hass)
    runtime = GrowbotRuntimeData()

    for growbot_name, cfg in growbots.items():
        source = cfg[CONF_SCANNER_SOURCE]
        # Register the growbot proxy as a "hub" device so the miflora sensors can
        # be nested beneath it via `via_device`.
        device_registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, source)},
            name=growbot_name,
            manufacturer="ESPHome",
            model="Growbot Bluetooth proxy",
        )
        for address in cfg[CONF_MIFLORA]:
            runtime.miflora.append(
                GrowbotMiflora(
                    coordinator=build_growbot_coordinator(hass, _LOGGER, address),
                    address=address,
                    growbot_name=growbot_name,
                    scanner_source=source,
                )
            )

    entry.runtime_data = runtime

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Start advertisement processing only after the platforms have registered
    # their listeners, so no early updates are missed.
    for miflora in runtime.miflora:
        entry.async_on_unload(miflora.coordinator.async_start())

    return True


async def async_unload_entry(hass: HomeAssistant, entry: GrowbotConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
