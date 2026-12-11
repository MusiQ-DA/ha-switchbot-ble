"""What the RGBIC lights share: strip protocol, encrypted, RGBIC effects.

RGBICWW Strip Light, RGBICWW Floor Lamp, RGBICWW Light Bars, Permanent Outdoor
Light; the RGBIC neon rope lights use the effects with RGB only. Effects are
``570F490D`` frames built from :data:`presets.RGBIC_EFFECTS`.
"""

from __future__ import annotations

from typing import ClassVar

from .light_base import ColorMode
from .presets import RGBIC_EFFECTS, Preset, effect_frames, match
from .strip_base import (
    COLOR_MODES,
    NO_EFFECT,
    EncryptedStripBase,
    StripLightColorMode,
    strip_parser,
)

# one mode numbering for every strip; the old name stays importable
RGBICStripLightColorMode = StripLightColorMode

__all__ = ["COLOR_MODES", "RGBICStripLightColorMode", "RgbicLightBase", "RgbicNeonLightBase"]

EFFECT_PARAMS = "570F4A0D02"  # [1..2] effect id BE, [3] speed, [4] colour count
EFFECT_COLOURS = "570F4A0D01"  # + offset + n (<= 5): RGB from [2]


class RgbicLightBase(EncryptedStripBase):
    """RGBICWW lights: RGB and colour temperature."""

    parse = staticmethod(strip_parser(cw_at=10))  # rule group rgbic: no colour preview
    presets: ClassVar[tuple[Preset, ...]] = RGBIC_EFFECTS
    effect_mode = StripLightColorMode.EFFECT
    color_modes = frozenset({ColorMode.RGB, ColorMode.COLOR_TEMP})

    def preset_frames(self, preset: Preset, brightness: int | None) -> list[str]:
        """Effect frames carry no brightness: one asked for is sent after them."""
        frames = effect_frames(preset)
        if brightness is not None:
            frames.append(self.brightness_command.format(f"{brightness:02X}"))
        return frames

    async def read_effect(self) -> str | None:
        """The running effect: id from ``570F4A0D02``, colours from ``570F4A0D01``,
        matched against the built-in list (ids 50-63 are also the animations of
        custom effects, so the colours decide)."""
        params = await self.request(EFFECT_PARAMS)
        if not self._accepted(params) or len(params) < 5:
            return None
        effect_id, count = int.from_bytes(params[1:3], "big"), params[4]
        self.merge({"effect_speed": params[3]})
        colours: list[int] = []
        while len(colours) < count:
            n = min(5, count - len(colours))
            reply = await self.request(f"{EFFECT_COLOURS}{len(colours):02X}{n:02X}")
            if not self._accepted(reply):
                return None
            rgb = reply[2:2 + 3 * n]
            if len(rgb) < 3:
                break
            colours += [int.from_bytes(rgb[i:i + 3], "big") for i in range(0, len(rgb) - 2, 3)]
        preset = match(self.presets, effect_id, colours)
        self.merge({"effect": preset.key if preset else NO_EFFECT})
        return preset.key if preset else None


class RgbicNeonLightBase(RgbicLightBase):
    """RGBIC neon rope lights: RGB only (no white tab in the app), RGBIC effects.

    The rgbic advertisement rule gives them a colour temperature too; it is
    parsed but not used.
    """

    color_modes = frozenset({ColorMode.RGB})
    color_temp_command = ""
