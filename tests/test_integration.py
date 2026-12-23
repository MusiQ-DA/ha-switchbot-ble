"""Integration tests: the catalog, every model's entities, values, the panel."""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from bleak.backends.device import BLEDevice
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
import pytest

from custom_components.ha_switchbot_ble.catalog import BY_MODEL, MODELS
from custom_components.ha_switchbot_ble.entity import SbDescription
from custom_components.ha_switchbot_ble.panel import (
    devices as panel_devices,
    sensors as panel_sensors,
)
from custom_components.ha_switchbot_ble.sbble import (
    MODELS as LIBRARY_MODELS,
    Model as M,
    OperationError,
)
from custom_components.ha_switchbot_ble.storage import EntryStore

ROOT = Path(__file__).parent.parent
SNAPSHOTS = Path(__file__).parent / "snapshots"


# --- catalog --------------------------------------------------------------------


# parsed by the library, but no entities for it (not in Home Assistant core either)
UNSUPPORTED: set[M] = set()

# the models whose commands are encrypted (the catalog said so before the class did)
ENCRYPTED = {
    M.LOCK, M.LOCK_LITE, M.LOCK_PRO, M.LOCK_PRO_WIFI, M.LOCK_ULTRA, M.LOCK_ULTRA_MAX,
    M.LOCK_VISION, M.LOCK_VISION_PRO, M.KEYPAD, M.KEYPAD_TOUCH, M.KEYPAD_VISION,
    M.KEYPAD_VISION_PRO, M.SMART_THERMOSTAT_RADIATOR, M.AIR_PURIFIER_JP, M.AIR_PURIFIER_US,
    M.AIR_PURIFIER_TABLE_JP, M.AIR_PURIFIER_TABLE_US, M.CIRCULATOR_FAN_PRO,
    M.EVAPORATIVE_HUMIDIFIER, M.RELAY_SWITCH_1, M.RELAY_SWITCH_1PM, M.PLUG_MINI_EU,
    M.PLUG_MINI_IT, M.OUTDOOR_PLUG_EU,
    M.RELAY_SWITCH_2PM, M.FLOOR_LAMP, M.STRIP_LIGHT_3, M.NEON_LAMP, M.RGBICWW_STRIP_LIGHT,
    M.RGBICWW_FLOOR_LAMP, M.RGBICWW_LIGHT_BARS, M.PERMANENT_OUTDOOR_LIGHT,
    M.CANDLE_WARMER_LAMP, M.RGBIC_NEON_ROPE_LIGHT, M.RGBIC_NEON_WIRE_ROPE_LIGHT,
    M.RGBICWW_CEILING_LIGHT,
    M.CURTAIN_TRACK_4,
    M.GARAGE_DOOR_OPENER,
    # only newer firmware encrypts (advertisement flag)
    M.HUB2, M.HUBMINI_MATTER, M.INDOOR_OUTDOOR_THERMO_HYGROMETER,
    # needed for the settings only
    M.CLIMATE_PANEL, M.PRESENCE_SENSOR,
}


def test_catalog_covers_every_library_model() -> None:
    assert set(LIBRARY_MODELS) - set(BY_MODEL) == UNSUPPORTED, "library models without a spec"
    assert len(BY_MODEL) == len(MODELS), "one spec per library model"


def test_specs_are_consistent() -> None:
    for spec in MODELS.values():
        assert spec.platforms, spec.type
        assert spec.device_cls.model is spec.model, spec.type
        assert spec.connectable or spec.passive, spec.type
    assert {s.model for s in MODELS.values() if s.encrypted} == ENCRYPTED


def test_one_entity_per_setting() -> None:
    """A value a model writes is not also shown by a read-only entity."""
    writable = (Platform.SWITCH, Platform.SELECT, Platform.NUMBER, Platform.TIME)
    for spec in MODELS.values():
        def keys(platforms, spec=spec):
            return {item.dkey for p in platforms for item in spec.items(p)
                    if isinstance(item, SbDescription)}
        both = keys(writable) & keys((Platform.SENSOR, Platform.BINARY_SENSOR))
        assert not both, (spec.type, both)


def test_entity_snapshot() -> None:
    """Every model's entities (unique_id, names, categories, units…) are unchanged.

    After a deliberate change: run tests/snapshots/entity_snapshot.py and replace the file.
    """
    out = subprocess.run(
        [sys.executable, str(SNAPSHOTS / "entity_snapshot.py"),
         "custom_components.ha_switchbot_ble", str(SNAPSHOTS / "keys.json")],
        capture_output=True, text=True, check=True, cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT), os.environ.get("PYTHONPATH")]))},
    ).stdout
    expected = json.loads((SNAPSHOTS / "ha_switchbot_ble.json").read_text())
    actual = json.loads(out)
    # no platform setup and no entity's state attributes raise (#6)
    errors = {(t, e["platform"], e.get("key")): e["error"]
              for t, ents in actual.items() for e in ents if "error" in e}
    assert not errors
    assert actual == expected


# --- values ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "value", "offset", "expected"),
    [
        ("temperature", 21.4, -0.4, 21.0),
        ("temperature", 18.3, 0.0, 18.3),
        ("humidity", 48, 2.0, 50),  # int stays int
        ("humidity", 48, 0.3, 48.3),
        ("humidity", 99, 5.0, 100),  # clamped
        ("humidity", 1, -5.0, 0),
        ("co2", 612, 15.4, 627),
        ("temperature", None, 1.0, None),
    ],
)
def test_offsets(key, value, offset, expected) -> None:
    store = EntryStore(MagicMock())
    store.data = {"e": {"offsets": {key: offset, "battery": 5.0}}}
    assert store.corrected("e", key, value) == expected
    assert store.corrected("e", "battery", 80) == 80  # not correctable


def test_store_set_and_remove() -> None:
    store = EntryStore(MagicMock())
    store._store = MagicMock()
    assert store.async_set_offset("e", "temperature", 12.0) == 10.0  # limit
    store.async_set("e", "passcodes", 3, {"name": "Ann"})
    assert store.section("e", "passcodes") == {"3": {"name": "Ann"}}
    store.async_set_offset("e", "temperature", 0)
    store.async_set("e", "passcodes", 3, None)
    assert store.data == {}


# --- panel ----------------------------------------------------------------------


