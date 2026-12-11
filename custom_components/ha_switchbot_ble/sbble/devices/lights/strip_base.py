"""What the light strips share: the 570F49 commands, state read and colour modes.

Light Strip, Strip Light 3, Floor Lamp, Candle Warmer Lamp and the RGBIC lights
all use this protocol (docs/light-strips.md). The legacy Light Strip is plain;
the others are the app's "floor lamp" family (:class:`EncryptedStripBase`).
"""

from __future__ import annotations

from enum import Enum
import time
from typing import Any, ClassVar

from ...core.device import EncryptedDevice
from ...core.errors import OperationError
from .light_base import ColorMode, LightBase, parse_strip
from .presets import STRIP_SCENES, Preset, by_key, match, scene_frames

HEADER = "570F4901"
STATUS = "570F4A01"
FIRMWARE = "570003"
BASIC_STATUS = "570F4A0700"  # [2] mode, [4] brightness, [5] scene rate, [6] music sensitivity
SCENE_COLOURS = "570F4A0701"  # + offset: [2] total, [3] offset, [4] animation, RGB from [5]
NO_EFFECT = ""  # "effect" when none or an unknown one runs (merge never stores None)
# scene brightness while the light's brightness is not known yet (the old fixed value)
DEFAULT_SCENE_BRIGHTNESS = 60


class StripLightColorMode(Enum):
    """Light mode: advertisement ``mfr[8]`` bits 0-3, status ``[10]`` (one numbering
    for every strip, ``LightStripTool`` in the app)."""

    SEGMENTED = 1  # segment (step) colours; the app shows the colour tab
    RGB = 2
    SCENE = 3
    MUSIC = 4
    CONTROLLER = 5  # no label in the app (?)
    COLOR_TEMP = 6
    EFFECT = 7  # RGBIC effects
    UNKNOWN = 10

    @classmethod
    def _missing_(cls, value: object) -> StripLightColorMode:
        # the app shows every other value as colour; never fail on one
        return cls.UNKNOWN


COLOR_MODES = {
    # segment colours: the app shows the colour tab, so RGB here (?) (the status
    # RGB after segment control is not known)
    StripLightColorMode.SEGMENTED: ColorMode.RGB,
    StripLightColorMode.RGB: ColorMode.RGB,
    StripLightColorMode.SCENE: ColorMode.EFFECT,
    StripLightColorMode.MUSIC: ColorMode.EFFECT,
    StripLightColorMode.CONTROLLER: ColorMode.EFFECT,
    StripLightColorMode.COLOR_TEMP: ColorMode.COLOR_TEMP,
    StripLightColorMode.EFFECT: ColorMode.EFFECT,
    StripLightColorMode.UNKNOWN: ColorMode.OFF,
}


def colour_preview(mfr: bytes) -> list[str] | None:
    """The app's colour preview, ``mfr[9..14]``: up to 8 colours of 3 x 2 bits
    (R, G, B) in one 48-bit stream; a channel ``c`` is ``(c + 1) * 64 - 1``,
    an all-zero colour is no colour. Only when the data is >= 15 bytes."""
    if len(mfr) < 15:
        return None
    bits = int.from_bytes(mfr[9:15], "big")
    colours = []
    for i in range(8):
        value = bits >> (42 - 6 * i) & 0x3F
        if value:
            colours.append("#" + "".join(
                f"{(value >> shift & 3) * 64 + 63:02X}" for shift in (4, 2, 0)))
    return colours


