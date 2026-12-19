"""Bot, Remote, Universal Remote: advertisement parsers, basic info, commands.

Results for generated inputs are pinned in data/ (record.py).
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from custom_components.ha_switchbot_ble.sbble.core.const import Model
from custom_components.ha_switchbot_ble.sbble.devices.buttons.bot import Bot
from custom_components.ha_switchbot_ble.sbble.devices.buttons.remote import Remote
from custom_components.ha_switchbot_ble.sbble.devices.buttons.universal_remote import (
    UniversalRemote,
)

from .common import BLE, run, samples, sent
from .record import check, seed

CLASSES = {Model.BOT: Bot, Model.REMOTE: Remote, Model.UNIVERSAL_REMOTE: UniversalRemote}


def _run_async(coro):
    try:
        return ("ok", asyncio.run(coro))
    except Exception as err:
        return ("error", type(err).__name__)


@pytest.mark.parametrize("model", list(CLASSES), ids=str)
def test_advertisement_parser(model: Model) -> None:
    for service, mfr in samples(seed(model.value), 600):
        check(run(CLASSES[model].parse, service, mfr), service, mfr)


BASIC = bytes.fromhex("01 5a 45 32 00 00 00 00 03 11 0a 00 01")


@pytest.mark.parametrize("reply", [BASIC, bytes.fromhex("01 5a 45 32 00 00 00 00 03 00 0a 00 00"),
                                   b"\x07", b"\x00"])
def test_bot_basic_info(reply: bytes) -> None:
    bot = Bot(BLE)
    bot.request = AsyncMock(return_value=reply)
    result = _run_async(bot.read_basic_info())
    if reply == BASIC:
        assert result[1]["switchMode"] is True
        assert result[1]["motor_strength"] == 50
        assert result[1]["reverse_direction"] is True
        assert result[1]["hold_duration"] == 10
    check(result)


@pytest.mark.parametrize("reply", [BASIC, b"\x07"])
def test_universal_remote_basic_info(reply: bytes) -> None:
    remote = UniversalRemote(BLE)
    remote.request = AsyncMock(return_value=reply)
    check(_run_async(remote.read_basic_info()))


@pytest.mark.parametrize("method", ["press", "turn_on", "turn_off"])
@pytest.mark.parametrize("reply", [b"\x01", b"\x05", b"\x09", b""])
def test_bot_commands(method: str, reply: bytes) -> None:
    bot = Bot(BLE, password="secret")
    bot.request = AsyncMock(return_value=reply)
    bot.update = AsyncMock()
    result = _run_async(getattr(bot, method)())
    assert all(call.kwargs == {"retry": 0} for call in bot.request.call_args_list)
    check({"result": result, "sent": sent(bot.request), "updates": bot.update.await_count})
    if result[0] == "ok" and method != "press":
        assert bot.is_on() is (method == "turn_on")


def test_bot_password_frame() -> None:
    """``57 01 00`` with a password becomes ``57 11 <crc32> 00``."""
    bot = Bot(BLE, password="secret")
    bot._conn.exchange = AsyncMock(return_value=b"\x01")
    asyncio.run(bot._exchange(bytes.fromhex("570100")))
    frame = bot._conn.exchange.await_args.args[0].hex()
    assert frame.startswith("5711") and frame.endswith("00")
    check(frame)


@pytest.mark.parametrize("strength", [50, 100, 155])
@pytest.mark.parametrize(
    ("mode", "reverse", "flags"),
    [("press", False, 0x00), ("press", True, 0x01),
     ("switch", False, 0x10), ("switch", True, 0x11)],
)
def test_bot_set_mode_preserves_strength_and_reverse(
    mode: str, reverse: bool, flags: int, strength: int
) -> None:
    bot = Bot(BLE)
    reply = bytes.fromhex(f"01 5a 45 {strength:02x} 00 00 00 00 00 {0x10 | int(reverse):02x} 07")
    bot.request = AsyncMock(side_effect=[reply, b"\x01", b"\x01"])
    bot.update_quietly = AsyncMock()
    asyncio.run(bot.set_operating_mode(mode))
    assert sent(bot.request) == ["5702", "57090200", f"5703{strength:02x}{flags:02x}"]
    assert bot.data["switchMode"] is (mode == "switch")
    assert bot.data["reverse_direction"] is reverse


@pytest.mark.parametrize("seconds", [0, 3, 7, 16, 60])
def test_bot_set_hold_time(seconds: int) -> None:
    bot = Bot(BLE)
    bot.request = AsyncMock(return_value=b"\x01")
    bot.update_quietly = AsyncMock()
    asyncio.run(bot.set_hold_duration(seconds))
    assert sent(bot.request) == [f"570f08{seconds:02x}"]
    assert bot.data["hold_duration"] == seconds


@pytest.mark.parametrize("mode", [0x00, 0x10])
@pytest.mark.parametrize("enabled", [False, True])
def test_bot_set_reverse_direction(mode: int, enabled: bool) -> None:
    bot = Bot(BLE)
    reply = bytes.fromhex(f"01 5a 45 64 00 00 00 00 03 {mode | int(not enabled):02x} 00")
    bot.request = AsyncMock(side_effect=[reply, b"\x01"])
    bot.update_quietly = AsyncMock()
    asyncio.run(bot.set_reverse_direction(enabled))
    assert sent(bot.request) == ["5702", f"570364{mode | int(enabled):02x}"]
    assert bot.data["reverse_direction"] is enabled


def test_bot_failed_reverse_write_keeps_previous_setting() -> None:
    from custom_components.ha_switchbot_ble.sbble import OperationError

    bot = Bot(BLE)
    bot.data = {"reverse_direction": False}
    bot.request = AsyncMock(side_effect=[BASIC, b"\x02"])
    with pytest.raises(OperationError):
        asyncio.run(bot.set_reverse_direction(True))
    assert bot.data["reverse_direction"] is False


@pytest.mark.parametrize("seconds", [-1, 61, 1.5, 256])
def test_bot_rejects_invalid_hold_time(seconds: float) -> None:
    from custom_components.ha_switchbot_ble.sbble import OperationError

    bot = Bot(BLE)
    bot.request = AsyncMock()
    with pytest.raises(OperationError):
        asyncio.run(bot.set_hold_duration(seconds))
    bot.request.assert_not_awaited()


def test_bot_failed_write_keeps_previous_setting() -> None:
    from custom_components.ha_switchbot_ble.sbble import OperationError

    bot = Bot(BLE)
    bot.data = {"hold_duration": 3}
    bot.request = AsyncMock(return_value=b"\x02")
    with pytest.raises(OperationError):
        asyncio.run(bot.set_hold_duration(7))
    assert bot.data["hold_duration"] == 3


def test_bot_mode_change_stops_when_timer_clear_fails() -> None:
    from custom_components.ha_switchbot_ble.sbble import OperationError

    bot = Bot(BLE)
    bot.request = AsyncMock(side_effect=[BASIC, b"\x02"])
    with pytest.raises(OperationError):
        asyncio.run(bot.set_operating_mode("press"))
    assert sent(bot.request) == ["5702", "57090200"]