def _entry(entry_id: str, sensor_type: str, data: dict, connectable: bool = True):
    spec = MODELS[sensor_type]
    device = MagicMock(spec=spec.device_cls)
    device.data = data
    steps = getattr(spec.device_cls, "calibration_steps", {})
    if isinstance(steps, property):  # depends on what the device drives
        steps = {} if not data.get("roller_mode") else {"start_auto": ()}
    device.calibration_steps = steps
    device.key_missing = False
    coordinator = SimpleNamespace(
        model=spec.model, spec=spec, device=device, device_name=f"name {entry_id}",
        ble_device=BLEDevice(f"AA:BB:CC:DD:EE:{entry_id[-2:]}", entry_id, {}),
        connectable=connectable, available=True, hass=None,
        channels=(None,) if spec.channels == 1 or data.get("roller_mode") else (1, 2),
    )
    return SimpleNamespace(entry_id=entry_id, state=ConfigEntryState.LOADED,
                           runtime_data=coordinator, data={"sensor_type": sensor_type})


def test_panel_device_kinds_and_features() -> None:
    entries = [
        _entry("lock01", "lock_ultra", {"status": None}),
        _entry("lock02", "lock_pro", {"status": None}),
        _entry("kpad03", "keypad", {"battery": 80}),
        _entry("meter4", "indoor_outdoor_thermo_hygrometer",
               {"temperature": 21.0, "humidity": 40}),
        _entry("plug05", "plug_mini_eu", {"isOn": True}),
        _entry("curt06", "curtain", {"position": 50}),
        _entry("bulb07", "bulb", {"isOn": True}),
        _entry("bot008", "bot", {"isOn": True}),
        _entry("humi09", "humidifier", {"isOn": True}),
        _entry("cont10", "contact", {"contact_open": True}),
        _entry("curt11", "curtain_3", {"position": 50}),
        _entry("roll12", "roller_shade", {"position": 50}),
        _entry("blnd13", "blind_tilt", {"tilt": 50}),
        _entry("trk414", "curtain_track_4", {"position": 50}),
        _entry("gara15", "garage_door_opener", {"door_open": False}),
        _entry("lock16", "lock", {"status": None}),
        _entry("lock17", "lock_lite", {"status": None}),
        _entry("lock18", "lock_vision", {"status": None}),
        _entry("kpvi19", "keypad_vision", {"battery": 80}),
        _entry("kpvp20", "keypad_vision_pro", {"battery": 80}),
        _entry("r2pm21", "relay_switch_2pm", {"roller_mode": False}),
        _entry("r2pm22", "relay_switch_2pm", {"roller_mode": True}),
        _entry("oplg23", "outdoor_plug_eu", {"isOn": True}),
    ]
    hass = MagicMock()
    hass.config_entries.async_entries.return_value = entries
    connection = MagicMock()
    with (
        patch.object(panel_devices.dr, "async_get"),
        patch.object(panel_sensors.bluetooth, "async_ble_device_from_address"),
        patch.object(panel_devices.dr, "async_entries_for_config_entry",
                     side_effect=lambda _reg, entry_id: [
                         SimpleNamespace(id=f"channel-{entry_id}", connections=set()),
                         SimpleNamespace(id=f"dev-{entry_id}", connections={("bluetooth", "x")}),
                     ]),
    ):
        panel_devices.ws_devices(hass, connection, {"id": 1})
    result = connection.send_result.call_args.args[1]
    assert set(result["offset_limits"]) >= {"temperature", "humidity"}
    by_id = {d["entry_id"]: d for d in result["devices"]}
    assert {k: d["kind"] for k, d in by_id.items()} == {
        "lock01": "lock", "lock02": "lock", "kpad03": "keypad", "meter4": "sensor",
        "plug05": "plug", "curt06": "cover", "bulb07": "light", "bot008": "switch",
        "humi09": "appliance", "cont10": "sensor", "curt11": "cover", "roll12": "cover",
        "blnd13": "cover", "trk414": "cover", "gara15": "switch",
        "lock16": "lock", "lock17": "lock", "lock18": "other",  # Lock Vision: no wizard
        "kpvi19": "keypad", "kpvp20": "keypad",  # the Vision family is a keypad
        "r2pm21": "switch", "r2pm22": "switch", "oplg23": "plug",
    }
    calibratable = {k for k, d in by_id.items() if d["features"]["cover_calibration"]}
    assert calibratable == {"curt11", "roll12", "blnd13", "trk414", "r2pm22"}  # not the first Curtain
    # driving a shade, the relay is one device: not a channel device left from before
    assert by_id["r2pm22"]["device_id"] == "dev-r2pm22"
    assert by_id["r2pm21"]["device_id"] == "channel-r2pm21"
    # product names, not the library ids (WoLockPro, WoKeypad, WoIOSensorTH)
    assert {k: by_id[k]["model_name"] for k in ("lock02", "kpad03", "meter4", "lock16")} == {
        "lock02": "Lock Pro", "kpad03": "Keypad", "meter4": "Indoor/Outdoor Thermo-Hygrometer",
        "lock16": "Lock",
    }
    assert by_id["lock01"]["features"]["half_lock"] is True
    assert by_id["lock02"]["features"]["auto_calibration"] is False
    assert by_id["lock02"]["features"]["lock_calibration"] is True
    # Lock (gen 1) and Lock Lite have their own wizard; Lock Vision none
    calibratable_locks = {k for k, d in by_id.items() if d["features"]["lock_calibration"]}
    assert calibratable_locks == {"lock01", "lock02", "lock16", "lock17"}
    assert not by_id["lock16"]["features"]["auto_calibration"]
    assert by_id["kpad03"]["features"]["keypad"] is True
    # passcode, NFC card and history tabs come with the keypad feature
    assert by_id["kpvi19"]["features"]["keypad"] and by_id["kpvp20"]["features"]["keypad"]
    meter = by_id["meter4"]["features"]
    assert meter["correction"] is True and meter["device_calibration"] is True
    assert by_id["plug05"]["features"]["correction"] is False


def test_device_calibration_needs_a_way_to_the_sensor() -> None:
    """Without a connectable path or the key the panel offers the offset in Home Assistant."""
    from custom_components.ha_switchbot_ble.sbble.devices.sensors.indoor_outdoor_thermo_hygrometer import (
        IndoorOutdoorThermoHygrometer,
    )

    entry = _entry("meter4", "indoor_outdoor_thermo_hygrometer", {})
    entry.runtime_data.device = device = IndoorOutdoorThermoHygrometer(BLEDevice("AA:BB:CC:DD:EE:FF", "m", {}))
    with patch.object(panel_sensors.bluetooth, "async_ble_device_from_address") as path:
        assert panel_sensors.supports_device_calibration(entry)
        device.data = {"encrypted": True}
        assert not panel_sensors.supports_device_calibration(entry)
        device.data = {"encrypted": False}
        path.return_value = None
        assert not panel_sensors.supports_device_calibration(entry)


