"""Plugs and relays: advertisements, state reads and commands.

Results for generated inputs are pinned in data/ (record.py).
"""

from __future__ import annotations

import asyncio
import os
import time
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.ha_switchbot_ble.sbble.core.advertisement import Advertisement
from custom_components.ha_switchbot_ble.sbble.core.const import Model
from custom_components.ha_switchbot_ble.sbble.core.errors import OperationError
from custom_components.ha_switchbot_ble.sbble.devices.plugs import (
    plug_base,
    plug_mini_base,
    relay_base,
)
from custom_components.ha_switchbot_ble.sbble.devices.plugs.garage_door_opener import (
    GarageDoorOpener,
)
from custom_components.ha_switchbot_ble.sbble.devices.plugs.outdoor_plug_eu import OutdoorPlugEU
from custom_components.ha_switchbot_ble.sbble.devices.plugs.plug_mini_eu import PlugMiniEU
from custom_components.ha_switchbot_ble.sbble.devices.plugs.plug_mini_it import PlugMiniIT
from custom_components.ha_switchbot_ble.sbble.devices.plugs.plug_mini_jp import PlugMiniJP
from custom_components.ha_switchbot_ble.sbble.devices.plugs.plug_mini_us import PlugMiniUS
from custom_components.ha_switchbot_ble.sbble.devices.plugs.relay_switch_1 import RelaySwitch1
from custom_components.ha_switchbot_ble.sbble.devices.plugs.relay_switch_1pm import (
    RelaySwitch1PM,
)
from custom_components.ha_switchbot_ble.sbble.devices.plugs.relay_switch_2pm import (
    RelaySwitch2PM,
)

from .common import BLE, KEY, run, samples
from .record import check, seed

WINDOW = "6924820069237c40"  # now, local midnight

ENCRYPTED = {
    Model.RELAY_SWITCH_1: RelaySwitch1,
    Model.RELAY_SWITCH_1PM: RelaySwitch1PM,
    Model.RELAY_SWITCH_2PM: RelaySwitch2PM,
    Model.PLUG_MINI_EU: PlugMiniEU,
    Model.PLUG_MINI_IT: PlugMiniIT,
    Model.OUTDOOR_PLUG_EU: OutdoorPlugEU,
    Model.GARAGE_DOOR_OPENER: GarageDoorOpener,
}
ALL = {Model.PLUG_MINI_US: PlugMiniUS, Model.PLUG_MINI_JP: PlugMiniJP, **ENCRYPTED}


def _device(model: Model):
    cls = ALL[model]
    if model in ENCRYPTED:
        return cls(BLE, key_id="ab", encryption_key=KEY)
    return cls(BLE)


@pytest.mark.parametrize("model", list(ALL), ids=str)
def test_advertisement_parser(model: Model) -> None:
    for service, mfr in samples(seed(model.value), 600):
        check(run(ALL[model].parse, service, mfr), model, service, mfr)


# --- state read ------------------------------------------------------------------------------

STATE = bytes.fromhex("01 2a c0 00 00 00 00 00 00 00 00 00 00 00 00 00 21")
STATE_OFF = bytes.fromhex("01 2a 20 00 00 00 00 00 00 00 00 00 00 00 00 00 21")
CHANNEL = bytes.fromhex("01 00 12 34 00 00 10 00 3c 08 fc 01 f4 05 dc")
CHANNEL_TINY = bytes.fromhex("01 00 00 01 00 00 00 00 00 00 01 00 01 00 01")


def _reply_for(state: bytes, channel: bytes):
    def reply(command: str | bytes | None = None, *_args, key: str | None = None,
              **_kwargs) -> bytes:
        command = key or command
        command = command if isinstance(command, str) else command.hex()
        return state if command.startswith("570f7181") else channel
    return reply


