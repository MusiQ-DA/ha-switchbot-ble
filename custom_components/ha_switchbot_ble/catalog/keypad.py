"""Keypads. Keypad / Keypad Touch: settings, actions, history; protocol in docs/keypad.md.

Passcode and NFC card management is in panel/keypad.py (the panel's Keypad tab).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import UnitOfTime

from ..entity import ButtonDesc, EventDesc
from ..event import HistoryEvent
from ..sbble import Model as M
from ..sbble.devices.keypads.keypad_base import BACKLIGHT_MODES, LOCK_BUTTON_MODES, KeypadBase
from ..sbble.devices.keypads.keypad_history import KEYPAD_EVENT_TYPES
from ..sbble.devices.keypads.keypad_vision_base import (
    VISION_DETECTION_OPTIONS,
    VISION_VOLUME_LEVELS,
)
from ..storage import entry_store
from .base import (
    CONFIG,
    ModelSpec,
    always,
    binary,
    diag,
    dynamic,
    enum,
    keyed,
    problem,
    setting_number,
    setting_select,
    setting_switch,
)

# --- status from the advertisement, shared with the common set ---------------------

STATUS_BINARY_SENSORS = keyed(
    problem("lockout", cat=None),
    problem("passcode_locked_out", cat=None, on=False),
    problem("nfc_locked_out", cat=None, on=False),
    problem("fingerprint_locked_out", cat=None, on=False),
)

STATUS_SENSORS = keyed(
    diag("event_counter", on=False),
    diag("passcodes_count"),
    diag("nfc_cards_count"),
)


async def read_keypad(device: KeypadBase, first: bool = False) -> dict[str, int]:
    """Settings and credential counts; the first read also sets the clock."""
    if first:
        await device.sync_time()
    await device.update()
    return await device.get_credential_counts()


def _action(key: str, press) -> ButtonDesc:
    return ButtonDesc(key=key, translation_key=key, entity_category=CONFIG,
                      add="always", press_fn=press)


def _credential_name(entity: Any, record: dict[str, Any], attrs: dict[str, Any]) -> None:
    kind = {"passcode": "passcodes", "nfc": "cards"}.get(record["source"])
    if kind and record.get("credential_id") is not None:
        item = entry_store(entity.hass).section(
            entity.coordinator.config_entry.entry_id, kind
        ).get(str(record["credential_id"]), {})
        attrs["credential_name"] = item.get("name", "") if item else None


ENTITIES = (
    *dynamic(*STATUS_SENSORS.values()),
    setting_switch("keypad_enabled", lambda d, v: d.set_keypad_enabled(v)),
    setting_switch("tamper_alarm_enabled", lambda d, v: d.set_tamper_alarm(v)),
    setting_switch("sound_enabled", lambda d, v: d.set_backlight_and_sound(sound=v)),
    setting_select("backlight_mode", BACKLIGHT_MODES.values(),
                   lambda d, v: d.set_backlight_and_sound(mode=v)),
    setting_select("lock_button_mode", LOCK_BUTTON_MODES.values(),
                   lambda d, v: d.set_lock_button(v)),
    setting_number("lock_button_time", 1, 600, lambda d, v: d.set_lock_button("timed", int(v))),
    _action("cancel_passcode_lockout", lambda d: d.cancel_lockout("passcode")),
    _action("cancel_nfc_lockout", lambda d: d.cancel_lockout("nfc")),
    _action("clear_tamper_alarm", lambda d: d.clear_tamper_alarm()),
    _action("cancel_duress_alarm", lambda d: d.cancel_duress_alarm()),
    _action("sync_time", lambda d: d.sync_time()),
    EventDesc(
        key="keypad_history",
        translation_key="keypad_history",
        event_types=list(KEYPAD_EVENT_TYPES),
        add="always",
        cls=HistoryEvent,
        trigger_fn=lambda d: tuple(
            d.get(k) for k in ("event_counter", "lockout", "tamper_alarm", "duress_alarm")
        ),
        read_fn=lambda dev, after: dev.get_log_records(after_key=after),
        read_delay=3.0,
        enrich_fn=_credential_name,
    ),
)

async def read_vision(device, _first: bool = False) -> None:
    await device.read_vision_settings()


VISION_READ_ONLY = dynamic(
    enum("backlight_mode", ("off", "auto", "on")),
    diag("backlight_level"),
    binary("sound_enabled"),
    enum("voice_language", ("english", "german", "french", "italian")),
)
VISION_STANDARD_READ_ONLY = tuple(
    replace(item, entity_registry_enabled_default=False)
    if item.key in {"backlight_mode", "backlight_level", "sound_enabled"} else item
    for item in VISION_READ_ONLY
)
# The scheduler needs an enabled control in the registry before the first read.
VISION_STANDARD_CONTROLS = always(
    setting_select(
        "voice_volume", VISION_VOLUME_LEVELS,
        lambda d, v: d.set_vision_volume("voice_volume", v),
    ),
    setting_select(
        "signal_tone_volume", VISION_VOLUME_LEVELS,
        lambda d, v: d.set_vision_volume("signal_tone_volume", v),
    ),
    setting_select(
        "detection_sensitivity", tuple(VISION_DETECTION_OPTIONS["detection_sensitivity"]),
        lambda d, v: d.set_vision_detection("detection_sensitivity", v),
    ),
    setting_select(
        "detection_trigger", tuple(VISION_DETECTION_OPTIONS["detection_trigger"]),
        lambda d, v: d.set_vision_detection("detection_trigger", v),
    ),
    setting_select(
        "deactivation_interval", tuple(VISION_DETECTION_OPTIONS["deactivation_interval"]),
        lambda d, v: d.set_vision_detection("deactivation_interval", v),
        value_fn=lambda _d, value: str(value) if value is not None else None,
    ),
)
VISION_STANDARD_ENTITIES = VISION_STANDARD_CONTROLS + VISION_STANDARD_READ_ONLY
VISION_PRO_READ_ENTITIES = VISION_READ_ONLY + dynamic(
    enum("detection_sensitivity", tuple(VISION_DETECTION_OPTIONS["detection_sensitivity"])),
    enum("detection_trigger", tuple(VISION_DETECTION_OPTIONS["detection_trigger"])),
    diag("deactivation_interval", device_class=SensorDeviceClass.DURATION,
         native_unit_of_measurement=UnitOfTime.SECONDS),
    enum("voice_volume", VISION_VOLUME_LEVELS),
    enum("signal_tone_volume", VISION_VOLUME_LEVELS),
)
VISION_PRO_ENTITIES = tuple(
    replace(item, entity_registry_enabled_default=False)
    for item in VISION_PRO_READ_ENTITIES
)


SPECS = (
    *(
        ModelSpec(type_, model, ENTITIES, refresh=read_keypad)
        for model, type_ in ((M.KEYPAD, "keypad"), (M.KEYPAD_TOUCH, "keypad_touch"))
    ),
    ModelSpec("keypad_vision", M.KEYPAD_VISION, VISION_STANDARD_ENTITIES,
              refresh=read_vision),
    ModelSpec("keypad_vision_pro", M.KEYPAD_VISION_PRO, VISION_PRO_ENTITIES,
              refresh=read_vision),
)
