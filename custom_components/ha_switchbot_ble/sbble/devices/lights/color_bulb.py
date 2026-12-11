"""Color Bulb: RGB, colour temperature, dynamic presets (docs/color-bulb.md).

Plain frames, no encryption. Control ``570F4701 …``, reads ``570F48…``.

The advertisement carries on, brightness, the mode and the sleep-timer flag;
the status read (``570F4801``) adds RGB, colour temperature and the preset
index. Like the app, a command does not read the status afterwards: the bulb
keeps what was sent and the next advertisement confirms it. A new advertisement
sequence still reads the status (for changes made elsewhere), except right after
one of our own commands. The firmware is read with the settings
(:meth:`ColorBulb.read_settings`), not with every status read.

Nothing here was tested on a device; **(?)** marks what the app does not prove.
"""

from __future__ import annotations

from enum import Enum
import time
from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.errors import OperationError
from .light_base import (
    ColorMode,
    LightBase,
    _validate_brightness,
    _validate_color_temp,
    _validate_rgb,
)
from .strip_base import floor_lamp_accepted

HEADER = "570F4701"
STATUS = "570F4801"
FIRMWARE = "570003"  # the app's firmware page is the shared strip one (?)
NO_PRESET = 0xFF  # status [9]: no preset selected
# a new advertisement sequence within this many seconds of our own accepted
# command is taken as its echo: no status read for it
OWN_CHANGE_WINDOW = 10.0


class BulbColorMode(Enum):
    """Mode: advertisement ``mfr[8]`` bits 0-2, status ``[8]`` (app
    ``BulbCommonUtils.n``, ``BulbControlActivity.V0``)."""

    COLOR_TEMP = 1  # white
    RGB = 2  # colour
    DYNAMIC = 3  # a dynamic preset plays (status [9] = its index)
    LOOP = 4  # the dynamic loop plays
    DYNAMIC_OTHER = 5  # the app labels it "Dynamic" too, with no preset selected (?)
    MUSIC = 6  # music mode, driven by the phone's microphone
    UNKNOWN = 10

    @classmethod
    def _missing_(cls, value: object) -> BulbColorMode:
        return cls.UNKNOWN  # never fail on a value the app does not know either


COLOR_MODES = {
    BulbColorMode.COLOR_TEMP: ColorMode.COLOR_TEMP,
    BulbColorMode.RGB: ColorMode.RGB,
    BulbColorMode.DYNAMIC: ColorMode.EFFECT,
    BulbColorMode.LOOP: ColorMode.EFFECT,
    BulbColorMode.DYNAMIC_OTHER: ColorMode.EFFECT,
    # music: the colour follows the sound, so neither the status RGB nor K
    # describes it; it is an effect HA cannot start (no microphone here)
    BulbColorMode.MUSIC: ColorMode.EFFECT,
    BulbColorMode.UNKNOWN: ColorMode.OFF,
}


