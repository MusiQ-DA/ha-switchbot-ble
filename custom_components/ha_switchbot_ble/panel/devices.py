"""``devices``: every loaded device with the panel features it supports."""

from __future__ import annotations

from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
import voluptuous as vol

from ..sbble import MODELS as LIBRARY_MODELS
from ..storage import OFFSET_KEYS
from . import WS, loaded_entries
from .covers import is_calibratable_cover
from .keypad import has_biometrics, is_keypad, supports_schedule
from .locks import has_auto_calibration, is_calibratable_lock, supports_half_lock
from .purifier import supports_schedule as supports_purifier_schedule
from .sensors import has_correction, supports_device_calibration

OFFSET_LIMITS = {k: [lo, hi] for k, (lo, hi, _) in OFFSET_KEYS.items()}


def _kind(entry: ConfigEntry) -> str:
    """Group in the panel's device list."""
    spec = entry.runtime_data.spec
    if spec.panel_kind:
        return spec.panel_kind
    platforms = set(spec.platforms)
    for kind, matches in (
        ("lock", is_calibratable_lock(entry)),
        ("keypad", is_keypad(entry)),
        ("sensor", has_correction(entry)),
        ("cover", Platform.COVER in platforms),
        ("appliance", bool(platforms & {Platform.HUMIDIFIER, Platform.CLIMATE, Platform.FAN})),
        ("light", Platform.LIGHT in platforms),
        ("switch", Platform.SWITCH in platforms),
        ("sensor", platforms <= {Platform.SENSOR, Platform.BINARY_SENSOR, Platform.EVENT,
                                Platform.SELECT, Platform.BUTTON}),
    ):
        if matches:
            return kind
    return "other"


def _device(entry: ConfigEntry, devices: dr.DeviceRegistry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    registered = dr.async_entries_for_config_entry(devices, entry.entry_id)
    if coordinator.spec.channels > 1 and coordinator.channels == (None,):
        # one unit now: not a channel device left from before
        registered = [d for d in registered if d.connections]
    device = next(iter(registered), None)
    model, kind = coordinator.model, _kind(entry)
    return {
        "entry_id": entry.entry_id,
        "device_id": device.id if device else None,
        "name": coordinator.device_name,
        "type": coordinator.spec.type,  # the catalog's model id ("curtain_3", "lock_ultra")
        "model": model.value,
        # product name as the app shows it ("Keypad Touch"), not the library id ("WoKeypadTouch")
        "model_name": info.name if (info := LIBRARY_MODELS.get(model)) else model.value,
        "address": coordinator.ble_device.address,
        "available": coordinator.available,
        "kind": kind,
        "features": {
            "correction": has_correction(entry),
            "device_calibration": supports_device_calibration(entry),
            "lock_calibration": is_calibratable_lock(entry),
            "half_lock": supports_half_lock(entry),
            "auto_calibration": has_auto_calibration(entry),
            "keypad": kind == "keypad",
            "recognition_schedule": supports_schedule(entry),
            "purifier_schedule": supports_purifier_schedule(entry),
            "biometrics": has_biometrics(entry),
            "cover_calibration": is_calibratable_cover(entry),
        },
    }


@websocket_api.websocket_command({vol.Required("type"): f"{WS}/panel/devices"})
@websocket_api.require_admin
@callback
def ws_devices(hass: HomeAssistant, connection, msg: dict) -> None:
    devices = dr.async_get(hass)
    connection.send_result(msg["id"], {
        "devices": [_device(e, devices) for e in loaded_entries(hass)],
        "offset_limits": OFFSET_LIMITS,
    })


COMMANDS = (ws_devices,)
