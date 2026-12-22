"""Coordinator: advertisements, polling and the periodic settings read."""

import asyncio
import contextlib
from datetime import timedelta
import logging
from typing import TYPE_CHECKING, Any, override

from bleak.exc import BleakError
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth.active_update_coordinator import (
    ActiveBluetoothDataUpdateCoordinator,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.start import async_at_started

from .sbble import Device, Model, OperationError

if TYPE_CHECKING:
    from bleak.backends.device import BLEDevice

    from .catalog import ModelSpec


_LOGGER = logging.getLogger(__name__)
SETTING_PLATFORMS = {Platform.NUMBER, Platform.SELECT, Platform.SWITCH, Platform.TIME}

DEVICE_STARTUP_TIMEOUT = 30
SETTINGS_REFRESH_INTERVAL = timedelta(hours=6)
BLE_ERRORS = (OperationError, BleakError, TimeoutError)

type SwitchbotConfigEntry = ConfigEntry[SwitchbotDataUpdateCoordinator]


class SwitchbotDataUpdateCoordinator(ActiveBluetoothDataUpdateCoordinator[None]):
    """Coordinator of one device: advertisements, polling and availability."""

    def __init__(
        self,
        hass: HomeAssistant,
        logger: logging.Logger,
        ble_device: BLEDevice,
        device: Device,
        base_unique_id: str,
        device_name: str,
        connectable: bool,
        model: Model,
        config_entry: ConfigEntry,
        spec: ModelSpec,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass=hass,
            logger=logger,
            address=ble_device.address,
            needs_poll_method=self._needs_poll,
            poll_method=self._async_update,
            mode=bluetooth.BluetoothScanningMode.ACTIVE,
            connectable=connectable,
        )
        self.ble_device = ble_device
        self.device = device
        self.device_name = device_name
        self.base_unique_id = base_unique_id
        self.model = model
        self.config_entry = config_entry
        self.spec = spec
        self.channels = self._current_channels()
        self._ready_event = asyncio.Event()
        self._was_unavailable = True

    def _current_channels(self) -> tuple[int | None, ...]:
        """The channels that have entities: (None,) for a device that works as one unit."""
        spec = self.spec
        if spec.channels == 1 or (spec.one_unit is not None and spec.one_unit(self.device)):
            return (None,)
        return tuple(range(1, spec.channels + 1))

    @callback
    def _needs_poll(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        seconds_since_last_poll: float | None,
    ) -> bool:
        # Only poll if hass is running, we need to poll,
        # and we actually have a way to connect to the device
        return (
            self.hass.state is CoreState.running
            and self.connectable
            and self.device.poll_needed(seconds_since_last_poll)
            and bool(
                bluetooth.async_ble_device_from_address(
                    self.hass, service_info.device.address, connectable=True
                )
            )
        )

    async def _async_update(
        self, service_info: bluetooth.BluetoothServiceInfoBleak
    ) -> None:
        """Poll the device."""
        await self.device.update()

    @callback
    @override
    def _async_handle_unavailable(
        self, service_info: bluetooth.BluetoothServiceInfoBleak
    ) -> None:
        """Handle the device going unavailable."""
        super()._async_handle_unavailable(service_info)
        self._was_unavailable = True
        _LOGGER.info("Device %s is unavailable", self.device_name)

    @callback
    @override
    def _async_handle_bluetooth_event(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        """Handle a Bluetooth event."""
        self.ble_device = service_info.device
        if not (
            adv := self.device.parse_advertisement(
                service_info.device, service_info.advertisement
            )
        ):
            return
        known = self._ready_event.is_set()
        self._ready_event.set()
        _LOGGER.debug(
            "%s: Switchbot data: %s", self.ble_device.address, self.device.data
        )
        if not self.device.advertisement_changed(adv) and not self._was_unavailable:
            return
        if self._was_unavailable:
            self._was_unavailable = False
            _LOGGER.info("Device %s is online", self.device_name)
        self.device.update_from_advertisement(adv)
        if (channels := self._current_channels()) != self.channels:
            self.channels = channels
            if known:
                _LOGGER.info("%s: working mode changed, reloading", self.device_name)
                self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
                return
        super()._async_handle_bluetooth_event(service_info, change)

    def data_for(self, channel: int | None) -> dict[str, Any]:
        """Parsed data of the device, or of one channel of a multi-channel relay."""
        if channel is None:
            return self.device.data
        return self.device.get_parsed_data(channel)

    @callback
    def async_start_settings_refresh(self) -> None:
        """Read the settings (spec.refresh) after startup, then every 6 h."""
        if (read := self.spec.refresh) is None:
            return
        entry, first = self.config_entry, True

        async def _refresh(_now: object = None) -> None:
            nonlocal first
            if not self._settings_wanted():
                return
            try:
                await read(self.device, first)
            except BLE_ERRORS as err:
                _LOGGER.warning("%s: reading settings failed: %s", self.device_name, err)
                return
            first = False

        @callback
        def _schedule_first(_hass: HomeAssistant) -> None:
            entry.async_on_unload(
                async_call_later(self.hass, self.spec.refresh_delay, _refresh)
            )

        entry.async_on_unload(async_at_started(self.hass, _schedule_first))
        entry.async_on_unload(
            async_track_time_interval(self.hass, _refresh, SETTINGS_REFRESH_INTERVAL)
        )

    @callback
    def async_start_polling(self) -> None:
        """Read the device every ``spec.poll_interval`` (metering), when it can be reached."""
        if self.spec.poll_interval is None:
            return

        async def _poll(_now: object) -> None:
            if self.available and bluetooth.async_ble_device_from_address(
                self.hass, self.ble_device.address, connectable=True
            ):
                await self.device.refresh_quietly()

        self.config_entry.async_on_unload(
            async_track_time_interval(self.hass, _poll, self.spec.poll_interval)
        )

    def _settings_wanted(self) -> bool:
        """Whether the periodic read is worth a connection.

        Not without a connectable path, and not when every setting entity is
        disabled (Meter Pro CO2: its display settings are off by default and a
        read costs battery). Before the first read there are no setting
        entities yet: they are created from what it reports, so read then.
        The refresh button still reads on demand.
        """
        address = self.ble_device.address
        if bluetooth.async_ble_device_from_address(self.hass, address, connectable=True) is None:
            _LOGGER.debug("%s: no connectable path, settings not read", self.device_name)
            return False
        settings = [
            entry
            for entry in er.async_entries_for_config_entry(
                er.async_get(self.hass), self.config_entry.entry_id
            )
            if entry.entity_category is EntityCategory.CONFIG and entry.domain in SETTING_PLATFORMS
        ]
        return not settings or any(not entry.disabled for entry in settings)

    async def async_wait_ready(self) -> bool:
        """Wait for the device to be ready."""
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(DEVICE_STARTUP_TIMEOUT):
                await self._ready_event.wait()
                return True
        return False
