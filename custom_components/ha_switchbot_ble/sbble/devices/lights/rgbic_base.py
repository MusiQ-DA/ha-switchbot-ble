"""What the RGBIC lights share: strip protocol, encrypted, RGBIC effects.

RGBICWW Strip Light, RGBICWW Floor Lamp, RGBICWW Light Bars, Permanent Outdoor
Light; the RGBIC neon rope lights use the effects with RGB only. Effects are
``570F490D`` frames built from :data:`presets.RGBIC_EFFECTS`.
"""

from __future__ import annotations

from typing import ClassVar

from .light_base import ColorMode
from .presets import RGBIC_EFFECTS, Preset, effect_frames
from .strip_base import (
    COLOR_MODES,
    EncryptedStripBase,
    StripLightColorMode,
    parse_strip,
    parse_strip_cw,
)

# one mode numbering for every strip; the old name stays importable
RGBICStripLightColorMode = StripLightColorMode

__all__ = ["COLOR_MODES", "RGBICStripLightColorMode", "RgbicLightBase", "RgbicNeonLightBase"]


class RgbicLightBase(EncryptedStripBase):
    """RGBICWW lights: RGB and colour temperature."""

    parse = staticmethod(parse_strip_cw(10))
    presets: ClassVar[tuple[Preset, ...]] = RGBIC_EFFECTS
    color_modes = frozenset({ColorMode.RGB, ColorMode.COLOR_TEMP})

    def preset_frames(self, preset: Preset, brightness: int | None) -> list[str]:
        """Effect frames carry no brightness: one asked for is sent after them."""
        frames = effect_frames(preset)
        if brightness is not None:
            frames.append(self.brightness_command.format(f"{brightness:02X}"))
        return frames


class RgbicNeonLightBase(RgbicLightBase):
    """RGBIC neon rope lights: RGB only, RGBIC effects."""

    parse = staticmethod(parse_strip)
    color_modes = frozenset({ColorMode.RGB})

    @property
    def color_mode(self) -> ColorMode:
        return ColorMode.RGB
