"""Keypad Vision / Vision Pro: parser, basic info, passcodes and the settings registers
for generated inputs, pinned in data/ (record.py)."""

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
        svc = bytes(rnd.randrange(256) for _ in range(7))
        mfr = bytes(rnd.randrange(256) for _ in range(rnd.choice((0, 12, 13, 14, 16))))
        check(run(MODELS[model].parser, svc, mfr or None), model, svc.hex(), mfr.hex())


def _device(model: Model, reply: bytes = b"\x01", **data):
    device = MODELS[model].cls(BLE, key_id="ab", encryption_key=KEY)
    device.request = AsyncMock(return_value=reply)
    device.data = dict(data)
    return device


@pytest.mark.parametrize("model", VISION, ids=str)
def test_basic_info(model: Model) -> None:
    rnd = random.Random(12)
    for _ in range(300):
        reply = bytes([1]) + bytes(rnd.randrange(256) for _ in range(15))
        check(asyncio.run(_device(model, reply).read_basic_info()), reply.hex())


@pytest.mark.parametrize("model", VISION, ids=str)
@pytest.mark.parametrize("code, reply", [
    ("123456", b"\x01\x00\x03"), ("123456789012", b"\x01\x00\x04"), ("98765432", b"\x05"),
])
def test_add_passcode(model: Model, code: str, reply: bytes) -> None:
    device = _device(model, reply)
    try:
        result = asyncio.run(device.add_passcode(code, start=1000))
    except OperationError:
        result = "OperationError"
    check([result, sent(device.request)])


@pytest.mark.parametrize("model", VISION, ids=str)
@pytest.mark.parametrize("firmware", [1.0, 1.7, 1.8, 2.8, 2.9, 3.0])
@pytest.mark.parametrize("hardware", [20, 25, 26])
def test_passcode_types(model: Model, firmware: float, hardware: int) -> None:
    device = _device(model, firmware=firmware, hardware_revision=hardware)
    check(list(device.passcode_types))


def test_event_does_not_connect() -> None:
    from custom_components.ha_switchbot_ble.sbble.core.advertisement import Advertisement

    async def go() -> None:
        device = _device(Model.KEYPAD_VISION, bytes([1]) + bytes(15))
        mfr = bytes(6) + bytes((5, 0x64, 0, 0, 0, 0, 0, 0))
        data = MODELS[Model.KEYPAD_VISION].parser(b"\x00\x00\x64", mfr)
        device.update_from_advertisement(Advertisement(BLE.address, Model.KEYPAD_VISION, "x",
                                                       data, -60, False, BLE))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert sent(device.request) == []
    asyncio.run(go())


SETTINGS = {
    "570f530107": b"\x01\x01", "570f530108": b"\x01\x03", "570f53010a": b"\x01\x01",
    "570f53010b": b"\x01\x0f", "570f53010c": b"\x01\x01\x03", "570f53010d": b"\x01\x02",
    "570f530703": bytes([1, 0, 0, 1, 2, 0, 3, 0, 5]), "570f530901": bytes([1, 0, 1, 2, 3, 4]),
    "570f530803": b"\x01\x01\x0b",
}


def _keypad_replies(**changes: bytes) -> AsyncMock:
    """Answers by frame: SETTINGS with ``changes`` (key = frame); b"" refuses."""
    replies = SETTINGS | {f"570f53{k}": v for k, v in changes.items()}
    return AsyncMock(side_effect=lambda frame, **_kw: replies[frame.lower()] or b"\x07")


@pytest.mark.parametrize("model", VISION, ids=str)
@pytest.mark.parametrize("hardware", [24, 25, 26])
@pytest.mark.parametrize("firmware", [1.0, 2.8])
def test_vision_settings_refresh(model: Model, hardware: int, firmware: float) -> None:
    device = _device(model, firmware=firmware, hardware_revision=hardware)
    single = model is Model.KEYPAD_VISION and firmware < 1.8  # one volume below firmware 18
    device.request = _keypad_replies(**({"010c": b"\x01\x02"} if single else {}))
    asyncio.run(device.read_vision_settings())
    check([device.data, sent(device.request)])