def test_cover_calibration_actions_track_the_wizard() -> None:
    """covers/action: a start step marks the wizard started, exit ends it; abort sends
    the model's exit frames; unknown steps are refused by the library."""
    import asyncio
    import inspect

    from custom_components.ha_switchbot_ble.panel import covers as panel_covers
    from custom_components.ha_switchbot_ble.sbble.devices.covers.curtain_3 import Curtain3

    device = Curtain3(BLEDevice("AA:BB:CC:DD:EE:11", "c3", {}))
    device.request = AsyncMock(return_value=b"\x01")
    entry = SimpleNamespace(entry_id="c3", title="Curtain", runtime_data=SimpleNamespace(
        device=device, available=True))
    hass = MagicMock()
    hass.data = {}
    handler = inspect.unwrap(panel_covers.ws_action)

    def act(**msg):
        return asyncio.run(handler(hass, entry, msg))

    assert act(action="start_manual")["success"]
    assert panel_covers._session(hass, "c3").started
    assert act(action="open_side", value=1)["success"]
    result = act(action="exit")
    assert not panel_covers._session(hass, "c3").started
    assert result["status"]["steps"][0] == "drive_closed"
    act(action="start_new_auto")
    act(action="abort")
    assert not panel_covers._session(hass, "c3").started
    frames = [c.args[0] for c in device.request.call_args_list]
    assert frames == ["570f45050a02", "570f4504060101", "570f4504020100", "570f450502",
                      "570f45050a05", "570f45050500", "570f450502"]
    with pytest.raises(ValueError):
        act(action="reset")


def test_lock_calibration_actions_track_the_wizard() -> None:
    """calibration/action: start / half-lock start mark the wizard started; leaving sends
    recover + notifications off + status read, or half_lock_complete for an Ultra Max half-lock; the
    half-lock steps need an EU lock; the panel status has the battery status."""
    import asyncio
    import inspect

    from custom_components.ha_switchbot_ble.panel import locks as panel_locks
    from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_ultra_max import LockUltraMax

    device = LockUltraMax(BLEDevice("AA:BB:CC:DD:EE:12", "um", {}), key_id="01",
                          encryption_key="00" * 16)
    device.request = AsyncMock(return_value=b"\x01")
    device.data.update(lock_type=1, battery_status=1)
    entry = SimpleNamespace(entry_id="um", title="Ultra Max", runtime_data=SimpleNamespace(
        device=device, available=True))
    hass = MagicMock()
    hass.data = {}
    handler = inspect.unwrap(panel_locks.ws_action)
    session = panel_locks._session(hass, "um")

    def act(**msg):
        return asyncio.run(handler(hass, entry, msg))

    def frames():
        sent = [c.args[0] for c in device.request.call_args_list]
        device.request.reset_mock()
        return sent

    result = act(action="half_lock_start")
    assert result["status"]["battery_status"] == 1
    assert session.started and session.extra["half_lock"]
    assert frames() == ["570f4e040c02"]
    act(action="leave")  # Cancel in half-lock calibration: half_lock_complete only
    assert not session.started and frames() == ["570f4e040c03"]
    act(action="start")
    assert session.started and not session.extra["half_lock"]
    frames()
    act(action="leave")  # recover, notifications off, status read
    assert not session.started
    assert frames() == ["570f4e030600", "570e00", "570f4f8107"]
    act(action="half_lock_start")
    asyncio.run(panel_locks._leave(device, session))  # panel closed: same as Cancel
    assert frames() == ["570f4e040c02", "570f4e040c03"]
    device.data["lock_type"] = 0
    with pytest.raises(ValueError):
        act(action="half_lock_set_and_test")


def test_classic_lock_calibration_frames() -> None:
    """Lock (gen 1): the wizard's actions send the app's frames (docs/locks.md);
    the status carries the knob angle and the latch type."""
    import asyncio
    import inspect

    from custom_components.ha_switchbot_ble.panel import locks as panel_locks
    from custom_components.ha_switchbot_ble.sbble.devices.locks.lock import Lock

    device = Lock(BLEDevice("AA:BB:CC:DD:EE:13", "l1", {}), key_id="01",
                  encryption_key="00" * 16)
    device.request = AsyncMock(return_value=b"\x01")
    device.command = AsyncMock(return_value=b"\x01")
    device.data.update(knob_angle=40, latch_type=2)
    entry = SimpleNamespace(entry_id="l1", title="Lock", runtime_data=SimpleNamespace(
        device=device, available=True))
    hass = MagicMock()
    hass.data = {}
    handler = inspect.unwrap(panel_locks.ws_action)

    def act(**msg):
        return asyncio.run(handler(hass, entry, msg))

    for action in ("start", "set_lock_position_door_closed", "set_unlock_position_door_open",
                   "set_latch_type", "notify_off", "set_door_open", "notify", "test_unlock",
                   "test_lock", "complete"):
        result = act(action=action)
        assert result["success"], action
    assert result["status"]["knob_angle"] == 40 and result["status"]["latch_type"] == 2
    assert [c.args[0] for c in device.request.call_args_list] == [
        "570f4e030100c0", "570f4e030400c000", "570f4e030400c0c0", "570f4e040802",
        "570f4e0304004040", "570f4e03030080", "570f4e03030000", "570f4e030200",
    ]
    commands = [c.args[0] for c in device.command.call_args_list]
    assert commands == ["570e01001e00008101", "570e00", "570e01001e00008101"]
    with pytest.raises(OperationError):
        act(action="auto_record_unlocked")  # a Lock 2 step the first generation does not have


def test_lock_ultra_position_buttons_wait_for_half_lock_calibration() -> None:
    """Half lock / full lock appear only once the half-lock position is calibrated."""
    from custom_components.ha_switchbot_ble import entity as entity_mod

    items = [i for i in BY_MODEL[M.LOCK_ULTRA].items(entity_mod.Platform.BUTTON)
             if getattr(i, "key", None) in ("half_lock", "full_lock")]
    assert {i.key for i in items} == {"half_lock", "full_lock"}
    listeners: list = []
    device = SimpleNamespace(
        data={"half_lock_calibration": False},
        subscribe=lambda cb: listeners.append(cb) or (lambda: None),
    )
    coordinator = SimpleNamespace(device=device, channels=(None,),
                                  data_for=lambda _channel: device.data)
    entry = SimpleNamespace(async_on_unload=lambda _unsub: None)
    added: list = []
    cls = MagicMock(side_effect=lambda _coord, item, _channel: item.key)
    entity_mod._async_add_when_reported(coordinator, entry, items, cls,
                                        lambda ents: added.extend(ents))
    assert added == []
    device.data["half_lock_calibration"] = True
    listeners[0]()
    assert sorted(added) == ["full_lock", "half_lock"]
    listeners[0]()  # added once
    assert len(added) == 2


