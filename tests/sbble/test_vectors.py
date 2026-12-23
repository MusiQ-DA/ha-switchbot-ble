"""Hand-made and captured vectors, against sbble.

The bytes, expected values and command hex come from real devices and the
SwitchBot app. Commands are captured at ``Device._exchange`` (plain payloads,
above encryption).
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import re
import time
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
import pytest

from custom_components.ha_switchbot_ble.sbble import LockStatus, Model, OperationError, parse
from custom_components.ha_switchbot_ble.sbble.core.history import record_key
from custom_components.ha_switchbot_ble.sbble.devices.air.air_purifier_base import parse_purifier
from custom_components.ha_switchbot_ble.sbble.devices.air.air_purifier_us import AirPurifierUS
from custom_components.ha_switchbot_ble.sbble.devices.air.circulator_fan import (
    CirculatorFan,
    parse_circulator_fan,
)
from custom_components.ha_switchbot_ble.sbble.devices.air.circulator_fan_pro import (
    CirculatorFanPro,
    parse_pro_status,
)
from custom_components.ha_switchbot_ble.sbble.devices.air.evaporative_humidifier import (
    EvaporativeHumidifier,
    HumidifierMode,
    parse_evaporative_humidifier,
)
from custom_components.ha_switchbot_ble.sbble.devices.air.humidifier import (
    Humidifier,
    parse_humidifier,
)
from custom_components.ha_switchbot_ble.sbble.devices.climate.climate_panel import (
    ClimatePanel,
    parse_climate_panel,
    press_type,
)
from custom_components.ha_switchbot_ble.sbble.devices.climate.radiator_thermostat import (
    ClimateAction,
    ClimateMode,
    RadiatorThermostat,
    decode_calibration as decode_trv_calibration,
    encode_calibration as encode_trv_calibration,
    parse_thermostat,
)
from custom_components.ha_switchbot_ble.sbble.devices.covers.blind_tilt import BlindTilt
from custom_components.ha_switchbot_ble.sbble.devices.covers.curtain_3 import Curtain3
from custom_components.ha_switchbot_ble.sbble.devices.covers.curtain_track_4 import (
    CurtainTrack4,
    combined_battery,
    parse_curtain_track_4,
)
from custom_components.ha_switchbot_ble.sbble.devices.covers.roller_shade import RollerShade
from custom_components.ha_switchbot_ble.sbble.devices.hubs.hub2 import (
    Hub2,
    parse_hub2,
    parse_screen_source,
    parse_stored_remote,
    remote_id_bytes,
)
from custom_components.ha_switchbot_ble.sbble.devices.hubs.hub3 import Hub3, parse_hub3
from custom_components.ha_switchbot_ble.sbble.devices.hubs.hub_mini_matter import (
    HubMiniMatter,
    parse_hub_mini_matter,
)
from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad import Keypad
from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_base import (
    NO_END,
    KeypadBase,
    packets,
    parse_keypad,
    weekday_mask,
)
from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_history import (
    parse_keypad_record,
)
from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_touch import KeypadTouch
from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_vision import (
    KeypadVision,
    parse_keypad_vision,
)
from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_vision_pro import (
    KeypadVisionPro,
    parse_keypad_vision_pro,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.candle_warmer_lamp import (
    CandleWarmerLamp,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.ceiling_light import CeilingLight
from custom_components.ha_switchbot_ble.sbble.devices.lights.ceiling_light_base import (
    CeilingLightColorMode,
    parse_ceiling,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.ceiling_light_pro import (
    CeilingLightPro,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.color_bulb import (
    RAINBOW,
    USAGE_KEYS,
    BulbColorMode,
    ColorBulb,
    DynamicPreset,
    parse_bulb,
    parse_preset_header,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.floor_lamp import FloorLamp
from custom_components.ha_switchbot_ble.sbble.devices.lights.light_base import ColorMode
from custom_components.ha_switchbot_ble.sbble.devices.lights.light_strip import LightStrip
from custom_components.ha_switchbot_ble.sbble.devices.lights.neon_lamp import NeonLamp
from custom_components.ha_switchbot_ble.sbble.devices.lights.permanent_outdoor_light import (
    PermanentOutdoorLight,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.presets import (
    RGBIC_EFFECTS,
    STRIP_SCENES,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.rgbic_neon_rope_light import (
    RgbicNeonRopeLight,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.rgbic_neon_wire_rope_light import (
    RgbicNeonWireRopeLight,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.rgbicww_ceiling_light import (
    RgbicwwCeilingLight,
    parse_rgbicww_ceiling,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.rgbicww_floor_lamp import (
    RgbicwwFloorLamp,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.rgbicww_light_bars import (
    RgbicwwLightBars,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.rgbicww_strip_light import (
    RgbicwwStripLight,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.strip_base import StripLightColorMode
from custom_components.ha_switchbot_ble.sbble.devices.lights.strip_light_3 import StripLight3
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock import Lock
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock2 import night_mode
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_base import (
    parse_lock2,
    parse_modern,
)
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_history import parse_lock_record
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_lite import LockLite
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_pro import LockPro
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_ultra import LockUltra
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_ultra_max import LockUltraMax
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_vision import LockVision
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_vision_pro import LockVisionPro
from custom_components.ha_switchbot_ble.sbble.devices.plugs.plug_mini_eu import PlugMiniEU
from custom_components.ha_switchbot_ble.sbble.devices.sensors.contact_sensor import parse_contact
from custom_components.ha_switchbot_ble.sbble.devices.sensors.indoor_outdoor_thermo_hygrometer import (
    IndoorOutdoorThermoHygrometer,
    parse_indoor_outdoor,
)
from custom_components.ha_switchbot_ble.sbble.devices.sensors.leak_detector import (
    LeakDetector,
    parse_leak,
)
from custom_components.ha_switchbot_ble.sbble.devices.sensors.meter import Meter
from custom_components.ha_switchbot_ble.sbble.devices.sensors.meter_pro import MeterPro
from custom_components.ha_switchbot_ble.sbble.devices.sensors.meter_pro_co2 import MeterProCO2
from custom_components.ha_switchbot_ble.sbble.devices.sensors.motion_sensor import parse_motion
from custom_components.ha_switchbot_ble.sbble.devices.sensors.presence_sensor import (
    PresenceSensor,
    parse_presence,
)
from custom_components.ha_switchbot_ble.sbble.devices.sensors.thermo_hygrometer_base import (
    Calibration,
    decode_calibration,
    encode_calibration,
    parse_climate,
)

BLE = BLEDevice("AA:BB:CC:DD:EE:FF", "dev", {})
MAC = bytes.fromhex("aabbccddeeff")


def make(cls, replies=(), data: dict[str, Any] | None = None, *, encrypted: bool = True):
    """A device whose commands get ``replies`` (a list, or a function of the command)."""
    device = cls(BLE, key_id="ab", encryption_key="00" * 16) if encrypted else cls(BLE)
    side_effect = replies if callable(replies) else list(replies)
    device._exchange = AsyncMock(side_effect=side_effect)
    device._sync_clock = AsyncMock()  # the clock frame is covered in test_transport.py
    device.update = AsyncMock()  # operations read the state afterwards
    device.data = dict(data or {})
    return device


def sent(device) -> list[str]:
    """Commands sent so far, lower-case hex."""
    return [c.args[0].hex() for c in device._exchange.call_args_list]


def run(coro):
    return asyncio.run(coro)


# ============================================================================
# locks
# ============================================================================


def test_status_extras() -> None:
    # status byte + payload; payload index n == app bytes[n + 1]
    payload = bytes(
        [
            0b1_0000_000,  # calibrated, status LOCKED
            0b01_0_1_00_1_1,  # door source 1, door open, on backup, half-lock calib
            0b1_0110010,  # charging, 50 %
            0b0000_1_1_1_1,  # rotation 1, night mode, power alarm, half-lock enabled
            0b10_000011,  # latch state 2, lock type 3
            0b1_0_1_0_1_101,  # unclosed, half-lock calib done, magnetic alarm, mode 5
            45,  # knob angle 90 degrees
        ]
    )
    data = LockUltra.parse_status(payload)
    assert data["calibration"] is True
    assert data["status"] is LockStatus.LOCKED
    assert data["door_open"] is True
    assert data["half_lock_calibration"] is True
    assert data["door_status_source"] == 1
    assert data["on_backup_battery"] is True
    assert data["battery_charging"] is True
    assert "battery" not in data  # battery stays owned by adv / basic info
    assert data["rotation_direction"] == 1
    assert data["night_mode_active"] is True
    assert data["power_alarm"] is True
    assert data["half_lock_enabled"] is True
    assert data["lock_type"] == 3
    assert data["latch_state"] == 2
    assert data["unclosed_alarm"] is True
    assert data["unlocked_alarm"] is False
    assert data["half_lock_calibration_done"] is True
    assert data["auto_calibration_done"] is False
    assert data["magnetic_position_alarm"] is True
    assert data["battery_status"] == 5
    assert data["knob_angle"] == 90

    # the first-generation layout has its own extras (test_classic_status); Lock Pro its own
    old = Lock.parse_status(payload)
    assert old["knob_angle"] == payload[2] * 2 and "battery_charging" not in old
    pro = LockPro.parse_status(payload)
    assert "half_lock_enabled" not in pro and "battery_status" not in pro


def test_adv_extras() -> None:
    mfr = bytearray(12)
    mfr[7] = 0b1_0001_011  # calibrated, status UNLOCKED, action source 3
    mfr[9] = 0b1_1010000  # charging, 80 %
    mfr[11] = 0b0_0_1_1_1_010  # low temp, power alarm, magnetic alarm, mode 2
    data = parse_lock2(None, bytes(mfr))
    assert data["battery"] == 80
    assert data["battery_charging"] is True
    assert data["action_source"] == 3
    assert data["low_temperature_alarm"] is True
    assert data["power_alarm"] is True
    assert data["magnetic_position_alarm"] is True
    assert data["battery_status"] == 2


SETTING_REPLIES = {  # 570f4f <sub> -> reply
    # 0401: LED on, sound off, button on, double press, toggle; speed quiet;
    #       half lock enabled (byte 5 bit 6)
    "0401": "01" + "8e" + "00" + "02" + "00" + "40",
    "0402": "01" + "9e" + "02",  # auto-lock on, 2 min 30 s
    "0403": "01" + "0a" + "00",  # forced auto-lock off, 0 min 10 s
    "0404": "01" + "80",
    "0501": "01" + "80" + "05",
    "0502": "01" + "00" + "00",
    "0409": "01" + "8c" + "61",  # on backup battery, main 12 %, backup 97 %
    "040f": "01" + "03520032",
    "0413": "01" + "01",
    "0412": "07",  # EU button rejected by firmware (status 0x07) -> skipped
    # night: lock at start, auto-unlock allowed, auto-lock on, quiet, sound on,
    #        enabled, half lock; 22:30-06:15; auto-lock 1 min 20 s
    "0700": "01" + "f7" + "16" + "1e" + "06" + "0f" + "14" + "01",
}


def test_settings() -> None:
    def reply(payload: bytes) -> bytes:
        assert payload[:3] == bytes.fromhex("570f4f")
        return bytes.fromhex(SETTING_REPLIES[payload[3:].hex()])

    lock = make(LockUltra, reply, {"firmware": 3.1})
    settings = run(lock.update_settings())
    expected = {
        "led_enabled": True,
        "sound_enabled": False,
        "button_enabled": True,
        "button_trigger": "double_press",
        "button_action": "toggle",
        "motor_speed": "quiet",
        "half_lock_enabled": True,
        "auto_lock_enabled": True,
        "auto_lock_delay": 150,
        "force_auto_lock_enabled": False,
        "force_auto_lock_delay": 10,
        "auto_lock_paused": True,
        "unclosed_alarm_enabled": True,
        "unclosed_alarm_delay": 300,
        "unlocked_alarm_enabled": False,
        "unlocked_alarm_delay": 0,
        "on_backup_battery": True,
        "backup_battery": 97,
        "drive_force": "standard",
        "drive_force_raw": "03520032",
        "quick_unlock_mode": "unlatch_only",
        "night_mode_enabled": True,
        "night_mode_start": "22:30",
        "night_mode_end": "06:15",
        "night_lock_at_start": True,
        "night_disable_auto_unlock": False,
        "night_auto_lock_enabled": True,
        "night_auto_lock_delay": 80,
        "night_motor_speed": "quiet",
        "night_sound_enabled": True,
        "night_lock_position": "half_lock",
    }
    assert settings == expected, {
        k: (settings.get(k), v) for k, v in expected.items() if settings.get(k) != v
    } | {k: settings[k] for k in settings.keys() - expected.keys()}


def test_night_mode_unset_times() -> None:
    parsed = night_mode(bytes.fromhex("0100ffffffff0000"))
    assert parsed["night_mode_start"] is None and parsed["night_mode_end"] is None


def test_drive_force_old_firmware() -> None:
    lock = make(LockUltra, (), {"firmware": 1.8})
    assert lock._drive_force(bytes.fromhex("01ffffffff"))["drive_force"] == "standard"
    assert lock._drive_force(bytes.fromhex("01028a000a"))["drive_force"] == "gentle"


EXPECTED_CALIBRATION = {
    # payloads as the app sends them (docs/locks.md)
    "start": "570f4e030100c0",
    "set_lock_position": "570f4e0304008000",
    "set_lock_position_door_closed": "570f4e030400c000",
    "set_unlock_position": "570f4e0304008080",
    "set_latch_position": "570f4e040b",
    "set_door_open": "570f4e0304004040",
    "set_door_closed": "570f4e0304004000",
    "test_unlock": "570f4e03030080",
    "test_lock": "570f4e03030000",
    "complete": "570f4e030200",
    "recover": "570f4e030600",
    "auto_record_unlocked": "570f4e03070001",
    "auto_record_locked": "570f4e03070002",
    "half_lock_set_and_test": "570f4e040c0101",
    "half_lock_start": "570f4e040c02",
    "half_lock_complete": "570f4e040c03",
}


def test_calibration_commands() -> None:
    lock = make(LockUltra, lambda _payload: b"\x01")
    lock.enable_notifications = AsyncMock()

    async def steps() -> None:
        for action in EXPECTED_CALIBRATION:
            assert await lock.calibration_command(action) is True
        assert await lock.set_calibration_latch(True) is True
        assert await lock.set_calibration_latch(False) is True

    run(steps())
    assert sent(lock) == [*EXPECTED_CALIBRATION.values(), "570f4e0407ffff01", "570f4e0407ffff00"]
    lock.enable_notifications.assert_awaited_once()  # only "start" turns notifications on


def test_calibration_rejects_other_models() -> None:
    # Lock Vision / Vision Pro calibrate differently in the app; not supported here
    assert not hasattr(LockVision, "calibration_command")
    assert not hasattr(LockVisionPro, "calibration_command")


def test_classic_calibration_frames() -> None:
    # payloads as the app sends them (docs/locks.md)
    expected = {
        "start": "030100c0",  # enter calibration
        "set_lock_position_door_closed": "030400c000",  # locked position, door closed
        "set_unlock_position_door_open": "030400c0c0",  # unlocked position, door open
        "set_door_open": "0304004040",  # door open
        "set_latch_type": "040802",  # night latch lock
        "test_unlock": "03030080",  # test unlocking
        "test_lock": "03030000",  # test locking
        "complete": "030200",  # save
        "recover": "030600",  # cancel, restore
    }
    assert Lock.calibration_steps == expected
    assert LockLite.calibration_steps == expected


def test_classic_status() -> None:
    # status byte stripped: payload[n] == reply byte [n + 1]
    payload = bytes([0b1_001_0_1_0_0, 0b0011_0000, 40, 0, 0, 0, 0, 0, 0, 0, 0b1_00000_10])
    data = Lock.parse_status(payload)
    assert data["calibration"] is True and data["status"] is LockStatus.UNLOCKED
    assert data["door_open"] is True
    assert data["knob_angle"] == 80
    assert data["latch_type"] == 2 and data["self_adjusting"] is True
    lite = LockLite.parse_status(payload)
    assert lite["knob_angle"] == 80 and lite["latch_type"] == 2 and "door_open" not in lite
    # a short frame (older firmware): angle only
    short = Lock.parse_status(payload[:3])
    assert short["knob_angle"] == 80 and "latch_type" not in short


TS = 0x6553F100


def _pkt(log_type: int, src: int, flags: int, tail: bytes = b"\x01\x03\x05") -> bytes:
    return b"\x01" + TS.to_bytes(4, "big") + bytes([0, log_type, src, flags]) + tail


def test_parse_unlock_by_fingerprint() -> None:
    rec = parse_lock_record(_pkt(0x02, 0x0F, 0x00))
    assert rec["type"] == "unlocked" and rec["source"] == "keypad"
    assert rec["credential"] == "fingerprint" and rec["credential_id"] == 5
    assert rec["key_id"] == 1 and rec["timestamp"] == TS


def test_parse_lock_variants() -> None:
    assert parse_lock_record(_pkt(0x01, 18, 0x00))["type"] == "locked"
    assert parse_lock_record(_pkt(0x01, 18, 0x00))["source"] == "auto_lock"
    assert parse_lock_record(_pkt(0x01, 16, 0x04))["type"] == "lock_failed"
    assert parse_lock_record(_pkt(0x01, 1, 0x20))["type"] == "half_locked"
    assert parse_lock_record(_pkt(0x01, 1, 0x40))["type"] == "latch_released"
    assert parse_lock_record(_pkt(0x02, 0x14, 0x00))["type"] == "emergency_unlock"
    assert parse_lock_record(_pkt(0x02, 1, 0x0C))["type"] == "unlock_failed"


def test_parse_alarm_and_unknown() -> None:
    assert parse_lock_record(_pkt(0x04, 0x80, 0x00))["type"] == "door_left_open"
    assert parse_lock_record(_pkt(0x04, 0x40, 0x00))["type"] == "left_unlocked"
    assert parse_lock_record(_pkt(0x03, 0, 0)) is None
    end = b"\x01" + bytes(11)
    assert parse_lock_record(end) is None
    # an all-zero record ends the log (core/history.py)
    lock = make(LockUltra, [b"\x01", end, _pkt(0x02, 0x0F, 0x00)])
    assert run(lock.get_log_records()) == []
    assert len(sent(lock)) == 2


def _lock(replies, cls=LockUltra):
    return make(cls, replies, {"status": None})


def test_setting_writes() -> None:
    lock = _lock([b"\x01"] * 10)
    lock.merge({"button_trigger": "single_press", "button_action": "lock", "auto_lock_delay": 30})

    async def writes() -> None:
        await lock.set_led(True)
        await lock.set_sound(False)
        await lock.set_button(action="toggle", trigger="double_press")
        await lock.set_button(enabled=False)
        await lock.set_motor_speed("quiet")
        await lock.set_timer("auto_lock", enabled=True)
        await lock.set_timer("unclosed_alarm", enabled=True, delay=125)
        await lock.set_auto_lock_paused(True)
        await lock.set_quick_unlock_mode("unlatch_only")
        await lock.set_eu_button(single="unlatch", double="none", relock_delay=10)

    run(writes())
    assert sent(lock) == [
        "570f4e0401008080ff",
        "570f4e0401004000ff",
        "570f4e0401000e0eff",
        "570f4e0401000800ff",
        "570f4e040100000002",
        "570f4e0402009e00",
        "570f4e0501008502",
        "570f4e04040080",
        "570f4e041301",
        "570f4e04120011040f0a",
    ]
    assert lock.data["led_enabled"] is True and lock.data["auto_lock_enabled"] is True
    assert lock.data["unclosed_alarm_delay"] == 125 and lock.data["button_enabled"] is False


def test_night_mode_toggle_keeps_block() -> None:
    block = bytes.fromhex("01160006001e00")  # info 0x01, 22:00-06:00, 30 s
    lock = _lock([b"\x01" + block, b"\x01"])
    run(lock.set_night_mode_enabled(True))
    assert sent(lock)[1] == "570f4e0700" + "03" + block[1:].hex()
    assert lock.data["night_mode_enabled"] is True


def test_history_stops_at_seen_record() -> None:
    newer = _pkt(0x02, 0x0F, 0x00)
    older = b"\x01" + (TS - 10).to_bytes(4, "big") + bytes([0, 1, 18, 0, 0, 0, 0])
    lock = _lock([b"\x01", newer, older])
    seen = record_key(parse_lock_record(older))
    records = run(lock.get_log_records(after_key=seen))
    assert [r["type"] for r in records] == ["unlocked"]
    assert sent(lock)[0].startswith("57001401") and sent(lock)[1] == "57001405"


# --- Lock Pro ------------------------------------------------------------------


def test_pro_status_extras() -> None:
    data = bytes(
        [
            0b1_0000_000,  # calibrated, LOCKED
            0b01_0_1_00_10,  # door source 1, door open, power supply mode 2
            0b1_1010000,  # charging, 80 %
            0b0000_1_111,  # rotation 1; low bits do not exist on Pro
            0b10_000011,  # latch 2, lock type 3
            0b11_1_1_1_1_1_0,  # alarms + low temp, lack of power, magnet, packs
            45,  # knob 90 deg
        ]
    )
    d = LockPro.parse_status(data)
    assert d["power_supply_mode"] == 2 and d["battery_charging"]
    assert d["low_temperature_alarm"] and d["power_alarm"] and d["magnetic_position_alarm"]
    assert d["left_pack_alarm"] and d["right_pack_alarm"]
    assert d["knob_angle"] == 90 and d["lock_type"] == 3 and d["latch_state"] == 2
    for key in ("half_lock_enabled", "night_mode_active", "battery_status", "on_backup_battery"):
        assert key not in d


def test_pro_settings_read() -> None:
    ok = b"\x01"
    lock = _lock(
        [
            b"\x01\xcd\x00\x02\x00\x40",  # 0401: LED, sound, button double toggle (bytes 3/5 ignored)
            b"\x01\x9e\x00",  # auto-lock on, 30 s
            ok + b"\x00\x00",
            ok + b"\x00",
            ok + b"\x00\x00",
            ok + b"\x00\x00",
            b"\x01\xd5\x3c",  # left inserted 85 %, right not inserted 60 %
        ],
        LockPro,
    )
    s = run(lock.update_settings())
    assert s["led_enabled"] and s["sound_enabled"] and s["button_action"] == "unlock"
    assert "motor_speed" not in s and "half_lock_enabled" not in s
    assert s["auto_lock_enabled"] and s["auto_lock_delay"] == 30
    assert s["left_pack_inserted"] and s["left_pack_battery"] == 85
    assert not s["right_pack_inserted"] and s["right_pack_battery"] == 60
    assert "570f4f040f" not in sent(lock) and "570f4f0700" not in sent(lock)


def test_pro_writes_have_no_speed_byte_and_lock2_only_rejected() -> None:
    lock = _lock([b"\x01"] * 4, LockPro)

    async def writes() -> None:
        await lock.set_led(True)
        await lock.set_button(enabled=False)
        await lock.set_timer("auto_lock", enabled=True, delay=10)
        await lock.calibration_command("test_lock")
        with pytest.raises(OperationError):
            await lock.calibration_command("auto_record_unlocked")

    run(writes())
    # Lock 2 settings do not exist on the Lock Pro class at all
    assert not hasattr(lock, "set_motor_speed") and not hasattr(lock, "set_night_mode_enabled")
    assert sent(lock) == [
        "570f4e0401008080",
        "570f4e0401000800",
        "570f4e0402008a00",
        "570f4e03030000",
    ]


def test_pro_adv_extras() -> None:
    mfr = bytes(7) + bytes([0b1_0000_011, 0, 0x80, 0, 0b0001_1000])
    d = parse_modern(None, mfr)
    assert d["battery_charging"] and d["action_source"] == 3
    assert d["power_alarm"] and d["magnetic_position_alarm"]


# --- Lock Ultra Max -------------------------------------------------------------


def test_ultra_max_reads_extra_settings() -> None:
    # 11 Lock 2 reads rejected (status 0x05) + volume, language, weather
    lock = _lock([b"\x05"] * 11 + [b"\x01\x03\x02", b"\x01\x02", b"\x01\x03"], LockUltraMax)
    assert run(lock.update_settings()) == {
        "voice_volume": 3,
        "beep_volume": 2,
        "voice_language": "english",
        "weather_announcement": "off",
    }


def test_ultra_max_writes_and_ultra_rejects() -> None:
    lock = _lock([b"\x01"] * 4, LockUltraMax)

    async def writes() -> None:
        await lock.set_volume("beep_volume", 4)
        await lock.set_volume("voice_volume", 0)
        await lock.set_voice_language("german")
        await lock.set_weather_announcement("scheduled")

    run(writes())
    assert sent(lock) == [
        "570f4e0414010401",
        "570f4e0414010002",
        "570f4e04140201",
        "570f4e04150202",
    ]
    assert not hasattr(LockUltra, "set_volume")


# ============================================================================
# keypads
# ============================================================================


def test_adv_flags() -> None:
    # mfr: MAC, counter 7, charging, penalty+tamper, passcode locked out
    mfr = MAC + bytes([7, 0x80, 0x03, 0x10, 0, 0, 0x20])
    d = parse_keypad(b"k\x00\x55", mfr)
    assert d["battery"] == 0x55 and d["event_counter"] == 7
    assert d["battery_charging"] and d["lockout"] and d["tamper_alarm"]
    assert d["passcode_locked_out"] and not d["nfc_locked_out"]
    assert not d["duress_alarm"]


def test_model_bytes() -> None:
    def adv(model: bytes):
        ad = AdvertisementData(
            local_name=None,
            manufacturer_data={2409: MAC + bytes(7)},
            service_data={"0000fd3d-0000-1000-8000-00805f9b34fb": model + b"\x00\x50"},
            service_uuids=[],
            tx_power=None,
            rssi=-60,
            platform_data=(),
        )
        return parse(BLE, ad)

    assert adv(b"k").model is Model.KEYPAD
    assert adv(b"y").model is Model.KEYPAD_TOUCH


def test_packetize_and_weekdays() -> None:
    assert packets("570f520202", bytes(range(13))) == [
        "570f52020220" + bytes(range(11)).hex(),
        "570f52020221" + "0b0c",
    ]
    assert weekday_mask([0, 6]) == 0b1000001  # Monday + Sunday


def _keypad(replies, cls=Keypad):
    return make(cls, replies, {"battery": 80})


def test_sync_time_tolerates_time_zone_rejection() -> None:
    # A real Keypad Touch answers 05 to the time zone frame; UTC still counts.
    kp = _keypad([b"\x01", b"\x05"], KeypadTouch)
    run(kp.sync_time(now=0x01020304, utc_offset=3600))
    assert sent(kp) == ["570005010000000001020304", "570005020d00"]


def test_add_passcode_permanent() -> None:
    kp = _keypad([b"\x01\x00\x07", b"\x01"])
    assert run(kp.add_passcode("123456", start=1000)) == 7
    cmds = sent(kp)
    assert cmds[0] == "570f52020210" + "ff0006" + "010203040506"
    assert cmds[1] == f"570f52020307{1000:08x}{NO_END:08x}"


def test_add_passcode_time_limited_12_digits() -> None:
    kp = _keypad([b"\x01", b"\x01\x00\x03", b"\x01"])
    run(kp.add_passcode("123456789012", "time_limited", 100, 200))
    cmds = sent(kp)
    # 3 + 12 = 15 bytes -> two packets
    assert cmds[0].startswith("570f52020220ff010c") and cmds[1].startswith("570f52020221")
    assert cmds[2] == f"570f52020303{100:08x}{200:08x}"


def test_periodic_passcode() -> None:
    kp = _keypad([b"\x01", b"\x01\x00\x09"])
    idx = run(kp.add_periodic_passcode("654321", [0, 1, 2, 3, 4], 22 * 60, 6 * 60,
                                       start=10, end=20))
    assert idx == 9
    payload = bytes.fromhex("".join(c[12:] for c in sent(kp)))
    assert payload == (
        bytes([0, 4, 6, 6, 5, 4, 3, 2, 1])
        + (10).to_bytes(4, "big")
        + (20).to_bytes(4, "big")
        + bytes([0b0011111, 22, 0])
        + (480).to_bytes(2, "big")  # 22:00 -> 06:00 wraps midnight
    )


def test_settings_and_actions() -> None:
    kp = _keypad([b"\x01"] * 9)

    async def actions() -> None:
        await kp.set_keypad_enabled(False)
        await kp.set_tamper_alarm(True)
        await kp.clear_tamper_alarm()
        await kp.set_backlight_and_sound(mode="on", sound=False)
        await kp.set_lock_button("timed", 30)
        await kp.cancel_lockout("nfc")
        await kp.cancel_lockout("fingerprint")
        await kp.cancel_duress_alarm()
        await kp.delete_passcode(5)

    run(actions())
    assert sent(kp) == [
        "570f52010202",
        "570f52010302",
        "570f52010303",
        "570f520104030501",
        "570f520101" + "03" + "001e",
        "570f52010502",
        "570f52010504",  # the app lifts a fingerprint lockout with bit 4, not 3
        "570f52010601",
        "570f52020505",
    ]
    assert kp.data["keypad_enabled"] is False
    assert kp.data["backlight_mode"] == "on"


def test_passcode_and_card_slot_checks() -> None:
    """570f530201 idx 00: [3] != 0 = exists; 570f530301 idx: status 1 yes / 2 no."""
    kp = _keypad([b"\x01\x00\x00\x01", b"\x01\x00\x00\x00", b"\x02", b"\x01", b"\x02"])

    async def checks():
        return [await kp.passcode_exists(3), await kp.passcode_exists(4),
                await kp.passcode_exists(5), await kp.nfc_exists(1), await kp.nfc_exists(2)]

    assert run(checks()) == [True, False, False, True, False]
    assert sent(kp) == ["570f53020103" + "00", "570f5302010400", "570f5302010500",
                        "570f53030101", "570f53030102"]


def test_basic_info() -> None:
    raw = bytes([1, 90, 12, 1, 0, 3, 0, 20, 1, 2, 2, 1, 2, 0, 0x02])
    info = KeypadBase.parse_basic_info(raw)
    assert info["battery"] == 90 and info["firmware"] == 1.2
    assert info["lock_button_mode"] == "timed" and info["lock_button_time"] == 20
    assert info["keypad_enabled"] and info["tamper_alarm_enabled"]
    assert info["backlight_mode"] == "auto" and info["sound_enabled"]
    assert info["battery_charging"]


def test_nfc_flow() -> None:
    kp = _keypad([b"\x01\x04", b"\x01\x00\x01", b"\x01", b"\x01"])

    async def flow():
        idx = await kp.nfc_start_enroll("time_limited")
        status = await kp.nfc_enroll_status()
        await kp.nfc_set_validity(idx, 1, 2)
        await kp.nfc_confirm(idx)
        return idx, status

    assert run(flow()) == (4, "success")
    assert sent(kp) == [
        "570f5203010102" + "01",
        "570f530106",
        "570f52030304" + "00000001" + "00000002",
        "570f52030704",
    ]


def test_log() -> None:
    def rec(ts, src, act, value):
        return bytes([1, 5, 0]) + ts.to_bytes(4, "big") + bytes([0, src, act, value])

    newest = rec(2000, 1, 0, 7)
    older = rec(1990, 5, 2, 0)
    end = bytes([1]) + bytes(10)
    r = parse_keypad_record(newest)
    assert r["type"] == "unlocked" and r["source"] == "passcode" and r["credential_id"] == 7
    assert parse_keypad_record(older)["type"] == "tamper"
    assert parse_keypad_record(rec(1, 2, 2, 255))["unknown_credential"]

    kp = _keypad([b"\x01", newest, older, end])
    records = run(kp.get_log_records())
    assert [x["type"] for x in records] == ["unlocked", "tamper"]
    assert sent(kp)[0].startswith("57001401") and sent(kp)[1] == "57001403"


# --- Keypad Vision / Vision Pro (docs/keypad-vision.md) -----------------------------


def test_vision_advertisement() -> None:
    svc = bytes.fromhex("00005a01110378")  # battery 90 in svc[2], product 11 03 78
    # counter 9, charging + 90 %, lockout + high temperature, fingerprint locked out,
    # doorbell pressed (counter 3), PIR level 2
    mfr = MAC + bytes([9, 0xDA, 0x41, 0x40, 0, 0, 0x0B, 0x02])
    d = parse_keypad_vision(svc, mfr)
    assert d["event_counter"] == 9 and d["battery"] == 90 and d["battery_charging"]
    assert d["lockout"] and d["fingerprint_locked_out"] and not d["passcode_locked_out"]
    assert d["high_temperature"] and not d["low_temperature"]
    assert d["doorbell"] and d["doorbell_seq"] == 3 and d["pir_triggered_level"] == 2
    pro = parse_keypad_vision_pro(svc[:4] + bytes.fromhex("115198"), mfr[:13] + b"\x0e")
    assert pro["radar_triggered_level"] == 2 and pro["radar_triggered_distance"] == 3
    assert "pir_triggered_level" not in pro


def test_vision_basic_info_has_no_register_04() -> None:
    # battery 80, fw 28, hw 25, fingerprint, lock button timed 20 s, enabled, tamper on,
    # backlight auto / 3 / sound (hidden by the app), penalty 0, charging, wakes too often
    raw = bytes([1, 80, 28, 25, 1, 3, 0, 20, 1, 2, 2, 3, 2, 0, 0x02, 1])
    info = KeypadVision.parse_basic_info(raw)
    assert info["hardware_revision"] == 25 and info["firmware"] == 2.8
    assert info["lock_button_mode"] == "timed" and info["tamper_alarm_enabled"]
    assert info["battery_charging"] and info["frequent_wakeups"]
    assert not {"backlight_mode", "backlight_level", "sound_enabled"} & set(info)
    # the app takes charging from bits 1-2 on every model; bit 3 alone is a charge type
    assert not KeypadVisionPro.parse_basic_info(raw[:14] + b"\x08\x00")["battery_charging"]


def test_vision_history_face_palm_expired() -> None:
    def rec(src, act, value):
        return bytes([1, 0, 0]) + (1797074400).to_bytes(4, "big") + bytes([3, src, act, value])

    face = parse_keypad_record(rec(6, 0, 2))
    assert face["source"] == "face" and face["type"] == "unlocked" and face["credential_id"] == 2
    palm = parse_keypad_record(rec(8, 3, 1))
    assert palm["source"] == "palm_vein" and palm["type"] == "expired_credential"
    wrong = parse_keypad_record(rec(3, 2, 255))
    assert wrong["type"] == "verification_failed" and wrong["unknown_credential"]
    bell = parse_keypad_record(rec(7, 0, 0))
    assert bell["source"] == "doorbell" and bell["type"] == "doorbell"


@pytest.mark.parametrize(("hardware", "codes"), [
    (24, {1: "english", 2: "japanese", 4: "german", 6: "italian"}),
    (25, {1: "chinese", 2: "english", 4: "german", 6: "italian"}),
])
def test_vision_voice_language(hardware: int, codes: dict[int, str]) -> None:
    for code, language in codes.items():
        kp = make(KeypadVision, [bytes([1, code])], {"hardware_revision": hardware})
        run(kp._read_register("0d"))
        assert sent(kp) == ["570f53010d"]
        assert kp._decode("0d", bytes([1, code])) == {"voice_language": language}
    # the Pro has no revision-25 table
    pro = make(KeypadVisionPro, [], {"hardware_revision": 25})
    assert pro._decode("0d", b"\x01\x01") == {"voice_language": "english"}


@pytest.mark.parametrize(("firmware", "reply", "expected"), [
    (1.7, b"\x01\x03", {"voice_volume": "medium"}),
    (1.8, b"\x01\x03\x01", {"voice_volume": "medium", "signal_tone_volume": "mute"}),
])
def test_vision_volume_by_firmware(firmware: float, reply: bytes, expected: dict) -> None:
    kp = make(KeypadVision, [reply, b"\x01", reply], {"firmware": firmware})
    assert run(kp._read_register("0c")) == expected
    run(kp.set_volume("voice_volume", "medium"))
    assert sent(kp)[1] == ("570f52010c03" if firmware < 1.8 else "570f52010c0302")


# ============================================================================
# thermo-hygrometers
# ============================================================================


@pytest.mark.parametrize(
    ("temp", "hum", "payload"),
    [
        (0.0, 0, "000000"),
        (0.5, 2, "808205"),  # +0.5 °C, +2 %
        (-0.5, -2, "000205"),  # -0.5 °C, -2 %
        (-1.3, 0, "010003"),
        (2.0, -10, "820a00"),
        (1.96, 1, "828100"),  # rounds to +2.0, no 0x0a nibble
        (-0.04, 0, "000000"),  # rounds to 0
    ],
)
def test_encode_matches_app(temp: float, hum: int, payload: str) -> None:
    assert encode_calibration(temp, hum).hex() == payload


@pytest.mark.parametrize(
    ("temp", "hum"), [(0.0, 0), (0.5, 2), (-0.5, -2), (-12.7, 33), (19.9, -50)]
)
def test_roundtrip(temp: float, hum: int) -> None:
    assert decode_calibration(encode_calibration(temp, hum)) == Calibration(temp, hum)


def _thermo(replies):
    return make(IndoorOutdoorThermoHygrometer, replies, encrypted=False)


def test_get_and_set_commands() -> None:
    dev = _thermo([bytes.fromhex("01"), bytes.fromhex("01808205")])
    assert run(dev.set_calibration(0.5, 2)) == Calibration(0.5, 2)
    assert sent(dev) == ["570f36808205", "570f37"]


def test_rejects_out_of_range_and_errors() -> None:
    with pytest.raises(ValueError):  # checked before anything is sent
        run(_thermo([]).set_calibration(25, 0))
    with pytest.raises(OperationError):
        run(_thermo([bytes.fromhex("05")]).get_calibration())


# real advertisements of two sensors (HA diagnostics; MAC bytes 0-3 anonymised)
ADV_442E = (b"\xaa\xbb\xcc\xddD.4\x0e\t\x915\x00", b"w\xc0\xe4")
ADV_0954 = (b"\xaa\xbb\xcc\xdd\tTo\n\t\x86X\x00", None)


def test_io_sensor_real_adverts() -> None:
    # comfort, battery code and alarm bits are dropped on purpose (dropped.py)
    mfr, svc = ADV_442E
    d = parse_climate(svc, mfr)
    assert d["temperature"] == 17.9 and d["humidity"] == 53 and d["battery"] == 100
    mfr, svc = ADV_0954
    d = parse_climate(svc, mfr)
    assert d["temperature"] == 6.9 and d["humidity"] == 88


def test_io_sensor_alarm_bits() -> None:
    mfr = bytearray(ADV_442E[0])
    d = parse_indoor_outdoor(ADV_442E[1], bytes(mfr))
    assert (d["temperature_alert"], d["humidity_alert"], d["battery_low"]) == ("none", "none", False)
    assert d["encrypted"] is False
    mfr[7] = 0b11_10_00_00  # dew point + VPD alarm, comfort 0, battery low
    mfr[8] = (mfr[8] & 0x0F) | 0b10_01_0000  # temperature + humidity alarm
    mfr[11] = 0b01  # absolute humidity alarm
    d = parse_indoor_outdoor(b"w\xe0\xe4", bytes(mfr))
    assert d["temperature"] == 17.9 and d["humidity"] == 53  # not disturbed by the alarms
    assert (d["temperature_alert"], d["humidity_alert"], d["battery_low"]) == ("high", "low", True)
    assert d["encrypted"] is True


def test_meter_alarms_are_in_the_service_data() -> None:
    """Service data 3: bits 7 / 6 temperature high / low, bits 5 / 4 humidity high / low."""
    d = Meter.parse(bytes.fromhex("54 00 64 95 94 2d"), None)
    assert (d["temperature_alert"], d["humidity_alert"]) == ("high", "low")
    assert d["temperature"] == 20.5 and d["battery"] == 100
    mfr = MAC + bytes.fromhex("01 00 05 94 2d")
    assert "temperature_alert" not in Meter.parse(None, mfr)  # passive scan: not known


def test_meter_pro_passive_scan() -> None:
    """Battery (when the service data is missing), alarms and CO2 state."""
    mfr = MAC + bytes.fromhex("01 5a 45 94 2d 00 00 04 d2 c0")
    d = MeterProCO2.parse(None, mfr)
    assert d["battery"] == 90 and d["temperature"] == 20.5 and d["co2"] == 1234
    assert (d["temperature_alert"], d["humidity_alert"]) == ("low", "none")
    assert d["co2_alarm"] is True and d["co2_level"] == 2
    assert MeterPro.parse(b"4\x00\x64", mfr)["battery"] == 100  # the service data first


def test_meter_pro_calibration_has_its_own_frames() -> None:
    dev = make(MeterPro, [bytes.fromhex("01"), bytes.fromhex("01808205")], encrypted=False)
    assert run(dev.set_calibration(0.5, 2)) == Calibration(0.5, 2)
    assert sent(dev) == ["570f6803808205", "570f6903"]


# 570f690701: [15..16] interval, [17] date, [18] button, [19] battery icon
METER_DISPLAY = "01 11 50" + "00" * 12 + "0258 01 01 01"


def _meter_replies(firmware: int, **more: str):
    """Answers of a Meter Pro by frame; what is not listed is refused."""
    replies = {"5702": f"01 5a {firmware:02x}", "570f690506": "01 00 000e10",
               "570f6901": "01e402942380 07e90c1e083701", "570f690701": METER_DISPLAY,
               "570f690204": "01 03 02"} | more
    return lambda cmd: bytes.fromhex(replies.get(cmd.hex(), "05"))


def test_meter_pro_settings() -> None:
    dev = make(MeterPro, _meter_replies(16), encrypted=False)
    run(dev.read_settings())
    assert dev.data == {
        "battery": 90, "firmware": 1.6, "display_time_offset": 3600, "time_format": "12h",
        "update_interval": "600", "date_format": "dd_mm", "button_changes_unit": False,
        "battery_icon": True, "alarm_volume": "medium"}
    # older firmware: no date format and battery icon; everything refused: nothing known
    dev = make(MeterPro, _meter_replies(14), encrypted=False)
    run(dev.read_settings())
    assert "date_format" not in dev.data and "battery_icon" not in dev.data
    dev = make(MeterPro, lambda _cmd: b"\x05", {"update_interval": "300"}, encrypted=False)
    run(dev.read_settings())
    assert dev.data == {"update_interval": "300"}


@pytest.mark.parametrize("method, value, frame, key", [
    ("set_update_interval", "1800", "570f680701050708", "update_interval"),
    ("set_date_format", "mm_dd", "570f6807010700", "date_format"),
    ("set_button_changes_unit", True, "570f6807010600", "button_changes_unit"),
    ("set_button_changes_unit", False, "570f6807010601", "button_changes_unit"),
    ("set_battery_icon", True, "570f6807010801", "battery_icon"),
    ("set_alarm_volume", "off", "570f680204ff00", "alarm_volume"),
    ("set_alarm_volume", "high", "570f6802040402", "alarm_volume"),
])
def test_meter_pro_setting_frames(method: str, value: Any, frame: str, key: str) -> None:
    dev = make(MeterPro, [b"\x01"], encrypted=False)
    run(getattr(dev, method)(value))
    assert sent(dev) == [frame] and dev.data[key] == value


def test_meter_pro_co2_settings() -> None:
    co2 = {"570f69020302": "01 03e8 0578", "570f690b03": "01 003c", "570f690b04": "01 0708",
           "570f690704": "01 00 01"}
    dev = make(MeterProCO2, _meter_replies(17, **co2), encrypted=False)
    run(dev.read_settings())
    assert {k: dev.data[k] for k in (
        "co2_good_limit", "co2_moderate_limit", "co2_interval_mains", "co2_interval_battery",
        "button_changes_unit", "button_changes_source")} == {
        "co2_good_limit": 1000, "co2_moderate_limit": 1400, "co2_interval_mains": 60,
        "co2_interval_battery": "1800", "button_changes_unit": True,
        "button_changes_source": True}
    dev._exchange = AsyncMock(return_value=b"\x01")
    run(dev.set_co2_limits(good=900))
    run(dev.set_co2_limits(moderate=2000))
    run(dev.set_co2_interval_mains(30))
    run(dev.set_co2_interval_battery("300"))
    run(dev.set_button_changes_unit(False))
    run(dev.set_button_changes_source(False))
    frames = ["570f6802030203840578", "570f68020302038407d0", "570f68070b01001e",
              "570f68070b06012c", "570f680701060101", "570f680701060100"]
    assert sent(dev) == frames
    for bad in ({"good": 2000}, {"moderate": 900}, {"good": 300}):
        with pytest.raises(ValueError):
            run(dev.set_co2_limits(**bad))
    assert sent(dev) == frames
    # before firmware 17 the button is the Meter Pro's
    dev = make(MeterProCO2, _meter_replies(15, **co2), encrypted=False)
    run(dev.read_settings())
    assert "button_changes_source" not in dev.data and "co2_interval_mains" not in dev.data
    dev._exchange = AsyncMock(return_value=b"\x01")
    run(dev.set_button_changes_unit(True))
    assert sent(dev) == ["570f6807010600"]


# motion byte e6: bit 7, both calibration bits, test mode, medium distance
CLIMATE_PANEL_SETTINGS = bytes.fromhex("01 5a 0a 00 e6 00 00 01 00 00 00 00 00")


def test_climate_panel_settings() -> None:
    replies = [CLIMATE_PANEL_SETTINGS, bytes.fromhex("01 04 02")]
    dev = make(ClimatePanel, replies)
    run(dev.read_settings())
    assert sent(dev) == ["5702", "570f750204"]
    assert dev.data == {"battery": 90, "firmware": 1.0, "detection_distance": "medium",
                        "sound_enabled": True, "backlight": False, "alarm_volume": "high"}
    dev = make(ClimatePanel, [b"\x01", b"\x01", CLIMATE_PANEL_SETTINGS, b"\x01", b"\x01"])
    run(dev.set_sound(False))
    run(dev.set_backlight(True))
    # neither the test mode nor a calibration is started, the other bits are kept
    run(dev.set_detection_distance("short"))
    run(dev.set_alarm_volume("low"))
    assert sent(dev) == ["5703ffffff00ffff", "5703ffffffffff01", "5702", "570388ffffffffff",
                         "570f7401040202"]
    dev = make(ClimatePanel, [b"\x01", bytes.fromhex("01808205")])
    assert run(dev.set_calibration(0.5, 2)) == Calibration(0.5, 2)
    assert sent(dev) == ["570f7402808205", "570f7503"]


def test_climate_panel_without_key_sends_nothing() -> None:
    dev = ClimatePanel(BLE)
    dev.data = parse_climate_panel(None, MAC + bytes.fromhex("01 5a 95 94 2d 00 00 22 41 80"))
    before = dict(dev.data)
    assert dev.key_missing
    run(dev.read_settings())
    assert dev.data == before
    with pytest.raises(OperationError) as err:
        run(dev.set_backlight(True))
    assert err.value.key == "encryption_key_needed"


def test_climate_panel_alarms_and_press_type() -> None:
    d = parse_climate_panel(None, MAC + bytes.fromhex("01 5a 95 94 2d 00 00 22 41 80"))
    assert (d["temperature_alert"], d["humidity_alert"]) == ("high", "low")
    assert d["temperature"] == 20.5
    assert press_type(d["on_keystate"]) == "single" and press_type(d["off_keystate"]) == "double"
    assert press_type(0x61) == "long" and press_type(0) is None


# ============================================================================
# Humidifier
# ============================================================================

# on, sound, delayed action; level 128, light 100, limits 60 / 40 / 30 / 10,
# 45 %, 10 bits 415 -> 21.5 °C
HUMIDIFIER_STATUS = "01 81 01 0d 02 80 64 bc 28 1e 0a 2d 06 7c 01 01"


def _humidifier(replies, data=None):
    device = make(Humidifier, replies, data, encrypted=False)
    del device.update  # the status read itself is under test
    return device


def test_humidifier_first_adv() -> None:
    assert parse_humidifier(bytes.fromhex("65 80 00 01 22"), None) == {
        "isOn": True, "level": 34, "tank_empty": True}
    assert parse_humidifier(bytes.fromhex("65 01 00 00 22"), None)["isOn"] is False  # only bit 7


def test_humidifier_status() -> None:
    now = 1_800_000_000
    dev = _humidifier([bytes.fromhex(HUMIDIFIER_STATUS),
                       bytes.fromhex(f"01 03 01 {now + 61:08x} 01 02")])
    with patch.object(time, "time", return_value=now):
        run(dev.update())
    assert sent(dev) == ["570f448101", "570f4403"]
    assert dev.data == {
        "isOn": True, "child_lock": False, "sound": True, "level": 128, "light": True,
        "auto_target": 60, "humidity": 45, "temperature": 21.5, "off_timer": 2}
    assert dev.is_auto()
    # another delayed action (a level) is no off timer; none set: 0 without a second read
    dev = _humidifier([bytes.fromhex(HUMIDIFIER_STATUS),
                       bytes.fromhex(f"01 03 01 {now:08x} 02 01 22 37 28 1e 0a")])
    run(dev.update())
    assert dev.data["off_timer"] == 0
    dev = _humidifier([bytes.fromhex(HUMIDIFIER_STATUS.replace("0d", "05", 1))])
    run(dev.update())
    assert dev.data["off_timer"] == 0 and sent(dev) == ["570f448101"]


def test_humidifier_writes_keep_the_limits() -> None:
    dev = _humidifier([bytes.fromhex(HUMIDIFIER_STATUS.replace("0d", "05", 1))] + [b"\x01"] * 5)
    run(dev.update())
    run(dev.set_auto_target(70))
    run(dev.set_level(34))
    run(dev.set_light(False))
    run(dev.set_sound(True))
    assert sent(dev)[1:] == ["570f4381010180" + "46281e0a", "570f4381010122" + "46281e0a",
                             "570f43040100", "570f43050164"]
    assert dev.data["auto_target"] == 70 and dev.data["light"] is False
    for value in (39, 101):
        with pytest.raises(ValueError):
            run(dev.set_auto_target(value))


def test_humidifier_refused_target_keeps_the_limits() -> None:
    dev = _humidifier([bytes.fromhex(HUMIDIFIER_STATUS.replace("0d", "05", 1)), b"\x05", b"\x01"])
    run(dev.update())
    with pytest.raises(OperationError):
        run(dev.set_auto_target(70))
    run(dev.set_level(34))
    assert sent(dev)[-1] == "570f4381010122" + "3c281e0a" and dev.data["auto_target"] == 60


@pytest.mark.parametrize(("offset", "zone"), [
    (3600, ("0d", "00")), (0, ("0c", "00")), (19800, ("11", "1e")), (-12600, ("08", "1e")),
])
def test_humidifier_off_timer(offset: int, zone: tuple[str, str]) -> None:
    now = 1_800_000_000
    dev = _humidifier([b"\x01"] * 3)
    with patch.object(time, "time", return_value=now):
        run(dev.set_off_timer(30, offset))
    assert dev.data["off_timer"] == 30
    run(dev.set_off_timer(0))
    assert sent(dev) == [f"57000503{zone[0]}{now:016x}{zone[1]}",
                         f"570f430301{now + 1800:08x}0102", "570f43030100000000"]
    assert dev.data["off_timer"] == 0
    with pytest.raises(ValueError):
        run(dev.set_off_timer(1440))


# ============================================================================
# Plug Mini EU
# ============================================================================


def _plug(replies):
    return make(PlugMiniEU, replies, {"isOn": False, "power": 5.0, "sequence_number": 1})


def test_read_settings() -> None:
    plug = _plug([b"\x01\x01", b"\x01\x02\xff"])
    run(plug.read_settings())
    assert plug.data["led_enabled"] is True and plug.data["power_on_state"] == "last_state"
    assert sent(plug) == ["570f7102", "570f7110"]


def test_write_settings() -> None:
    plug = _plug([b"\x01", b"\x01", b"\x01"])

    async def writes() -> None:
        await plug.set_led(False)
        await plug.set_led(True)
        await plug.set_power_on_state("off")

    run(writes())
    assert sent(plug) == ["570f700202", "570f700201", "570f701001ff"]
    assert plug.data["power_on_state"] == "off"


def test_settings_survive_next_advertisement() -> None:
    from custom_components.ha_switchbot_ble.sbble import Advertisement

    plug = _plug([b"\x01\x00", b"\x01\x00\xff"])  # 0 = on after a power cut
    run(plug.read_settings())
    plug.update_from_advertisement(Advertisement(
        BLE.address, Model.PLUG_MINI_EU, "Plug Mini (EU)",
        {"isOn": True, "power": 5.0, "sequence_number": 1}, -60, True, BLE,
    ))
    assert plug.data["isOn"] is True
    assert plug.data["led_enabled"] is False and plug.data["power_on_state"] == "on"


# ============================================================================
# appliances
# ============================================================================


def _dev(cls, replies, data=None, encrypted=True):
    return make(cls, replies, {"sequence_number": 1, **(data or {})}, encrypted=encrypted)


def test_purifier_adv_faults() -> None:
    d = bytes([7, 0x81, 0x00, 50, 0x02, 0x00, 0x10, 0x09])
    data = parse_purifier(None, MAC + d)
    assert data["filter_door_open"] is True
    assert data["fan_fault"] is True
    assert data["voc_sensor_fault"] is False and data["pm25_sensor_fault"] is False


def test_purifier_settings() -> None:
    dev = _dev(AirPurifierUS,
               [b"\x01\x01", b"\x01\x80\x02\x58", b"\x01", b"\x01", b"\x01", b"\x01"])

    async def settings_and_writes():
        settings = await dev.get_extra_settings()
        await dev.set_off_timer(30)
        await dev.set_off_timer(0)
        await dev.set_beep(False)
        await dev.set_indicator_mode("auto")
        return settings

    assert run(settings_and_writes()) == {
        "beep_enabled": True, "off_timer_remaining": 600, "off_timer": 10,
    }
    assert sent(dev) == [
        "570f4d06",
        "570f4d04",
        "570f4c04800708",
        "570f4c04000000",
        "570f4c0600",
        "570f4c0702",
    ]
    assert dev.data["off_timer"] == 0
    assert dev.data["indicator_mode"] == "auto"
    assert dev.data["beep_enabled"] is False


def test_purifier_settings_unsupported_read() -> None:
    dev = _dev(AirPurifierUS, [b"\x07", b"\x07"])
    assert run(dev.get_extra_settings()) == {}


def test_circulator_fan_charging() -> None:
    data = parse_circulator_fan(None, MAC + bytes([3, 0x80, 0x80 | 55, 40]))
    assert data["battery_charging"] is True and data["battery"] == 55


def test_circulator_fan_night_light() -> None:
    dev = _dev(CirculatorFan, [b"\x01"], encrypted=False)
    run(dev.set_night_light(3))  # OFF -> 0x00
    assert sent(dev) == ["570f41050200ffff"]


def test_fan_pro_oscillation_matches_app() -> None:
    dev = _dev(CirculatorFanPro, [b"\x01"] * 4)

    async def moves() -> None:
        await dev.set_oscillation(True)
        await dev.set_oscillation(False)
        await dev.set_horizontal_oscillation(True)
        await dev.set_vertical_oscillation(False)

    run(moves())
    assert sent(dev) == [
        "570f4102010101",
        "570f4102010202",
        "570f41020101ff",
        "570f410201ff02",
    ]


def test_fan_pro_status_and_settings() -> None:
    # off_delay_active, schedule_count and ionizer are dropped on purpose (dropped.py)
    status = bytes([0x01, 0xC9, 0x80 | 77, 0x91, 60, 0, 30, 0, 0x01, 50])
    parsed = parse_pro_status(status)
    assert parsed["indicator_light"] and parsed["child_lock"]
    assert parsed["battery_charging"] and parsed["battery"] == 77
    assert parsed["horizontal_recenter"] and not parsed["vertical_recenter"]
    assert parsed["horizontal_swing_angle"] == 60 and parsed["vertical_swing_angle"] == 30

    dev = _dev(CirculatorFanPro, [b"\x01\x01", b"\x01", b"\x01", b"\x01", b"\x01"])

    async def settings_and_writes():
        settings = await dev.get_extra_settings()
        await dev.set_beep(False)
        await dev.set_child_lock(True)
        await dev.set_indicator_light(False)
        await dev.set_power_off_recenter(horizontal=False)
        return settings

    assert run(settings_and_writes()) == {"beep_enabled": True}
    assert sent(dev) == [
        "570f9705",
        "570f960500ff",
        "570f960601",
        "570f960a0100ffff",
        "570f41020502ff",
    ]
    assert dev.data["horizontal_recenter"] is False
    assert "vertical_recenter" not in dev.data


def _humi_mfr(mode: int = 0x81, water: int = 0x02) -> bytes:
    return MAC + bytes(
        [
            9,  # sequence
            mode,
            0x20 | 0x10 | 0x04,  # child lock, DND, tank removed
            0x80 | 45,  # meter bound, 45 %
            0x80 | 21,  # +21
            0x50 | water,  # .5, water level
            0x00, 0x30,  # 48 h since cleaning
            0x01, 0x00,  # 256 h since replacement
            55,  # target
        ]
    )


def test_humidifier_adv() -> None:
    data = parse_evaporative_humidifier(None, _humi_mfr())
    assert data["sequence_number"] == 9 and "seq_number" not in data
    assert data["mode"] is HumidifierMode.HIGH
    assert data["temperature"] == 21.5 and data["humidity"] == 45
    assert data["water_level"] == "medium"
    assert data["child_lock"] and data["tank_removed"] and data["dnd_active"]
    assert data["filter_hours_since_clean"] == 48
    assert data["filter_hours_since_replace"] == 256


def test_humidifier_unknown_values_do_not_raise() -> None:
    data = parse_evaporative_humidifier(None, _humi_mfr(mode=0x8C, water=0x09))
    assert data["mode"] is None and data["water_level"] is None



def test_humidifier_settings() -> None:
    dev = _dev(
        EvaporativeHumidifier,
        [
            b"\x01\x01\x46",
            b"\x01\x03\x01",
            b"\x01\x00",
            b"\x01\x01\x16\x00\x05\x1e",
            b"\x01\x02\x00\x00\x00",
            b"\x01", b"\x01", b"\x01", b"\x01", b"\x01",
        ],
    )

    async def settings_and_writes():
        settings = await dev.get_extra_settings()
        await dev.set_over_humidify_protection(threshold=65)
        await dev.set_prompt_sound(False)
        await dev.set_alarm_sound(True)
        await dev.set_dnd(start_utc="21:30")
        await dev.set_dnd(enabled=False)
        return settings

    assert run(settings_and_writes()) == {
        "over_humidify_protection": True,
        "over_humidify_threshold": 70,
        "prompt_sound": True,
        "indicator_light": None,
        "indicator_in_sleep": True,
        "alarm_sound": False,
        "dnd_enabled": True,
        "dnd_start_utc": "22:00",
        "dnd_end_utc": "05:30",
        "auto_dry": False,
    }
    assert sent(dev) == [
        "570f4402",
        "570f4409",
        "570f440d",
        "570f440e",
        "570f440c",
        "570f43030141",
        "570f430800",
        "570f430b01",
        "570f430e01151e051e",
        "570f430e00151e051e",
    ]


def test_humidifier_light_drying_and_filter() -> None:
    # the light and its Sleep-mode bit share a byte: read before each write
    dev = _dev(EvaporativeHumidifier, [b"\x01\x0a\x01", b"\x01", b"\x01\x09\x01", b"\x01"])
    run(dev.set_indicator(light="soft"))
    run(dev.set_indicator(in_sleep=True))
    assert sent(dev) == ["570f4409", "570f430709", "570f4409", "570f430701"]
    assert dev.data["indicator_light"] == "soft" and dev.data["indicator_in_sleep"] is True
    dev = _dev(EvaporativeHumidifier, [b"\x01"] * 3)
    dev.data = {"filter_hours_since_clean": 241}
    run(dev.set_auto_dry(True))
    run(dev.set_auto_dry(False))
    run(dev.reset_filter_usage())
    assert sent(dev) == ["570f430a01", "570f430a02", "570f430902"]
    assert dev.data == {"filter_hours_since_clean": 0, "auto_dry": False}


# ============================================================================
# sensors
# ============================================================================


def _leak(flags: int) -> bytes:
    return MAC + bytes([5, 0x80 | 64, flags]) + (1700000000).to_bytes(4, "big") + bytes(
        [60, 5]
    ) + (1700000500).to_bytes(4, "big")


def test_leak_wet_is_bit6() -> None:
    # leak mode (bit 7), wet (bit 6), buzzer (bit 5), volume 2, alarm count 1
    # (last_alarm_time, last_test_time and low_battery are dropped on purpose)
    data = parse_leak(None, _leak(0x80 | 0x40 | 0x20 | (2 << 3) | 0x01))
    assert data["leak"] is True and data["alarm_mode"] == "leak"
    assert data["alarm_active"] is True and data["buzzer_ringing"] is True
    assert data["alarm_volume"] == "medium" and data["alarm_count"] == 1
    assert data["alarm_duration"] == 60 and data["alarm_interval"] == 5
    assert data["battery"] == 64
    assert "tampered" not in data


def test_leak_count_bit_is_not_leak() -> None:
    data = parse_leak(None, _leak(0x80 | 0x01))  # leak mode, dry, count 1
    assert data["leak"] is False and data["alarm_active"] is False


def test_leak_dry_alert_mode() -> None:
    data = parse_leak(None, _leak(0x00))  # dry mode, dry -> alarm
    assert data["alarm_mode"] == "dry" and data["alarm_active"] is True


def test_leak_short_advert() -> None:
    data = parse_leak(None, MAC + bytes([1, 50, 0x40]))
    assert data["leak"] is True and "alarm_duration" not in data


# Frames a user confirmed on a Water Leak Detector V1.5 (2026-12-19): each write
# shows up in the read-back, the app and the device.
@pytest.mark.parametrize(("method", "value", "frame", "key"), [
    ("set_alarm_mode", "leak", "570f600101ffffff", "alarm_mode"),
    ("set_alarm_mode", "dry", "570f600100ffffff", "alarm_mode"),
    ("set_alarm_volume", "medium", "570f6001ff02ffff", "alarm_volume"),
    ("set_alarm_duration", 61, "570f6001ffff3dff", "alarm_duration"),
    ("set_alarm_interval", 6, "570f6001ffffff06", "alarm_interval"),
])
def test_leak_settings_write(method: str, value: Any, frame: str, key: str) -> None:
    device = LeakDetector(BLE)
    device.request = AsyncMock(return_value=bytes.fromhex("01"))
    asyncio.run(getattr(device, method)(value))
    assert device.request.call_args.args[0] == frame
    assert device.data[key] == value


def test_leak_quiet_volume_and_mute_stop_the_buzzer() -> None:
    device = LeakDetector(BLE)
    device.request = AsyncMock(return_value=b"\x01")
    device.merge({"buzzer_ringing": True})
    asyncio.run(device.set_alarm_volume("quiet"))
    assert device.request.call_args.args[0] == "570f6001ff00ffff"
    assert device.data["buzzer_ringing"] is False
    device.merge({"buzzer_ringing": True})
    asyncio.run(device.mute())
    assert device.request.call_args == (("570f6002",), {"retry": 0})
    assert device.data["buzzer_ringing"] is False


def test_leak_read_settings() -> None:
    device = LeakDetector(BLE)
    # battery 87, leak mode, medium, 61 s, 6 min, dry, last alarm
    device.request = AsyncMock(return_value=bytes.fromhex("015701023d06006553f100"))
    asyncio.run(device.read_settings())
    assert device.request.call_args.args[0] == "570f6101"
    assert {k: device.data[k] for k in ("battery", "alarm_mode", "alarm_volume",
                                         "alarm_duration", "alarm_interval")} == {
        "battery": 87, "alarm_mode": "leak", "alarm_volume": "medium",
        "alarm_duration": 61, "alarm_interval": 6,
    }


@pytest.mark.parametrize("reply", ["05", "0157050200050000"])
def test_leak_read_settings_rejects_bad_reply(reply: str) -> None:
    device = LeakDetector(BLE)
    device.request = AsyncMock(return_value=bytes.fromhex(reply))
    with pytest.raises(OperationError):
        asyncio.run(device.read_settings())
    assert "alarm_mode" not in device.data


@pytest.mark.parametrize(("method", "value"), [
    ("set_alarm_duration", 0), ("set_alarm_duration", 181), ("set_alarm_interval", 61),
])
def test_leak_settings_out_of_range(method: str, value: int) -> None:
    device = LeakDetector(BLE)
    device.request = AsyncMock(return_value=b"\x01")
    with pytest.raises(ValueError):
        asyncio.run(getattr(device, method)(value))
    device.request.assert_not_called()


def test_contact() -> None:
    # seconds_since_* are dropped on purpose
    svc = bytes([0x64, 0x40, 90, 0x80 | 0x40 | 0x02, 0x00, 0x10, 0x01, 0x00, 0x03])
    data = parse_contact(svc, None)
    assert data["contact_open"] is True and data["motion_detected"] is True


def test_motion_settings() -> None:
    svc = bytes([0x73, 0x40, 80, 0x01, 0x02, 0x80 | 0x20 | (1 << 2) | 0x02])
    data = parse_motion(svc, None)
    assert data["led_enabled"] is True
    assert data["detection_distance"] == "medium"
    assert data["is_light"] is True


def test_presence_status_layout() -> None:
    reply = bytes([0x01, 63, 0x0D, 0x05, 0x00, 0x00, 0xEF, 0, 0, 0, 0, 0x03])
    assert PresenceSensor.parse_status(reply) == {
        "battery": 63, "led_state": True, "adaptive_state": True, "unoccupied_timeout": 239}


def test_presence_flags() -> None:
    mfr = MAC + bytes([3, 0x80 | 0x40 | 0x01, 0x00, 0x05, 0x00, 0x80 | 12])
    data = parse_presence(None, mfr)
    assert data["adaptive_state"] and data["led_state"] and data["lightLevel"] == 12


# --- radiator thermostat --------------------------------------------------------


def _trv_adv(mode: int = 4, valve_closed: bool = False, target: int = 21) -> bytes:
    return MAC + bytes(
        [7, 0x80 | 90, 0x05, 0x80 | 20, 0x80 | target, mode | (0x08 if valve_closed else 0),
         0x01 | (3 << 1)]
    )


def test_trv_adv_valve_window_fault() -> None:
    data = parse_thermostat(None, _trv_adv(valve_closed=True))
    assert data["valve_open"] is False
    assert data["door_open"] is True and data["fault"] is True
    assert parse_thermostat(None, _trv_adv())["valve_open"] is True


def test_trv_unknown_mode_is_none() -> None:
    assert parse_thermostat(None, _trv_adv(mode=7))["mode"] is None


def _trv(replies, adv: bytes | None = None, extra: dict | None = None):
    data = parse_thermostat(None, adv or _trv_adv()) | (extra or {})
    return make(RadiatorThermostat, replies, data)


def test_trv_basic_info_fixes() -> None:
    reply = bytes(
        [
            0x01, 88, 13, 2,
            (0 << 3) | 4,  # previous mode schedule, mode comfort, valve open
            0x80, 215,  # +21.5
            0x00, 200,  # manual 20.0
            220, 170, 30,  # comfort 22.0, eco 17.0, fast heating 30 min
            0x02 | 0x04 | 0x40,  # bit1 only (not child lock), anti-frost, window detection
            0x00, 211,  # target 21.1 (odd: the old window bug)
            0x02 | (5 << 3),  # restarted, MCU 5, window closed
            12,  # fast-heating countdown
        ]
    )
    info = run(_trv([reply]).read_basic_info())
    assert info["child_lock"] is False
    assert info["door_open"] is False
    assert info["target_temperature"] == 21.1
    assert info["anti_frost"] and info["window_detection"] and not info["descaling"]
    assert info["valve_open"] is True and info["restarted"] is True
    assert info["mcu_version"] == 5 and info["fast_heat_remaining"] == 12


def test_trv_settings_writes() -> None:
    dev = _trv([b"\x01"] * 8 + [b"\x01\x83", b"\x01\x00"], extra={"firmware": 1.3})

    async def writes():
        await dev.set_basic_function("window_detection", True)
        await dev.set_basic_function("child_lock", False)
        await dev.set_mode_temperature("comfort_target_temp", 22.5)
        await dev.set_mode_temperature("manual_target_temp", 19.0)
        await dev.set_fast_heat_time(45)
        await dev.set_response_time(3)
        await dev.set_temperature_calibration(-2)
        await dev.set_temperature_calibration(3)
        return await dev.get_extra_settings()

    assert run(writes()) == {"temperature_calibration": 3, "response_time": 1}
    assert sent(dev) == [s.lower() for s in (
        "5703ffffffffffff7f",
        "5703fffffffffffffc",
        "570F7803E1",
        "570F780100BE",
        "570F78042D",
        "570F780F03",
        "570F780902",
        "570F780983",
        "570F7909",
        "570F7910",
    )]
    assert dev.data["comfort_target_temp"] == 22.5


def test_trv_calibration_encoding() -> None:
    for v in range(-10, 11):
        assert decode_trv_calibration(encode_trv_calibration(v)) == v


def test_trv_off_and_action() -> None:
    off = _trv([], adv=_trv_adv(mode=1, target=4))
    idle = _trv([], adv=_trv_adv(valve_closed=True), extra={"firmware": 1.3})
    heating = _trv([], adv=_trv_adv(valve_closed=False), extra={"firmware": 1.3})
    assert off.hvac_mode == ClimateMode.OFF and off.hvac_action == ClimateAction.OFF
    assert idle.hvac_mode == ClimateMode.HEAT and idle.hvac_action == ClimateAction.IDLE
    assert heating.hvac_action == ClimateAction.HEATING


def test_trv_heat_resumes_previous_mode() -> None:
    # knob "OF" (mode 2), previous mode eco (adv mfr[11] bits 4-7 = 3)
    dev = _trv([b"\x01"], adv=_trv_adv(mode=2 | (3 << 4)))
    run(dev.set_hvac_mode(ClimateMode.HEAT))
    manual_off = _trv([b"\x01"], adv=_trv_adv(mode=1, target=4))
    run(manual_off.set_hvac_mode(ClimateMode.HEAT))
    assert sent(dev) == ["570f780003"]
    assert sent(manual_off) == ["570f780004"]


# ============================================================================
# covers (frames and layouts from docs/curtain-3.md, curtain-track-4.md,
# roller-shade.md, blind-tilt.md)
# ============================================================================


def _cover(cls, replies=(b"\x01",), data=None):
    device = make(cls, replies, data, encrypted=cls is CurtainTrack4)
    device.follow_motion = Mock()
    return device


def _adv(service: str | None, mfr: str | None):
    return parse(BLE, AdvertisementData(
        None, {2409: MAC + bytes.fromhex(mfr)} if mfr else {},
        {"0000fd3d-0000-1000-8000-00805f9b34fb": bytes.fromhex(service)} if service else {},
        [], None, -60, ()))


def test_curtain_3_advertisement() -> None:
    adv = _adv("7b c0 50 1e 02 07", "00 80 00 00 00 81")
    assert adv is not None and adv.model is Model.CURTAIN_3
    d = adv.data
    assert d["calibration"] is True and d["group_master"] is True
    assert d["battery"] == 80
    assert d["position"] == 70  # app 30 % closed
    assert d["chain_length"] == 2 and d["overheating"] is True
    assert d["high_temperature"] is True and d["low_temperature"] is False
    assert d["mount_type"] == "rod" and d["kit"] is True
    assert d["magnet_alarm"] is None  # only with more than 12 bytes
    d = _adv("7b 00 50 64 01 00", "00 44 00 00 00 02 00 00").data
    assert d["low_temperature"] is True and d["magnet_alarm"] is True
    assert d["mount_type"] == "i_rail" and d["position"] == 0
    assert _adv("5b 00 50 00 01 00", "00 00 00 00 00 00 00").data["mount_type"] == "u_rail"
    assert _adv("7b 00 50 00 01 00", "00 00 00 00 00 05 00").data["mount_type"] == "u_rail"


def test_curtain_3_frames() -> None:
    dev = _cover(Curtain3, [b"\x01"] * 6, {"position": 50, "firmware": 2.2})
    run(dev.set_position(30))
    run(dev.set_position(100, "quietdrift"))
    run(dev.close(2))
    run(dev.stop())
    run(dev.set_motion_mode("silent"))
    run(dev.set_touch_and_go(True))
    assert sent(dev) == ["570f45010401ff46", "570f450104010100", "570f450104010264",
                         "570f45010001", "570f45040101" "02", "570f450403010101"]
    assert dev.data["motion_mode"] == "silent" and dev.data["touch_and_go"] is True
    # motion modes need firmware > 10 (raw byte): the default mode is sent instead
    old = _cover(Curtain3, data={"firmware": 1.0, "position": 50})
    run(old.set_position(0, "silent"))
    assert sent(old) == ["570f45010401ff64"]
    with pytest.raises(ValueError):
        run(dev.set_motion_mode("fast"))


def test_curtain_3_home_info() -> None:
    reply = bytes.fromhex("01 4b 16 05 c4 02 81 1e 00 00 00 00 00 20 00")
    dev = _cover(Curtain3, [reply])
    data = run(dev.read_home_info())
    assert data["battery"] == 75 and data["firmware"] == 2.2
    assert data["charge_status"] == "solar_idle" and data["solar_panel"] is True
    assert data["battery_charging"] is False
    assert data["calibration"] is True and data["open_direction"] == "right"
    assert data["touch_and_go"] is True and data["motion_status"] == "stopped"
    assert data["timers"] == 2 and data["position"] == 70 and data["motion_mode"] == "silent"
    assert sent(dev) == ["570f460403"]
    with pytest.raises(OperationError):  # the app needs more than 10 bytes
        run(_cover(Curtain3, [reply[:10]]).read_home_info())


def test_curtain_motion_and_distance() -> None:
    dev = _cover(Curtain3, [bytes.fromhex("01 02"), bytes.fromhex("01 00"),
                            bytes.fromhex("01 00 00 c8 00 f0"), bytes.fromhex("01 00 00 05 00 0f")])
    assert run(dev.read_motion()) is True and dev.is_closing()
    assert run(dev.read_motion()) is False
    assert run(dev.read_calibration_info()) == {"distance_cm": 200, "steps": 240,
                                                "route_too_short": False}
    assert run(dev.read_calibration_info(slave=True))["route_too_short"] is True
    assert sent(dev) == ["570f460100", "570f460100", "570f460500", "570f460501"]


def test_curtain_track_4_identified_by_product_id() -> None:
    mfr = "00 03 1e 01 00 01 50 80"
    for service in ("00 20 00 00 10 c8 e0", "00 20 00 01 10 c8 e0", "80 20 00 00 10 c8 e0 aa bb"):
        adv = _adv(service, mfr)
        assert adv is not None and adv.model is Model.CURTAIN_TRACK_4, service
    d = _adv(None, mfr)  # passive scan: the model is not told
    assert d is None
    data = parse_curtain_track_4(None, MAC + bytes.fromhex(mfr))
    assert data["calibration"] is True and data["group_master"] is True
    assert data["position"] == 70 and data["chain_length"] == 1
    assert data["mount_type"] == "rod" and data["builtin_battery"] == 80
    assert data["extended_battery_installed"] is True and data["battery"] is None
    data = parse_curtain_track_4(None, MAC + bytes.fromhex("00 a0 00 01 07 00 3c 00"))
    assert data["high_temperature"] is True and data["low_temperature"] is False
    assert data["overheating"] is True and data["battery"] == 60
    assert data["calibration"] is False  # service byte 1 bit 6 is not the flag here


def test_curtain_track_4_moving_bit() -> None:
    """mfr[8] bit 7 while travelling either way (5 motors, firmware 0.6, pySwitchbot #632)."""
    service = "00 20 00 00 10 c8 e0"
    for mfr, moving, position in (("00 01 64 00 00 00 50 80", False, 0),
                                  ("00 01 d2 00 00 00 50 80", True, 0),  # 0x52 = 82 closed
                                  ("00 01 4a 00 00 00 50 80", False, 26)):
        adv = _adv(service, mfr)
        assert adv is not None and adv.data["moving"] is moving
        if not moving:
            assert adv.data["position"] == position
    # moved from elsewhere: the flag starts the motion polling before the position changes
    dev = _cover(CurtainTrack4)
    dev.update_from_advertisement(_adv(service, "00 01 64 00 00 00 50 80"))
    dev.follow_motion.reset_mock()
    dev.update_from_advertisement(_adv(service, "00 01 e4 00 00 00 50 80"))  # still at 100
    dev.follow_motion.assert_called_once()


def test_curtain_track_4_home_info_and_battery() -> None:
    assert combined_battery(80, 68) == 71 and combined_battery(80, None) == 80
    reply = bytes.fromhex("01 50 c4 16 01 a5 00 00 1e 00 00 00 00 00 00 20 00")
    dev = _cover(CurtainTrack4, [reply, b"\x01"])
    data = run(dev.read_home_info())
    assert data["builtin_battery"] == 80 and data["extended_battery"] == 68
    assert data["battery"] == 71 and data["extended_battery_installed"] is True
    assert data["firmware"] == 2.2 and data["battery_charging"] is True
    assert data["solar_panel"] is True and data["calibration"] is True
    assert data["touch_and_go"] is True and data["position"] == 70
    assert data["motion_mode"] == "silent"
    run(dev.set_position(70, "standard"))  # always has motion modes
    assert sent(dev) == ["570f460403", "570f45010401001e"]


def test_curtain_track_4_home_info_with_status_81() -> None:
    """Firmware 0.6 (issue #5): status 0x81, fields two bytes later. Real replies, closed."""
    a = bytes.fromhex("81112145e40600c4000064000000000000")
    b = bytes.fromhex("81112149e4060084000063000000000000")
    dev = _cover(CurtainTrack4, [a, b])
    data = run(dev.read_home_info())
    assert sent(dev) == ["570f460403"]  # no status reads needed
    assert data["builtin_battery"] == 69 and data["extended_battery"] == 100
    assert data["battery"] == 92 and data["extended_battery_installed"] is True
    assert data["firmware"] == 0.6 and data["charge_status"] == "not_charging"
    assert data["battery_charging"] is False and data["solar_panel"] is False
    assert data["calibration"] is True and data["open_direction"] == "right"
    assert data["touch_and_go"] is True and data["motion_status"] == "stopped"
    assert data["position"] == 0 and data["timers"] == 0
    assert data["motion_mode"] is None  # would be byte 17, past the reply
    data = run(dev.read_home_info())
    assert data["builtin_battery"] == 73 and data["battery"] == 93
    assert data["open_direction"] == "left" and data["position"] == 1
    moving = bytes.fromhex("81112145e40600e4000025000000000000")  # A while closing
    assert dev.parse_home_info(moving, dev.HOME_81)["motion_status"] != "stopped"


def test_curtain_track_4_status_when_home_info_is_refused() -> None:
    """Any other refused home info: 570F460402 + 570F468101 (layouts from the app)."""
    refused = b"\x07"
    advanced = bytes.fromhex("01 49 c4 16 02 00 00 00 00")  # built-in 73, ext 68, fw 2.2, solar
    status = bytes.fromhex("01 00 00 00 9e 49 c4 00 00 00")  # solar used, position 30 (0 open)
    dev = _cover(CurtainTrack4, [refused, advanced, status, refused, advanced, status])
    data = run(dev.read_home_info())
    assert sent(dev) == ["570f460403", "570f460402", "570f468101"]
    assert data["builtin_battery"] == 73 and data["extended_battery"] == 68
    assert data["battery"] == 69 and data["extended_battery_installed"] is True
    assert data["firmware"] == 2.2 and data["charge_status"] == "solar_charging"
    assert data["battery_charging"] is True and data["solar_panel"] is True
    assert data["position"] == 70
    run(dev.read_home_info())  # the home info is tried again every time
    assert sent(dev)[3:] == ["570f460403", "570f460402", "570f468101"]

    dev = _cover(CurtainTrack4, [refused, b"\x81", b"\x81"])
    with pytest.raises(OperationError):
        run(dev.read_home_info())


def test_roller_shade_advertisement() -> None:
    adv = _adv("2c 00 33", "05 02 9e 61 03 4b a0")
    assert adv is not None and adv.model is Model.ROLLER_SHADE
    d = adv.data
    assert d["sequence_number"] == 5 and d["motion"] == "opening"
    assert d["allow_connect"] is False and d["calibration"] is True
    assert d["position"] == 70 and d["lightLevel"] == 6 and d["chain_length"] == 1
    assert d["motor_stop_reason"] == "stuck" and d["stuck"] is False  # still moving
    assert d["battery"] == 75  # mfr[11], not the service data
    assert d["charge_status"] == "solar_idle" and d["solar_panel"] is True
    d = _adv("2c 00 33", "05 05 1e 61 23 4b 08").data
    assert d["motion"] == "closing" and d["crash_reason"] == "rom_watchdog"
    assert d["stuck"] is True  # mfr[12] bit 3
    d = _adv("2c 00 33", "05 01 1e 61 02").data
    assert d["motion"] == "stopped" and d["stuck"] is True and d["battery"] == 51
    assert _adv("2c 00 33", "05 01 1e 61") is None  # the app needs 11 bytes


def test_roller_shade_frames_and_state() -> None:
    state = bytes.fromhex("01 03 12 4b 05 01 1e")
    dev = _cover(RollerShade, [b"\x01"] * 6 + [state, b"\x01"], {"position": 50})
    run(dev.open())
    run(dev.close("quietdrift"))
    run(dev.set_position(70, 1))
    run(dev.stop())
    run(dev.locate())
    run(dev.toggle())
    assert run(dev.read_motion()) is True and dev.is_opening()
    assert sent(dev) == ["570f470105010000", "570f470105010164", "570f47010501011e",
                         "570f47010a01", "570f47010c", "570f4701060101", "570f48041100"]
    assert dev.data["roll_direction"] == "standard" and dev.data["charge_status"] == "solar_charging"
    assert dev.data["position"] == 70 and dev.data["calibration"] is False
    dev.set_default_mode("quietdrift")
    run(dev.open())
    assert sent(dev)[-1] == "570f470105010100"
    with pytest.raises(ValueError):
        run(dev.open(2))


def test_blind_tilt_advertisement() -> None:
    adv = _adv("78 00 3a", "07 c1 32 02 80")
    assert adv is not None and adv.model is Model.BLIND_TILT
    d = adv.data
    assert d["calibration"] is True and d["slat_direction"] == "vertical"
    assert d["tilt"] == 50 and d["stuck"] is False and d["battery"] == 58
    assert d["chain_length"] == 2 and d["allow_connect"] is True
    assert "lightLevel" not in d  # the app has no light level in the advertisement
    d = _adv("78 00 3a", "07 89 14 32 00").data
    assert d["slat_direction"] == "horizontal" and d["stuck"] is True
    assert d["chain_length"] == 2  # bits 0-2 only
    assert _adv("78 00 3a", "07 08 94 00 00").data["stuck"] is False  # moving: not stuck
    assert _adv("78 00 3a", "07 41 32").data["slat_direction"] is None  # not set yet


def test_blind_tilt_frames() -> None:
    basic = lambda fw: bytes([1, 90, fw, 0, 0x28, 0x0c, 0x32, 1])  # noqa: E731
    motion = bytes.fromhex("01 00 00 00 00 00 32 00")
    old = _cover(BlindTilt, [basic(19), motion, b"\x01"], {"tilt": 20})
    old.update = BlindTilt.update.__get__(old)
    run(old.open())
    assert sent(old) == ["5702", "570f460100", "570f4501010132"]
    assert old.data["solar_panel"] is True and old.data["calibration"] is True
    new = _cover(BlindTilt, [b"\x01"] * 4 + [bytes.fromhex("01 01")], {"tilt": 20})
    new._ble_version = 20
    run(new.close_up())
    run(new.stop())
    run(new.set_motor_mode("quiet"))
    run(new.set_position(25))
    assert sent(new) == ["570f450105ff64", "570f45010001", "570f4504010101", "570f450105ff19"]
    assert new.is_opening() is True  # 20 -> 25: towards 50 opens


def test_cover_clock_sync_once_per_connection() -> None:
    dev = Curtain3(BLE)
    dev._exchange = AsyncMock(return_value=b"\x01")
    dev._conn.ensure_connected = AsyncMock()
    dev._conn.generation = 1
    run(dev.request("570f460100"))
    run(dev.request("570f460100"))
    frames = sent(dev)
    assert frames[0].startswith("57000501") and len(frames[0]) == 24
    assert frames[1:] == ["570f460100", "570f460100"]
    dev._conn.generation = 2
    run(dev.request("570f460100"))
    assert sent(dev)[3].startswith("57000501")


def test_cover_settings_reads() -> None:
    home = bytes.fromhex("01 4b 16 00 84 00 00 1e 00 00 00 00 00 10 00")
    c3 = _cover(Curtain3, [home, bytes.fromhex("01 01")])
    c3.update = Curtain3.update.__get__(c3)
    run(c3.read_settings())
    assert sent(c3) == ["570f460403", "570f460401"]
    assert c3.data["logo_outside"] is True and c3.data["motion_mode"] == "quietdrift"
    bt = _cover(BlindTilt, [bytes([1, 90, 21, 0, 0x28, 0x04, 0x32, 1]),
                            bytes.fromhex("01 00 00 00 00 00 32 00"),
                            bytes.fromhex("01 5a 15 04 00 00 00"), bytes.fromhex("01 01")])
    bt.update = BlindTilt.update.__get__(bt)
    run(bt.read_settings())
    assert sent(bt) == ["5702", "570f460100", "570f460402", "570f46040300"]
    assert bt.data["charge_status"] == "solar_full" and bt.data["solar_panel"] is True
    assert bt.data["motor_mode"] == "quiet" and bt.data["move_state"] == "stopped"


# ============================================================================
# light strips (docs/light-strips.md; app 10.12, no device tested)
# ============================================================================

DOC = Path(__file__).parents[2] / "docs" / "light-strips.md"
RGBIC_LIGHTS = (RgbicwwStripLight, RgbicwwFloorLamp, RgbicwwLightBars, PermanentOutdoorLight,
                RgbicNeonRopeLight, RgbicNeonWireRopeLight)
SCENE_LIGHTS = (LightStrip, StripLight3, FloorLamp, NeonLamp)
FAMILY = (StripLight3, FloorLamp, NeonLamp, CandleWarmerLamp, *RGBIC_LIGHTS)  # the app's floor-lamp family


def _light(cls, replies=(), data: dict[str, Any] | None = None):
    """A light with its own update() (operations read the status themselves)."""
    device = make(cls, replies, data, encrypted=cls is not LightStrip)
    del device.update  # the class's update again
    return device


def _doc_rows(heading: str) -> list[tuple[str, int, int, list[str]]]:
    """(our key, id / animation, speed, colours) of a section 5 table, in list order."""
    if not DOC.exists():
        pytest.skip("docs/ not available")
    text = DOC.read_text()
    part = text[text.index(heading):]
    part = part[:part.find("\n### ", 1) if "\n### " in part[1:] else None]
    rows = []
    for line in part.splitlines():
        if m := re.match(r"\| \d+ \| [^|]+ \| `(\w+)` \| (\d+)[^|]*\| (\d+) \| (.*) \|$", line):
            rows.append((m[1], int(m[2]), int(m[3]), re.findall(r"`([0-9A-F]{6})`", m[4])))
    return rows


def _chunks(colours: list[str]) -> list[tuple[int, str]]:
    return [(i, "".join(colours[i:i + 3]).lower()) for i in range(0, len(colours), 3)]


def test_light_effects_match_the_doc_tables() -> None:
    """All 26 RGBIC effects: colour packets, then the speed once (cloud rate)."""
    rows = _doc_rows("### Default RGBIC effects")
    assert len(rows) == 26
    for cls in RGBIC_LIGHTS:
        assert _light(cls).effect_keys() == [r[0] for r in rows]  # the app's order
    for key, effect_id, speed, colours in rows:
        dev = _light(RgbicwwStripLight, [b"\x01"] * 8, {"brightness": 40})
        run(dev.set_effect(key))
        n = len(colours)
        expected = [f"570f490d01{effect_id & 0xFF:02x}{(effect_id >> 8) << 4 | n:02x}{o:02x}{rgb}"
                    for o, rgb in _chunks(colours)]
        expected.append(f"570f490d03{speed:02x}")
        assert sent(dev)[:-1] == expected, key
        assert sent(dev)[-1] == "570f4a01"  # the effect reply carries no status


def test_light_scenes_match_the_doc_tables() -> None:
    """All 16 scenes: header with the current brightness, then 3-colour packets."""
    rows = _doc_rows("### Default strip scenes")
    assert len(rows) == 16
    for cls in SCENE_LIGHTS:
        assert _light(cls).effect_keys() == [r[0] for r in rows]
    for key, anim, rate, colours in rows:
        for cls in SCENE_LIGHTS:
            dev = _light(cls, [b"\x01"] * 8, {"brightness": 35})
            run(dev.set_effect(key))
            n = len(colours)
            expected = [f"570f49070200{anim:02x}23{rate:02x}",
                        *(f"570f49070100{n:02x}{o:02x}{rgb}" for o, rgb in _chunks(colours))]
            assert sent(dev)[:-1] == expected, (cls.__name__, key)


def test_light_preset_tables_against_literal_frames() -> None:
    """A few frames written out (sunset scene at 60 %, Christmas effect)."""
    sunset = next(p for p in STRIP_SCENES if p.key == "sunset")
    christmas = next(p for p in RGBIC_EFFECTS if p.key == "christmas")
    assert len(STRIP_SCENES) == 16 and len(RGBIC_EFFECTS) == 26
    assert sunset.name == "Sunset" and christmas.mode == 0x38
    dev = _light(StripLight3, [b"\x01"] * 6, {"brightness": 60})
    run(dev.set_effect("Sunset"))
    assert sent(dev)[:4] == ["570f49070200033c3c", "570f490701000900ff9000ed8c04dd5800",
                             "570f490701000903ff2e008e0b004f0500",
                             "570f4907010009063f0010270056140033"]
    dev = _light(PermanentOutdoorLight, [b"\x01"] * 6)
    run(dev.set_effect("christmas"))
    assert sent(dev)[:3] == ["570f490d01380400dc143c228b22daa520", "570f490d0138040332cd32",
                             "570f490d0364"]


def test_light_scene_brightness() -> None:
    # unknown brightness: the old fixed 60 %; explicit brightness wins; never 0
    dev = _light(LightStrip, [b"\x01"] * 4)
    run(dev.set_effect("christmas"))
    assert sent(dev)[0] == "570f49070200033c01"
    dev = _light(StripLight3, [b"\x01"] * 4, {"brightness": 35})
    run(dev.set_effect("christmas", 80))
    assert sent(dev)[0] == "570f49070200035001"
    dev = _light(FloorLamp, [b"\x01"] * 4, {"brightness": 35})
    run(dev.set_effect("christmas", 0))
    assert sent(dev)[0] == "570f49070200030101"
    # RGBIC effects carry no brightness: one asked for follows them
    dev = _light(RgbicwwLightBars, [b"\x01"] * 4 + [b"\x01"])
    run(dev.set_effect("romance", 30))
    assert sent(dev) == ["570f490d01350100ff10ee", "570f490d0364", "570f4901141e", "570f4a01"]
    with pytest.raises(ValueError):
        run(_light(StripLight3).set_effect("christmas", 101))


def test_light_unknown_modes_are_unknown() -> None:
    assert StripLightColorMode(8) is StripLightColorMode.UNKNOWN
    assert StripLightColorMode(1) is StripLightColorMode.SEGMENTED
    assert StripLightColorMode(7) is StripLightColorMode.EFFECT
    for cls in (LightStrip, StripLight3, FloorLamp, RgbicwwStripLight):
        for mode in range(16):
            dev = _light(cls, data={"color_mode": mode})
            assert dev.color_mode in ColorMode, (cls.__name__, mode)
        assert _light(cls, data={"color_mode": 9}).color_mode is ColorMode.OFF
        assert _light(cls, data={"color_mode": 7}).color_mode is ColorMode.EFFECT


@pytest.mark.parametrize("status, ok", [
    (0x01, True), (0x06, True), (0x0C, True), (0x80, True), (0x81, True), (0xFE, True),
    (0x00, False), (0x02, False), (0x05, False), (0x07, False), (0x0E, False), (0x7F, False),
    (0xFF, False),
])
def test_light_reply_acceptance(status: int, ok: bool) -> None:
    for cls in FAMILY:
        assert _light(cls)._accepted(bytes([status])) is ok, cls.__name__
    assert _light(LightStrip)._accepted(bytes([status])) is (status == 0x01)


# 570F4A01 layout: [1] bit 7 on, [2] brightness, [3..5] RGB, [7..8] K, [9] colour index, [10] mode
STATUS = bytes.fromhex("01" "80" "32" "ff8000" "00" "0bb8" "ff" "06")  # on, 50 %, 3000 K, white


def test_light_state_from_the_set_reply() -> None:
    # floor-lamp family: colour, colour temperature, brightness answer with the status
    for method, args, frame in (("set_rgb", (50, 255, 128, 0), "570f49011232ff8000"),
                                ("set_color_temp", (50, 3000), "570f490111320bb8"),
                                ("set_brightness", (50,), "570f49011432")):
        dev = _light(StripLight3, [b"\x06" + STATUS[1:]])
        run(getattr(dev, method)(*args))
        assert sent(dev) == [frame]  # no read afterwards
        assert dev.data["brightness"] == 50 and dev.color_temp == 3000 and dev.rgb == (255, 128, 0)
        assert dev.color_mode is ColorMode.COLOR_TEMP
    # a short reply: read the status
    dev = _light(RgbicwwStripLight, [b"\x01", STATUS])
    run(dev.set_rgb(50, 1, 2, 3))
    assert sent(dev) == ["570f49011232010203", "570f4a01"]
    # on / off (reply layout not known): status read, never the firmware
    dev = _light(FloorLamp, [b"\x01", STATUS])
    run(dev.turn_on())
    assert sent(dev) == ["570f490101", "570f4a01"] and dev.on is True
    # legacy strip: brightness answers with the status, colour does not (app 10.12)
    dev = _light(LightStrip, [STATUS])
    run(dev.set_brightness(50))
    assert sent(dev) == ["570f49011432"]
    dev = _light(LightStrip, [b"\x01", STATUS])
    run(dev.set_rgb(50, 255, 128, 0))
    assert sent(dev) == ["570f49011232ff8000", "570f4a01"]
    # Candle: the status is 3 bytes
    dev = _light(CandleWarmerLamp, [bytes.fromhex("06 80 1e")])
    run(dev.set_brightness(30))
    assert sent(dev) == ["570f4901141e"] and dev.data == {"isOn": True, "brightness": 30}


def test_light_update_reads_the_status_only() -> None:
    dev = _light(StripLight3, [STATUS])
    run(dev.update())
    assert sent(dev) == ["570f4a01"] and "firmware" not in dev.data
    candle = _light(CandleWarmerLamp, [bytes.fromhex("01 85")])  # too short: ignored
    run(candle.update())
    assert candle.data == {}


# 570F4A05: [1..5] ?, [6..9] seconds (end time on the legacy strip), [10] on, [11] fade?, [12..13] fade
TIMER_REPLY = bytes.fromhex("01 0000000000 00000e10 00 01 012c")


def test_light_settings_read_per_family() -> None:
    dev = _light(StripLight3, [bytes.fromhex("01 00 2a"), bytes.fromhex("01 02"), TIMER_REPLY,
                               bytes.fromhex("01 01 03 ff 32 0a 50 00 2a"), bytes.fromhex("01 ff")])
    run(dev.read_settings())
    assert sent(dev) == ["570003", "570f4a02", "570f4a05", "570f4a0700", "570f4a080100"]
    assert {k: dev.data[k] for k in ("firmware", "power_on_state", "off_timer", "timer_fade",
                                     "scene_speed", "music_sensitivity", "music_multi")} == {
        "firmware": 4.2, "power_on_state": "off", "off_timer": 60, "timer_fade": "300",
        "scene_speed": 10, "music_sensitivity": 80, "music_multi": 255}
    # RGBIC with firmware >= 7: speed, music style, bead count
    dev = _light(RgbicwwStripLight, [bytes.fromhex("01 00 07"), bytes.fromhex("01 00"),
                                     TIMER_REPLY[:11], _effect_params(0, 128, 3),
                                     bytes.fromhex("01 02"), bytes.fromhex("01 00"),
                                     bytes.fromhex("01 28")])
    run(dev.read_settings())
    assert sent(dev)[3:] == ["570f4a0d02", "570f4a0800", "570f4a080100", "570f4a03"]
    assert dev.data["effect_speed"] == 128 and dev.data["music_style"] == "bloom"
    assert dev.data["bead_count"] == 40 and dev.data["power_on_state"] == "last_state"
    assert dev.data["timer_fade"] == "0" and dev.data["music_sensitivity"] == 100  # defaults
    # older firmware, or a model without the setting: no bead count read
    dev = _light(RgbicwwLightBars, [bytes.fromhex("01 00 09")] + [b"\x05"] * 5)
    run(dev.read_settings())
    assert "570f4a03" not in sent(dev) and "power_on_state" not in dev.data  # 05: refused
    # Candle: no music, no speed
    dev = _light(CandleWarmerLamp, [bytes.fromhex("01 00 0a"), bytes.fromhex("01 01"), TIMER_REPLY])
    run(dev.read_settings())
    assert sent(dev) == ["57000300", "570f4a02", "570f4a05"] and dev.data["power_on_state"] == "on"


def test_light_settings_writes() -> None:
    dev = _light(FloorLamp, [b"\x01"] * 8, {"brightness": 50})
    run(dev.set_power_on_state("last_state"))
    run(dev.set_timer_fade("30"))
    run(dev.set_off_timer(90))
    run(dev.set_off_timer(0))
    assert sent(dev) == ["570f490200", "570f4905" "00001518" "00" "01" "001e",
                         "570f4905" "00000000" "00" "01" "001e"]
    assert dev.data["off_timer"] == 0 and dev.data["timer_running"] is False
    with pytest.raises(ValueError):
        run(dev.set_timer_fade("7"))
    with pytest.raises(ValueError):
        run(dev.set_power_on_state("maybe"))
    # legacy strip: the timer holds the end time (?)
    dev = _light(LightStrip, [b"\x01"])
    with patch("time.time", return_value=1_700_000_000):
        run(dev.set_off_timer(1, 0))
    assert sent(dev) == [f"570f4905{1_700_000_060:08x}000000" "00"]
    # a refused write raises
    dev = _light(StripLight3, [b"\x05"])
    with pytest.raises(OperationError):
        run(dev.set_power_on_state("on"))


def test_light_speed_settings() -> None:
    # scene: the running built-in scene again with the new rate
    dev = _light(StripLight3, [b"\x01"] * 4, {"color_mode": 3, "effect": "relax", "brightness": 20})
    run(dev.set_scene_speed(12))
    assert sent(dev) == ["570f4907020003140c", "570f490701000400ff8c00ff7200ff1d00",
                         "570f490701000403ff5500"]
    assert dev.data["scene_speed"] == 12
    with pytest.raises(OperationError):  # no built-in scene running
        run(_light(StripLight3, data={"color_mode": 2}).set_scene_speed(5))
    # RGBIC: the speed byte alone
    dev = _light(RgbicNeonWireRopeLight, [b"\x01"])
    run(dev.set_effect_speed(128))
    assert sent(dev) == ["570f490d0380"] and dev.data["effect_speed"] == 128


def test_light_music_frames() -> None:
    # strip family: 570F4908 02 {multi} 04 {brightness} 04 {sensitivity} 00
    dev = _light(NeonLamp, [b"\x01", STATUS[:10] + b"\x04"], {"brightness": 50})
    run(dev.set_music(True))
    assert sent(dev) == ["570f490802ff04320464" "00", "570f4a01"] and dev.is_music_on()
    run_dev = _light(StripLight3, [b"\x01"], {"brightness": 50, "color_mode": 4, "music_multi": 0})
    run(run_dev.set_music_sensitivity(30))  # music on: sent at once
    assert sent(run_dev) == ["570f490802000432041e00"]
    idle = _light(StripLight3, [], {"color_mode": 2})
    run(idle.set_music_sensitivity(30))  # music off: kept for the next start
    assert sent(idle) == [] and idle.data["music_sensitivity"] == 30
    # RGBIC: 570F4908 02 {multi} {style} {brightness} 00 {sensitivity} {00 Beat | 02}
    dev = _light(RgbicwwFloorLamp, [b"\x01", STATUS[:10] + b"\x04", b"\x01"], {"brightness": 50})
    run(dev.set_music(True))
    assert sent(dev)[0] == "570f490802ff00320064" "00"
    run(dev.set_music_style("energy"))
    assert sent(dev)[2] == "570f490802ff05320064" "02"
    with pytest.raises(ValueError):
        run(dev.set_music_style("disco"))
    # off: back to the last colour (?)
    dev = _light(StripLight3, [STATUS], {"brightness": 50, "color_mode": 4})
    dev._state.update(r=1, g=2, b=3)
    run(dev.set_music(False))
    assert sent(dev) == ["570f49011232010203"]
    with pytest.raises(OperationError):
        run(_light(CandleWarmerLamp).set_music(True))


def test_light_bead_count() -> None:
    dev = _light(PermanentOutdoorLight, [b"\x01"])
    run(dev.set_bead_count(72))
    assert sent(dev) == ["570f490348"] and dev.data["bead_count"] == 72
    with pytest.raises(ValueError):
        run(_light(RgbicwwStripLight).set_bead_count(73))
    with pytest.raises(OperationError):
        run(_light(RgbicwwFloorLamp).set_bead_count(10))


def test_light_colour_temperature_only_with_white() -> None:
    for cls in (LightStrip, RgbicNeonRopeLight, RgbicNeonWireRopeLight, CandleWarmerLamp):
        dev = _light(cls, [STATUS])
        run(dev.update())
        assert dev.color_temp is None and "cw" not in dev.data, cls.__name__
    dev = _light(RgbicwwFloorLamp, [STATUS])
    run(dev.update())
    assert dev.color_temp == 3000


def _strip_adv(service_code: str, mfr_tail: str) -> Any:
    service = bytes(6) + bytes.fromhex(service_code) if len(service_code) > 2 \
        else bytes.fromhex(service_code) + b"\x00\x64"
    adv = AdvertisementData(None, {2409: MAC + bytes.fromhex(mfr_tail)},
                            {"0000fd3d-0000-1000-8000-00805f9b34fb": service}, [], None, -60, ())
    return parse(BLE, adv)


def test_light_neon_lamp() -> None:
    adv = _strip_adv("0010d0b2", "07" "b2" "82" "00" * 9 + "0bb8")
    assert adv.model is Model.NEON_LAMP and adv.name == "RGB Neon Rope Light"
    assert _strip_adv("0110d0b2", "07b282").model is Model.NEON_LAMP  # pair mode
    dev = _light(NeonLamp, [b"\x01"] * 4, {"brightness": 20})
    assert dev.color_modes == {ColorMode.RGB} and dev.color_temp is None
    assert dev.effect_keys()[:2] == ["christmas", "halloween"]  # 4907 scenes
    run(dev.set_effect("halloween"))
    assert sent(dev)[0] == "570f49070200051404"
    with pytest.raises(OperationError):
        run(dev.set_color_temp(50, 3000))  # no white tab in the app
    assert _light(NeonLamp, data={"color_mode": 6}).color_mode is ColorMode.RGB



def test_light_advertisements() -> None:
    # floorLamp rule: on 50 %, timer running, scene; preview; 3000 K at [16..17]
    preview = "fc0000000000"  # first colour 0b111111 -> white, rest empty
    adv = _strip_adv("0010d0b1", "07" "b2" "83" + preview + "00" + "0bb8")
    assert adv.data == {"sequence_number": 7, "isOn": True, "brightness": 50, "color_mode": 3,
                        "timer_running": True, "color_preview": ["#FFFFFF"], "cw": 3000}
    # the same, shorter than 18 bytes: still on / brightness / mode (app: each rule alone)
    adv = _strip_adv("0010d0b0", "07" "32" "02")
    assert adv.data == {"sequence_number": 7, "isOn": False, "brightness": 50, "color_mode": 2,
                        "timer_running": False}
    # colour preview: 2 bits a channel, (c + 1) * 64 - 1; zero colours skipped
    # 0x18 = 000110|00..: R0 G1 B2 = #3F7FBF; the last 6 bits 000001 = #3F3F7F
    adv = _strip_adv("72", "07" "b2" "02" "18" "00" "00" "00" "00" "01")
    assert adv.model is Model.LIGHT_STRIP and "cw" not in adv.data
    assert adv.data["color_preview"] == ["#3F7FBF", "#3F3F7F"]
    # rgbic rule: colour temperature at [10..11]
    adv = _strip_adv("0010d0b3", "07" "b2" "06" "00" "15" "7c")
    assert adv.data["cw"] == 5500 and adv.data["color_mode"] == 6
    dev = _light(RgbicwwStripLight)
    dev.merge(adv.data)
    assert dev.color_temp == 5500 and dev.color_mode is ColorMode.COLOR_TEMP
    # candle rule: timer bit only
    adv = _strip_adv("001122b8", "07" "9e" "80")
    assert adv.data == {"sequence_number": 7, "isOn": True, "brightness": 30, "timer_running": True}


def _effect_params(effect_id: int, speed: int, count: int) -> bytes:
    return b"\x01" + effect_id.to_bytes(2, "big") + bytes((speed, count))


def test_light_rgbic_effect_read_back() -> None:
    # id 53 is Romance (1 colour) and Meditation (2 colours): the colours decide
    dev = _light(RgbicwwStripLight, [_effect_params(53, 200, 2),
                                     bytes.fromhex("01 00 1e90ff 9370db")],
                 {"color_mode": 7})
    assert run(dev.read_effect()) == "meditation"
    assert sent(dev) == ["570f4a0d02", "570f4a0d010002"]
    assert dev.get_effect() == "meditation" and dev.data["effect_speed"] == 200
    # 6 colours: read in pages of 5
    dev = _light(PermanentOutdoorLight, [
        _effect_params(22, 250, 6),
        bytes.fromhex("01 00 ff0000 ff7f00 ffff00 00ff00 0000ff"),
        bytes.fromhex("01 05 9400d3")], {"color_mode": 7})
    assert run(dev.read_effect()) == "rainbow"
    assert sent(dev) == ["570f4a0d02", "570f4a0d010005", "570f4a0d010501"]
    # a custom effect (known animation, other colours): no effect, replacing the old one
    dev = _light(RgbicNeonRopeLight, [_effect_params(53, 100, 1), bytes.fromhex("01 00 123456")],
                 {"color_mode": 7, "effect": "romance"})
    assert run(dev.read_effect()) is None and dev.get_effect() is None
    # not in effect mode: no effect, whatever was stored
    dev = _light(RgbicwwLightBars, data={"color_mode": 2, "effect": "romance"})
    assert dev.get_effect() is None


def test_light_scene_read_back() -> None:
    basic = bytes.fromhex("01 01 03 ff 32 3c 50 00 2a")  # scene, rate 60, sensitivity 80
    # Strip Light 3: 4 colours a page
    dev = _light(StripLight3, [basic,
                               bytes.fromhex("01 00 09 00 03 ff9000 ed8c04 dd5800 ff2e00"),
                               bytes.fromhex("01 00 09 04 03 8e0b00 4f0500 3f0010 270056"),
                               bytes.fromhex("01 00 09 08 03 140033")], {"color_mode": 3})
    assert run(dev.read_effect()) == "sunset"
    assert sent(dev) == ["570f4a0700", "570f4a070100", "570f4a070104", "570f4a070108"]
    assert dev.data["scene_speed"] == 60 and dev.data["music_sensitivity"] == 80
    # legacy strip: 5 a page; the rate is a setting, so a changed one still matches
    dev = _light(LightStrip, [basic,
                              bytes.fromhex("01 00 05 00 04 ff5481 ff00e1 9d70ff ff0515 ff7feb")],
                 {"color_mode": 3})
    assert run(dev.read_effect()) == "fade" and dev.get_effect() == "fade"
    # unknown scene
    dev = _light(FloorLamp, [basic, bytes.fromhex("01 00 01 00 03 010203")],
                 {"color_mode": 3, "effect": "fade"})
    assert run(dev.read_effect()) is None and dev.get_effect() is None


def test_light_refresh_reads_the_effect_only_in_effect_mode() -> None:
    colour = STATUS[:10] + b"\x02"
    dev = _light(StripLight3, [colour])
    run(dev.refresh())
    assert sent(dev) == ["570f4a01"]
    scene = STATUS[:10] + b"\x03"
    dev = _light(StripLight3, [scene, b"\x01" + bytes(8), bytes.fromhex("01 00 03 00 05 ff6a00 9e00ed 00ea0f")])
    run(dev.refresh())
    assert sent(dev) == ["570f4a01", "570f4a0700", "570f4a070100"] and dev.get_effect() == "halloween"
    dev = _light(RgbicwwFloorLamp, [STATUS[:10] + b"\x07", _effect_params(10, 100, 1),
                                    bytes.fromhex("01 00 ff8c00")])
    run(dev.refresh())
    assert dev.get_effect() == "starlight"
    candle = _light(CandleWarmerLamp, [bytes.fromhex("01 80 1e")])
    run(candle.refresh())
    assert sent(candle) == ["570f4a01"]


def test_light_segment_mode_is_colour() -> None:
    # mode 1 (segment colours): the app shows the colour tab (?)
    for cls in (StripLight3, RgbicwwStripLight, LightStrip):
        assert _light(cls, data={"color_mode": 1}).color_mode is ColorMode.RGB


# --- Candle Warmer Lamp (docs/candle-warmer-lamp.md; app 10.12, no device tested) ------


def test_candle_frames() -> None:
    # on / off: the 570F49 form we always sent; the app sends 570101 / 570102 (?)
    dev = _light(CandleWarmerLamp, [b"\x01", bytes.fromhex("01 80 1e")] * 2)
    run(dev.turn_on())
    run(dev.turn_off())
    assert sent(dev) == ["570f490101", "570f4a01", "570f490102", "570f4a01"]
    # brightness: the reply is the 3-byte status, no read afterwards
    dev = _light(CandleWarmerLamp, [bytes.fromhex("01 80 4b")])
    run(dev.set_brightness(75))
    assert sent(dev) == ["570f4901144b"] and dev.data == {"isOn": True, "brightness": 75}
    # no colour, no colour temperature, no effects
    for method, args in (("set_rgb", (50, 1, 2, 3)), ("set_color_temp", (50, 3000))):
        with pytest.raises(OperationError):
            run(getattr(_light(CandleWarmerLamp), method)(*args))
    assert _light(CandleWarmerLamp).effect_keys() == []


def test_candle_firmware_read() -> None:
    # 57000300 as the app sends it to the Candle; the other lights keep 570003
    dev = _light(CandleWarmerLamp, [bytes.fromhex("01 00 0b")])
    assert run(dev.read_firmware()) == 1.1
    assert sent(dev) == ["57000300"]
    for cls in (LightStrip, StripLight3, FloorLamp, NeonLamp, *RGBIC_LIGHTS):
        assert cls.firmware_command == "570003"


def test_candle_short_status() -> None:
    # 3 bytes are enough ([1] bit 7 on, [2] brightness); the rest is ignored
    for reply, data in (("01 80 1e", {"isOn": True, "brightness": 30}),
                        ("06 64", None),  # too short
                        ("80 00 64 ff ff", {"isOn": False, "brightness": 100})):
        dev = _light(CandleWarmerLamp, [bytes.fromhex(reply)])
        assert run(dev.read_status()) == data


@pytest.mark.parametrize(("status", "ok"), [
    (0x01, True), (0x06, True), (0x0C, True), (0x80, True), (0xFE, True),
    (0x00, False), (0x05, False), (0x07, False), (0x7F, False), (0xFF, False)])
def test_candle_reply_acceptance(status: int, ok: bool) -> None:
    dev = _light(CandleWarmerLamp, [bytes((status, 0x80, 0x1E))])
    assert run(dev.read_status()) == ({"isOn": True, "brightness": 30} if ok else None)


def test_candle_power_loss() -> None:
    dev = _light(CandleWarmerLamp, [bytes.fromhex("01 00 0a"), bytes.fromhex("01 02"),
                                    TIMER_REPLY, b"\x01", b"\x01", b"\x01"])
    run(dev.read_settings())
    assert dev.data["power_on_state"] == "off"
    for state in ("last_state", "on", "off"):
        run(dev.set_power_on_state(state))
    assert sent(dev)[3:] == ["570f490200", "570f490201", "570f490202"]
    dev = _light(CandleWarmerLamp, [b"\x05"])
    with pytest.raises(OperationError):
        run(dev.set_power_on_state("on"))


def test_candle_advertisement_timer_flag() -> None:
    adv = _strip_adv("011122b8", "09" "1e" "00")
    assert adv.model is Model.CANDLE_WARMER_LAMP
    assert adv.data == {"sequence_number": 9, "isOn": False, "brightness": 30,
                        "timer_running": False}
    assert _strip_adv("001122b8", "09" "e4" "80").data["timer_running"] is True


def test_candle_key_check_reads_the_status() -> None:
    # the Candle confirms a key with 570F4A01 and its own acceptance, not 5702
    dev = make(CandleWarmerLamp, [bytes.fromhex("06 80 1e")])
    run(dev.verify_key())
    assert sent(dev) == ["570f4a01"]
    dev = make(CandleWarmerLamp, [b"\x05"])
    with pytest.raises(OperationError):
        run(dev.verify_key())
    # the strips are unchanged: 5702
    dev = make(StripLight3, [bytes.fromhex("01 64 0a")])
    run(dev.verify_key())
    assert sent(dev) == ["5702"]


# ============================================================================
# Ceiling Light / Pro (docs/ceiling-lights.md sections 1-2; app 10.12, no device tested)
# ============================================================================

CEILINGS = (CeilingLight, CeilingLightPro)


def _ceiling(cls, replies=(), data: dict[str, Any] | None = None):
    device = make(cls, replies, data, encrypted=False)
    del device.update  # the class's update again
    return device


def _ceiling_mfr(byte10: int, brightness: int = 0x32, kelvin: int = 3000) -> bytes:
    return bytes.fromhex("aabbccddeeff") + bytes([7, brightness]) + kelvin.to_bytes(2, "big") \
        + bytes([byte10])


def test_ceiling_advertisement() -> None:
    # [7] brightness (full byte), [8..9] K, [10] bit 7 on, bit 6 night
    assert parse_ceiling(None, _ceiling_mfr(0x80)) == {
        "sequence_number": 7, "isOn": True, "brightness": 50, "color_mode": 0, "cw": 3000}
    night = parse_ceiling(None, _ceiling_mfr(0xC1, 0x14, 2700))
    assert night["color_mode"] == 1 and night["isOn"] and night["cw"] == 2700
    assert parse_ceiling(None, _ceiling_mfr(0x40))["isOn"] is False
    assert parse_ceiling(None, _ceiling_mfr(0x80, 0xE4))["brightness"] == 0xE4  # no mask
    assert "cw" not in parse_ceiling(None, _ceiling_mfr(0x80, kelvin=0xFFFF))
    assert parse_ceiling(None, _ceiling_mfr(0x80)[:10]) == {}


def test_ceiling_state_from_the_advertisement_only() -> None:
    for cls in CEILINGS:
        dev = _ceiling(cls)
        dev.merge(parse_ceiling(None, _ceiling_mfr(0xC0, 0x14, 2700)))
        assert dev.is_night_light_on() is True and dev.color_temp == 2700
        assert dev.color_mode is ColorMode.COLOR_TEMP
        dev.merge(parse_ceiling(None, _ceiling_mfr(0x80, 0x46, 4500)))
        assert dev.is_night_light_on() is False and dev.color_temp == 4500
        dev.merge({"isOn": False})
        assert dev.is_night_light_on() is False
        assert sent(dev) == []
        assert cls.refresh_on_sequence is False  # nothing to read on a new sequence
        assert _ceiling(cls).is_night_light_on() is None


def test_ceiling_unknown_modes() -> None:
    assert CeilingLightColorMode(4) is CeilingLightColorMode.UNKNOWN
    assert not hasattr(CeilingLightColorMode, "MUSIC")
    for mode in range(16):
        assert _ceiling(CeilingLight, data={"color_mode": mode}).color_mode in ColorMode


@pytest.mark.parametrize("status, ok", [
    (0x01, True), (0x06, True), (0x0C, True), (0x80, True), (0xFE, True),
    (0x00, False), (0x02, False), (0x05, False), (0x0E, False), (0x7F, False), (0xFF, False),
])
def test_ceiling_reply_acceptance(status: int, ok: bool) -> None:
    for cls in CEILINGS:
        assert _ceiling(cls)._accepted(bytes([status])) is ok


def test_ceiling_frames() -> None:
    day = {"isOn": True, "color_mode": 0, "brightness": 40, "cw": 3500}
    for cls in CEILINGS:
        # on / off as the app's switch action: keep type, brightness and K
        for method, frame in (("turn_on", "570f540101ff01ffffff"),
                              ("turn_off", "570f540102ff01ffffff")):
            dev = _ceiling(cls, [b"\x01"])
            run(getattr(dev, method)())
            assert sent(dev) == [frame]  # no read afterwards
        # brightness: daylight (00), keeping the last colour temperature
        dev = _ceiling(cls, [b"\x01"], day)
        run(dev.set_brightness(55))
        assert sent(dev) == ["570f5401010001370dac"]
        assert dev.data["brightness"] == 55 and dev.data["color_mode"] == 0
        # brightness + colour temperature: daylight
        dev = _ceiling(cls, [b"\x06"], day)
        run(dev.set_color_temp(60, 3000))
        assert sent(dev) == ["570f54010100013c0bb8"] and dev.color_temp == 3000
        # night light: always brightness 20 (0x14), the daylight K
        dev = _ceiling(cls, [b"\x01"], day)
        run(dev.set_night_light(True))
        assert sent(dev) == ["570f5401010101140dac"] and dev.is_night_light_on()
        # leaving it: the last daylight brightness and K, not 100 %
        dev.merge({"brightness": 1})  # what the night advertisement may say
        dev._exchange.side_effect = [b"\x01"]
        run(dev.set_night_light(False))
        assert sent(dev)[-1] == "570f5401010001280dac" and dev.is_night_light_on() is False
        # brightness changes in night mode leave it (type 00) (?)
        dev = _ceiling(cls, [b"\x01"] * 2, day)
        run(dev.set_night_light(True))
        run(dev.set_brightness(30))
        assert sent(dev)[-1] == "570f54010100011e0dac"
        # nothing known: 100 % and the default K
        dev = _ceiling(cls, [b"\x01"], {"color_mode": 1})
        run(dev.set_night_light(False))
        assert sent(dev) == ["570f5401010001640fa1"]


def test_ceiling_rejected_reply_reads_the_status() -> None:
    status = bytes.fromhex("01 c0 14 0a8c")  # on, night, 20 %, 2700 K
    dev = _ceiling(CeilingLight, [b"\x05", status], {"isOn": False, "color_mode": 0})
    with pytest.raises(OperationError):
        run(dev.set_brightness(50))
    assert sent(dev) == ["570f540101000132" + "0fa1", "570f5581"]
    assert dev.data["isOn"] and dev.is_night_light_on() and dev.color_temp == 2700


def test_ceiling_status_and_settings_reads() -> None:
    dev = _ceiling(CeilingLightPro, [bytes.fromhex("01 80 46 1194")])
    run(dev.update())
    assert sent(dev) == ["570f5581"]  # the status only, never the firmware
    assert dev.data == {"isOn": True, "color_mode": 0, "brightness": 70, "cw": 4500}
    now = 1_800_000_000
    timer = bytes.fromhex("01 01") + (now + 600).to_bytes(4, "big") + b"\x02"
    dev = _ceiling(CeilingLight, [bytes.fromhex("01 64 1f"), bytes.fromhex("01 01"), timer,
                                  bytes.fromhex("01 02")])
    with patch("time.time", return_value=now):
        run(dev.read_settings())
    assert sent(dev) == ["5702", "570f550301", "570f550204", "570f550302"]
    assert {k: dev.data[k] for k in ("firmware", "sound", "off_timer", "timer_turn_on",
                                     "power_on_state")} == {
        "firmware": 3.1, "sound": True, "off_timer": 10, "timer_turn_on": False,
        "power_on_state": "off"}
    # a read the light does not answer: no value, so no entity
    dev = _ceiling(CeilingLightPro, [bytes.fromhex("01 64 1f"), b"\x05", b"\x05", b"\x05"])
    run(dev.read_settings())
    assert "sound" not in dev.data and "power_on_state" not in dev.data
    # a past end time, or one beyond the app's range, is no timer
    for end in (now - 60, now + 30 * 3600, 0):
        reply = bytes.fromhex("01 01") + end.to_bytes(4, "big") + b"\x01"
        with patch("time.time", return_value=now):
            assert CeilingLight._parse_timer(reply)["off_timer"] == 0


SCENES = [("full_light", 100, 6200), ("midnight", 1, 2700), ("sleeping", 20, 2700),
          ("reading", 100, 6200), ("leisure", 50, 2700), ("dining", 70, 3000)]


def test_ceiling_scenes() -> None:
    for cls in CEILINGS:
        assert _ceiling(cls).effect_keys() == [key for key, _, _ in SCENES]  # the app's order
        for key, brightness, kelvin in SCENES:
            dev = _ceiling(cls, [b"\x01"], {"isOn": True, "color_mode": 1, "brightness": 20})
            run(dev.set_effect(key, 33))  # the scene's brightness wins
            assert sent(dev) == [f"570f5401010001{brightness:02x}{kelvin:04x}"]
            # exact match only; Reading has Full light's values, the first one wins
            assert dev.get_effect() == ("full_light" if key == "reading" else key)
        with pytest.raises(OperationError):
            run(_ceiling(cls).set_effect("christmas"))
    # no scene when the values differ, in night mode or when off
    for data in ({"isOn": True, "color_mode": 0, "brightness": 51, "cw": 2700},
                 {"isOn": True, "color_mode": 1, "brightness": 50, "cw": 2700},
                 {"isOn": False, "color_mode": 0, "brightness": 50, "cw": 2700}):
        assert _ceiling(CeilingLight, data=data).get_effect() is None
    assert _ceiling(CeilingLight, data={"isOn": True, "color_mode": 0, "brightness": 50,
                                        "cw": 2700}).get_effect() == "leisure"


def test_ceiling_settings_writes() -> None:
    dev = _ceiling(CeilingLight, [b"\x01"] * 2)
    run(dev.set_key_sound(True))
    run(dev.set_key_sound(False))
    assert sent(dev) == ["570f54030101", "570f54030102"] and dev.data["sound"] is False
    dev = _ceiling(CeilingLightPro, [b"\x01"])
    run(dev.set_power_on_state("last_state"))
    assert sent(dev) == ["570f54030200"]
    with pytest.raises(ValueError):
        run(dev.set_power_on_state("maybe"))
    dev = _ceiling(CeilingLight, [b"\x05"])
    with pytest.raises(OperationError):
        run(dev.set_key_sound(True))
    assert "sound" not in dev.data


def test_ceiling_timer_sets_the_clock_first() -> None:
    now = 1_800_000_000
    offset = round(time.localtime(now).tm_gmtoff / 3600) + 12
    dev = _ceiling(CeilingLight, [b"\x01"] * 4)
    with patch("time.time", return_value=now):
        run(dev.set_off_timer(30))
        run(dev.set_off_timer(0))
    assert sent(dev) == [
        f"57000503{offset:02x}{now:016x}", f"570f54020401{now + 1800:08x}02",
        f"57000503{offset:02x}{now:016x}", "570f5402040100000000" + "02",
    ]
    assert dev.data["off_timer"] == 0
    with pytest.raises(ValueError):
        run(dev.set_off_timer(24 * 60))


# ============================================================================
# RGBICWW Ceiling Light (docs/ceiling-lights.md sections 1, 3; app 10.12 JS codec)
# ============================================================================


def _cl2(replies=(), data: dict[str, Any] | None = None) -> RgbicwwCeilingLight:
    return _light(RgbicwwCeilingLight, replies, data)


def test_rgbicww_ceiling_advertisement() -> None:
    # [7] ring on + brightness, [8] timer bit 7 + ring mode, [10..11] white K,
    # [13] white on + brightness
    mfr = bytes.fromhex("aabbccddeeff" "09" "b2" "87" "00" "0fa0" "00" "c6")
    assert parse_rgbicww_ceiling(None, mfr) == {
        "sequence_number": 9, "isOn": True, "brightness": 0x32, "color_mode": 7,
        "timer_running": True, "cw": 4000, "main_isOn": True, "main_brightness": 0x46}
    off = parse_rgbicww_ceiling(None, bytes.fromhex("aabbccddeeff" "01" "1e" "02" "00" "0a8c"
                                                    "00" "14"))
    assert (off["isOn"], off["main_isOn"], off["main_brightness"], off["cw"]) == (
        False, False, 20, 2700)
    # short: the ring only; an impossible K is dropped
    short = parse_rgbicww_ceiling(None, bytes.fromhex("aabbccddeeff" "01" "9e" "02" "00" "ffff"))
    assert "main_isOn" not in short and "cw" not in short and short["isOn"]
    assert RgbicwwCeilingLight.model is Model.RGBICWW_CEILING_LIGHT


# 570F4A01: [1] bit 7 ring on, [2] ring bri, [3..5] RGB, [6] white on + bri, [7..8] K, [10] mode
CL2_STATUS = bytes.fromhex("01" "80" "50" "ff8000" "c6" "0fa0" "00" "02")


def test_rgbicww_ceiling_status() -> None:
    dev = _cl2([CL2_STATUS])
    run(dev.update())
    assert sent(dev) == ["570f4a01"]
    assert {k: dev.data[k] for k in (
        "isOn", "brightness", "main_isOn", "main_brightness", "cw", "color_mode")} == {
        "isOn": True, "brightness": 80, "main_isOn": True, "main_brightness": 70, "cw": 4000,
        "color_mode": 2}
    assert dev.rgb == (255, 128, 0) and dev.color_mode is ColorMode.RGB
    assert dev.color_temp is None and dev.main_color_temp == 4000


def test_rgbicww_ceiling_key_check_reads_the_status() -> None:
    # the light answers 5702 with 05; a key is confirmed with 570F4A01
    dev = make(RgbicwwCeilingLight, [CL2_STATUS])
    run(dev.verify_key())
    assert sent(dev) == ["570f4a01"]
    dev = make(RgbicwwCeilingLight, [b"\x05"])
    with pytest.raises(OperationError):
        run(dev.verify_key())


def test_rgbicww_ceiling_frames() -> None:
    cases = [
        # separate on / off: flag 1 << 7 | ring << 2 | white (0 keep, 1 on, 2 off)
        ("set_parts", (True, None), "570f49010181", {"main_isOn": True}),
        ("set_parts", (False, None), "570f49010182", {"main_isOn": False}),
        ("set_parts", (None, True), "570f49010184", {"isOn": True}),
        ("set_parts", (None, False), "570f49010188", {"isOn": False}),
        ("set_parts", (True, False), "570f49010189", {"main_isOn": True, "isOn": False}),
        ("turn_on", (), "570f49010184", {"isOn": True}),
        ("turn_off", (), "570f49010188", {"isOn": False}),
        # white
        ("set_main_brightness", (40,), "570f49010928", {"main_brightness": 40}),
        ("set_main_color_temp", (3000,), "570f4901100bb8", {"cw": 3000}),
        ("set_main", (60, 5000), "570f4901113c1388", {"main_brightness": 60, "cw": 5000}),
        # ring
        ("set_brightness", (30,), "570f4901141e", {"brightness": 30}),
        ("set_rgb", (50, 255, 0, 16), "570f49011232ff001000ff", {"brightness": 50, "r": 255}),
    ]
    for method, args, frame, expect in cases:
        for status in (0x01, 0x06, 0x0C, 0x0E, 0x80):
            dev = _cl2([bytes([status])])
            run(getattr(dev, method)(*args)), (method, status)
            assert sent(dev) == [frame], method  # no read afterwards
            assert {k: dev.data[k] for k in expect} == expect, method
    # not accepted: the status is read instead of assuming
    dev = _cl2([b"\x05", CL2_STATUS])
    with pytest.raises(OperationError):
        run(dev.set_main(60, 5000))
    assert sent(dev) == ["570f4901113c1388", "570f4a01"] and dev.data["cw"] == 4000
    # whole light: 5701, then the status (which parts come on is the light's choice)
    dev = _cl2([b"\x01", CL2_STATUS])
    run(dev.set_power(True))
    assert sent(dev) == ["570101", "570f4a01"]
    with pytest.raises(OperationError):
        run(_cl2().set_color_temp(50, 3000))
    with pytest.raises(ValueError):
        run(_cl2().set_main(50, 2000))


@pytest.mark.parametrize("status, ok", [
    (0x01, True), (0x06, True), (0x0C, True), (0x0E, True), (0x80, True), (0xFE, True),
    (0x00, False), (0x02, False), (0x05, False), (0x0D, False), (0x7F, False), (0xFF, False),
])
def test_rgbicww_ceiling_reply_acceptance(status: int, ok: bool) -> None:
    assert _cl2()._accepted(bytes([status])) is ok


def test_rgbicww_ceiling_effects_and_settings() -> None:
    dev = _cl2()
    assert dev.effect_keys() == [p.key for p in RGBIC_EFFECTS]  # the strips' list and keys
    dev = _cl2([b"\x01"] * 3 + [CL2_STATUS[:10] + b"\x07"], {"brightness": 40})
    run(dev.set_effect("romance"))
    assert sent(dev) == ["570f490d01350100ff10ee", "570f490d0364", "570f4a01"]
    # with the effect speed known, an effect keeps it instead of the preset's 250
    dev = _cl2([b"\x01"] * 3 + [CL2_STATUS[:10] + b"\x07"], {"effect_speed": 3})
    run(dev.set_effect("dream"))
    assert sent(dev)[-2:] == ["570f490d0303", "570f4a01"]
    # settings: firmware, power-loss, timer (refused here), effect speed (no music)
    dev = _cl2([bytes.fromhex("01 00 0b"), bytes.fromhex("01 01"), b"\x05",
                bytes.fromhex("01 0035 80 01")])
    run(dev.read_settings())
    assert sent(dev) == ["570003", "570f4a02", "570f4a05", "570f4a0d02"]
    assert "off_timer" not in dev.data
    assert (dev.data["firmware"], dev.data["power_on_state"], dev.data["effect_speed"]) == (
        1.1, "on", 128)
    dev = _cl2([b"\x01"] * 2)
    run(dev.set_power_on_state("off"))
    run(dev.set_effect_speed(200))
    assert sent(dev) == ["570f490202", "570f490d03c8"]


def test_rgbicww_ceiling_timer() -> None:
    """End time, then action (1 on, 2 off) and fade of the ring and of the white light."""
    now = 1_800_000_000
    with patch("time.time", return_value=now):
        dev = _cl2([b"\x01"] * 2, {"timer_fade": "300"})
        run(dev.set_off_timer(10))
        run(dev.set_off_timer(0))
        assert sent(dev) == [f"570f4905{now + 600:08x}02012c02012c", "570f49050000000002012c02012c"]
        assert dev.data["off_timer"] == 0 and dev.data["timer_running"] is False

        def read(end: int, parts: str) -> dict[str, Any]:
            return _cl2()._parse_timer(bytes.fromhex(f"01 0000000000 {end:08x} {parts}"))

        assert read(now + 61, "02 0000 02 001e") == {"off_timer": 2, "timer_fade": "30"}
        assert read(now + 60, "02 003c 01 0000") == {"off_timer": 1, "timer_fade": "60"}
        assert read(now + 60, "01 0000 00 0000") == {"off_timer": 0}  # turns the ring on
        assert read(now - 60, "02 0000 02 0000") == {"off_timer": 0, "timer_fade": "0"}


# ============================================================================
# Color Bulb (docs/color-bulb.md; app 10.12, no device tested)
# ============================================================================


def _bulb(replies=(), data: dict[str, Any] | None = None) -> ColorBulb:
    device = make(ColorBulb, replies, data, encrypted=False)
    del device.update  # the class's update again
    return device


def _bulb_mfr(byte7: int, byte8: int, *rest: int) -> bytes:
    return MAC + bytes([0x2A, byte7, byte8, *rest])


def test_bulb_advertisement() -> None:
    # 9 bytes are enough: [7] bit 7 on + brightness, [8] bit 7 timer + mode
    assert parse_bulb(None, _bulb_mfr(0xB2, 0x01)) == {
        "sequence_number": 0x2A, "isOn": True, "brightness": 50, "color_mode": 1,
        "timer_running": False}
    assert parse_bulb(None, _bulb_mfr(0xB2, 0x01)[:8]) == {}
    # 10 bytes, mode 3: brightness from [9] & 0x7F (bit 7 is Wi-Fi)
    dyn = parse_bulb(None, _bulb_mfr(0xB2, 0x83, 0x80 | 20))
    assert dyn["brightness"] == 20 and dyn["color_mode"] == 3 and dyn["timer_running"]
    # [9] is not the brightness in other modes
    assert parse_bulb(None, _bulb_mfr(0xB2, 0x02, 0x80 | 20))["brightness"] == 50
    # mode 4: preset index from [10] >> 2; absent with 10 bytes
    loop = parse_bulb(None, _bulb_mfr(0x80 | 60, 0x04, 0x80, 5 << 2 | 0x03))
    assert loop["color_mode"] == 4 and loop["preset_index"] == 5
    assert "preset_index" not in parse_bulb(None, _bulb_mfr(0xB2, 0x04, 0x00))
    # mode 6 (music) and the mode bits only
    assert parse_bulb(None, _bulb_mfr(0x32, 0xFE))["color_mode"] == 6


def test_bulb_modes_never_fail() -> None:
    assert BulbColorMode(4) is BulbColorMode.LOOP
    assert BulbColorMode(7) is BulbColorMode.UNKNOWN
    expected = {1: ColorMode.COLOR_TEMP, 2: ColorMode.RGB, 3: ColorMode.EFFECT,
                4: ColorMode.EFFECT, 5: ColorMode.EFFECT, 6: ColorMode.EFFECT}
    for mode in range(256):
        dev = _bulb(data={"color_mode": mode})
        assert dev.color_mode is expected.get(mode, ColorMode.OFF), mode


# 570F4801: [1] on, [2] brightness, [3..5] RGB, [6..7] K, [8] mode, [9] preset index
BULB_STATUS = bytes.fromhex("01 80 32 ff8000 0bb8 03 02")


def test_bulb_status() -> None:
    dev = _bulb([BULB_STATUS])
    run(dev.update())
    assert sent(dev) == ["570f4801"]  # the status only, never the firmware
    assert dev.data == {"isOn": True, "brightness": 50, "r": 255, "g": 128, "b": 0,
                        "cw": 3000, "color_mode": 3, "preset_index": 2}
    assert dev.rgb == (255, 128, 0) and dev.color_temp == 3000
    # [8] == FF: [10] when present ...
    dev = _bulb([BULB_STATUS[:8] + bytes([0xFF, 0x01, 0x04])])
    run(dev.update())
    assert dev.data["color_mode"] == 4 and dev.data["preset_index"] == 0xFF  # mode > 3
    # ... else white when K > 0, colour otherwise
    dev = _bulb([BULB_STATUS[:8] + bytes([0xFF, 0x00])])
    run(dev.update())
    assert dev.data["color_mode"] == 1 and dev.data["preset_index"] == 0
    dev = _bulb([BULB_STATUS[:6] + bytes([0, 0, 0xFF, 0xFF])])
    run(dev.update())
    assert dev.data["color_mode"] == 2 and dev.data["preset_index"] == 0xFF
    # shorter than 10 bytes, or not accepted: nothing
    for reply in (BULB_STATUS[:9], b"\x05" + BULB_STATUS[1:]):
        dev = _bulb([reply])
        run(dev.update())
        assert dev.data == {}


@pytest.mark.parametrize("status, ok", [
    (0x01, True), (0x06, True), (0x0C, True), (0x80, True), (0x81, True), (0xFE, True),
    (0x00, False), (0x02, False), (0x05, False), (0x07, False), (0x7F, False), (0xFF, False),
])
def test_bulb_reply_acceptance(status: int, ok: bool) -> None:
    assert _bulb()._accepted(bytes([status])) is ok


def test_bulb_reads_nothing_after_a_command() -> None:
    for method, args, frame, state in (
        ("turn_on", (), "570f470101", {"isOn": True}),
        ("turn_off", (), "570f470102", {"isOn": False}),
        ("set_brightness", (55,), "570f47011437", {"brightness": 55}),
        ("set_color_temp", (60, 3000), "570f4701133c0bb8",
         {"brightness": 60, "cw": 3000, "color_mode": 1}),
        ("set_rgb", (70, 1, 2, 3), "570f47011246010203",
         {"brightness": 70, "r": 1, "g": 2, "b": 3, "color_mode": 2}),
    ):
        dev = _bulb([b"\x06"])  # 06 is a success too
        run(getattr(dev, method)(*args))
        assert sent(dev) == [frame], method
        assert state.items() <= dev.data.items(), method
    assert dev.rgb == (1, 2, 3) and dev.color_mode is ColorMode.RGB
    # a reply that is not accepted: read the status to learn what happened
    dev = _bulb([b"\x05", BULB_STATUS])
    with pytest.raises(OperationError):
        run(dev.set_brightness(20))
    assert sent(dev) == ["570f47011414", "570f4801"] and dev.data["brightness"] == 50


def test_bulb_sequence_after_own_command_reads_nothing() -> None:
    dev = _bulb([b"\x01", BULB_STATUS, BULB_STATUS])
    run(dev.turn_on())
    run(dev.refresh())  # the advertisement that echoes our command
    assert sent(dev) == ["570f470101"]
    dev._last_sent -= 60  # later: a change made elsewhere
    run(dev.refresh())
    assert sent(dev) == ["570f470101", "570f4801"]


# docs section 3: counts [5] dynamic (incl. the rainbow), header per preset, loop list
PRESET_COUNTS = bytes.fromhex("01 00 00 02 03 05")


def _header(index: int, speed: int, *modes: int) -> bytes:
    return bytes([1, 0, index, speed, len(modes), *(m + 1 for m in modes)])


def test_bulb_preset_header() -> None:
    preset = parse_preset_header(_header(3, 80, 0, 1, 2, 3, 4))
    assert preset == DynamicPreset(3, 80, ("fade_in", "fade_out", "display", "breath", "flash"))
    assert preset.key == "preset_3"
    assert parse_preset_header(b"\x01\x00\x03\x50") is None  # too short
    # a mode byte 0 (or past the list) is taken as fade in, like the app's max(0, b - 1)
    assert parse_preset_header(bytes([1, 0, 1, 50, 2, 0, 9])).modes == ("fade_in", "fade_in")


def test_bulb_effect_list_from_the_presets() -> None:
    dev = _bulb([PRESET_COUNTS, _header(1, 50, 3), _header(2, 20, 4),
                 _header(3, 80, 0, 3), _header(4, 10, 2), bytes.fromhex("01 02 01 03")])
    # before the first read: the three effects of the old fixed list
    assert dev.get_effect_list == ["colorful", "flickering", "breathing"]
    run(dev.read_presets())
    assert sent(dev) == ["570f480400", "570f4804030101", "570f4804030102",
                         "570f4804030103", "570f4804030104", "570f480404"]
    assert dev.get_effect_list == ["colorful", "flickering", "breathing", "preset_3",
                                   "preset_4", "loop"]
    assert dev.preset_modes() == {
        "colorful": ["fade_in"], "flickering": ["breath"], "breathing": ["flash"],
        "preset_3": ["fade_in", "breath"], "preset_4": ["display"]}
    assert dev.data["loop_count"] == 2 and dev.data["preset_count"] == 5
    # no user preset, no loop: only the rainbow
    dev = _bulb([bytes.fromhex("01 00 00 00 00 01"), bytes.fromhex("01 00")])
    run(dev.read_presets())
    assert dev.get_effect_list == ["colorful"]
    # a failed read keeps the last list
    dev = _bulb([b"\x05"])
    run(dev.read_presets())
    assert dev.presets is None and dev.get_effect_list == ["colorful", "flickering", "breathing"]


def test_bulb_effect_frames() -> None:
    for effect, frame, mode, index in (
        ("colorful", "570f4701010300", 3, 0), ("flickering", "570f4701010301", 3, 1),
        ("breathing", "570f4701010302", 3, 2), ("preset_3", "570f4701010303", 3, 3),
        ("preset_1", "570f4701010301", 3, 1),  # alias of flickering
        ("Colorful", "570f4701010300", 3, 0), ("loop", "570f47010104", 4, None),
    ):
        dev = _bulb([b"\x01"], {"color_mode": 1, "isOn": False})
        run(dev.set_effect(effect, 30)), effect  # the brightness is not sent
        assert sent(dev) == [frame], effect
        assert dev.data["color_mode"] == mode and dev.data["isOn"]
        assert dev.get_effect() == ("loop" if index is None else
                                    ("colorful", "flickering", "breathing", "preset_3")[index])
    # a preset the bulb does not have, once the list is known
    dev = _bulb([], {"color_mode": 1})
    dev._state["presets"] = [RAINBOW]
    for effect in ("breathing", "preset_9", "nope"):
        with pytest.raises(OperationError):
            run(dev.set_effect(effect))
    assert sent(dev) == []


def test_bulb_effect_from_the_device() -> None:
    cases = [({"color_mode": 3, "preset_index": 0}, "colorful"),
             ({"color_mode": 3, "preset_index": 2}, "breathing"),
             ({"color_mode": 3, "preset_index": 7}, "preset_7"),
             ({"color_mode": 3, "preset_index": 0xFF}, None),
             ({"color_mode": 3}, None),
             ({"color_mode": 4, "preset_index": 1}, "loop"),
             ({"color_mode": 5, "preset_index": 1}, None),  # no preset selected (?)
             ({"color_mode": 6}, "music"),
             ({"color_mode": 1, "preset_index": 1}, None),  # a white preset index
             ({"color_mode": 2, "preset_index": 1}, None)]
    for data, effect in cases:
        assert _bulb(data=data).get_effect() == effect, data
    # the status read gives the index; a colour command clears it
    dev = _bulb([BULB_STATUS, b"\x01"])
    run(dev.update())
    assert dev.get_effect() == "breathing"
    run(dev.set_rgb(50, 1, 2, 3))
    assert dev.get_effect() is None


# 570F480601: minutes / Wh for the day, 7 days, month (2 B BE each)
USAGE_REPLY = bytes.fromhex("01 003c 0005 01a4 0023 0708 0096")
BULB_TIMER = bytes.fromhex("01 0000000000") + (1_800_000_600).to_bytes(4, "big") \
    + bytes.fromhex("00 01 012c")


def test_bulb_settings_read() -> None:
    dev = _bulb([bytes.fromhex("01 64 1f"), bytes.fromhex("01 02"), BULB_TIMER,
                 bytes.fromhex("01 00 00 00 00 02"), _header(1, 50, 3), bytes.fromhex("01 00"),
                 b"\x01", USAGE_REPLY])
    with patch("time.time", return_value=1_800_000_000), \
            patch("time.localtime", return_value=time.struct_time((2027, 1, 1, 0, 0, 0, 0, 1, 0,
                                                                     "CET", 3600))):
        run(dev.read_settings())
    assert sent(dev) == ["570003", "570f4802", "570f4805", "570f480400", "570f4804030101",
                         "570f480404", "570005020d", "570f480601"]
    assert {k: dev.data[k] for k in ("firmware", "power_on_state", "off_timer",
                                     "timer_fade")} == {
        "firmware": 3.1, "power_on_state": "off", "off_timer": 10, "timer_fade": "300"}
    assert dev.get_effect_list == ["colorful", "flickering"]
    assert {k: dev.data[k] for k in USAGE_KEYS} == {
        "usage_day_time": 60, "usage_day_energy": 5, "usage_week_time": 420,
        "usage_week_energy": 35, "usage_month_time": 1800, "usage_month_energy": 150}


def test_bulb_settings_read_skips_what_is_not_answered() -> None:
    dev = _bulb([b"\x05"] * 4 + [b"\x05", b"\x01", USAGE_REPLY[:12]])
    run(dev.read_settings())
    assert not {"firmware", "power_on_state", "off_timer", "loop_count",
                *USAGE_KEYS} & set(dev.data)
    # a refused time zone does not stop the usage read
    dev = _bulb([b"\x05", USAGE_REPLY])
    assert run(dev.read_usage())["usage_month_energy"] == 150
    assert sent(dev)[1] == "570f480601"


def test_bulb_time_zone_frame() -> None:
    for offset_s, frame in ((0, "570005020c"), (2 * 3600, "570005020e"),
                            (-5 * 3600, "5700050207"), (int(5.5 * 3600), "5700050212")):
        dev = _bulb([b"\x01"])
        with patch("time.localtime", return_value=time.struct_time(
                (2027, 1, 1, 0, 0, 0, 0, 1, 0, "X", offset_s))):
            assert run(dev.sync_time_zone())
        assert sent(dev) == [frame]


def test_bulb_settings_writes() -> None:
    for state, frame in (("last_state", "570f470200"), ("on", "570f470201"),
                         ("off", "570f470202")):
        dev = _bulb([b"\x01"])
        run(dev.set_power_on_state(state))
        assert sent(dev) == [frame] and dev.data["power_on_state"] == state
    # sleep timer: end time (Unix s), 00 turn off, fade flag, fade s; 0 deletes it
    dev = _bulb([b"\x01", b"\x01"], {"timer_fade": "300"})
    with patch("time.time", return_value=1_800_000_000):
        run(dev.set_off_timer(10))
    run(dev.set_off_timer(0, fade=0))
    assert sent(dev) == ["570f4705" + f"{1_800_000_600:08x}" + "0001012c",
                         "570f4705000000000000" + "0000"]
    assert dev.data["timer_running"] is False
    with pytest.raises(OperationError):
        run(_bulb([b"\x05"]).set_power_on_state("on"))
    with pytest.raises(ValueError):
        run(_bulb().set_off_timer(10, fade=7))


def test_bulb_never_sends_unsafe_frames() -> None:
    """No OTA, Wi-Fi, reset or preset-memory write (570F4704) from any method."""
    dev = _bulb(lambda _cmd: b"\x01" + bytes(14), {"color_mode": 3})
    run(dev.read_settings())
    for method, args in (("turn_on", ()), ("set_effect", ("colorful",)),
                         ("set_effect", ("loop",)), ("set_power_on_state", ("on",)),
                         ("set_off_timer", (5,))):
        run(getattr(dev, method)(*args))
    assert not [c for c in sent(dev) if c.startswith("570f4704")]


# ============================================================================
# Remotes (docs/remotes.md; app 10.12, no remote tested)
# ============================================================================


def _remote_adv(service: str, mfr: str | None = None):
    return parse(BLE, AdvertisementData(
        None, {2409: bytes.fromhex(mfr)} if mfr else {},
        {"0000fd3d-0000-1000-8000-00805f9b34fb": bytes.fromhex(service)}, [], None, -60, ()))


@pytest.mark.parametrize(("service", "battery"), [
    ("27 00 5a", 90),  # normal
    ("07 00 d5", 85),  # pair mode; bit 7 of [2] is not battery
    ("27 20 3c", 60),  # encrypted (svc[1] bit 5): same advertisement layout
])
def test_universal_remote_advertisement(service: str, battery: int) -> None:
    # manufacturer data is ignored, as in the app: its [7] once gave a wrong battery
    adv = _remote_adv(service, "aabbccddeeff 0000 ff 00")
    assert adv is not None and adv.model is Model.UNIVERSAL_REMOTE
    assert adv.data == {"battery": battery}


@pytest.mark.parametrize(("service", "battery"), [
    ("62 00 5a", 90),  # normal
    ("42 00 d5", 85),  # pair mode
    ("e2 00 3c", 60),  # encrypted: svc[0] bit 7
    ("62 20 3c", 60),  # encrypted: svc[1] bit 5
])
def test_remote_advertisement(service: str, battery: int) -> None:
    adv = _remote_adv(service)
    assert adv is not None and adv.model is Model.REMOTE
    assert adv.data == {"battery": battery}


# --- hubs (docs/hubs.md; SwitchBot app 10.12, no hub tested) --------------------------


def _hub_mfr(b12: int, b13: int, b14: int, b15: int, b16: int = 0) -> bytes:
    return bytes.fromhex("aabbccddeeff") + bytes((0x2A, 0, 0, 0, 0, 0)) + bytes((b12, b13, b14, b15, b16))


def test_hub2_advertisement() -> None:
    # 23.4 °C, 45 %, light level 17, no alert, °C, plain firmware
    d = parse_hub2(b"\x76\x00", _hub_mfr(0x11, 0x04, 0x80 | 23, 45))
    assert d == {
        "climate_sensor_fault": False, "temperature_alert": "none", "humidity_alert": "none",
        "temperature_unit": "celsius", "temperature": 23.4, "humidity": 45,
        "lightLevel": 17, "illuminance": 707, "encrypted": False,
    }


def test_hub2_sensor_cable_missing_hides_the_reading() -> None:
    d = parse_hub2(b"\x76\x20", _hub_mfr(0x20 | 3, 0x04, 0x80 | 23, 45))
    assert d["climate_sensor_fault"] is True and d["encrypted"] is True
    assert "temperature" not in d and "humidity" not in d
    assert d["lightLevel"] == 3  # the light sensor is in the hub itself


def test_hub_zero_reading_is_kept() -> None:
    # the meters drop 0.0 °C / 0 % as a placeholder; the hubs flag a missing sensor instead
    d = parse_hub_mini_matter(None, _hub_mfr(0, 0, 0x80, 0))
    assert d["temperature"] == 0.0 and d["humidity"] == 0
    assert str(parse_hub_mini_matter(None, _hub_mfr(0, 0, 0, 0))["temperature"]) == "0.0"


@pytest.mark.parametrize(("b13", "temperature", "humidity"), [
    (0b01_00_0000, "low", "none"),
    (0b10_00_0000, "high", "none"),
    (0b00_01_0000, "none", "low"),
    (0b00_10_0000, "none", "high"),
    (0b11_11_0000, "other", "other"),
])
def test_hub_alert_states(b13: int, temperature: str, humidity: str) -> None:
    d = parse_hub_mini_matter(None, _hub_mfr(0, b13 | 5, 0x80 | 20, 0x80 | 50))
    assert (d["temperature_alert"], d["humidity_alert"]) == (temperature, humidity)
    assert d["temperature"] == 20.5 and d["humidity"] == 50  # alert bits leave the reading alone
    assert d["temperature_unit"] == "fahrenheit"


def test_hub3_advertisement() -> None:
    d = parse_hub3(None, _hub_mfr(0x13, 0x02, 0x00 | 4, 60, 0x80))
    assert d["lightLevel"] == 10 and d["illuminance"] == 1023  # level 19 capped at 10
    assert d["temperature"] == -4.2 and d["humidity"] == 60
    assert d["motion_detected"] is True and d["sequence_number"] == 0x2A
    assert "encrypted" not in d  # Hub 3 is plain
    d = parse_hub3(None, _hub_mfr(0x20 | 0x05, 0, 0x80 | 20, 50))
    assert d["climate_sensor_fault"] is True and "temperature" not in d
    assert d["lightLevel"] == 5


def _hub2(replies, data=None):
    return make(Hub2, replies, {"encrypted": False, **(data or {})}, encrypted=False)


def test_hub2_settings_read() -> None:
    hub = _hub2([
        bytes.fromhex("01 25 95 2d 07 01"),  # status: alert active, buttons switch the backlight
        bytes.fromhex("01 02 01 02 02 01"),  # lights
        bytes.fromhex("01 33 9e 46 52 05 1e 02 00"),  # alerts
        bytes.fromhex("01 02"),  # °F
        bytes.fromhex("01 01 16 1e 07 00"),  # do-not-disturb 22:30-07:00
        bytes.fromhex("01 32"),  # panel brightness (auto brightness is off)
        bytes.fromhex("01 00 01 01 02"),  # screen: clock, 12 h, style 2
        bytes.fromhex("01 01"),  # rounded values
    ])
    run(hub.read_settings())
    assert sent(hub) == ["570f5781", "570f5701", "570f5702", "570f5703", "570f570b06",
                         "570f5706", "570f5709", "570f570c"]
    assert {k: hub.data[k] for k in (
        "alarm_active", "climate_sensor_fault", "button_backlight_control", "status_light",
        "reading_backlight", "button_backlight", "auto_brightness", "alarm_sound",
        "temperature_alarm_enabled", "humidity_alarm_enabled", "temperature_alarm_high",
        "temperature_alarm_low", "humidity_alarm_high", "humidity_alarm_low", "alarm_signal",
        "temperature_unit", "dnd_enabled", "dnd_start", "dnd_end", "panel_brightness",
        "screen_source", "clock_12h", "clock_style", "rounded_values")} == {
        "alarm_active": True, "climate_sensor_fault": False, "button_backlight_control": True,
        "status_light": "when_controlled", "reading_backlight": True, "button_backlight": False,
        "auto_brightness": False, "alarm_sound": True,
        "temperature_alarm_enabled": True, "humidity_alarm_enabled": True,
        "temperature_alarm_high": 30.5, "temperature_alarm_low": -5.2,
        "humidity_alarm_high": 70, "humidity_alarm_low": 30, "alarm_signal": 2,
        "temperature_unit": "fahrenheit", "dnd_enabled": True, "dnd_start": "22:30",
        "dnd_end": "07:00", "panel_brightness": 50, "screen_source": "clock",
        "clock_12h": 1, "clock_style": 2, "rounded_values": True,
    }


@pytest.mark.parametrize(("reply", "source"), [
    ("01 00 00", "own_reading"),
    ("01 00 01 00 01", "clock"),
    ("01 05 aa bb cc dd ee ff", "other_meter"),
])
def test_hub2_screen_source(reply: str, source: str) -> None:
    assert parse_screen_source(bytes.fromhex(reply))["screen_source"] == source


@pytest.mark.parametrize(("method", "args", "frame"), [
    ("set_status_light", ("always",), "570f56020101"),
    ("set_status_light", ("when_controlled",), "570f56020102"),
    ("set_status_light", ("off",), "570f56020103"),
    ("set_light_option", ("reading_backlight", False), "570f56020202"),
    ("set_light_option", ("button_backlight", True), "570f56020301"),
    ("set_light_option", ("auto_brightness", False), "570f56020402"),
    ("set_light_option", ("alarm_sound", True), "570f56020501"),
    ("set_light_option", ("button_backlight_control", False), "570f56020602"),
    ("set_units", ("fahrenheit",), "570f560402"),
    ("set_units", ("celsius",), "570f560401"),
    ("set_panel_brightness", (80,), "570f560950"),
    ("set_screen_source", ("own_reading",), "570f560c0000"),
    ("set_screen_source", ("clock",), "570f560c00010102"),  # 12 h and style kept
    ("set_rounded_values", (True,), "570f560e01"),
    ("set_dnd", (True, "23:05", "06:45"), "570f560f04011705062d"),
    ("silence_alarm", (), "570f5607"),
])
def test_hub2_writes(method: str, args: tuple, frame: str) -> None:
    hub = _hub2([b"\x01"], {"clock_12h": 1, "clock_style": 2})
    run(getattr(hub, method)(*args))
    assert sent(hub) == [frame]


def test_hub2_write_limits() -> None:
    hub = _hub2([])
    with pytest.raises(ValueError):
        run(hub.set_panel_brightness(0))
    with pytest.raises(OperationError):
        run(hub.set_screen_source("other_meter"))  # needs another meter's MAC: the app
    with pytest.raises(ValueError):
        run(hub.set_dnd(start="24:00"))
    assert sent(hub) == []


# the account's form: the first byte, six, four (two digits each)
REMOTE_ID = "01-202612201234-56789012"


def test_hub2_remote_id_is_digit_pairs() -> None:
    assert remote_id_bytes(REMOTE_ID) == bytes([1, 20, 26, 12, 20, 12, 34, 56, 78, 90, 12])
    for bad in ("01-2026", "AB-202612201234-56789012", "01-202612201234-5678901234"):
        with pytest.raises(OperationError):
            remote_id_bytes(bad)


@pytest.mark.parametrize(("reply", "state"), [
    ("01 00 00 00 00 00 12 34", "stored"),
    ("01 01 00 00 00 00 12 34", "damaged"),  # error bit: the app copies it again
    ("01 00 00 00 00 00 00 00", "missing"),  # no length
    ("01", "missing"),
])
def test_hub2_stored_remote_state(reply: str, state: str) -> None:
    assert parse_stored_remote(bytes.fromhex(reply)) == state


def test_hub2_sends_a_stored_key_after_asking_for_the_remote() -> None:
    ident = remote_id_bytes(REMOTE_ID).hex()
    hub = _hub2([bytes.fromhex("01 00 00 00 00 00 12 34"), b"\x01"])
    run(hub.send_stored_key(REMOTE_ID, 0x0102A0, 0x0160))
    assert sent(hub) == ["570f57080103" + ident, "570f560b" + ident + "0102a0" + "0160"]
    # a remote the hub does not hold (or holds broken): nothing is sent
    for reply, key in (("01 00 00 00 00 00 00 00", "remote_missing"),
                       ("01 01 00 00 00 00 12 34", "remote_damaged")):
        hub = _hub2([bytes.fromhex(reply)])
        with pytest.raises(OperationError) as err:
            run(hub.send_stored_key(REMOTE_ID, 0, 96))
        assert err.value.key == key and len(sent(hub)) == 1
    with pytest.raises(ValueError):
        run(_hub2([]).send_stored_key(REMOTE_ID, 0, 0))
    # never the delete frames
    assert not any(c.startswith("570f560a") for c in sent(hub))


@pytest.mark.parametrize(("offset", "frames"), [
    (3600, ["570f560f0065a0bc00", "570f560f0100000e10"]),  # UTC+1: east
    (0, ["570f560f0065a0bc00", "570f560f0180000000"]),  # UTC counts as west
    (-5 * 3600, ["570f560f0065a0bc00", "570f560f0180004650"]),
])
def test_hub_clock_sync(offset: int, frames: list[str]) -> None:
    hub = _hub2([b"\x01", b"\x01"])
    run(hub.sync_clock(0x65A0BC00, offset))
    assert sent(hub) == frames


def test_hub_calibration_uses_the_meter_bytes() -> None:
    hub = make(HubMiniMatter, [bytes.fromhex("01 81 03 05"), b"\x01",
                               bytes.fromhex("01 01 85 05")], encrypted=False)
    assert run(hub.get_calibration()).as_dict() == {"temperature": 1.5, "humidity": -3}
    assert run(hub.set_calibration(-1.5, 5)).as_dict() == {"temperature": -1.5, "humidity": 5}
    assert sent(hub) == ["570f5704", "570f5605018505", "570f5704"]


def test_hub_mini_matter_reads_only_its_settings() -> None:
    hub = make(HubMiniMatter, [
        bytes.fromhex("01 15 95 2d 00 00"),  # sensor cable missing
        bytes.fromhex("01 03 00 00 00 00"),  # status light off
        b"\x05",  # alert read refused: skipped
        bytes.fromhex("01 01"),
        bytes.fromhex("01 00 00 00 00 00"),
    ], {"encrypted": False}, encrypted=False)
    settings = run(hub.read_settings())
    assert sent(hub) == ["570f5781", "570f5701", "570f5702", "570f5703", "570f570b06"]
    assert settings == {
        "alarm_active": False, "climate_sensor_fault": True, "status_light": "off",
        "temperature_unit": "celsius", "dnd_enabled": False, "dnd_start": "00:00",
        "dnd_end": "00:00",
    }


def _hub3(replies, data=None):
    return make(Hub3, replies, data, encrypted=False)


def test_hub3_settings_read() -> None:
    hub = _hub3([
        bytes.fromhex("01 04 00 4b 1e 01 82 3c 01 83 00 01"),  # 570F7301
        bytes.fromhex("01 80 01"),  # 12 h, style 1
        bytes.fromhex("01 06"),  # °F + g/m³
        b"\x05",  # do-not-disturb read refused: skipped
    ], {"dnd_enabled": True})
    settings = run(hub.read_settings())
    assert sent(hub) == ["570f7301", "570f570b08", "570f5703", "570f570b06"]
    assert settings == {
        "language": "german", "auto_brightness": False, "screen_brightness": 75,
        "button_brightness": 30, "beep_enabled": True, "standby_screen": True,
        "standby_view": "clock", "standby_time": "60", "approach_wake": True,
        "detection_sensitivity": "high", "auto_dim": "never", "dim_in_dark": True,
        "time_format": "12h", "clock_style": 1,
        "temperature_unit": "fahrenheit", "humidity_unit": "absolute",
    }
    assert hub.data["dnd_enabled"] is True  # not re-read: kept


@pytest.mark.parametrize(("method", "args", "frame"), [
    ("set_language", ("dutch",), "570f72020108"),
    ("set_language", ("chinese_traditional",), "570f7202010b"),
    ("set_auto_brightness", (True,), "570f72020201ffff"),
    ("set_brightness", ("screen_brightness", 100), "570f720202ff64ff"),
    ("set_brightness", ("button_brightness", 1), "570f720202ffff01"),
    ("set_key_sound", (False,), "570f72020300"),
    ("set_standby", (True,), "570f72020482ff"),  # view kept: clock
    ("set_standby", (None, "home"), "570f72020401ff"),  # standby kept: off
    ("set_standby_time", ("90",), "570f720204ff5a"),
    ("set_approach_wake", (True,), "570f72020501ff"),
    ("set_detection_sensitivity", ("low",), "570f720205ff81"),
    ("set_auto_dim", ("15",), "570f720206 0f ff"),
    ("set_auto_dim", ("never",), "570f72020600ff"),
    ("set_dim_in_dark", (False,), "570f720206ff00"),
    ("set_time_format", (True,), "570f560f068002"),  # style kept
    ("set_units", ("celsius", "absolute"), "570f560405"),
    ("set_units", ("fahrenheit",), "570f560402"),  # humidity unit kept: %
])
def test_hub3_writes(method: str, args: tuple, frame: str) -> None:
    hub = _hub3([b"\x01"], {"standby_screen": False, "standby_view": "clock", "clock_style": 2,
                            "humidity_unit": "percent"})
    run(getattr(hub, method)(*args))
    assert sent(hub) == [frame.replace(" ", "")]


def test_hub3_write_limits() -> None:
    hub = _hub3([])
    with pytest.raises(ValueError):
        run(hub.set_brightness("screen_brightness", 0))
    with pytest.raises(OperationError):
        run(hub.set_auto_dim("45"))
    assert sent(hub) == []
