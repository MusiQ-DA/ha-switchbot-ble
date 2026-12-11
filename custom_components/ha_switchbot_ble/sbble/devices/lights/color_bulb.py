"""Color Bulb: RGB, colour temperature, dynamic presets (docs/color-bulb.md).

Effects are the dynamic presets stored on the bulb (section 3): id 0 the
built-in rainbow (``colorful``), then the user's presets (``flickering``,
``breathing``, ``preset_3``, …) and the loop. The list is read with the
settings; the running effect comes from the mode and the preset index.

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

from dataclasses import dataclass
from enum import Enum
import logging
import time
from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.errors import OperationError
from .light_base import (
    ColorMode,
    LightBase,
    LightSettings,
    _validate_brightness,
    _validate_color_temp,
    _validate_rgb,
)
from .strip_base import floor_lamp_accepted

_LOGGER = logging.getLogger(__name__)

HEADER = "570F4701"
STATUS = "570F4801"
FIRMWARE = "570003"  # the app's firmware page is the shared strip one (?)
NO_PRESET = 0xFF  # status [9]: no preset selected
# dynamic presets stored on the bulb (docs section 3); reads only, never 570F4704
PRESET_COUNTS = "570F480400"  # [3] white, [4] colour, [5] dynamic (incl. the rainbow)
PRESET_HEADER = "570F48040301"  # + {index}: [2] id, [3] speed, [4] n, [5..] modes + 1
LOOP_LIST = "570F480404"  # [1] count, [2..] preset ids
PLAY_PRESET = f"{HEADER}0103"  # + {id}: the app sends the list position (id == index)
PLAY_LOOP = f"{HEADER}0104"
# transition modes of a dynamic preset, in the app's order (header byte - 1)
PRESET_MODES = ("fade_in", "fade_out", "display", "breath", "flash")
# id 0 is the bulb's fixed rainbow (the app shows its own copy: 7 colours,
# fade in, speed 50); 1 and 2 keep the keys our effects always had, although
# they play whatever the user saved in those slots (docs, Bugs 6) (?)
PRESET_KEYS = {0: "colorful", 1: "flickering", 2: "breathing"}
RAINBOW_SPEED = 50
LOOP = "loop"
MUSIC = "music"  # reported in mode 6; not offered (the phone's microphone drives it)
# usage counters (BulbUsageActivity): the app sets the time zone first
TIME_ZONE = "57000502"  # + {UTC offset in hours + 12}
USAGE = "570F480601"  # [1..12]: 6 x 2 B BE, lit minutes and Wh per window
USAGE_KEYS = ("usage_day_time", "usage_day_energy", "usage_week_time",
              "usage_week_energy", "usage_month_time", "usage_month_energy")
# a new advertisement sequence within this many seconds of our own accepted
# command is taken as its echo: no status read for it
OWN_CHANGE_WINDOW = 10.0


@dataclass(frozen=True)
class DynamicPreset:
    """A dynamic preset stored on the bulb (header only: the colours are not
    needed to play it)."""

    index: int
    speed: int
    modes: tuple[str, ...]

    @property
    def key(self) -> str:
        return preset_key(self.index)


def preset_key(index: int) -> str:
    """Our effect key: fixed (automations use it), never the user's name."""
    return PRESET_KEYS.get(index, f"preset_{index}")


def preset_index(key: str) -> int | None:
    """Index for an effect key; ``preset_0`` / ``preset_1`` / ``preset_2`` are
    accepted as aliases of the three fixed keys."""
    key = key.lower()
    if (index := next((i for i, k in PRESET_KEYS.items() if k == key), None)) is not None:
        return index
    if key.startswith("preset_") and key[7:].isdigit():
        return int(key[7:])
    return None


def parse_preset_header(reply: bytes) -> DynamicPreset | None:
    """``570F48040301 {index}`` reply (``getBulbDynamicFunction``)."""
    if len(reply) < 5:
        return None
    count = reply[4]
    modes = tuple(PRESET_MODES[m - 1] if 0 < m <= len(PRESET_MODES) else PRESET_MODES[0]
                  for m in reply[5:5 + count])
    return DynamicPreset(reply[2], reply[3], modes)


RAINBOW = DynamicPreset(0, RAINBOW_SPEED, ("fade_in",))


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


def parse_usage(reply: bytes) -> dict[str, int] | None:
    """``570F480601``: lit minutes and Wh for the last day, 7 days and month
    (the app shows minutes / 60 h and Wh / 1000 kWh)."""
    if len(reply) < 13:
        return None
    return {key: int.from_bytes(reply[1 + 2 * i:3 + 2 * i], "big")
            for i, key in enumerate(USAGE_KEYS)}