def test_operation_error_with_key_gets_its_own_translation() -> None:
    """An OperationError with a key becomes that translated message, not the generic one."""
    import asyncio

    from homeassistant.exceptions import HomeAssistantError

    from custom_components.ha_switchbot_ble import entity as entity_mod

    async def fail(_self, key):
        raise OperationError("english detail", key=key)

    wrapped = entity_mod.exception_handler(fail)
    with pytest.raises(HomeAssistantError) as err:
        asyncio.run(wrapped(None, "half_lock_from_full_lock"))
    assert err.value.translation_key == "half_lock_from_full_lock"
    with pytest.raises(HomeAssistantError) as err:
        asyncio.run(wrapped(None, None))
    assert err.value.translation_key == "operation_error"
    assert err.value.translation_placeholders == {"error": "english detail"}
    root = Path(__file__).parents[1] / "custom_components/ha_switchbot_ble/translations"
    for lang in ("en", "pl"):
        exceptions = json.loads((root / f"{lang}.json").read_text())["exceptions"]
        assert exceptions["half_lock_from_full_lock"]["message"]


def _relay_2pm_coordinator(roller: bool):
    from custom_components.ha_switchbot_ble import coordinator as coord

    spec = MODELS["relay_switch_2pm"]
    device = spec.device_cls(BLEDevice("AA:BB:CC:DD:EE:FF", "2pm", {}), key_id="ab",
                             encryption_key="00" * 16)
    mfr = bytes.fromhex("aabbccddeeff" "07" "80") + (
        bytes.fromhex("4804" "00000000" "1e") if roller else bytes.fromhex("0030" "0000000000"))
    device.data = device._with_meter(device.parse(None, mfr))
    fake = SimpleNamespace(
        spec=spec, device=device, base_unique_id="aabbccddeeff", model=spec.model,
        device_name="2PM", ble_device=device.ble_device, available=True)
    fake.channels = coord.SwitchbotDataUpdateCoordinator._current_channels(fake)
    fake.data_for = lambda ch: coord.SwitchbotDataUpdateCoordinator.data_for(fake, ch)
    return fake


def _added(coordinator, platform) -> dict:
    """Entities a platform creates now, by unique id."""
    from custom_components.ha_switchbot_ble import entity as entity_mod
    from custom_components.ha_switchbot_ble.binary_sensor import DescribedBinarySensor
    from custom_components.ha_switchbot_ble.number import DescribedNumber
    from custom_components.ha_switchbot_ble.select import DescribedSelect
    from custom_components.ha_switchbot_ble.sensor import DescribedSensor
    from custom_components.ha_switchbot_ble.switch import DescribedSwitch

    default = {"binary_sensor": DescribedBinarySensor, "number": DescribedNumber,
               "select": DescribedSelect, "sensor": DescribedSensor,
               "switch": DescribedSwitch}.get(platform.value)
    added: list = []
    entity_mod.async_add_catalog_entities(
        coordinator, SimpleNamespace(async_on_unload=lambda _unsub: None), platform, default,
        lambda ents: added.extend(ents))
    return {e.unique_id.removeprefix("aabbccddeeff"): e for e in added}


def test_relay_2pm_entities_follow_the_mode() -> None:
    """Two switches in channel mode, one cover when it drives a roller shade."""
    channels = _relay_2pm_coordinator(roller=False)
    assert set(_added(channels, Platform.SWITCH)) == {"-1", "-2"}
    assert not _added(channels, Platform.COVER)
    channels.device.merge({1: {"power_on_state": "on"}, 2: {"power_on_state": "off",
                                                            "auto_off": 5}})
    selects = _added(channels, Platform.SELECT)
    assert set(selects) == {f"-{key}-{ch}" for key in ("relay_mode", "power_on_state")
                            for ch in (1, 2)}
    # following the wall switch needs toggle mode; auto-off can only start off
    assert selects["-power_on_state-1"].options == ["on", "off", "last_state", "follow_switch"]
    assert selects["-power_on_state-2"].options == ["off"]
    assert selects["-relay_mode-2"].current_option == "momentary"
    assert "-power-1" in _added(channels, Platform.SENSOR)

    roller = _relay_2pm_coordinator(roller=True)
    assert not _added(roller, Platform.SWITCH) and not _added(roller, Platform.SELECT)
    (cover,) = _added(roller, Platform.COVER).values()
    cover._handle_coordinator_update = None
    assert cover.unique_id == "aabbccddeeff"
    assert cover.supported_features & cover.supported_features.SET_POSITION
    roller.device.data["calibration"] = False
    assert not cover.supported_features & cover.supported_features.SET_POSITION
    assert "-power" in _added(roller, Platform.SENSOR)


def test_mode_change_reloads_the_entry() -> None:
    import asyncio

    from custom_components.ha_switchbot_ble import coordinator as coord

    cls = coord.SwitchbotDataUpdateCoordinator
    fake = _relay_2pm_coordinator(roller=False)
    fake._ready_event = asyncio.Event()
    fake._ready_event.set()
    fake._was_unavailable = False
    fake.config_entry = SimpleNamespace(entry_id="e1")
    fake.hass = MagicMock()
    fake._current_channels = lambda: cls._current_channels(fake)
    device = fake.device
    device.parse_advertisement = lambda *_: object()
    device.advertisement_changed = lambda _adv: True
    device.update_from_advertisement = lambda _adv: device.merge({"roller_mode": True})
    info = SimpleNamespace(device=device.ble_device, advertisement=None)
    cls._async_handle_bluetooth_event(fake, info, None)
    fake.hass.config_entries.async_schedule_reload.assert_called_once_with("e1")
    assert fake.channels == (None,)


def test_garage_door_state_is_unknown_until_reported() -> None:
    from custom_components.ha_switchbot_ble.cover import SwitchbotGarageDoorOpenerEntity as Garage

    def closed(state):
        return Garage.is_closed.fget(SimpleNamespace(
            _device=SimpleNamespace(door_open=lambda: state)))

    assert closed(None) is None
    assert closed(True) is False and closed(False) is True