@pytest.mark.parametrize("model", list(ENCRYPTED), ids=str)
@pytest.mark.parametrize("state, channel", [
    (STATE, CHANNEL), (STATE_OFF, CHANNEL), (STATE, CHANNEL_TINY), (STATE, b"\x01\x00"),
    (b"\x07", CHANNEL), (STATE[:10], CHANNEL),
])
def test_state_read(model: Model, state: bytes, channel: bytes) -> None:
    device = _device(model)
    device.request = AsyncMock(side_effect=_reply_for(state, channel))
    with patch.object(relay_base, "meter_window", return_value=WINDOW):
        info = asyncio.run(device.read_basic_info())
    check((info, [c.args[0] for c in device.request.call_args_list]))


# --- commands ----------------------------------------------------------------------------------

COMMANDS = [
    (Model.RELAY_SWITCH_1, "turn_on", ()), (Model.RELAY_SWITCH_1PM, "turn_off", ()),
    (Model.PLUG_MINI_EU, "turn_on", ()),
    (Model.RELAY_SWITCH_2PM, "turn_on", (1,)), (Model.RELAY_SWITCH_2PM, "turn_on", (2,)),
    (Model.RELAY_SWITCH_2PM, "turn_off", (1,)), (Model.RELAY_SWITCH_2PM, "turn_off", (2,)),
    (Model.GARAGE_DOOR_OPENER, "open", ()), (Model.GARAGE_DOOR_OPENER, "close", ()),
    (Model.GARAGE_DOOR_OPENER, "press", ()),
    (Model.PLUG_MINI_EU, "set_led", (True,)), (Model.PLUG_MINI_EU, "set_led", (False,)),
    (Model.PLUG_MINI_EU, "set_power_on_state", ("last_state",)),
    (Model.PLUG_MINI_EU, "read_settings", ()),
    (Model.RELAY_SWITCH_1, "set_relay_mode", ("detached",)),
    (Model.RELAY_SWITCH_1, "set_relay_mode", ("momentary",)),
    (Model.RELAY_SWITCH_1PM, "set_auto_off", (30.0,)),
    (Model.RELAY_SWITCH_1PM, "set_power_on_state", ("follow_switch",)),
    (Model.RELAY_SWITCH_2PM, "set_relay_mode", ("edge", 2)),
    (Model.RELAY_SWITCH_2PM, "set_auto_off", (0, 2)),
    (Model.RELAY_SWITCH_2PM, "set_power_on_state", ("off", 2)),
    (Model.GARAGE_DOOR_OPENER, "set_press_duration", (3.0,)),
    (Model.GARAGE_DOOR_OPENER, "read_settings", ()),
]


@pytest.mark.parametrize("model, method, args", COMMANDS, ids=str)
@pytest.mark.parametrize("reply", [b"\x01\x01\x02", b"\x05\x00"])
def test_commands(model: Model, method: str, args: tuple, reply: bytes) -> None:
    device = _device(model)
    device.request = AsyncMock(return_value=reply)
    device.update = AsyncMock()
    result = _run_async(getattr(device, method)(*args))
    check((result, [c.args[0] for c in device.request.call_args_list],
           device.update.await_count))


def _run_async(coro):
    try:
        return ("ok", asyncio.run(coro))
    except Exception as err:  # the error is part of the result
        return ("error", type(err).__name__)


@pytest.mark.parametrize("model", [Model.PLUG_MINI_US, Model.PLUG_MINI_JP], ids=str)
@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("reply", [b"\x01\x80", b"\x01\x00", b"\x01"])
def test_plug_mini_switch(model: Model, on: bool, reply: bytes) -> None:
    method = "turn_on" if on else "turn_off"
    device = _device(model)
    device.request = AsyncMock(return_value=reply)
    result = _run_async(getattr(device, method)())
    check((result, [c.args[0] for c in device.request.call_args_list]))
    if result[0] == "ok":
        assert device.is_on() is on
    assert not device.poll_needed(None)


