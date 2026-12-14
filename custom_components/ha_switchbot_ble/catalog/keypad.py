"""Keypads: settings, actions, history; protocol in docs/keypad.md and docs/keypad-vision.md.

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
    INTERVALS,
    SENSITIVITIES,
    TRIGGERS,
    VOLUME_LEVELS,
    KeypadVisionBase,
)
from ..storage import entry_store
from .base import (
    CONFIG,
    ModelSpec,
    always,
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


# what every keypad has: counts, alarm actions, the clock and the history
SHARED = (
    *dynamic(*STATUS_SENSORS.values()),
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
        # (?) Vision: that mfr[6] changes with every record is unconfirmed
        trigger_fn=lambda d: tuple(
            d.get(k) for k in ("event_counter", "lockout", "tamper_alarm", "duress_alarm")
        ),
        read_fn=lambda dev, after: dev.get_log_records(after_key=after),
        read_delay=3.0,
        enrich_fn=_credential_name,
    ),
)

ENTITIES = (
    *SHARED,
    setting_switch("keypad_enabled", lambda d, v: d.set_keypad_enabled(v)),
    setting_switch("tamper_alarm_enabled", lambda d, v: d.set_tamper_alarm(v)),
    setting_switch("sound_enabled", lambda d, v: d.set_backlight_and_sound(sound=v)),
    setting_select("backlight_mode", BACKLIGHT_MODES.values(),
                   lambda d, v: d.set_backlight_and_sound(mode=v)),
    setting_select("lock_button_mode", LOCK_BUTTON_MODES.values(),
                   lambda d, v: d.set_lock_button(v)),
    setting_number("lock_button_time", 1, 600, lambda d, v: d.set_lock_button("timed", int(v))),
)


async def read_vision(device: KeypadVisionBase, first: bool = False) -> None:
    await read_keypad(device, first)
    await device.read_vision_settings()


VOLUME_OPTIONS = tuple(VOLUME_LEVELS.values())
VISION_LANGUAGES = ("english", "japanese", "german", "italian", "chinese")
VISION_SHARED = (
    *SHARED,
    # released in 1.1.2 as "lockout_alarm"; same data key as the other keypads now
    replace(problem("lockout", cat=None), uid="-lockout_alarm", translation_key="lockout_alarm"),
)
# The scheduler needs an enabled control in the registry before the first read.
VISION_STANDARD_ENTITIES = VISION_SHARED + dynamic(
    enum("voice_language", VISION_LANGUAGES),
) + always(
    setting_select("voice_volume", VOLUME_OPTIONS,
                   lambda d, v: d.set_volume("voice_volume", v)),
    setting_select("signal_tone_volume", VOLUME_OPTIONS,
                   lambda d, v: d.set_volume("signal_tone_volume", v)),
    setting_select("detection_sensitivity", SENSITIVITIES.values(),
                   lambda d, v: d.set_detection_sensitivity(v)),
    setting_select("detection_trigger", TRIGGERS.values(),
                   lambda d, v: d.set_detection_trigger(v)),
    setting_select("deactivation_interval", [str(s) for s in INTERVALS],
                   lambda d, v: d.set_deactivation_interval(int(v)),
                   value_fn=lambda _d, value: str(value) if value is not None else None),
)
VISION_PRO_ENTITIES = VISION_SHARED + tuple(
    replace(item, entity_registry_enabled_default=False) for item in dynamic(
        enum("voice_language", VISION_LANGUAGES),
        enum("detection_sensitivity", SENSITIVITIES.values()),
        enum("detection_trigger", TRIGGERS.values()),
        diag("deactivation_interval", device_class=SensorDeviceClass.DURATION,
             native_unit_of_measurement=UnitOfTime.SECONDS),
        enum("voice_volume", VOLUME_OPTIONS),
        enum("signal_tone_volume", VOLUME_OPTIONS),
    )
)


SPECS = (
    *(
        ModelSpec(type_, model, ENTITIES, refresh=read_keypad)
        for model, type_ in ((M.KEYPAD, "keypad"), (M.KEYPAD_TOUCH, "keypad_touch"))
    ),
    ModelSpec("keypad_vision", M.KEYPAD_VISION, VISION_STANDARD_ENTITIES, refresh=read_vision),
    ModelSpec("keypad_vision_pro", M.KEYPAD_VISION_PRO, VISION_PRO_ENTITIES,
              refresh=read_vision),
)
