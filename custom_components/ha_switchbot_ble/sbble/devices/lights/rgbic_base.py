"""What the RGBIC lights share: strip protocol, encrypted, RGBIC effects.

RGBICWW Strip Light, RGBICWW Floor Lamp, RGBICWW Light Bars, Permanent Outdoor
Light; the RGBIC neon rope lights use the effects with RGB only. Effects are
``570F490D`` frames built from :data:`presets.RGBIC_EFFECTS` and the user's own
effects (:attr:`RgbicLightBase.own_effects`). The light keeps no effect list: an own
effect is an animation, colours and a speed sent when it starts, like a built-in one.
"""

from __future__ import annotations

from typing import Any, ClassVar

from ...core.errors import OperationError
from .light_base import ColorMode
from .presets import RGBIC_EFFECTS, Preset, by_key, effect_frames, match
from .strip_base import (
    DEFAULT_MUSIC_SENSITIVITY,
    DEFAULT_SCENE_BRIGHTNESS,
    MULTI_COLOUR,
    MUSIC_COLOURS,
    NO_EFFECT,
    EncryptedStripBase,
    StripLightColorMode,
    strip_parser,
)

EFFECT_PARAMS = "570F4A0D02"  # [1..2] effect id BE, [3] speed, [4] colour count
EFFECT_COLOURS = "570F4A0D01"  # + offset + n (<= 5): RGB from [2]
MUSIC_STYLE = "570F4A0800"  # [1] style
BEAD_COUNT = "570F4A03"  # [1] 1-72; write 570F4903 {n}
# in the app's order
MUSIC_STYLES = ("beat", "audio_wave", "bloom", "collision", "flow", "energy")
BEADS_MIN_FIRMWARE = 7  # bead count and segments: BLE firmware version >= 7 (raw byte)


class RgbicLightBase(EncryptedStripBase):
    """RGBICWW lights: RGB and colour temperature."""

    parse = staticmethod(strip_parser(cw_at=10))  # RGBIC layout: no colour preview
    presets: ClassVar[tuple[Preset, ...]] = RGBIC_EFFECTS
    effect_mode = StripLightColorMode.EFFECT
    color_modes = frozenset({ColorMode.RGB, ColorMode.COLOR_TEMP})
    # bead (LED group) count setting: RGBICWW Strip Light and Outdoor Light only
    has_bead_count: ClassVar[bool] = False

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # the user's own effects, keyed by their name (kept by Home Assistant)
        self.own_effects: tuple[Preset, ...] = ()

    def all_effects(self) -> tuple[Preset, ...]:
        return (*self.presets, *self.own_effects)

    def effect_keys(self) -> list[str]:
        return [preset.key for preset in self.all_effects()]

    def effect_frames(self, effect: str, brightness: int | None) -> list[str] | None:
        if (preset := by_key(self.all_effects(), effect)) is None:
            return None
        return self.preset_frames(preset, brightness)

    def preset_frames(self, preset: Preset, brightness: int | None) -> list[str]:
        """Effect frames carry no brightness: one asked for is sent after them."""
        frames = effect_frames(preset)
        if brightness is not None:
            frames.append(self.brightness_command.format(f"{brightness:02X}"))
        return frames

    async def read_effect(self) -> str | None:
        """The running effect matched against the built-in and own effects by id and
        colours (ids 50-63 are also the animations of own effects, so the colours
        decide; the speed is a setting and left out)."""
        if (running := await self.read_running_effect()) is None:
            return None
        preset = match(self.all_effects(), running.mode, list(running.colors))
        self.merge({"effect": preset.key if preset else NO_EFFECT})
        return preset.key if preset else None

    async def read_running_effect(self) -> Preset | None:
        """Id, colours and speed of the running effect (``570F4A0D02`` + ``570F4A0D01
        {offset} {n}``), as an unnamed preset; None when the light does not answer."""
        if (params := await self._read_effect_params()) is None:
            return None
        effect_id, count = int.from_bytes(params[1:3], "big"), params[4]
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
        return Preset("", "", effect_id, params[3], tuple(colours))

    async def try_effect(self, effect: Preset) -> None:
        """Play an effect at its own speed without keeping it (the panel's editor)."""
        await self._play(effect_frames(effect), effect.name or "effect")
        known = match(self.all_effects(), effect.mode, list(effect.colors))
        self.merge({"effect_speed": effect.rate, "effect": known.key if known else NO_EFFECT})
        await self.update_quietly()

    async def _read_effect_params(self) -> bytes | None:
        """``570F4A0D02``: [1..2] effect id, [3] speed (merged), [4] colour count."""
        if (params := await self._read(EFFECT_PARAMS, 5)) is not None:
            self.merge({"effect_speed": params[3]})
        return params

    # --- settings -----------------------------------------------------------------------

    async def _read_mode_settings(self) -> None:
        """Effect speed, music style and colours, bead count."""
        await self._read_effect_params()
        if (style := await self._read(MUSIC_STYLE, 2)) is not None and style[1] < len(MUSIC_STYLES):
            self.merge({"music_style": MUSIC_STYLES[style[1]]})
        if (music := await self._read(MUSIC_COLOURS, 2)) is not None:
            self.merge({"music_multi": music[1]})
        if self.has_bead_count and self._firmware_raw() >= BEADS_MIN_FIRMWARE \
                and (beads := await self._read(BEAD_COUNT, 2)) is not None:
            self.merge({"bead_count": beads[1]})

    def _firmware_raw(self) -> int:
        return round((self.data.get("firmware") or 0) * 10)

    async def set_effect_speed(self, speed: int) -> None:
        """Effect speed byte 0-255 (``570F490D03``; the app shows round(v / 2.55) %)."""
        if not 0 <= speed <= 255:
            raise ValueError("speed must be 0-255")
        await self._write(f"570F490D03{speed:02X}", "effect speed")
        self.merge({"effect_speed": speed})

    def music_frame(self) -> str:
        """``570F4908 02 {multi} {style} {brightness} 00 {sensitivity} {00|02}``: the
        last byte is 00 for Beat, else 02, meaning unknown (?)."""
        multi = self.data.get("music_multi", MULTI_COLOUR)
        style = MUSIC_STYLES.index(self.data.get("music_style") or MUSIC_STYLES[0])
        sensitivity = self.data.get("music_sensitivity", DEFAULT_MUSIC_SENSITIVITY)
        brightness = max(1, self.brightness or DEFAULT_SCENE_BRIGHTNESS)
        return (f"570F490802{multi:02X}{style:02X}{brightness:02X}00{sensitivity:02X}"
                f"{0 if style == 0 else 2:02X}")

    async def set_music_style(self, style: str) -> None:
        """RGBIC music style; sent at once when music mode is on."""
        if style not in MUSIC_STYLES:
            raise ValueError(f"unknown music style {style}")
        self.merge({"music_style": style})
        if self.is_music_on():
            await self._write(self.music_frame(), "music style")

    async def set_bead_count(self, count: int) -> None:
        """Number of LED groups, 1-72 (``570F4903``)."""
        if not self.has_bead_count:
            raise OperationError(f"{self.model} has no bead count setting")
        if not 1 <= count <= 72:
            raise ValueError("bead count must be 1-72")
        await self._write(f"570F4903{count:02X}", "bead count")
        self.merge({"bead_count": count})


class RgbicNeonLightBase(RgbicLightBase):
    """RGBIC neon rope lights: RGB only (no white tab in the app), RGBIC effects.

    The rgbic advertisement rule gives them a colour temperature too; it is
    parsed but not used.
    """

    color_modes = frozenset({ColorMode.RGB})
    color_temp_command = ""