def strip_parser(*, cw_at: int | None = None, preview: bool = False):
    """Advertisement of the strips (``ble_parse_rule.json`` groups floorLamp / rgbic,
    the legacy strip's parser): on, brightness, mode, timer running (``mfr[8]``
    bit 7), the colour temperature at ``cw_at`` (big endian) and the colour
    preview. Each value needs only its own bytes, like the app's rules: a short
    advertisement still gives on, brightness and mode."""

    def parse(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
        if not (data := parse_strip(service, mfr)):
            return {}
        assert mfr is not None
        data["timer_running"] = bool(mfr[8] & 0x80)
        if preview and (colours := colour_preview(mfr)) is not None:
            data["color_preview"] = colours
        if cw_at is not None and len(mfr) >= cw_at + 2 \
                and (kelvin := int.from_bytes(mfr[cw_at:cw_at + 2], "big")):
            data["cw"] = kelvin
        return data

    return parse


def floor_lamp_accepted(status: int) -> bool:
    """Reply status the app's floor-lamp family takes as success
    (``DeviceEncryptManager.w``): 01, 06, 0C, or bit 7 set except FF."""
    return status in (0x01, 0x06, 0x0C) or (status & 0x80 and status != 0xFF)


class LightStripBase(LightBase):
    """Light strip protocol (as the legacy, unencrypted Light Strip uses it)."""

    parse = staticmethod(strip_parser(preview=True))
    turn_on_command = f"{HEADER}01"
    turn_off_command = f"{HEADER}02"
    rgb_command = f"{HEADER}12{{}}"
    color_temp_command = f"{HEADER}11{{}}"
    brightness_command = f"{HEADER}14{{}}"
    basic_info_commands = (FIRMWARE, STATUS)
    firmware_command = FIRMWARE
    status_command = STATUS
    status_min_length = 11  # [10] is the mode
    # 570F4901 sub-commands the device answers with the status frame (so no read
    # is needed after them); legacy strip: toggle and brightness (app 10.12)
    status_replies: ClassVar[frozenset[str]] = frozenset({"03", "14"})
    presets: ClassVar[tuple[Preset, ...]] = STRIP_SCENES
    effect_mode: ClassVar[StripLightColorMode] = StripLightColorMode.SCENE
    color_modes = frozenset({ColorMode.RGB})

    # --- state --------------------------------------------------------------------------

    @property
    def color_mode(self) -> ColorMode:
        mode = COLOR_MODES[StripLightColorMode(self.data.get("color_mode") or 10)]
        if mode is ColorMode.COLOR_TEMP and mode not in self.color_modes:
            return ColorMode.RGB  # an RGB-only light never reports white (?)
        return mode

    @property
    def color_temp(self) -> int | None:
        if ColorMode.COLOR_TEMP not in self.color_modes:
            return None  # no white channel: the status bytes mean nothing
        return self.data.get("cw") or self._state.get("cw") or self.min_temp

    def get_effect(self) -> str | None:
        """The running scene / effect: only in the scene (effect) mode, read from
        the device on a new advertisement sequence (:meth:`read_effect`)."""
        if self.data.get("color_mode") != self.effect_mode.value:
            return None
        return self.data.get("effect") or None

    # --- effects / scenes -----------------------------------------------------------------

    def effect_keys(self) -> list[str]:
        return [preset.key for preset in self.presets]

    def effect_frames(self, effect: str, brightness: int | None) -> list[str] | None:
        if (preset := by_key(self.presets, effect)) is None:
            return None
        return self.preset_frames(preset, brightness)

    def preset_frames(self, preset: Preset, brightness: int | None) -> list[str]:
        """Scene: the app sends the current brightness (1-100) in the header."""
        if brightness is None:
            brightness = self.brightness or DEFAULT_SCENE_BRIGHTNESS
        return scene_frames(preset, max(1, brightness))

    # --- reading --------------------------------------------------------------------------

    async def refresh(self) -> None:
        """New advertisement sequence: the status, and the running scene / effect
        when the light is in that mode (the device keeps no scene id)."""
        await self.update()
        if self.presets and self.data.get("color_mode") == self.effect_mode.value:
            await self.read_effect()

    async def read_effect(self) -> str | None:
        """Scene from ``570F4A0700`` + ``570F4A0701 {offset}``: animation and colours
        matched against the built-in scenes (rate is a setting, not compared).

        Which of 4A07 / 4A08 is scene and which music is taken from the write
        frames: the app's branch is inverted in the decompiled code (?).
        """
        basic = await self.request(BASIC_STATUS)
        if self._accepted(basic) and len(basic) >= 7:
            self.merge({"scene_speed": basic[5], "music_sensitivity": basic[6]})
        animation, total, colours = None, None, []
        while total is None or len(colours) < total:
            # paged: a light returns up to 4 (Strip Light 3) or 5 (Light Strip) colours
            page = await self.request(f"{SCENE_COLOURS}{len(colours):02X}")
            if not self._accepted(page) or len(page) < 5:
                return None
            total, animation = page[2], page[4]
            rgb = page[5:5 + 3 * (total - len(colours))]
            if len(rgb) < 3:
                break
            colours += [int.from_bytes(rgb[i:i + 3], "big") for i in range(0, len(rgb) - 2, 3)]
        preset = match(self.presets, animation, colours)
        self.merge({"effect": preset.key if preset else NO_EFFECT})
        return preset.key if preset else None

    def parse_status(self, data: bytes) -> dict[str, Any]:
        """Status frame (``570F4A01`` reply and the reply to most set commands)."""
        self._state.update(r=data[3], g=data[4], b=data[5])
        status = {
            "isOn": bool(data[1] & 0x80),
            "brightness": data[2] & 0x7F,
            "r": data[3],
            "g": data[4],
            "b": data[5],
            "color_mode": data[10] & 0x0F,
        }
        if ColorMode.COLOR_TEMP in self.color_modes:
            self._state["cw"] = status["cw"] = int.from_bytes(data[7:9], "big")
        return status

    def parse_state(self, version: bytes, data: bytes) -> dict[str, Any]:
        return self.parse_status(data) | {"firmware": version[2] / 10.0}

    async def read_status(self) -> dict[str, Any] | None:
        reply = await self.request(self.status_command)
        if not self._accepted(reply) or len(reply) < self.status_min_length:
            return None
        return self.parse_status(reply)

    async def update(self) -> None:
        """The status only: the firmware is read with the settings (:meth:`read_settings`)."""
        if (status := await self.read_status()) is not None:
            self._last_full_update = time.monotonic()
            self.merge(status)

    async def read_firmware(self) -> float | None:
        reply = await self.request(self.firmware_command)
        if not self._accepted(reply) or len(reply) < 3:
            return None
        self.merge({"firmware": reply[2] / 10.0})
        return self.data["firmware"]

    async def read_settings(self) -> dict[str, Any]:
        """What changes rarely: read after startup, every 6 h and on request."""
        await self.read_firmware()
        return self.data

    # --- operations -------------------------------------------------------------------------

    def _answers_status(self, command: str) -> bool:
        command = command.upper()
        return command.startswith(HEADER) and command[8:10] in self.status_replies

    async def _operate(self, command: str | None) -> bool:
        """Send ``command``; take the state from its reply when it is the status
        frame (as the app does), else read the status."""
        if not command:
            raise OperationError(f"{self.model} does not support this")
        reply = await self.request(command)
        accepted = self._accepted(reply)
        if accepted and self._answers_status(command) and len(reply) >= self.status_min_length:
            self._last_full_update = time.monotonic()
            self.merge(self.parse_status(reply))
        else:
            await self.update()
        return accepted


class EncryptedStripBase(LightStripBase, EncryptedDevice):
    """The app's floor-lamp family: Strip Light 3, Floor Lamp, Neon Lamp, the RGBIC
    lights and the Candle Warmer Lamp. Always encrypted; wider reply acceptance;
    toggle, colour temperature, colour and brightness answer with the status."""

    status_replies = frozenset({"03", "11", "12", "14"})

    def _accepted(self, reply: bytes) -> bool:
        if not reply:
            raise OperationError(f"{self.name}: no reply")
        return bool(floor_lamp_accepted(reply[0]))


def parse_strip_cw(offset: int):
    """Strip layout that must also carry the colour temperature at ``offset``
    (the value itself is not used: the state read has it)."""

    def parse(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
        if not (data := parse_strip(service, mfr)) or len(mfr) < offset + 2:
            return {}
        return data

    return parse

