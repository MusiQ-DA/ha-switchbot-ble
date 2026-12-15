"""Keypads: passcodes, NFC cards, biometrics, the recognition schedule (protocol:
docs/keypad.md, docs/keypad-vision.md). Settings, actions and the history are entities
(catalog/keypad.py).

Passcodes are never stored in Home Assistant; only their index, name, type and
validity (storage.py, sections "passcodes", "cards", "fingerprints", "faces",
"palm_veins").
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from datetime import UTC, datetime
import logging
import time
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util
import voluptuous as vol

from ..entity import ButtonDesc
from ..sbble.core.errors import OperationError
from ..sbble.devices.keypads.keypad_base import KeypadBase
from ..sbble.devices.keypads.keypad_vision_base import schedule_to_local, schedule_to_utc
from ..storage import entry_store
from . import WS, entry_command, loaded_entries, notify, subscribe_entries

_LOGGER = logging.getLogger(__name__)

PUBLIC_KEYS = (
    "battery", "battery_charging", "firmware", "lockout", "passcode_locked_out",
    "nfc_locked_out", "fingerprint_locked_out", "tamper_alarm", "duress_alarm",
    "keypad_enabled", "tamper_alarm_enabled", "sound_enabled", "backlight_mode",
    "backlight_level", "lock_button_mode", "lock_button_time", "passcodes_count",
    "nfc_cards_count", "supports_fingerprint", "high_temperature", "low_temperature",
    "frequent_wakeups", "detection_trigger",
)


def is_keypad(entry: ConfigEntry) -> bool:
    return isinstance(entry.runtime_data.device, KeypadBase)


def has_biometrics(entry: ConfigEntry) -> bool:
    return is_keypad(entry) and bool(entry.runtime_data.device.biometric_kinds)


SCAN_SLOTS = 100  # app limit for passcodes and cards (?)
SCAN_COUNTS = {"passcodes": ("passcodes", "duress_passcodes"), "cards": ("nfc_cards",)}


def _section(kind: str) -> str:
    """Store section of a biometric kind ("fingerprint" -> "fingerprints")."""
    return f"{kind}s"


MANAGERS = ("ha", "app")
CREDENTIAL_SECTIONS = ("passcodes", "cards", "fingerprints", "faces", "palm_veins")


def _manager(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    """Where the credentials are managed: "ha", "app" or None (not chosen yet). The keypad
    keeps only slot numbers and the app its own list in the cloud, so the panel manages
    them only after "ha" is chosen. A keypad with names stored before the choice existed
    counts as "ha"; names imported from the app do not decide it."""
    store = entry_store(hass)
    if chosen := store.section(entry.entry_id, "panel").get("credentials_manager"):
        return chosen
    if any(not item.get("imported") for name in CREDENTIAL_SECTIONS
           for item in store.section(entry.entry_id, name).values()):
        return "ha"
    return None


def supports_schedule(entry: ConfigEntry) -> bool:
    return is_keypad(entry) and entry.runtime_data.device.schedule_supported


def _schedule_offset() -> int:
    """Minutes from UTC of standard time in HA's time zone (January 1st), as the app
    converts the schedule: no daylight saving shift (?)."""
    january = datetime(dt_util.now().year, 1, 1, tzinfo=dt_util.get_default_time_zone())
    return int(january.utcoffset().total_seconds() // 60)


def _payload(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    coordinator, store = entry.runtime_data, entry_store(hass)
    data = coordinator.device.data
    schedule = data.get("recognition_schedule")
    return {
        "entry_id": entry.entry_id,
        "name": coordinator.device_name,
        "model": coordinator.model.value,
        "type": coordinator.spec.type,
        "available": coordinator.available,
        "state": {k: data[k] for k in PUBLIC_KEYS if k in data},
        "passcode_types": list(coordinator.device.passcode_types),
        "credentials_manager": _manager(hass, entry),
        "schedule_supported": coordinator.device.schedule_supported,
        # local times; None until read
        "schedule": None if schedule is None else schedule_to_local(schedule, _schedule_offset()),
        "passcodes": store.section(entry.entry_id, "passcodes"),
        "cards": store.section(entry.entry_id, "cards"),
        "biometrics": {
            kind: {"types": list(coordinator.device.biometric_types(kind)),
                   "items": store.section(entry.entry_id, _section(kind))}
            for kind in coordinator.device.biometric_kinds
        },
    }


def _ts(value: Any) -> int | None:
    """Unix seconds or an ISO date-time (local time of the HA host when naive)."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    moment = datetime.fromisoformat(str(value))
    return int((moment if moment.tzinfo else moment.astimezone()).timestamp())


def _iso(ts: int | None) -> str | None:
    return None if ts is None else datetime.fromtimestamp(ts, tz=UTC).isoformat()