@pytest.mark.parametrize("model", [Model.PLUG_MINI_US, Model.PLUG_MINI_JP], ids=str)
def test_plug_mini_meter_and_led(model: Model) -> None:
    device = _device(model)
    replies = {"570f5106": CHANNEL, "570f5181": b"\x01\x80", "570f5102": b"\x01\x01",
               "570f5002": b"\x01"}
    device._exchange = AsyncMock(side_effect=lambda payload: replies[payload[:4].hex()])
    device.disconnect = AsyncMock()

    async def settings() -> None:
        await device.read_settings()
        await device.set_led(False)

    with patch.object(plug_mini_base, "meter_window", return_value=WINDOW):
        asyncio.run(settings())
    assert [c.args[0].hex() for c in device._exchange.call_args_list] == [
        "570f5102", f"570f5106{WINDOW}", "570f5181", "570f500202"]
    device.disconnect.assert_awaited_once()  # advertisements count again
    assert device.data == {"led_enabled": False, "isOn": True, "energy": 0.08,
                           "energy_yesterday": 0.01, "time_on": 60, "voltage": 230,
                           "current": 0.5, "power": 150.0}


def test_plug_mini_overload_hides_the_power() -> None:
    mfr = bytes.fromhex("aabbccddeeff" "07" "c0" "01" "30" "8123")
    data = PlugMiniUS.parse(None, mfr)
    assert data["isOn"] is True and data["overload"] is True and data["power"] is None


def test_meter_window_starts_at_local_midnight() -> None:
    zone = os.environ.get("TZ")
    os.environ["TZ"] = "CET-1"  # one hour ahead of UTC
    time.tzset()
    try:
        with patch.object(plug_base.time, "time", return_value=1_764_028_800 + 1800):
            # 2025-11-25 00:30 UTC = 01:30 local: the day began at 23:00 UTC
            assert plug_base.meter_window() == f"{1_764_030_600:08x}{1_764_025_200:08x}"
    finally:
        os.environ.pop("TZ") if zone is None else os.environ.update(TZ=zone)
        time.tzset()


# --- advertisements ------------------------------------------------------------------------------


def _adv(model: Model, data: dict) -> Advertisement:
    return Advertisement(BLE.address, model, str(model), data, -60, True, BLE)


def test_metering_keeps_read_values_and_sequence_triggers_read() -> None:
    async def run() -> None:
        device = _device(Model.RELAY_SWITCH_1PM)
        device.update = AsyncMock()

        def advertise(sequence: int, power: float) -> None:
            device.update_from_advertisement(_adv(Model.RELAY_SWITCH_1PM, {
                "sequence_number": sequence, "isOn": True, "power": power}))

        advertise(1, 9.0)
        await asyncio.sleep(0)
        # not read yet is unknown, not 0: a 0 would look like a meter reset
        assert device.data["power"] == 9.0
        assert device.data["voltage"] is None and device.data["energy"] is None
        assert device.update.await_count == 1  # first advertisement
        device.merge({"power": 12.5, "voltage": 230, "energy": 1.2})
        advertise(1, 3.0)
        await asyncio.sleep(0)
        assert device.data["power"] == 3.0  # live
        assert device.data["voltage"] == 230 and device.data["energy"] == 1.2
        assert device.update.await_count == 1  # same sequence number
        advertise(2, 0.0)
        await asyncio.sleep(0)
        assert device.update.await_count == 2
    asyncio.run(run())


def test_advertised_power_is_in_tenths_of_a_watt() -> None:
    on = bytes.fromhex("aabbccddeeff" "07" "86" "00" "03" "0123")
    data = RelaySwitch1PM.parse(None, on)
    assert data["power"] == 29.1 and data["relay_mode"] == "momentary"
    assert data["overload"] is True and data["overheating"] is True
    assert RelaySwitch1PM.parse(None, on[:7] + b"\x00" + on[8:])["power"] == 0


# --- Relay Switch 2PM ------------------------------------------------------------------------------


