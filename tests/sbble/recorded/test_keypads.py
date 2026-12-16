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


@pytest.mark.parametrize(("model", "firmware"), [(Model.KEYPAD_VISION, 2.6),
                                               (Model.KEYPAD_VISION_PRO, 1.5)], ids=str)
def test_quick_unlock_types(model: Model, firmware: float) -> None:
    """From Vision fw 26 / Pro fw 15 quick unlock is never / always / auto, not on / off."""
    device = _device(model, firmware=firmware)
    device.request = AsyncMock(side_effect=[b"\x01\x02", b"\x01", b"\x01\x00"])
    assert asyncio.run(device._read_register("07")) == {"quick_unlock_type": "auto"}
    asyncio.run(device.set_quick_unlock_type("off"))
    assert sent(device.request) == ["570f530107", "570f52010700", "570f530107"]
    assert device.data["quick_unlock_type"] == "off"
    older = _device(model, firmware=round(firmware - 0.1, 1))
    older.request = AsyncMock(return_value=b"\x01\x02")
    assert asyncio.run(older._read_register("07")) == {"quick_unlock": True}
    with pytest.raises(OperationError):
        asyncio.run(older.set_quick_unlock_type("auto"))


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


def test_unknown_interval_is_refused() -> None:
    device = _device(Model.KEYPAD_VISION)
    with pytest.raises(OperationError):
        asyncio.run(device.set_deactivation_interval(10))
    device.request.assert_not_called()


def test_schedule_local_and_utc() -> None:
    from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_vision_base import (
        schedule_to_local,
        schedule_to_utc,
    )

    local = [
        {"enabled": True, "days": [0, 4], "start": 30, "end": 22 * 60},  # crosses midnight in UTC
        {"enabled": False, "days": [], "start": 23 * 60, "end": 60},  # once, over midnight
        {"enabled": True, "days": [6], "start": 23 * 60 + 30, "end": 23 * 60 + 30},  # all day
    ]
    utc = schedule_to_utc(local, 60)
    assert utc[0] == {"enabled": True, "days": [3, 6], "start": 23 * 60 + 30, "duration": 1290}
    assert utc[1]["days"] == [] and utc[1]["duration"] == 120
    assert utc[2]["duration"] == 1440
    assert schedule_to_local(utc, 60)[:2] == local[:2]
    assert schedule_to_utc(local, -330)[2]["days"] == [0]  # UTC-5:30: Monday 05:00
    check([utc, schedule_to_local(utc, 120)])


def test_schedule_read_and_write() -> None:
    device = _device(Model.KEYPAD_VISION, firmware=1.5)
    device.request = AsyncMock(side_effect=[
        b"\x01\x02", bytes.fromhex("01801e1500003c"), bytes.fromhex("01008117000078"),
    ])
    periods = asyncio.run(device.read_schedule())
    assert sent(device.request) == ["57004f01", "57004f02", "57004f12"]
    # 0x1e: Wednesday..Saturday (bit 6 = Monday); 0x81: once, the day bits ignored
    assert periods == [
        {"enabled": True, "days": [2, 3, 4, 5], "start": 21 * 60, "duration": 60},
        {"enabled": False, "days": [], "start": 23 * 60, "duration": 120},
    ]
    device.request = AsyncMock(return_value=b"\x01")
    asyncio.run(device.write_schedule([periods[0] | {"days": [0, 6]}]))
    assert sent(device.request) == ["57004e0101", "57004e020141150000" "3c"]
    assert device.data["recognition_schedule"][0]["days"] == [0, 6]
    check([device.data, sent(device.request)])


def test_schedule_trigger_needs_an_enabled_period() -> None:
    device = _device(Model.KEYPAD_VISION, firmware=1.5)
    device.request = AsyncMock(side_effect=[b"\x01\x01", bytes.fromhex("01001e1500003c")])
    with pytest.raises(OperationError, match="enabled schedule period"):
        asyncio.run(device.set_detection_trigger("schedule"))
    device.data["recognition_schedule"][0]["enabled"] = True
    device.request = AsyncMock(side_effect=[b"\x01", b"\x01\x03"])
    asyncio.run(device.set_detection_trigger("schedule"))
    assert sent(device.request) == ["570f52010a03", "570f53010a"]
    # the last enabled period cannot go while the keypad uses the schedule
    with pytest.raises(OperationError):
        asyncio.run(device.write_schedule([]))
    old = _device(Model.KEYPAD_VISION, firmware=1.4)
    with pytest.raises(OperationError, match="no custom schedule"):
        asyncio.run(old.set_detection_trigger("schedule"))
    assert _device(Model.KEYPAD_VISION_PRO).schedule_supported
    check([device.data, sent(device.request)])


@pytest.mark.parametrize("model", VISION, ids=str)
def test_biometric_kinds_and_types(model: Model) -> None:
    device = _device(model)
    kinds = device.biometric_kinds
    assert ("palm_vein" in kinds) is (model is Model.KEYPAD_VISION_PRO)
    assert device.biometric_types("fingerprint")[-1] == "emergency"
    assert "emergency" not in device.biometric_types("face")
    check([list(kinds), {k: list(device.biometric_types(k)) for k in kinds}])


