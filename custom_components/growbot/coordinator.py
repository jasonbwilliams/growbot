"""Bluetooth coordinator for Growbot miflora devices.

One ActiveBluetoothProcessorCoordinator is created per miflora BLE address. It
listens passively to advertisements relayed by the growbot ESPHome Bluetooth
proxies and, when a connectable path is available, actively polls the device
(e.g. for battery / realtime values) using the ``xiaomi-ble`` parser.
"""

from __future__ import annotations

import logging

from xiaomi_ble import SensorUpdate, XiaomiBluetoothDeviceData

from homeassistant.components.bluetooth import (
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
    async_ble_device_from_address,
)
from homeassistant.components.bluetooth.active_update_processor import (
    ActiveBluetoothProcessorCoordinator,
)
from homeassistant.core import CoreState, HomeAssistant


def build_growbot_coordinator(
    hass: HomeAssistant, logger: logging.Logger, address: str
) -> ActiveBluetoothProcessorCoordinator[SensorUpdate]:
    """Create a passive/active BLE coordinator for a single miflora device.

    ``address`` is the BLE MAC address of the miflora device. Parsing is handled
    by ``XiaomiBluetoothDeviceData``; if the device named ``miflora*`` is not a
    genuine Xiaomi Flower Care the parser will simply yield no measurements, in
    which case a custom parser can be swapped in here.
    """
    data = XiaomiBluetoothDeviceData()

    def _needs_poll(
        service_info: BluetoothServiceInfoBleak, last_poll: float | None
    ) -> bool:
        return (
            hass.state is CoreState.running
            and data.poll_needed(service_info, last_poll)
            and bool(
                async_ble_device_from_address(
                    hass, service_info.device.address, connectable=True
                )
            )
        )

    async def _async_poll(service_info: BluetoothServiceInfoBleak) -> SensorUpdate:
        # The advertisement may have been picked up by a non-connectable proxy;
        # resolve a connectable device (another proxy / local adapter) for GATT.
        if service_info.connectable:
            connectable_device = service_info.device
        elif device := async_ble_device_from_address(
            hass, service_info.device.address, True
        ):
            connectable_device = device
        else:
            raise RuntimeError(
                f"No connectable device found for {service_info.device.address}"
            )
        return await data.async_poll(connectable_device)

    return ActiveBluetoothProcessorCoordinator(
        hass,
        logger,
        address=address,
        mode=BluetoothScanningMode.PASSIVE,
        update_method=data.update,
        needs_poll_method=_needs_poll,
        poll_method=_async_poll,
        connectable=False,
    )