def test_2pm_channels() -> None:
    async def run() -> None:
        device = _device(Model.RELAY_SWITCH_2PM)
        device.update = AsyncMock()
        mfr = bytes.fromhex("aabbccddeeff" "07" "48" "00" "21")
        device.update_from_advertisement(_adv(Model.RELAY_SWITCH_2PM, device.parse(None, mfr)))
        assert device.is_on(1) is False and device.is_on(2) is True
        assert device.get_parsed_data(2)["power"] is None  # known after the first read
        assert device.get_parsed_data(2)["overload"] is True
        assert device.get_parsed_data(1)["relay_mode"] == "edge"
        assert device.get_parsed_data(2)["relay_mode"] == "detached"
        assert device.switch_mode(1) is True
        assert device.get_parsed_data(3) == {}
        assert not device.roller_mode and not device.calibration_steps
    asyncio.run(run())


def _roller(replies: dict[str, bytes] | None = None, **data):
    """A 2PM driving a shade; ``replies`` by the start of the command, else ``01``."""
    device = _device(Model.RELAY_SWITCH_2PM)
    device.data = {"roller_mode": True, "calibration": True, "position": 40, **data}
    known = {"570f710a": b"\x01\x00\x00", "570f710d": bytes.fromhex("01803c"), **(replies or {})}

    def reply(payload: bytes) -> bytes:
        command = payload.hex()
        return next((r for start, r in known.items() if command.startswith(start)), b"\x01")

    device._exchange = AsyncMock(side_effect=reply)
    device.follow_motion = lambda: None
    return device


def _sent(device) -> list[str]:
    return [c.args[0].hex() for c in device._exchange.call_args_list]


def test_2pm_roller_advertisement() -> None:
    mfr = bytes.fromhex("aabbccddeeff" "07" "80" "48" "04" "00000000" "1e")
    data = RelaySwitch2PM.parse(None, mfr)
    assert data == {
        "sequence_number": 7, "overheating": False, "roller_mode": True, "overload": False,
        "calibration": True, "motion": "closing", "position": 70, "stuck": False}
    jammed = RelaySwitch2PM.parse(None, mfr[:8] + b"\x10" + mfr[9:])
    assert jammed["stuck"] is True and "position" not in jammed  # not calibrated


def test_2pm_roller_read_uses_the_motor_meter() -> None:
    state = bytes.fromhex("01 2a 80 40 00 00 00 00 04 3c 01 00 00 00 00 00 21")
    meter = bytes.fromhex("01 00012340 0000ea60 003c 08fc 01f4 05dc")
    device = _roller({"570f7181": state, "570f7106ff": meter})
    info = asyncio.run(device.read_basic_info())
    assert info["position"] == 70 and info["motion"] == "opening" and info["calibration"]
    assert info["energy"] == 1.24 and info["energy_yesterday"] == 1.0
    assert (info["time_on"], info["voltage"], info["current"], info["power"]) == (60, 230, 0.5, 150)


def test_2pm_roller_moves() -> None:
    device = _roller()

    async def moves() -> None:
        await device.open()
        await device.set_position(30)
        await device.stop()
        device.data["calibration"] = False
        await device.open()
        await device.close()

    asyncio.run(moves())
    assert _sent(device) == [
        "570f700d040001", "570f700d044601", "570f700d00",
        "570f710a", "570f700d05", "570f710a", "570f700d06"]
    swapped = _roller({"570f710a": b"\x01\x00\x01"}, calibration=False)
    asyncio.run(swapped.open())
    assert _sent(swapped)[-1] == "570f700d06"