def test_fingerprint_enrollment() -> None:
    device = _device(Model.KEYPAD_VISION)
    device.request = AsyncMock(side_effect=[
        b"\x01\x07",  # start: slot 7
        bytes.fromhex("0100002000000000"),  # 2 presses done
        bytes.fromhex("01000030c0000000"),  # 4th press: bad quality (step 3, bits 6-7 = 3)
        bytes.fromhex("0100004100000000"),  # done
        b"\x01", b"\x01\x00\x01",  # validity, confirm
    ])
    assert asyncio.run(device.biometric_start("fingerprint", "time_limited")) == 7
    statuses = [asyncio.run(device.biometric_status("fingerprint")) for _ in range(3)]
    assert statuses[0] == {"status": "idle", "step": 2, "step_error": False}
    assert statuses[1]["step_error"] and statuses[2]["status"] == "success"
    asyncio.run(device.biometric_finish("fingerprint", 7, "time_limited", 1000, 2000))
    assert sent(device.request) == [
        "570f5204010102" "00", "570f530106", "570f530106", "570f530106",
        "570f52040207000003e8000007d0", "570f52040507",
    ]
    check([statuses, sent(device.request)])


def test_keypad_touch_fingerprints() -> None:
    """The Keypad Touch enrolls fingerprints with the same frames (shared app use cases);
    no faces or palms, and the plain Keypad has no biometrics."""
    device = _device(Model.KEYPAD_TOUCH)
    assert device.biometric_kinds == ("fingerprint",)
    assert device.biometric_types("fingerprint") == ("permanent", "time_limited", "emergency")
    assert _device(Model.KEYPAD).biometric_kinds == ()
    device.request = AsyncMock(side_effect=[
        b"\x01\x02", bytes.fromhex("0100004100000000"), b"\x01\x00\x01",  # start, done, confirm
        b"\x01",  # delete
    ])
    assert asyncio.run(device.biometric_start("fingerprint", "emergency")) == 2
    assert asyncio.run(device.biometric_status("fingerprint"))["status"] == "success"
    asyncio.run(device.biometric_finish("fingerprint", 2, "emergency"))
    asyncio.run(device.biometric_delete("fingerprint", 2))
    assert sent(device.request) == ["570f5204010202" "00", "570f530106", "570f52040502",
                                    "570f52040302"]
    with pytest.raises(OperationError):
        asyncio.run(device.biometric_start("face"))


def test_face_and_palm_enrollment() -> None:
    device = _device(Model.KEYPAD_VISION_PRO)
    device.request = AsyncMock(side_effect=[
        b"\x01\x03", bytes.fromhex("01000000000014"), bytes.fromhex("01000000000100"),
        b"\x01\x00\x02",  # confirmation timed out
        b"\x01\x09", bytes.fromhex("0100000000003a"), bytes.fromhex("01000000000300"),
        b"\x01",  # leave enrollment
    ])
    assert asyncio.run(device.biometric_start("face")) == 3
    face = [asyncio.run(device.biometric_status("face")) for _ in range(2)]
    assert face == [{"status": "idle", "hint": "turn_right"}, {"status": "success", "hint": None}]
    with pytest.raises(OperationError, match="timed out"):
        asyncio.run(device.biometric_finish("face", 3))
    assert asyncio.run(device.biometric_start("palm_vein")) == 9
    palm = [asyncio.run(device.biometric_status("palm_vein")) for _ in range(2)]
    assert palm == [{"status": "idle", "hint": "real_palm"},
                    {"status": "already_exists", "hint": None}]
    asyncio.run(device.biometric_cancel("palm_vein"))
    assert sent(device.request)[-1] == "570f520606"
    with pytest.raises(OperationError):  # no duress faces
        asyncio.run(device.biometric_start("face", "emergency"))
    with pytest.raises(OperationError):  # no palm reader on the standard Vision
        asyncio.run(_device(Model.KEYPAD_VISION).biometric_start("palm_vein"))
    check([face, palm, sent(device.request)])


def test_biometric_delete() -> None:
    device = _device(Model.KEYPAD_VISION)
    device.request = AsyncMock(side_effect=[b"\x01"])
    asyncio.run(device.biometric_delete("face", 4))
    assert sent(device.request) == ["570f52050304"]
    assert not hasattr(device, "biometric_exists")  # every slot answers "in use" (fw 28)
    check([sent(device.request)])


def test_vision_languages_by_hardware() -> None:
    """The app offers Chinese (code 1) instead of Japanese only on hardware revision 25
    (KeypadFaceVoiceLanguageActivity); other units refuse it."""
    assert list(_device(Model.KEYPAD_VISION, hardware_revision=22).languages.values()) == [
        "english", "japanese", "german", "italian"]
    assert list(_device(Model.KEYPAD_VISION, hardware_revision=25).languages.values()) == [
        "chinese", "english", "german", "italian"]
    assert "chinese" not in _device(Model.KEYPAD_VISION_PRO, hardware_revision=25).languages.values()