def test_dropped_model_fails_setup_with_a_repair() -> None:
    """An entry of a model that is no longer supported (robot vacuums) asks to be deleted."""
    import asyncio

    from homeassistant.exceptions import ConfigEntryError

    from custom_components import ha_switchbot_ble as integration

    entry = SimpleNamespace(entry_id="e1", title="S10 Vacuum",
                            data={"address": "AA:BB:CC:DD:EE:FF", "sensor_type": "s10_vacuum"})
    hass = MagicMock()
    with patch.object(integration.ir, "async_create_issue") as create, \
            pytest.raises(ConfigEntryError) as err:
        asyncio.run(integration.async_setup_entry(hass, entry))
    assert err.value.translation_key == "model_not_supported_error"
    assert create.call_args.args[2] == "unsupported_model_e1"
    assert create.call_args.kwargs["translation_key"] == "model_not_supported"



@pytest.mark.parametrize(
    ("connectable", "entries", "expected"),
    [
        (True, [("switch", "config", False)], True),
        (True, [("number", "config", True), ("button", "config", False)], False),
        (True, [("sensor", None, False)], True),
        (False, [("switch", "config", False)], False),
        # settings not created yet: the first read creates them
        (True, [], True),
        (False, [], False),
    ],
)
def test_periodic_settings_read_needs_a_path_and_an_enabled_setting(
    connectable, entries, expected
) -> None:
    from homeassistant.const import EntityCategory

    from custom_components.ha_switchbot_ble import coordinator as coord

    fake = SimpleNamespace(
        hass=MagicMock(), device_name="Test",
        ble_device=SimpleNamespace(address="AA:BB:CC:DD:EE:FF"),
        config_entry=SimpleNamespace(entry_id="e1"),
    )
    registry = [
        SimpleNamespace(domain=domain, disabled=disabled,
                        entity_category=EntityCategory(category) if category else None)
        for domain, category, disabled in entries
    ]
    with (
        patch.object(coord.bluetooth, "async_ble_device_from_address",
                     return_value=object() if connectable else None),
        patch.object(coord.er, "async_get"),
        patch.object(coord.er, "async_entries_for_config_entry", return_value=registry),
    ):
        assert coord.SwitchbotDataUpdateCoordinator._settings_wanted(fake) is expected


def test_universal_remote_is_never_polled() -> None:
    """Advertisements carry all we show, so the coordinator never connects."""
    from homeassistant.core import CoreState

    from custom_components.ha_switchbot_ble import coordinator as coord

    spec = MODELS["universal_remote"]
    assert spec.passive and not spec.connectable and spec.refresh is None
    fake = SimpleNamespace(
        hass=SimpleNamespace(state=CoreState.running),
        connectable=spec.connectable and not spec.passive,  # as async_setup_entry passes it
        device=spec.device_cls(BLEDevice("AA:BB:CC:DD:EE:FF", "remote", {})),
    )
    info = SimpleNamespace(device=fake.device.ble_device)
    with patch.object(coord.bluetooth, "async_ble_device_from_address", return_value=object()):
        assert not coord.SwitchbotDataUpdateCoordinator._needs_poll(fake, info, None)
        assert not coord.SwitchbotDataUpdateCoordinator._needs_poll(fake, info, 10**9)


def test_vision_catalog_extends_the_keypad() -> None:
    from homeassistant.const import Platform

    keypad, standard, pro = (BY_MODEL[m] for m in (M.KEYPAD_TOUCH, M.KEYPAD_VISION,
                                                     M.KEYPAD_VISION_PRO))
    history = {spec.model: next(i for i in spec.items(Platform.EVENT) if i.key == "keypad_history")
               for spec in (keypad, standard, pro)}
    # one history description for every keypad, not a copy per model
    assert history[M.KEYPAD_VISION] is history[M.KEYPAD_TOUCH] is history[M.KEYPAD_VISION_PRO]
    buttons = {i.key for i in keypad.items(Platform.BUTTON)}
    for spec in (standard, pro):
        assert {i.key for i in spec.items(Platform.BUTTON)} == buttons
        keys = {i.key for i in spec.entities}
        # register 04 is hidden in the app for the Vision family
        assert not {"backlight_mode", "backlight_level", "sound_enabled"} & keys
        lockout = next(i for i in spec.items(Platform.BINARY_SENSOR) if i.key == "lockout")
        assert lockout.uid == "-lockout_alarm"  # released in 1.1.2
        language = next(i for i in spec.items(Platform.SELECT) if i.key == "voice_language")
        assert "french" not in language.options and "chinese" in language.options
        # each unit offers only its own languages: Chinese instead of Japanese on hw 25
        unit = SimpleNamespace(languages={1: "english", 2: "japanese", 4: "german", 6: "italian"})
        assert language.options_fn(unit, {}) == ["english", "japanese", "german", "italian"]
        # one setting, one entity: the 1.1.2 Pro sensors are now selects with the same uid
        assert not {i.key for i in spec.items(Platform.SENSOR)} & {
            i.key for i in spec.items(Platform.SELECT)}
        assert {"keypad_enabled", "tamper_alarm_enabled", "quick_unlock"} <= {
            i.key for i in spec.items(Platform.SWITCH)}
    # the same entities for both; the units report what they have
    assert standard.entities is pro.entities
    selects = {item.key: item.add for item in standard.items(Platform.SELECT)}
    assert selects == {
        "voice_language": "always", "voice_volume": "always", "detection_sensitivity": "always",
        "detection_trigger": "always", "deactivation_interval": "always",
        "lock_button_mode": "dynamic", "signal_tone_volume": "dynamic",
        # on / off switch on older firmware, this select on newer: whichever is reported
        "quick_unlock_type": "dynamic",
    }
    for spec in (standard, pro):
        refresh = next(item for item in spec.items(Platform.BUTTON)
                       if item.key == "refresh_settings")
        assert refresh.uid.format(key=refresh.key, channel=None).endswith("-refresh_settings")


def test_leak_detector_settings_catalog() -> None:
    """Issue #21: the alarm settings are writable; state still comes from advertisements."""
    from homeassistant.const import Platform

    from custom_components.ha_switchbot_ble.catalog import needs_connection

    spec = BY_MODEL[M.LEAK]
    assert spec.passive and not needs_connection(M.LEAK)
    assert {i.key for i in spec.items(Platform.SELECT)} == {"alarm_mode", "alarm_volume"}
    assert {i.key for i in spec.items(Platform.NUMBER)} == {"alarm_duration", "alarm_interval"}
    assert {i.key for i in spec.items(Platform.BUTTON)} == {"mute_alarm", "refresh_settings"}
    # one setting, one entity: the read-only sensors of 1.1.x are gone
    assert not {"alarm_mode", "alarm_volume", "alarm_duration", "alarm_interval"} & {
        i.key for i in spec.items(Platform.SENSOR)}