def test_single_volume_below_firmware_18() -> None:
    device = _device(Model.KEYPAD_VISION, firmware=1.7)
    device.request = _keypad_replies(**{"010c": b"\x01\x02"})
    asyncio.run(device.read_vision_settings())
    assert device.data["voice_volume"] == "low" and "signal_tone_volume" not in device.data
    device.request = AsyncMock(side_effect=[b"\x01", b"\x01\x04"])
    asyncio.run(device.set_volume("voice_volume", "high"))
    assert sent(device.request) == ["570f52010c04", "570f53010c"]
    with pytest.raises(OperationError):
        asyncio.run(device.set_volume("signal_tone_volume", "high"))
    check([device.data, sent(device.request)])


def test_failed_group_keeps_values_and_reads_the_rest() -> None:
    device = _device(Model.KEYPAD_VISION, firmware=2.8, voice_volume="low",
                     signal_tone_volume="high", detection_trigger="manual", quick_unlock=True)
    # a 2-byte volume reply on firmware 18+ is refused, the trigger read fails; a refused
    # quick unlock read (keypad not bound to a lock) is not an error
    device.request = _keypad_replies(**{"010a": b"", "010c": b"\x01\x01", "0107": b""})
    with pytest.raises(OperationError, match=r"0a, 0c failed$"):
        asyncio.run(device.read_vision_settings())
    assert device.data["voice_volume"] == "low" and device.data["quick_unlock"] is True
    assert device.data["detection_trigger"] == "manual"
    assert device.data["voice_language"] == "japanese"
    check([device.data, sent(device.request)])


def test_quick_unlock_and_language_writes() -> None:
    device = _device(Model.KEYPAD_VISION, hardware_revision=25)
    device.request = AsyncMock(side_effect=[b"\x01", b"\x01\x01", b"\x01", b"\x01\x01"])
    asyncio.run(device.set_quick_unlock(True))
    asyncio.run(device.set_voice_language("chinese"))
    assert sent(device.request) == ["570f52010701", "570f530107", "570f52010d01", "570f53010d"]
    assert device.data["voice_language"] == "chinese" and device.data["quick_unlock"]
    with pytest.raises(OperationError):  # no Japanese on hardware 25
        asyncio.run(device.set_voice_language("japanese"))
    check([device.data, sent(device.request)])


def test_volume_write_reads_back() -> None:
    device = _device(Model.KEYPAD_VISION, firmware=2.8, detection_sensitivity="high")
    device.request = AsyncMock(side_effect=[b"\x01", bytes.fromhex("010403")])
    asyncio.run(device.set_volume("voice_volume", "high"))
    assert sent(device.request) == ["570f52010c0402", "570f53010c"]
    assert [call.kwargs for call in device.request.call_args_list] == [{"retry": 0}, {"retry": None}]
    assert device.data["voice_volume"] == "high"
    check([device.data, sent(device.request)])


def test_write_not_applied_is_an_error() -> None:
    device = _device(Model.KEYPAD_VISION_PRO)
    device.request = AsyncMock(side_effect=[b"\x01", bytes.fromhex("0102")])
    with pytest.raises(OperationError):
        asyncio.run(device.set_detection_sensitivity("high"))
    assert device.data["detection_sensitivity"] == "medium"  # what the keypad reports
    check([device.data, sent(device.request)])


def test_detection_writes() -> None:
    device = _device(Model.KEYPAD_VISION_PRO)
    device.request = AsyncMock(side_effect=[b"\x01", b"\x01\x02", b"\x01", b"\x01\x1e"])
    asyncio.run(device.set_detection_trigger("manual"))
    asyncio.run(device.set_deactivation_interval(30))
    assert sent(device.request) == ["570f52010a02", "570f53010a", "570f52010b1e", "570f53010b"]
    check([device.data, sent(device.request)])


def test_schedule_trigger_is_refused() -> None:
    device = _device(Model.KEYPAD_VISION)
    with pytest.raises(OperationError):
        asyncio.run(device.set_detection_trigger("schedule"))
    with pytest.raises(OperationError):
        asyncio.run(device.set_deactivation_interval(10))
    device.request.assert_not_called()
