"""What Ceiling Light and Ceiling Light Pro share (docs/ceiling-lights.md section 2).

Plain frames, no password. Light control is
``570F5401 {status} {type} {channel} {brightness} {colour temperature 2 B BE}``
(type 00 daylight, 01 night light, FF keep), the status read ``570F5581``.

The advertisement carries everything the light shows: on, the light type
(``mfr[10]`` bit 6: 0 daylight, 1 night light), the brightness (``mfr[7]``)
and the colour temperature (``mfr[8..9]``). Like the app, a command does not
read the status afterwards: the light keeps what was sent and the next
advertisement confirms it. Only a reply that is not accepted is followed by a
status read. The firmware is read with the settings (:meth:`read_settings`).
"""

from __future__ import annotations

from enum import Enum
import time
from typing import Any

from ...core.errors import OperationError
from .light_base import (
    MAX_TEMP,
    MIN_TEMP,
    ColorMode,
    LightBase,
    _validate_brightness,
    _validate_color_temp,
)
from .strip_base import floor_lamp_accepted

HEADER = "570F5401"
STATUS = "570F5581"
FIRMWARE = "5702"
CHANNEL_APP = 0x01
KEEP_BRIGHTNESS = 0xFF
KEEP_COLOR_TEMP = 0xFFFF
# the app always sends 0x14 (20) with the night type (CeilingCmdGenerator.d);
# what the firmware does with another value is not known (?)
NIGHT_BRIGHTNESS = 0x14
# colour temperature when none is known yet (the advertisement normally has one)
DEFAULT_COLOR_TEMP = 4001


class CeilingLightColorMode(Enum):
    """Light type: one bit in the advertisement and the status (sun / night)."""

    COLOR_TEMP = 0  # daylight
    NIGHT = 1
    UNKNOWN = 10

    @classmethod
    def _missing_(cls, value: object) -> CeilingLightColorMode:
        return cls.UNKNOWN  # never fail on a value the light should not send


COLOR_MODES = {
    CeilingLightColorMode.COLOR_TEMP: ColorMode.COLOR_TEMP,
    CeilingLightColorMode.NIGHT: ColorMode.COLOR_TEMP,
    CeilingLightColorMode.UNKNOWN: ColorMode.OFF,
}


def _kelvin(value: int) -> int | None:
    return value if MIN_TEMP <= value <= MAX_TEMP else None