def test_vision_history_follows_the_event_counter(tmp_path: Path) -> None:
    """mfr[6] changes -> one read -> one published state per record (PR #9)."""
    import asyncio

    from homeassistant.const import Platform
    from homeassistant.core import HomeAssistant

    from custom_components.ha_switchbot_ble.event import HistoryEvent
    from custom_components.ha_switchbot_ble.sbble.core.history import record_key
    from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_vision import (
        parse_keypad_vision,
    )

    desc = next(i for i in BY_MODEL[M.KEYPAD_VISION].items(Platform.EVENT)
                if i.key == "keypad_history")
    svc = bytes.fromhex("00005a01110378")

    def adv(counter: int) -> dict:
        return parse_keypad_vision(svc, bytes(6) + bytes([counter, 90]) + bytes(6))

    assert desc.trigger_fn(adv(4)) != desc.trigger_fn(adv(5))
    assert desc.trigger_fn(adv(5)) == desc.trigger_fn(adv(5))

    async def run():
        hass = HomeAssistant(str(tmp_path))
        face = {"timestamp": 1797074500, "sequence": 8, "type": "unlocked", "source": "face",
                "credential_id": 1}
        palm = {"timestamp": 1797074400, "sequence": 7, "type": "expired_credential",
                "source": "palm_vein", "credential_id": 2}
        device = SimpleNamespace(get_log_records=AsyncMock(return_value=[face, palm]))
        event = object.__new__(HistoryEvent)
        event.hass, event.entity_id, event._device = hass, "event.vision_history", device
        event.coordinator = SimpleNamespace(device_name="Vision")
        event.entity_description = replace(desc, enrich_fn=None)
        event._last_key = record_key(palm) - 1
        published = []

        def write_state():
            hass.states.async_set(event.entity_id, event.state, event.state_attributes)
            published.append(hass.states.get(event.entity_id).attributes["event_type"])

        event.async_write_ha_state = write_state
        await event.async_read_history()
        assert published == ["expired_credential", "unlocked"]
        device.get_log_records.assert_awaited_with(after_key=record_key(palm) - 1)

    asyncio.run(run())


def test_multiple_history_records_are_individually_published(tmp_path: Path) -> None:
    import asyncio

    from homeassistant.core import HomeAssistant

    from custom_components.ha_switchbot_ble.entity import EventDesc
    from custom_components.ha_switchbot_ble.event import HistoryEvent
    from custom_components.ha_switchbot_ble.sbble.core.history import record_key

    async def run():
        hass = HomeAssistant(str(tmp_path))
        older = {"timestamp": 1797074400, "sequence": 2, "type": "unlocked", "source": "keypad"}
        newer = {"timestamp": 1797074400, "sequence": 1, "type": "locked", "source": "keypad"}
        read = AsyncMock(side_effect=[[newer, older], []])
        event = object.__new__(HistoryEvent)
        event.hass = hass
        event.entity_id = "event.test_history"
        event._device = object()
        event.coordinator = SimpleNamespace(device_name="Test")
        event.entity_description = EventDesc(key="history", event_types=["locked", "unlocked"], read_fn=read)
        event._last_key = record_key(older) - 1
        published = []

        def write_state():
            hass.states.async_set(event.entity_id, event.state, event.state_attributes)
            state = hass.states.get(event.entity_id)
            published.append(state.attributes["event_type"])

        event.async_write_ha_state = write_state
        await event.async_read_history()
        assert published == ["unlocked", "locked"]
        assert event._last_key == record_key(newer)
        await event.async_read_history()
        assert len(published) == 2
        read.assert_awaited_with(event._device, record_key(newer))

    asyncio.run(run())


def test_keypad_history_names_every_credential_kind() -> None:
    from custom_components.ha_switchbot_ble.catalog import keypad

    store = EntryStore(MagicMock())
    store.data = {"k": {"passcodes": {"12": {"name": "Courier"}},
                        "fingerprints": {"2": {"name": "Anna's thumb"}},
                        "palm_veins": {"1": {"name": ""}}}}
    entity = SimpleNamespace(hass=MagicMock(), coordinator=SimpleNamespace(
        config_entry=SimpleNamespace(entry_id="k")))

    def name(source: str, slot: int | None) -> dict:
        attrs: dict = {}
        keypad._credential_name(entity, {"source": source, "credential_id": slot}, attrs)
        return attrs

    with patch.object(keypad, "entry_store", return_value=store):
        assert name("passcode", 12) == {"credential_name": "Courier"}
        assert name("fingerprint", 2) == {"credential_name": "Anna's thumb"}
        assert name("palm_vein", 1) == {"credential_name": ""}  # known slot, no name
        assert name("face", 4) == {"credential_name": None}  # slot unknown to HA
        assert name("lock_button", 0) == {}
        assert name("nfc", None) == {}


def test_lock_type_and_latch_state_are_named() -> None:
    """The status codes of the door lock type and the EU latch show as enum states;
    a code with no name (0 = latch not detected yet, or a new one) shows as unknown."""
    from custom_components.ha_switchbot_ble.catalog import locks

    lock_type = locks.STATUS_SENSORS["lock_type"].value_fn
    latch = locks.STATUS_SENSORS["latch_state"].value_fn
    assert [lock_type(None, v) for v in (0, 1, 2, 3)] == [
        "standard", "europe", "north_america", None]
    assert [latch(None, v) for v in (0, 1, 2)] == [None, "one_piece", "night_latch"]