def _button(entry: ConfigEntry, key: str) -> ButtonDesc:
    """The catalog button behind a panel action (one definition of each action)."""
    for item in entry.runtime_data.spec.items(Platform.BUTTON):
        if isinstance(item, ButtonDesc) and item.key == key:
            return item
    raise ValueError(f"unknown action {key}")


# --- operations: (hass, entry, keypad, data) -> result ------------------------------

type Op = Callable[[HomeAssistant, ConfigEntry, KeypadBase, dict], Awaitable[Any]]
OPS: dict[str, Op] = {}
LOCAL_OPS = {"rename", "set_manager"}  # store only (rename: Bluetooth to check a new slot)
# credential operations, refused until "ha" is chosen as the place to manage them
CREDENTIAL_OPS = {"add_passcode", "delete_passcode", "rename", "bio_start", "bio_status",
                  "bio_finish", "bio_cancel", "bio_delete", "bio_scan", "passcode_scan",
                  "nfc_scan", "nfc_start", "nfc_status", "nfc_finish", "nfc_delete"}


def op(func: Op) -> Op:
    OPS[func.__name__.lstrip("_")] = func
    return func


def _store(hass: HomeAssistant, entry: ConfigEntry, kind: str, index: int, item) -> None:
    entry_store(hass).async_set(entry.entry_id, kind, index, item)


def _meta(data: dict, kind: str, start: int | None, end: int | None) -> dict[str, Any]:
    item = {"name": str(data.get("name") or "").strip()[:40], "type": kind,
            "start": _iso(start), "end": _iso(end), "created": _iso(int(time.time()))}
    return item | {k: data[k] for k in ("weekdays", "begin_minute", "end_minute") if k in data}




@op
async def _set_manager(hass, entry, dev, data):
    if data.get("manager") not in MANAGERS:
        raise ValueError("manager must be ha or app")
    _store(hass, entry, "panel", "credentials_manager", data["manager"])


@op
async def _action(hass, entry, dev, data):
    if data["action"] == "cancel_fingerprint_lockout":  # fingerprint models, no button entity
        return await dev.cancel_lockout("fingerprint")
    await _button(entry, data["action"]).press_fn(dev)


@op
async def _add_passcode(hass, entry, dev, data):
    kind = data.get("type", "permanent")
    start, end = _ts(data.get("start")), _ts(data.get("end"))
    if kind != "permanent" or start or end:
        await dev.sync_time()  # time windows are checked against the keypad clock
    if kind == "periodic":
        index = await dev.add_periodic_passcode(
            str(data["code"]), list(data["weekdays"]), int(data["begin_minute"]),
            int(data["end_minute"]), start, end,
        )
    else:
        if kind in ("time_limited", "one_time") and not end:
            raise ValueError("this passcode type needs an end time")
        index = await dev.add_passcode(str(data["code"]), kind, start, end)
    _store(hass, entry, "passcodes", index, _meta(data, kind, start, end))
    return {"index": index}


@op
async def _delete_passcode(hass, entry, dev, data):
    await dev.delete_passcode(index := int(data["index"]))
    _store(hass, entry, "passcodes", index, None)



@op
async def _rename(hass, entry, dev, data):
    """Name a credential, also one created in the SwitchBot app."""
    kind, index = data["kind"], int(data["index"])
    if kind not in ("passcodes", "cards", *map(_section, dev.biometric_kinds)):
        raise ValueError(f"unknown credential kind {kind}")
    item = entry_store(hass).section(entry.entry_id, kind).get(str(index))
    if item is None:  # not listed yet: name only a slot the keypad really holds
        if not await _exists(dev, kind, index):
            raise ValueError(f"the keypad has no {kind[:-1].replace('_', ' ')} #{index}")
        item = {"type": "unknown"}
    _store(hass, entry, kind, index, item | {"name": str(data.get("name") or "").strip()[:40]})




@op
async def _schedule_read(hass, entry, dev, data):
    await dev.read_schedule()


@op
async def _schedule_write(hass, entry, dev, data):
    """Replace the periods (local start / end); ``use`` also switches the trigger to them."""
    periods = [
        {"enabled": bool(p["enabled"]), "days": [int(d) for d in p["days"]],
         "start": int(p["start"]), "end": int(p["end"])}
        for p in data["periods"]
    ]
    await dev.write_schedule(schedule_to_utc(periods, _schedule_offset()))
    if data.get("use"):
        await dev.set_detection_trigger("schedule")


@op
async def _bio_start(hass, entry, dev, data):
    kind_type = data.get("type", "permanent")
    if kind_type == "time_limited":
        await dev.sync_time()
    return {"index": await dev.biometric_start(data["kind"], kind_type)}


@op
async def _bio_status(hass, entry, dev, data):
    return await dev.biometric_status(data["kind"])