def parse_ceiling(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """``mfr[7]`` brightness, ``[8..9]`` colour temperature (BE), ``[10]`` bit 7 on,
    bit 6 light type (``WoCeilingLightProParser`` in the app)."""
    if mfr is None or len(mfr) < 11:
        return {}
    data = {
        "sequence_number": mfr[6],
        "isOn": bool(mfr[10] & 0x80),
        "brightness": mfr[7],
        "color_mode": (mfr[10] >> 6) & 0x01,
    }
    if (kelvin := _kelvin(int.from_bytes(mfr[8:10], "big"))) is not None:
        data["cw"] = kelvin
    return data


class CeilingLightBase(LightBase):
    parse = staticmethod(parse_ceiling)
    # the advertisement has the whole state: no read on a new sequence number
    refresh_on_sequence = False
    turn_on_command = f"{HEADER}01FF01FFFFFF"
    turn_off_command = f"{HEADER}02FF01FFFFFF"
    basic_info_commands = (FIRMWARE, STATUS)
    color_modes = frozenset({ColorMode.COLOR_TEMP})

    # --- state ---------------------------------------------------------------------

    @property
    def light_type(self) -> CeilingLightColorMode | None:
        value = self.data.get("color_mode")
        return None if value is None else CeilingLightColorMode(value)

    @property
    def color_mode(self) -> ColorMode:
        return COLOR_MODES[self.light_type or CeilingLightColorMode.UNKNOWN]

    @property
    def color_temp(self) -> int | None:
        return self.data.get("cw")

    def is_night_light_on(self) -> bool | None:
        """Night light on (from the advertisement or the status read)."""
        if (mode := self.light_type) is None or self.data.get("isOn") is None:
            return None
        return bool(self.data["isOn"]) and mode is CeilingLightColorMode.NIGHT

    def merge(self, updates: dict[str, Any], *, notify: bool = True) -> bool:
        changed = super().merge(updates, notify=notify)
        self._remember_daylight()
        return changed

    def _remember_daylight(self) -> None:
        """Keep the last daylight brightness and K: brightness changes and leaving
        the night light go back to them, like the app's control page."""
        if self.light_type is CeilingLightColorMode.COLOR_TEMP:
            if self.data.get("brightness"):
                self._state["day_brightness"] = self.data["brightness"]
            if self.data.get("cw"):
                self._state["day_cw"] = self.data["cw"]

    def _day_color_temp(self) -> int:
        self._remember_daylight()
        return self._state.get("day_cw") or self.data.get("cw") or DEFAULT_COLOR_TEMP

    def _day_brightness(self) -> int:
        self._remember_daylight()
        return min(100, self._state.get("day_brightness") or 100)

    # --- reading -------------------------------------------------------------------

    def _accepted(self, reply: bytes) -> bool:
        """01, 06, 0C and 80-FE, as the app's ceiling actions (docs, Bugs 3)."""
        if not reply:
            raise OperationError(f"{self.name}: no reply")
        return bool(floor_lamp_accepted(reply[0]))

    def parse_status(self, data: bytes) -> dict[str, Any]:
        """``570F5581``: [1] bit 7 on, bit 6 type, [2] brightness, [3..4] K."""
        status = {
            "isOn": bool(data[1] & 0x80),
            "color_mode": (data[1] >> 6) & 0x01,
            # the app takes the full byte; values are 0-100 (Mismatches, (?))
            "brightness": data[2] & 0x7F,
        }
        if (kelvin := _kelvin(int.from_bytes(data[3:5], "big"))) is not None:
            status["cw"] = kelvin
        return status

    def parse_state(self, version: bytes, data: bytes) -> dict[str, Any]:
        return self.parse_status(data) | {"firmware": version[2] / 10.0}

    async def update(self) -> None:
        """The status only (``570F5581``); the firmware is a setting."""
        reply = await self.request(STATUS)
        if self._accepted(reply) and len(reply) >= 5:
            self._last_full_update = time.monotonic()
            self.merge(self.parse_status(reply))

    async def read_firmware(self) -> float | None:
        reply = await self.request(FIRMWARE)
        if not self._accepted(reply) or len(reply) < 3:
            return None
        self.merge({"firmware": reply[2] / 10.0})
        return self.data["firmware"]

    async def read_settings(self) -> dict[str, Any]:
        """What changes rarely: read after startup, every 6 h and on request."""
        await self.read_firmware()
        return self.data

    # --- operations ----------------------------------------------------------------

    def _frame(self, status: int, light_type: int, brightness: int, kelvin: int) -> str:
        return f"{HEADER}{status:02X}{light_type:02X}{CHANNEL_APP:02X}{brightness:02X}{kelvin:04X}"

    async def _send(self, command: str, assumed: dict[str, Any]) -> bool:
        """Send ``command``; keep ``assumed`` when accepted (as the app does), else
        read the status to learn what the light really did."""
        accepted = self._accepted(await self.request(command))
        if accepted:
            self.merge(assumed)
        else:
            await self.update()
        return accepted

    async def turn_on(self) -> bool:
        return await self._send(self.turn_on_command, {"isOn": True})

    async def turn_off(self) -> bool:
        return await self._send(self.turn_off_command, {"isOn": False})

    async def set_daylight(self, brightness: int, color_temp: int) -> bool:
        """Daylight (type 00) with this brightness and colour temperature: what the
        app's sliders and scenes send. It also leaves the night light (?)."""
        _validate_brightness(brightness)
        _validate_color_temp(color_temp)
        return await self._send(
            self._frame(0x01, CeilingLightColorMode.COLOR_TEMP.value, brightness, color_temp),
            {"isOn": True, "color_mode": CeilingLightColorMode.COLOR_TEMP.value,
             "brightness": brightness, "cw": color_temp},
        )

    async def set_brightness(self, brightness: int) -> bool:
        """Brightness in daylight, keeping the last colour temperature."""
        _validate_brightness(brightness)
        return await self.set_daylight(brightness, self._day_color_temp())

    async def set_color_temp(self, brightness: int, color_temp: int) -> bool:
        return await self.set_daylight(brightness, color_temp)

    async def set_night_light(self, is_on: bool) -> bool:
        """Night light on, or back to the last daylight brightness and colour
        temperature. The night frame always carries brightness 20 like the app's;
        no other brightness is offered, as the app has none (?)."""
        if is_on:
            return await self._send(
                self._frame(0x01, CeilingLightColorMode.NIGHT.value, NIGHT_BRIGHTNESS,
                            self._day_color_temp()),
                {"isOn": True, "color_mode": CeilingLightColorMode.NIGHT.value},
            )
        return await self.set_daylight(self._day_brightness(), self._day_color_temp())