def test_lock_history_names_the_keypad_credential() -> None:
    """The lock logs a keypad credential by key id and slot; the name comes from the keypad
    paired under that key id (from the account), or from the only keypad."""
    from custom_components.ha_switchbot_ble.catalog import locks
    from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_base import KeypadBase

    store = EntryStore(MagicMock())
    store._store = MagicMock()
    store.data = {"k1": {"passcodes": {"12": {"name": "Courier"}}},
                  "k2": {"cards": {"3": {"name": "Anna"}}}}

    def keypad(entry_id: str, address: str) -> MagicMock:
        entry = MagicMock(entry_id=entry_id, title=f"Keypad {entry_id}",
                          state=ConfigEntryState.LOADED, data={"address": address})
        entry.runtime_data.device = MagicMock(spec=KeypadBase)
        return entry

    k1, k2 = keypad("k1", "AA:BB:CC:DD:EE:01"), keypad("k2", "aa:bb:cc:dd:ee:02")
    lock = MagicMock(entry_id="l", title="Front door", state=ConfigEntryState.LOADED,
                     data={"paired_keypads": {"111": "AA:BB:CC:DD:EE:02"}})
    lock.runtime_data.device = object()
    hass = MagicMock()
    hass.config_entries.async_entries.return_value = [lock, k1, k2]
    entity = SimpleNamespace(hass=hass, coordinator=SimpleNamespace(config_entry=lock))

    def name(record: dict) -> dict:
        attrs: dict = {}
        locks._keypad_credential(entity, record, attrs)
        return attrs

    with (patch.object(locks, "entry_store", return_value=store),
          patch.object(locks.ir, "async_create_issue") as issue):
        assert name({"credential": "nfc_card", "key_id": 111, "credential_id": 3}) == {
            "keypad": "Keypad k2", "credential_name": "Anna"}
        assert name({"credential": "keypad_button", "key_id": 111, "credential_id": 0}) == {}
        issue.assert_not_called()
        # a key id the list lacks: re-read it; two keypads in HA, so no guess
        assert name({"credential": "passcode", "key_id": 5, "credential_id": 12}) == {}
        assert issue.call_args.args[2] == "paired_keypads_l"
        # no list read: the only keypad
        lock.data = {}
        hass.config_entries.async_entries.return_value = [lock, k1]
        assert name({"credential": "passcode", "key_id": 5, "credential_id": 12}) == {
            "keypad": "Keypad k1", "credential_name": "Courier"}
        assert name({"credential": "passcode", "key_id": 5, "credential_id": 7}) == {
            "keypad": "Keypad k1", "credential_name": None}


def test_schedule_uses_standard_time() -> None:
    """Schedules use January's offset even during summer."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from custom_components.ha_switchbot_ble.sbble.schedules import schedule_offset

    for zone, offset in (("Europe/Warsaw", 60), ("America/New_York", -300), ("Asia/Kolkata", 330)):
        for month in (1, 7):
            assert schedule_offset(datetime(2026, month, 1, tzinfo=ZoneInfo(zone))) == offset


def test_biometric_rename() -> None:
    """Biometric slots are not scanned (a Keypad Vision answers "in use" for every slot):
    any slot can be named, listed or not."""
    import asyncio

    from custom_components.ha_switchbot_ble.panel import keypad as panel_keypad

    assert "bio_scan" not in panel_keypad.OPS
    store = EntryStore(MagicMock())
    store._store = MagicMock()
    store.async_set("e", "fingerprints", 5, {"name": "Kept", "type": "permanent"})
    entry = SimpleNamespace(entry_id="e")
    dev = MagicMock(biometric_kinds=("fingerprint", "face"))
    with patch.object(panel_keypad, "entry_store", return_value=store):
        asyncio.run(panel_keypad.OPS["rename"](None, entry, dev, {"kind": "fingerprints",
                                                                  "index": 5, "name": "Ann"}))
        assert store.section("e", "fingerprints") == {"5": {"name": "Ann", "type": "permanent"}}
        with pytest.raises(ValueError):  # only credential sections
            asyncio.run(panel_keypad.OPS["rename"](None, entry, dev, {"kind": "offsets",
                                                                      "index": 1, "name": "x"}))
        asyncio.run(panel_keypad.OPS["rename"](None, entry, dev, {"kind": "faces",
                                                                  "index": 3, "name": "Bo"}))
        assert store.section("e", "faces") == {"3": {"name": "Bo", "type": "unknown"}}
    dev.request.assert_not_called()


def test_passcode_and_card_scan() -> None:
    """Passcodes / cards: slot checks stop at the keypad's count; gone names are dropped."""
    import asyncio

    from custom_components.ha_switchbot_ble.panel import keypad as panel_keypad
    from custom_components.ha_switchbot_ble.sbble.core.errors import OperationError

    store = EntryStore(MagicMock())
    store._store = MagicMock()
    store.async_set("e", "passcodes", 0, {"name": "Gone", "type": "permanent"})
    store.async_set("e", "passcodes", 12, {"name": "HA", "type": "time_limited"})
    store.async_set("e", "cards", 40, {"name": "Old card", "type": "permanent"})
    entry = SimpleNamespace(entry_id="e")
    dev = MagicMock(biometric_kinds=())
    dev.get_credential_counts = AsyncMock(return_value={"passcodes": 3, "duress_passcodes": 0,
                                                        "nfc_cards": 1})
    dev.passcode_exists = AsyncMock(side_effect=lambda index: index in (1, 2, 12))
    dev.nfc_exists = AsyncMock(side_effect=lambda index: index == 1)
    with patch.object(panel_keypad, "entry_store", return_value=store):
        result = asyncio.run(panel_keypad.OPS["passcode_scan"](None, entry, dev, {}))
        assert result == {"found": [1, 2, 12], "count": 3}
        assert dev.passcode_exists.await_count == 13  # slots 0..12, then the count is reached
        assert store.section("e", "passcodes") == {
            "1": {"name": "", "type": "unknown"}, "2": {"name": "", "type": "unknown"},
            "12": {"name": "HA", "type": "time_limited"}}
        assert asyncio.run(panel_keypad.OPS["nfc_scan"](None, entry, dev, {}))["found"] == [1]
        assert set(store.section("e", "cards")) == {"1"}  # #40 dropped past the count
        dev.get_credential_counts = AsyncMock(side_effect=OperationError("no counts"))
        dev.passcode_exists.reset_mock()
        asyncio.run(panel_keypad.OPS["passcode_scan"](None, entry, dev, {}))
        assert dev.passcode_exists.await_count == panel_keypad.SCAN_SLOTS



def test_credentials_manager_choice() -> None:
    """Credential ops need "ha" as the manager; names stored earlier count as "ha"."""
    import asyncio

    from custom_components.ha_switchbot_ble.panel import keypad as panel_keypad

    assert set(panel_keypad.OPS) - panel_keypad.CREDENTIAL_OPS == {
        "action", "schedule_read", "schedule_write", "set_manager"}
    store = EntryStore(MagicMock())
    store._store = MagicMock()
    entry = SimpleNamespace(entry_id="e")
    with patch.object(panel_keypad, "entry_store", return_value=store):
        assert panel_keypad._manager(None, entry) is None
        store.async_set("e", "cards", 1, {"name": "Badge", "type": "permanent"})
        assert panel_keypad._manager(None, entry) == "ha"
        asyncio.run(panel_keypad.OPS["set_manager"](None, entry, None, {"manager": "app"}))
        assert panel_keypad._manager(None, entry) == "app"
        with pytest.raises(ValueError):
            asyncio.run(panel_keypad.OPS["set_manager"](None, entry, None, {"manager": "x"}))