@device("Color Bulb", "u", "U")
class ColorBulb(LightSettings, LightBase):
    model = Model.COLOR_BULB
    parse = staticmethod(parse_bulb)
    # power loss 4802 / 4702, sleep timer 4805 / 4705 (LightSettings); the timer
    # value is the end time in Unix s (BulbControlActivity: value - now)
    write_prefix = "570F47"
    read_prefix = "570F48"
    timer_end_time = True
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
    # until the presets are read: the three effects the bulb always offered
    effects = {preset_key(i): [f"{PLAY_PRESET}{i:02X}"] for i in range(3)}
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

    # --- effects (dynamic presets) ------------------------------------------------------

    @property
    def presets(self) -> list[DynamicPreset] | None:
        """The dynamic presets read from the bulb (None before the first read)."""
        return self._state.get("presets")

    def effect_keys(self) -> list[str]:
        """Rainbow, the user's presets by index, then the loop when one is saved.
        Before the first read: the three effects of the old fixed list."""
        if (presets := self.presets) is None:
            return list(self.effects)
        keys = [preset.key for preset in presets]
        if self.data.get("loop_count"):
            keys.append(LOOP)
        return keys

    def preset_modes(self) -> dict[str, list[str]]:
        """Transition modes of each preset, by effect key (for the panel)."""
        return {p.key: list(p.modes) for p in self.presets or ()}

    def get_effect(self) -> str | None:
        """From the device: the preset index in mode 3 (status ``[9]``), the
        loop in mode 4, music in mode 6. None in white / colour and in mode 5,
        where the app selects no preset either (?)."""
        mode = self.mode
        if mode is BulbColorMode.DYNAMIC:
            index = self.data.get("preset_index", NO_PRESET)
            return None if index == NO_PRESET else preset_key(index)
        if mode is BulbColorMode.LOOP:
            return LOOP
        if mode is BulbColorMode.MUSIC:
            return MUSIC
        return None

    def effect_frames(self, effect: str, brightness: int | None) -> list[str] | None:
        if effect.lower() == LOOP:
            return [PLAY_LOOP]
        if (index := preset_index(effect)) is None:
            return None
        if self.presets is not None and index >= len(self.presets):
            return None  # no such preset on the bulb
        return [f"{PLAY_PRESET}{index:02X}"]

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

    async def read_presets(self) -> list[DynamicPreset] | None:
        """The effect list: the dynamic preset count (``570F480400`` ``[5]``), the
        header of each user preset (``570F48040301 {index}``) and the loop
        length (``570F480404`` ``[1]``). Id 0 is not read: the app always
        shows its own copy of the rainbow. A failed read keeps the last list."""
        if (counts := await self._read(PRESET_COUNTS, 6)) is None:
            return self.presets
        presets = [RAINBOW]
        for index in range(1, counts[5]):
            reply = await self._read(f"{PRESET_HEADER}{index:02X}", 5)
            if reply is None or (preset := parse_preset_header(reply)) is None:
                return self.presets
            # the app plays by list position, so the index is the id (?)
            presets.append(DynamicPreset(index, preset.speed, preset.modes))
        self._state["presets"] = presets
        if (loop := await self._read(LOOP_LIST, 2)) is not None:
            self.merge({"loop_count": loop[1]})
        self.merge({"preset_count": len(presets)})
        self.notify()  # the list lives outside data: tell the listeners
        return presets

    async def sync_time_zone(self) -> bool:
        """``57000502 {UTC offset h + 12}``, as the app sends it before reading
        the usage counters (their day starts at local midnight (?))."""
        offset = round(time.localtime().tm_gmtoff / 3600) + 12
        if self._accepted(await self.request(f"{TIME_ZONE}{offset:02X}")):
            return True
        _LOGGER.debug("%s: time zone not accepted", self.name)
        return False

    async def read_usage(self) -> dict[str, int] | None:
        """Usage counters (minutes, Wh), the time zone set first. A refused time
        zone does not stop the read: the counters are still worth having."""
        await self.sync_time_zone()
        if (reply := await self._read(USAGE, 13)) is None or (usage := parse_usage(reply)) is None:
            return None
        self.merge(usage)
        return usage

    async def read_settings(self) -> dict[str, Any]:
        """What changes rarely: read after startup, every 6 h and on request.
        A read the bulb does not answer is skipped (its entity is not created)."""
        await self.read_firmware()
        await self.read_power_loss_and_timer()
        await self.read_presets()
        await self.read_usage()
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
        """Play a dynamic preset (``570F4701 0103 {id}``) or the loop
        (``570F4701 0104``). The frames carry no brightness: ``brightness`` is
        not used."""
        if brightness is not None:
            _validate_brightness(brightness)
        if not (commands := self.effect_frames(effect, brightness)):
            raise OperationError(f"Effect {effect} not supported")
        if effect.lower() == LOOP:
            assumed = {"isOn": True, "color_mode": BulbColorMode.LOOP.value}
        else:
            assumed = {"isOn": True, "color_mode": BulbColorMode.DYNAMIC.value,
                       "preset_index": preset_index(effect)}
        return await self._send(commands[0], assumed)
