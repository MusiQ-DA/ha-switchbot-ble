"""Keypad Vision / Vision Pro: parser, basic info and add-password results for generated
inputs, pinned in data/ (record.py)."""

from __future__ import annotations

import asyncio
import random
from unittest.mock import AsyncMock

import pytest

from custom_components.ha_switchbot_ble.sbble import MODELS, Model
from custom_components.ha_switchbot_ble.sbble.core.errors import OperationError

from .common import BLE, KEY, run, sent
from .record import check

VISION = (Model.KEYPAD_VISION, Model.KEYPAD_VISION_PRO)


@pytest.mark.parametrize("model", VISION, ids=str)
def test_parser(model: Model) -> None:
    rnd = random.Random(11)
    for _ in range(1500):
        mfr = bytes(rnd.randrange(256) for _ in range(rnd.choice((0, 12, 13, 14, 16))))
        check(run(MODELS[model].parser, None, mfr or None), model, mfr.hex())


def _device(model: Model, reply: bytes):
    device = MODELS[model].cls(BLE, key_id="ab", encryption_key=KEY)
    device.request = AsyncMock(return_value=reply)
    return device


@pytest.mark.parametrize("model", VISION, ids=str)
def test_basic_info(model: Model) -> None:
    rnd = random.Random(12)
    for _ in range(300):
        reply = bytes([1]) + bytes(rnd.randrange(256) for _ in range(15))
        check(asyncio.run(_device(model, reply).read_basic_info()), reply.hex())


@pytest.mark.parametrize("model", VISION, ids=str)
@pytest.mark.parametrize("password, reply", [
    ("123456", b"\x01"), ("123456789012", b"\x01"), ("98765432", b"\x05"),
])
def test_add_password(model: Model, password: str, reply: bytes) -> None:
    device = _device(model, reply)
    try:
        result = asyncio.run(device.add_password(password))
    except OperationError:
        result = "OperationError"
    check([result, sent(device.request)])


def test_add_password_rejects_bad_codes() -> None:
    device = _device(Model.KEYPAD_VISION, b"\x01")
    for bad in ("12345", "1234567890123", "12a456"):
        with pytest.raises(ValueError):
            asyncio.run(device.add_password(bad))
    device.request.assert_not_called()


def test_event_does_not_connect() -> None:
    from custom_components.ha_switchbot_ble.sbble.core.advertisement import Advertisement

    async def go() -> None:
        device = _device(Model.KEYPAD_VISION, bytes([1]) + bytes(15))
        mfr = bytes(6) + bytes((5, 0x64, 0, 0, 0, 0, 0, 0))
        data = MODELS[Model.KEYPAD_VISION].parser(None, mfr)
        device.update_from_advertisement(Advertisement(BLE.address, Model.KEYPAD_VISION, "x",
                                                       data, -60, False, BLE))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert sent(device.request) == []
    asyncio.run(go())


@pytest.mark.parametrize("model", VISION, ids=str)
def test_vision_settings_refresh(model: Model) -> None:
    device = _device(model, b"\x01")
    device.request = AsyncMock(side_effect=[
        bytes.fromhex("01030502"), bytes.fromhex("0103"), bytes.fromhex("0101"),
        bytes.fromhex("010f"), bytes.fromhex("010103"), bytes.fromhex("0101"),
    ])
    asyncio.run(device.read_vision_settings())
    assert sent(device.request) == [
        "570f530104", "570f530108", "570f53010a",
        "570f53010b", "570f53010c", "570f53010d",
    ]
    assert all(not call.kwargs for call in device.request.call_args_list)
    assert device.data == {
        "backlight_mode": "on", "backlight_level": 5, "sound_enabled": True,
        "detection_sensitivity": "high", "detection_trigger": "auto",
        "deactivation_interval": 15, "voice_volume": "mute",
        "signal_tone_volume": "medium", "voice_language": "english",
    }
    check([device.data, sent(device.request)])


def test_vision_read_keeps_values_not_returned() -> None:
    device = _device(Model.KEYPAD_VISION, b"\x01")
    device.data = {"voice_volume": "low", "detection_trigger": "manual"}
    device.request = AsyncMock(side_effect=[bytes.fromhex("01030502"), b"\x09"])
    with pytest.raises(OperationError):
        asyncio.run(device.read_vision_settings())
    assert device.data["backlight_mode"] == "on"
    assert device.data["voice_volume"] == "low"
    assert device.data["detection_trigger"] == "manual"
    assert sent(device.request) == ["570f530104", "570f530108"]
    check([device.data, sent(device.request)])


def test_vision_volume_uses_single_verified_request_path() -> None:
    device = _device(Model.KEYPAD_VISION, b"\x01")
    device.data = {"detection_sensitivity": "high"}
    device.request = AsyncMock(side_effect=[
        bytes.fromhex("010103"), b"\x01", bytes.fromhex("010403"),
    ])
    asyncio.run(device.set_vision_volume("voice_volume", "high"))
    assert sent(device.request) == ["570f53010c", "570f52010c0402", "570f53010c"]
    assert [call.kwargs for call in device.request.call_args_list] == [{}, {"retry": 0}, {}]
    assert device.data == {
        "detection_sensitivity": "high", "voice_volume": "high", "signal_tone_volume": "medium",
    }
    check([device.data, sent(device.request)])


def test_vision_detection_write_verifies_and_preserves_other_fields() -> None:
    device = _device(Model.KEYPAD_VISION, b"\x01")
    device.request = AsyncMock(side_effect=[
        bytes.fromhex("0102"), bytes.fromhex("0101"), bytes.fromhex("010f"), b"\x01",
        bytes.fromhex("0103"), bytes.fromhex("0101"), bytes.fromhex("010f"),
    ])
    asyncio.run(device.set_vision_detection("detection_sensitivity", "high"))
    assert sent(device.request) == [
        "570f530108", "570f53010a", "570f53010b", "570f52010803",
        "570f530108", "570f53010a", "570f53010b",
    ]
    assert device.data == {
        "detection_sensitivity": "high", "detection_trigger": "auto",
        "deactivation_interval": 15,
    }
    check([device.data, sent(device.request)])


def test_vision_schedule_is_not_changed() -> None:
    device = _device(Model.KEYPAD_VISION, b"\x01")
    device.request = AsyncMock(side_effect=[
        bytes.fromhex("0102"), bytes.fromhex("0103"), bytes.fromhex("010f"),
    ])
    with pytest.raises(OperationError):
        asyncio.run(device.set_vision_detection("detection_trigger", "manual"))
    assert sent(device.request) == ["570f530108", "570f53010a", "570f53010b"]
    check([device.data, sent(device.request)])
