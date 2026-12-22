"""Garage Door Opener: a relay with a door contact; open / close / toggle pulses.

The length of the button press is the momentary setting of channel 1
(``570f700c 00 00 <seconds u32>``, 1-3 s).
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from .relay_base import (
    CONTROL,
    DOOR_CLOSED,
    READ_MOMENTARY,
    SET_MOMENTARY,
    RelayBase,
    parse_relay,
)

OPEN = f"{CONTROL}110101"
CLOSE = f"{CONTROL}110201"
TOGGLE = f"{CONTROL}110301"


def parse_garage_door_opener(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if mfr is None:
        return {}
    return parse_relay(service, mfr) | {"door_open": not mfr[7] & DOOR_CLOSED}


@device("Garage Door Opener", ">", b"\x1e")
class GarageDoorOpener(RelayBase):
    model = Model.GARAGE_DOOR_OPENER
    parse = staticmethod(parse_garage_door_opener)

    def _compose(self, raw: bytes, state: dict[str, Any], channel: dict[str, Any]) -> dict[str, Any]:
        return state | {"door_open": not raw[2] & DOOR_CLOSED}

    def door_open(self) -> bool | None:
        return self.data.get("door_open")

    async def open(self) -> None:
        await self._operate(OPEN)

    async def close(self) -> None:
        await self._operate(CLOSE)

    async def press(self) -> None:
        """Toggle the door: sent once, a repeat would reverse it."""
        await self._operate(TOGGLE, retry=0)

    async def read_settings(self) -> None:
        reply = await self._read_setting(f"{READ_MOMENTARY}00", "reading press duration", 6)
        if reply is not None:
            self.merge({"press_duration": int.from_bytes(reply[2:6], "big")})

    async def set_press_duration(self, seconds: float) -> None:
        await self.command(f"{SET_MOMENTARY}0000{int(seconds):08x}", "setting press duration")
        self.merge({"press_duration": int(seconds)})
