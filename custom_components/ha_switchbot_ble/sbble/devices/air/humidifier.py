"""Humidifier (the first one, cloud type WoHumi), docs/humidifier.md.

From the SwitchBot app 10.12, not tried on a real unit; power and level are the writes
of the built-in integration.

Service data: 1 bit 7 on, 3 bit 0 tank empty, 4 level: mist output in %, 101-103
the three manual buttons, bit 7 auto. The model is told by service data 'e' / 'E'
(passive scans: manufacturer data of 6 bytes).

Commands over a plain connection:

* ``570f4481 01``  status -> 3 bit 0 on, bit 1 child lock, bit 2 sound, bit 3 delayed
                   action set; 5 level; 6 light %; 7-10 high (= auto target) / low
                   humidity, high / low temperature limit; 11 humidity;
                   12 bits 0-3 + 13 bits 2-7 temperature, tenths of a degree + 200 (?)
* ``570f4381 01 <on> <level> <4 limits>``   write power, level and limits
* ``570f4304 01 <0 / 64>`` / ``570f4305 01 <0 / 64>``   light / sound
* ``570f4403``     delayed action -> 3-6 UTC seconds, 7- action (``01 02`` = off)
* ``570f4303 01 <UTC seconds> <action>``    set it; time 0 without an action cancels
* ``57000503 ZZ <u64 UTC seconds> MM``      clock: ZZ = UTC offset hours + 12, MM minutes
"""

from __future__ import annotations

import time
from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.device import OK, Device

COMMAND = "570f4381"
AUTO_LEVEL = 128
AUTO_FLAG = 0x80
MANUAL_BUTTON_LEVELS = {101: 33, 102: 66, 103: 100}
AUTO_TARGET_RANGE = (40, 100)  # as in the app
OFF_TIMER_MAX_MINUTES = 24 * 60 - 1

READ_STATUS = "570f448101"
SET_LIGHT = "570f430401"
SET_SOUND = "570f430501"
READ_DELAY = "570f4403"
SET_DELAY = "570f430301"
SET_CLOCK = "57000503"
ACTION_OFF = b"\x01\x02"


def parse_humidifier(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if service is None or len(service) < 5:
        # not empty: a passive scan without service data must still detect it
        return {"isOn": None, "level": None}
    return {
        "isOn": bool(service[1] & 0x80),
        "level": service[4],
        "tank_empty": bool(service[3] & 0x01),
    }


def parse_status(r: bytes) -> dict[str, Any]:
    return {
        "isOn": bool(r[3] & 0x01),
        "child_lock": bool(r[3] & 0x02),
        "sound": bool(r[3] & 0x04),
        "level": r[5],
        "light": bool(r[6] & 0x7F),
        "auto_target": r[7] & 0x7F,
        "humidity": r[11] & 0x7F,
        "temperature": round((((r[12] & 0x0F) << 6) | (r[13] >> 2)) / 10 - 20, 1),
    }


@device("Humidifier", "e", "E", mfr=(741, 6))
class Humidifier(Device):
    model = Model.HUMIDIFIER
    parse = staticmethod(parse_humidifier)
    # the four limits every power / level write repeats; FF until the status is read
    _limits = b"\xff" * 4

    def is_on(self) -> bool | None:
        return self.data.get("isOn")

    def get_level(self) -> int | None:
        return self.data.get("level")

    def is_auto(self) -> bool:
        return bool((self.get_level() or 0) & AUTO_FLAG)

    def get_target_humidity(self) -> int | None:
        if self.is_auto():
            return None
        level = self.get_level()
        return MANUAL_BUTTON_LEVELS.get(level, level)

    def poll_needed(self, seconds_since_last_poll: float | None) -> bool:
        return False  # read on the catalog's poll interval

    async def update(self) -> None:
        """The full status and the delayed switch-off."""
        r = await self.command(READ_STATUS, "reading the status", min_length=16)
        self._limits = bytes(b & 0x7F for b in r[7:11])
        self.merge(parse_status(r))
        minutes = 0
        if r[3] & 0x08:
            d = await self.command(READ_DELAY, "reading the off timer", min_length=9)
            if d[7:9] == ACTION_OFF:
                minutes = max(0, -(-(int.from_bytes(d[3:7], "big") - int(time.time())) // 60))
        self.merge({"off_timer": minutes})

    def _command(self, level: int, on: bool | None = None, limits: bytes | None = None) -> str:
        on = self.is_on() if on is None else on
        limits = limits or self._limits
        return f"{COMMAND}01{'01' if on else '00'}{level:02X}{limits.hex().upper()}"

    async def _send(self, command: str, updates: dict[str, Any]) -> None:
        await self.command(command, "humidifier command", ok=OK)
        self.merge(updates)

    async def turn_on(self) -> None:
        level = self.get_target_humidity() or AUTO_LEVEL
        await self._send(self._command(level, True), {"isOn": True, "level": level})

    async def turn_off(self) -> None:
        level = self.get_target_humidity() or AUTO_LEVEL
        await self._send(self._command(level, False), {"isOn": False, "level": level})

    async def set_level(self, level: int) -> None:
        if not 1 <= level <= 100:
            raise ValueError("Level must be between 1 and 100")
        await self._send(self._command(level), {"level": level})

    async def async_set_auto(self) -> None:
        await self._send(self._command(AUTO_LEVEL), {"level": AUTO_LEVEL})

    async def async_set_manual(self) -> None:
        await self._send(self._command(50), {"level": 50})

    async def set_auto_target(self, humidity: int) -> None:
        """The humidity the auto mode keeps; power and mode stay as they are."""
        lo, hi = AUTO_TARGET_RANGE
        if not lo <= humidity <= hi:
            raise ValueError(f"Auto target must be between {lo} and {hi}")
        level, limits = self.get_level(), bytes((humidity, *self._limits[1:]))
        await self._send(self._command(AUTO_LEVEL if level is None else level, limits=limits),
                         {"auto_target": humidity})
        self._limits = limits

    async def set_light(self, on: bool) -> None:
        await self._send(f"{SET_LIGHT}{100 if on else 0:02x}", {"light": on})

    async def set_sound(self, on: bool) -> None:
        await self._send(f"{SET_SOUND}{100 if on else 0:02x}", {"sound": on})

    async def set_off_timer(self, minutes: int, utc_offset_seconds: int = 0) -> None:
        """Turn off after ``minutes`` (0 cancels); it replaces another delayed action."""
        if not 0 <= minutes <= OFF_TIMER_MAX_MINUTES:
            raise ValueError(f"off timer must be 0-{OFF_TIMER_MAX_MINUTES} minutes")
        if minutes:
            now, offset = int(time.time()), utc_offset_seconds // 60
            await self.commands(
                (f"{SET_CLOCK}{offset // 60 + 12:02x}{now:016x}{offset % 60:02x}",
                 f"{SET_DELAY}{now + minutes * 60:08x}{ACTION_OFF.hex()}"),
                "setting the off timer")
        else:
            await self.command(f"{SET_DELAY}{0:08x}", "cancelling the off timer")
        self.merge({"off_timer": minutes})