def parse_bulb(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """``WoBulbParser``: needs 9 bytes; ``[9]`` and ``[10]`` only when present.

    ``[7]`` bit 7 on, bits 0-6 brightness; ``[8]`` bit 7 sleep timer set, bits
    0-2 mode; ``[9]`` bits 0-6 the brightness in mode 3 (replaces ``[7]``);
    ``[10]`` bits 2-7 the preset index in mode 4.
    """
    if mfr is None or len(mfr) < 9:
        return {}
    mode = mfr[8] & 0x07
    data = {
        "sequence_number": mfr[6],
        "isOn": bool(mfr[7] & 0x80),
        "brightness": mfr[7] & 0x7F,
        "color_mode": mode,
        "timer_running": bool(mfr[8] & 0x80),
    }
    if mode == BulbColorMode.DYNAMIC.value and len(mfr) > 9:
        data["brightness"] = mfr[9] & 0x7F
    if mode == BulbColorMode.LOOP.value and len(mfr) > 10:
        data["preset_index"] = (mfr[10] >> 2) & 0x3F
    return data


@device("Color Bulb", "u", "U")
class ColorBulb(LightBase):
    model = Model.COLOR_BULB
    parse = staticmethod(parse_bulb)
    # On / off: the app sends 570101 / 570102; 570F4701 01 / 02 is the start of
    # its "send preset" command. Ours works for users, so it stays until a
    # device shows otherwise (docs, Mismatches) (?).
    turn_on_command = f"{HEADER}01"
    turn_off_command = f"{HEADER}02"
    rgb_command = f"{HEADER}12{{}}"
    color_temp_command = f"{HEADER}13{{}}"
    # brightness alone: not in the app 10.12, whose slider re-sends the white
    # or colour frame; kept as it works for users (docs, Mismatches) (?)
    brightness_command = f"{HEADER}14{{}}"
    basic_info_commands = (FIRMWARE, STATUS)
    effects = {
        "colorful": ["570F4701010300"],
        "flickering": ["570F4701010301"],
        "breathing": ["570F4701010302"],
    }
    color_modes = frozenset({ColorMode.RGB, ColorMode.COLOR_TEMP})

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._own_change = -OWN_CHANGE_WINDOW

    # --- state ------------------------------------------------------------------------

    @property
    def mode(self) -> BulbColorMode:
        return BulbColorMode(self.data.get("color_mode") or BulbColorMode.UNKNOWN.value)

    @property
    def color_mode(self) -> ColorMode:
        return COLOR_MODES[self.mode]

    # --- reading ------------------------------------------------------------------------

    def _accepted(self, reply: bytes) -> bool:
        """01, 06, 0C and 80-FE, as the app's ``BcdSucceedIAction`` (docs, Bugs 3)."""
        if not reply:
            raise OperationError(f"{self.name}: no reply")
        return bool(floor_lamp_accepted(reply[0]))

    def parse_status(self, data: bytes) -> dict[str, Any]:
        """``570F4801`` (``BleMsgParser.i``, >= 10 bytes).

        ``[1]`` bit 7 on, ``[2]`` brightness, ``[3..5]`` RGB, ``[6..7]`` K, ``[8]``
        mode (``FF``: ``[10]`` if present, else white when K > 0, otherwise
        colour), ``[9]`` preset index in modes <= 3 (``FF`` = none).
        """
        kelvin = int.from_bytes(data[6:8], "big")
        if (mode := data[8]) == 0xFF:
            if len(data) > 10:
                mode = data[10]
            else:
                mode = (BulbColorMode.COLOR_TEMP if kelvin else BulbColorMode.RGB).value
        self._state.update(r=data[3], g=data[4], b=data[5], cw=kelvin)
        return {
            "isOn": bool(data[1] & 0x80),
            # the app takes the full byte (0 -> 1); the mask stays until a device
            # shows a value above 100 (docs, Mismatches) (?)
            "brightness": data[2] & 0x7F,
            "r": data[3],
            "g": data[4],
            "b": data[5],
            "cw": kelvin,
            "color_mode": mode,
            "preset_index": data[9] if mode <= BulbColorMode.DYNAMIC.value else NO_PRESET,
        }

    def parse_state(self, version: bytes, data: bytes) -> dict[str, Any]:
        return self.parse_status(data) | {"firmware": version[2] / 10.0}

    async def read_status(self) -> dict[str, Any] | None:
        reply = await self.request(STATUS)
        if not self._accepted(reply) or len(reply) < 10:
            return None
        return self.parse_status(reply)

    async def update(self) -> None:
        """The status only; the firmware is a setting."""
        if (status := await self.read_status()) is not None:
            self._last_full_update = time.monotonic()
            self.merge(status)

    async def refresh(self) -> None:
        """New advertisement sequence: read the status, unless it only echoes our
        own command (the app reads nothing after a command either)."""
        if time.monotonic() - self._own_change < OWN_CHANGE_WINDOW:
            return
        await self.update()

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

    # --- operations ---------------------------------------------------------------------

    async def _send(self, command: str, assumed: dict[str, Any]) -> bool:
        """Send ``command``; keep ``assumed`` when accepted (as the app does), else
        read the status to learn what the bulb really did."""
        accepted = self._accepted(await self.request(command))
        if accepted:
            self._own_change = time.monotonic()
            for key in ("r", "g", "b", "cw"):
                if key in assumed:
                    self._state[key] = assumed[key]
            self.merge(assumed)
        else:
            await self.update()
        return accepted

    async def turn_on(self) -> bool:
        return await self._send(self.turn_on_command, {"isOn": True})

    async def turn_off(self) -> bool:
        return await self._send(self.turn_off_command, {"isOn": False})

    async def set_brightness(self, brightness: int) -> bool:
        _validate_brightness(brightness)
        return await self._send(self.brightness_command.format(f"{brightness:02X}"),
                                {"isOn": True, "brightness": brightness})

    async def set_color_temp(self, brightness: int, color_temp: int) -> bool:
        _validate_brightness(brightness)
        _validate_color_temp(color_temp)
        return await self._send(
            self.color_temp_command.format(f"{brightness:02X}{color_temp:04X}"),
            {"isOn": True, "brightness": brightness, "cw": color_temp,
             "color_mode": BulbColorMode.COLOR_TEMP.value, "preset_index": NO_PRESET},
        )

    async def set_rgb(self, brightness: int, r: int, g: int, b: int) -> bool:
        _validate_brightness(brightness)
        _validate_rgb(r, g, b)
        return await self._send(
            self.rgb_command.format(f"{brightness:02X}{r:02X}{g:02X}{b:02X}"),
            {"isOn": True, "brightness": brightness, "r": r, "g": g, "b": b,
             "color_mode": BulbColorMode.RGB.value, "preset_index": NO_PRESET},
        )

    async def set_effect(self, effect: str, brightness: int | None = None) -> bool:
        """Play a dynamic preset. Its frame carries no brightness: ``brightness``
        is not used."""
        if brightness is not None:
            _validate_brightness(brightness)
        if not (commands := self.effect_frames(effect, brightness)):
            raise OperationError(f"Effect {effect} not supported")
        accepted = False
        for command in commands:
            accepted |= await self._send(command, {})
        if accepted:
            self.merge({"effect": effect.lower(), "isOn": True,
                        "color_mode": BulbColorMode.DYNAMIC.value})
        return accepted