def test_2pm_roller_settings_keep_the_other_limits() -> None:
    limits = bytes.fromhex("01 003c 0002 83e8")  # 60 s, 2, detect, stop, 1000 W
    device = _roller({"570f710e": limits, "570f7113": b"\x01\x01"})

    async def settings() -> None:
        await device.read_settings()
        assert device.data["obstacle_detection"] and device.data["obstacle_action"] == "stop"
        assert device.data["obstacle_power"] == 1000
        assert device.data["wall_switch_type"] == "momentary"
        await device.set_obstacle_detection(False)
        await device.set_obstacle_action("reverse")
        await device.set_obstacle_power(500.0)
        await device.set_wall_switch_type("latching")

    asyncio.run(settings())
    assert [f for f in _sent(device) if f.startswith("570f70")] == [
        "570f700e003c000203e8", "570f700e003c0002c3e8", "570f700e003c000281f4", "570f701300"]


def test_2pm_roller_calibration() -> None:
    device = _roller()
    assert "start_auto" in device.calibration_steps
    assert "start_manual" not in device.calibration_steps  # older firmware
    device.data["wall_switch_type"] = "latching"
    assert "start_manual" in device.calibration_steps

    async def wizard() -> None:
        for step in ("start_manual", "jog_up", "pause", "set_open", "start_closing", "set_closed",
                     "start_opening", "confirm_open"):
            await device.calibration_command(step)
        await device.calibration_abort()

    asyncio.run(wizard())
    assert [f for f in _sent(device) if f.startswith("570f70")] == [
        "570f700d08", "570f700d05", "570f700d00", "570f700d10", "570f700d11", "570f700d12",
        "570f700d13", "570f700d14", "570f700d00", "570f700d03"]
    # a direction the device did not take is an error, not a shade running the wrong way
    with pytest.raises(OperationError):
        asyncio.run(device.calibration_command("swap_direction"))


def test_2pm_jog_stops_a_running_motor_first() -> None:
    device = _roller({"570f710d": bytes.fromhex("01203c")}, wall_switch_type="latching")  # opening
    asyncio.run(device.calibration_command("jog_down"))
    assert _sent(device) == ["570f710d00", "570f700d00", "570f710a", "570f700d06"]


@pytest.mark.parametrize("state, expected", [
    (0x80, "running"), (0x88, "done"), (0x10, "timeout"), (0x18, "failed")])
def test_2pm_calibration_result(state: int, expected: str) -> None:
    device = _roller({"570f710d": bytes((1, state, 0))}, position=None)
    assert asyncio.run(device.read_motion()) is False
    assert device.data["calibration_result"] == expected
    assert device.data["position"] == (100 if state & 0x80 else None)


# --- settings ----------------------------------------------------------------------------------------


def test_relay_settings_read_the_time_only_in_momentary_mode() -> None:
    device = _device(Model.RELAY_SWITCH_2PM)
    device.data = {1: {"relay_mode": "toggle"}, 2: {"relay_mode": "momentary"}}
    replies = {"570f7110": b"\x01\x03\x01", "570f710c01": bytes.fromhex("01000000001e")}
    device._exchange = AsyncMock(side_effect=lambda p: replies[p.hex()])
    asyncio.run(device.read_settings())
    assert device.data[1] == {"relay_mode": "toggle", "power_on_state": "follow_switch"}
    assert device.data[2] == {"relay_mode": "momentary", "power_on_state": "off", "auto_off": 30}


def test_settings_the_firmware_lacks_stay_unknown() -> None:
    device = _device(Model.RELAY_SWITCH_1)
    device._exchange = AsyncMock(return_value=b"\x05")
    asyncio.run(device.read_settings())
    assert device.data == {}


def test_outdoor_plug_reads_both_directions() -> None:
    device = _device(Model.OUTDOOR_PLUG_EU)
    generated = bytes.fromhex("01 00ea60 000000 0000 08fc 0064 01f4")
    replies = {"570f7181": STATE, "570f710600": CHANNEL, "570f710601": generated}
    device._exchange = AsyncMock(side_effect=lambda p: next(
        r for start, r in replies.items() if p.hex().startswith(start)))
    info = asyncio.run(device.read_basic_info())
    assert info["power"] == 150.0 and info["energy"] == 0.08
    assert info["power_generated"] == 50.0 and info["energy_generated"] == 1.0