@op
async def _bio_finish(hass, entry, dev, data):
    kind, index, kind_type = data["kind"], int(data["index"]), data.get("type", "permanent")
    start, end = _ts(data.get("start")), _ts(data.get("end"))
    await dev.biometric_finish(kind, index, kind_type, start or int(time.time()), end)
    _store(hass, entry, _section(kind), index, _meta(data, kind_type, start, end))
    return {"index": index}


@op
async def _bio_cancel(hass, entry, dev, data):
    await dev.biometric_cancel(data["kind"])


@op
async def _bio_delete(hass, entry, dev, data):
    kind, index = data["kind"], int(data["index"])
    await dev.biometric_delete(kind, index)
    _store(hass, entry, _section(kind), index, None)


@op
async def _bio_scan(hass, entry, dev, data):
    return await _scan(hass, entry, dev, _section(data["kind"]), min(int(data.get("slots", 20)), 100))


@op
async def _passcode_scan(hass, entry, dev, data):
    return await _scan(hass, entry, dev, "passcodes", SCAN_SLOTS)


@op
async def _nfc_scan(hass, entry, dev, data):
    return await _scan(hass, entry, dev, "cards", SCAN_SLOTS)


async def _exists(dev: KeypadBase, section: str, index: int) -> bool:
    if section == "passcodes":
        return await dev.passcode_exists(index)
    if section == "cards":
        return await dev.nfc_exists(index)
    return await dev.biometric_exists(section[:-1], index)


async def _scan(hass, entry, dev, section: str, slots: int) -> dict[str, Any]:
    """Ask the keypad which slots hold a credential: slots it has are listed (unnamed when
    added in the app), names of slots it no longer has are dropped. Passcodes and cards
    stop once the keypad's own count is reached (the slots after that are all empty).
    When every slot answers "in use" the result is not trusted and nothing changes."""
    known = entry_store(hass).section(entry.entry_id, section)
    total = None
    if section in SCAN_COUNTS:
        try:
            counts = await dev.get_credential_counts()
            total = sum(counts.get(key, 0) for key in SCAN_COUNTS[section])
        except OperationError:
            total = None  # scan every slot
    found: list[int] = []
    for index in range(slots):
        if total is not None and len(found) >= total:
            break  # the slots after the count are all empty
        if await _exists(dev, section, index):
            found.append(index)
    if total is None and slots > 1 and len(found) == slots:
        # every slot "in use": seen on a Keypad Vision for faces, where the app never scans
        # (it checks one slot from its cloud list); change nothing (?)
        return {"found": found, "count": None, "unreliable": True}
    for index in found:
        if str(index) not in known:
            _store(hass, entry, section, index, {"name": "", "type": "unknown"})
    for index in known:
        if int(index) not in found:
            _store(hass, entry, section, int(index), None)
    return {"found": found, "count": total}


@op
async def _nfc_start(hass, entry, dev, data):
    kind = data.get("type", "permanent")
    if kind == "time_limited":
        await dev.sync_time()
    return {"index": await dev.nfc_start_enroll(kind)}


@op
async def _nfc_status(hass, entry, dev, data):
    return {"status": await dev.nfc_enroll_status()}


@op
async def _nfc_finish(hass, entry, dev, data):
    index, kind = int(data["index"]), data.get("type", "permanent")
    start, end = _ts(data.get("start")), _ts(data.get("end"))
    if kind == "time_limited":
        if not end:
            raise ValueError("time-limited card needs an end time")
        await dev.nfc_set_validity(index, start or int(time.time()), end)
    await dev.nfc_confirm(index)
    _store(hass, entry, "cards", index, _meta(data, kind, start, end))
    return {"index": index}


@op
async def _nfc_delete(hass, entry, dev, data):
    await dev.nfc_delete(index := int(data["index"]))
    _store(hass, entry, "cards", index, None)



# --- import from the SwitchBot account (config flow "reconfigure") --------------------

# store section -> the app's key category
IMPORT_CATEGORIES = {"passcodes": "password", "cards": "nfc", "fingerprints": "fingerprint",
                     "faces": "face", "palm_veins": "vein"}
# the app's keyType -> ours
IMPORT_TYPES = {"permanent": "permanent", "timeLimit": "time_limited", "disposable": "one_time",
                "urgent": "emergency", "cycle": "periodic"}