@pytest.mark.parametrize(
    ("mode", "control", "hidden", "expected"),
    [
        (None, False, "integration", None),
        (None, True, None, "integration"),
        (False, False, None, None),
        (False, True, None, "integration"),
        (True, False, "integration", "integration"),
        (True, True, "integration", None),
        (True, False, "user", "user"),
    ],
)
def test_bot_control_visibility(mode, control, hidden, expected) -> None:
    from homeassistant.helpers import entity_registry as er

    from custom_components.ha_switchbot_ble.entity import BotModeEntity

    registry = MagicMock()
    registry.async_get.return_value = SimpleNamespace(
        hidden_by=er.RegistryEntryHider(hidden) if hidden else None
    )
    entity = SimpleNamespace(
        hass=MagicMock(), entity_id="button.test",
        bot_switch_mode=control, _device=SimpleNamespace(switch_mode=lambda: mode),
    )
    with patch.object(er, "async_get", return_value=registry):
        BotModeEntity._update_mode_visibility(entity)
    if expected == hidden:
        registry.async_update_entity.assert_not_called()
    else:
        registry.async_update_entity.assert_called_once_with(
            "button.test", hidden_by=er.RegistryEntryHider(expected) if expected else None
        )


def test_bot_catalog_preserves_switch_and_adds_press_button() -> None:
    from homeassistant.const import Platform

    from custom_components.ha_switchbot_ble.button import BotPressButton
    from custom_components.ha_switchbot_ble.switch import BotModeSwitch

    spec = BY_MODEL[M.BOT]
    assert spec.items(Platform.SWITCH)[0].cls is BotModeSwitch
    press = next(item for item in spec.items(Platform.BUTTON) if item.key == "press")
    assert press.cls is BotPressButton
    assert press.uid.format(key=press.key) == "-press"


def test_bot_mode_select_uses_advertised_mode() -> None:
    from homeassistant.const import Platform

    select = next(item for item in BY_MODEL[M.BOT].items(Platform.SELECT)
                  if item.key == "operating_mode")
    assert select.dkey == "switchMode"
    assert [select.value_fn(None, value) for value in (None, False, True)] == [
        "press", "press", "switch"
    ]


@pytest.mark.parametrize("mode", [None, False, True])
def test_bot_switch_still_operates_in_both_modes(mode) -> None:
    import asyncio
    from unittest.mock import AsyncMock

    from custom_components.ha_switchbot_ble.switch import BotModeSwitch

    device = SimpleNamespace(switch_mode=lambda: mode, turn_on=AsyncMock(), turn_off=AsyncMock())
    entity = SimpleNamespace(_device=device, async_write_ha_state=MagicMock(), _attr_is_on=False)
    asyncio.run(BotModeSwitch.async_turn_on(entity))
    assert entity._attr_is_on is True
    asyncio.run(BotModeSwitch.async_turn_off(entity))
    assert entity._attr_is_on is False
    device.turn_on.assert_awaited_once()
    device.turn_off.assert_awaited_once()


def test_stored_remotes_send_command() -> None:
    """remote.send_command: remote by name or id, keys from its key map, repeats."""
    import asyncio

    from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

    from custom_components.ha_switchbot_ble.remote import StoredRemotes

    remote_id = "01-202612201234-56789012"
    device = SimpleNamespace(send_stored_key=AsyncMock())
    entity = SimpleNamespace(
        _device=device,
        coordinator=SimpleNamespace(config_entry=SimpleNamespace(data={"hub_remotes": {
            remote_id: {"name": "TV", "keys": {"power": [0, 120], "mute": [120, 96]}}}})))
    entity._remotes = StoredRemotes._remotes.fget(entity)
    entity._remote = lambda name: StoredRemotes._remote(entity, name)
    entity._send = lambda *a: StoredRemotes._send(entity, *a)
    assert StoredRemotes.extra_state_attributes.fget(entity) == {"remotes": {"TV": ["power", "mute"]}}
    asyncio.run(StoredRemotes.async_send_command(entity, ["power", "mute"], device="TV",
                                                 num_repeats=2, delay_secs=0))
    assert [c.args for c in device.send_stored_key.call_args_list] == [
        (remote_id, 0, 120), (remote_id, 120, 96)] * 2
    device.send_stored_key.reset_mock()
    for kwargs, key in (({"device": "Radio"}, "remote_unknown"), ({}, "remote_unknown"),
                        ({"device": remote_id, "command": ["eject"]}, "remote_key_unknown")):
        with pytest.raises(ServiceValidationError) as err:
            asyncio.run(StoredRemotes.async_send_command(
                entity, kwargs.pop("command", ["power"]), **kwargs))
        assert err.value.translation_key == key
    device.send_stored_key.assert_not_called()
    device.send_stored_key = AsyncMock(side_effect=OperationError("gone", key="remote_missing"))
    with pytest.raises(HomeAssistantError) as err:
        asyncio.run(StoredRemotes.async_send_command(entity, ["power"], device="TV"))
    assert err.value.translation_key == "remote_missing"
    root = Path(__file__).parents[1] / "custom_components/ha_switchbot_ble/translations"
    for lang in ("en", "pl"):
        texts = json.loads((root / f"{lang}.json").read_text())
        assert all(texts["exceptions"][k]["message"] for k in
                   ("remote_unknown", "remote_key_unknown", "remote_missing", "remote_damaged"))
        assert texts["config"]["abort"]["remotes_read"] and texts["config"]["step"]["reconfigure_hub"]



def test_climate_panel_button_event_tells_the_press_type() -> None:
    from custom_components.ha_switchbot_ble.event import CounterEvent

    spec = MODELS["climate_panel"]
    desc = next(d for d in spec.items(Platform.EVENT) if d.key == "on_button")
    data = {"on_keystate": 0}
    coordinator = MagicMock(base_unique_id="u", data_for=lambda _channel: data)
    event = CounterEvent(coordinator, desc)
    event._trigger_event = MagicMock()
    for keystate, press in ((0x21, "single"), (0x42, "double"), (0x63, "long")):
        data["on_keystate"] = keystate
        event._async_update_attrs()
        event._trigger_event.assert_called_with("press", {"press_type": press})
    event._async_update_attrs()  # the same byte again: no new press
    assert event._trigger_event.call_count == 3
