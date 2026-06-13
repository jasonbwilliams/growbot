"""Config flow for the Growbot integration.

Wizard:
  1. Discover growbot ESPHome Bluetooth proxies (zeroconf and/or the live
     Bluetooth scanner registry) and let the user multi-select them.
  2. For each selected growbot proxy, list the ``miflora*`` BLE devices that that
     specific proxy has detected (scoped via the advertisement ``source``) and
     let the user multi-select them.
  3. Create a single config entry describing every selected growbot proxy and its
     chosen miflora devices.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BaseHaScanner,
    async_current_scanners,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import (
    CONF_GROWBOTS,
    CONF_MIFLORA,
    CONF_SCANNER_SOURCE,
    CONF_SELECTED_GROWBOTS,
    DOMAIN,
    ESPHOME_ZEROCONF_TYPE,
    GROWBOT_PREFIX,
    MIFLORA_PREFIX,
)


def _node_name(discovery_info: ZeroconfServiceInfo) -> str:
    """Return the ESPHome node name from a zeroconf record."""
    return discovery_info.name.removesuffix(f".{ESPHOME_ZEROCONF_TYPE}")


def _growbot_scanners(hass) -> dict[str, str]:
    """Return {scanner_source: scanner_name} for live growbot proxies."""
    scanners: dict[str, str] = {}
    scanner: BaseHaScanner
    for scanner in async_current_scanners(hass):
        name = scanner.name or ""
        if name.lower().startswith(GROWBOT_PREFIX):
            scanners[scanner.source] = name
    return scanners


def _configured_sources(hass) -> set[str]:
    """Scanner sources already covered by an existing config entry."""
    sources: set[str] = set()
    for entry in hass.config_entries.async_entries(DOMAIN):
        for cfg in entry.data.get(CONF_GROWBOTS, {}).values():
            sources.add(cfg[CONF_SCANNER_SOURCE])
    return sources


def _miflora_for_source(hass, source: str) -> dict[str, str]:
    """Return {ble_address: label} for miflora devices seen by one proxy."""
    options: dict[str, str] = {}
    for info in async_discovered_service_info(hass, connectable=False):
        if info.source != source:
            continue
        if info.name and info.name.lower().startswith(MIFLORA_PREFIX):
            options[info.address] = f"{info.name} ({info.address}) {info.rssi} dBm"
    return options


class GrowbotConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the Growbot config flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise wizard state."""
        # source -> name for the proxies the user selected.
        self._selected: dict[str, str] = {}
        # ordered list of selected sources, consumed one per miflora step.
        self._queue: list[str] = []
        # source -> {name, scanner_source, miflora: [...]} accumulated result.
        self._result: dict[str, dict[str, Any]] = {}

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle a growbot ESPHome device discovered over zeroconf."""
        node = _node_name(discovery_info)
        if not node.lower().startswith(GROWBOT_PREFIX):
            return self.async_abort(reason="not_growbot")
        # Dedupe concurrent discovery flows per physical device; aggregate entries
        # are de-duplicated separately by scanner source in async_step_user.
        await self.async_set_unique_id(
            discovery_info.properties.get("mac", node), raise_on_progress=False
        )
        self.context["title_placeholders"] = {"name": node}
        return await self.async_step_user()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Discover growbot proxies and let the user select them."""
        available = {
            source: name
            for source, name in _growbot_scanners(self.hass).items()
            if source not in _configured_sources(self.hass)
        }

        if not available:
            return self.async_abort(reason="no_devices_found")

        if user_input is not None:
            self._selected = {
                source: available[source]
                for source in user_input[CONF_SELECTED_GROWBOTS]
            }
            self._queue = list(self._selected)
            return await self.async_step_select_miflora()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SELECTED_GROWBOTS): cv.multi_select(
                        {source: name for source, name in available.items()}
                    )
                }
            ),
        )

    async def async_step_select_miflora(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """For the next selected growbot, pick its miflora devices."""
        source = self._queue[0]
        name = self._selected[source]

        if user_input is not None:
            self._result[source] = {
                CONF_SCANNER_SOURCE: source,
                CONF_MIFLORA: list(user_input.get(CONF_MIFLORA, [])),
            }
            self._queue.pop(0)
            if self._queue:
                return await self.async_step_select_miflora()
            return self._create_entry()

        options = _miflora_for_source(self.hass, source)
        return self.async_show_form(
            step_id="select_miflora",
            data_schema=vol.Schema(
                {vol.Optional(CONF_MIFLORA, default=[]): cv.multi_select(options)}
            ),
            description_placeholders={"growbot": name},
            last_step=len(self._queue) == 1,
        )

    def _create_entry(self) -> ConfigFlowResult:
        """Create the config entry from accumulated selections."""
        growbots = {
            self._selected[source]: data for source, data in self._result.items()
        }
        count = len(growbots)
        title = (
            next(iter(growbots))
            if count == 1
            else f"Growbot ({count} proxies)"
        )
        return self.async_create_entry(
            title=title, data={CONF_GROWBOTS: growbots}
        )