def _seconds(value: Any) -> int | None:
    """The app's times: Unix seconds or milliseconds (as its UtcUtils); 0 = none."""
    if not isinstance(value, (int, float)) or value <= 0:
        return None
    return int(value // 1000 if value >= 10**12 else value)


def _imported(key: dict[str, Any]) -> dict[str, Any]:
    kind = IMPORT_TYPES.get(str(key.get("keyType")), "unknown")
    timed = kind in ("time_limited", "one_time", "periodic")
    item: dict[str, Any] = {
        "name": str(key.get("name") or "").strip()[:40], "type": kind,
        "start": _iso(_seconds(key.get("startTime")) if timed else None),
        "end": _iso(_seconds(key.get("endTime")) if timed else None),
        "created": _iso(_seconds(key.get("createTime"))), "imported": True,
    }
    if kind == "periodic":
        mask = int(key.get("repeatWeekdays") or 0)  # bit 0 = Monday, as the keypad's
        item |= {"weekdays": [d for d in range(7) if mask >> d & 1],
                 "begin_minute": int(key.get("cycleBeginMinute") or 0),
                 "end_minute": int(key.get("cycleEndMinute") or 0)}
    return item


CONF_IMPORTED_KEYS = "imported_keys"  # entry data: the app's list, fetched while adding


async def async_fetch_keys(account, address: str,
                           sections: Iterable[str] = tuple(IMPORT_CATEGORIES)) -> dict[str, list]:
    """The app's credential list per store section, the passcodes already dropped."""
    return {section: await account.keypad_keys(address, IMPORT_CATEGORIES[section])
            for section in sections}


@callback
def merge_imported_keys(hass: HomeAssistant, entry: ConfigEntry,
                        lists: dict[str, list]) -> dict[str, int]:
    """Copy the app's credential list (slots, names, types, validity) into the store.

    Names given in Home Assistant win; a slot HA added itself keeps its own type and
    validity; slots not in the app's list are left alone. Returns the count per section.
    A fingerprint's second sample (``enhancedId``) is a slot of its own on the keypad.
    """
    counts: dict[str, int] = {}
    for section, keys in lists.items():
        if section not in IMPORT_CATEGORIES or not isinstance(keys, list):
            continue
        known = entry_store(hass).section(entry.entry_id, section)
        items: dict[int, dict[str, Any]] = {}
        for key in keys:
            if not isinstance(key, dict) or not isinstance(key.get("id"), int):
                continue
            items[key["id"]] = _imported(key)
            if isinstance(extra := key.get("enhancedId"), int) and extra >= 0:
                items.setdefault(extra, _imported(key) | {"sample_of": key["id"]})
        for index, item in items.items():
            old = known.get(str(index)) or {}
            if old.get("type", "unknown") != "unknown":  # added in HA: only fill a name
                item = old | {"name": old.get("name") or item["name"]}
            elif old.get("name"):
                item |= {"name": old["name"]}
            _store(hass, entry, section, index, item)
        counts[section] = len(items)
    return counts


async def async_import_keys(hass: HomeAssistant, entry: ConfigEntry, account) -> dict[str, int]:
    """Reconfigure: fetch the app's list for the kinds this keypad has and merge it."""
    dev: KeypadBase = entry.runtime_data.device
    sections = ["passcodes", "cards", *map(_section, dev.biometric_kinds)]
    counts = merge_imported_keys(
        hass, entry, await async_fetch_keys(account, entry.data[CONF_ADDRESS], sections))
    notify(entry)
    return counts


@callback
def async_apply_setup_import(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The list fetched while the keypad was added: into the store, out of the entry."""
    if (lists := entry.data.get(CONF_IMPORTED_KEYS)) is None:
        return
    counts = merge_imported_keys(hass, entry, lists)
    hass.config_entries.async_update_entry(
        entry, data={k: v for k, v in entry.data.items() if k != CONF_IMPORTED_KEYS})
    _LOGGER.info("%s: imported from the SwitchBot app: %s", entry.title, counts)


# --- websocket ---------------------------------------------------------------------


@websocket_api.websocket_command({vol.Required("type"): f"{WS}/keypad/subscribe"})
@websocket_api.require_admin
@callback
def ws_subscribe(hass: HomeAssistant, connection, msg: dict) -> None:
    subscribe_entries(connection, msg, loaded_entries(hass, is_keypad), "keypads",
                      lambda entry: _payload(hass, entry))


@entry_command("keypad/op", {
    vol.Required("op"): vol.In(tuple(OPS)),
    vol.Optional("data", default={}): dict,
}, is_keypad)
async def ws_op(hass: HomeAssistant, entry: ConfigEntry, msg: dict) -> dict:
    if msg["op"] in CREDENTIAL_OPS and _manager(hass, entry) != "ha":
        raise ValueError("credentials of this keypad are managed in the SwitchBot app; "
                         "choose Home Assistant in the panel first")
    result = await OPS[msg["op"]](hass, entry, entry.runtime_data.device, msg["data"])
    if msg["op"] in LOCAL_OPS:
        notify(entry)  # push the new names to the subscribers
    return {"result": result, "keypad": _payload(hass, entry)}


COMMANDS = (ws_subscribe, ws_op)
