"""Built-in scenes and RGBIC effects of the light strips, as data.

The lists are the defaults the SwitchBot cloud gives every new light (its RGBIC
effect list and its strip scene list), downloaded 2026-12-10; docs/light-strips.md section 5 has
the same tables. Frames are built the way the app 10.12 builds them.

The keys are ours and stay fixed (automations use them); ``name`` is the
app's label. The tuple order is the app's list order (cloud ``index``).
"""

from __future__ import annotations

from dataclasses import dataclass

SCENE = "570F4907"
EFFECT = "570F490D"
COLOURS_PER_PACKET = 3


@dataclass(frozen=True)
class Preset:
    """One scene or effect: ``mode`` is the scene animation or the effect id."""

    key: str
    name: str  # label in the app
    mode: int
    rate: int  # scene: period 0-60 s (higher is slower); effect: speed 0-255
    colors: tuple[int, ...]  # 0xRRGGBB, in packet order


# The animations of own (custom) effects, as the app's editor offers them: 50 Flow,
# 52 Bounce, 53 Breath, 55 Overlay, 57 Stack, 61 Wave, 62 Flash, 63 Comet.
OWN_EFFECT_ANIMATIONS: dict[int, str] = {
    50: "flow", 52: "bounce", 53: "breath", 55: "overlay",
    57: "stack", 61: "wave", 62: "flash", 63: "comet",
}
# the colour count shares a nibble with the top bits of the effect id
MAX_EFFECT_COLOURS = 15

# RGBICWW Strip Light / Floor Lamp / Light Bars, Permanent Outdoor Light and the
# RGBIC neon ropes. ``mode`` = 12-bit effect id (50-63 are also the animations of
# own effects, :data:`OWN_EFFECT_ANIMATIONS`).
RGBIC_EFFECTS: tuple[Preset, ...] = (
    Preset("romance", "Romance", 53, 100, (0xFF10EE,)),
    Preset("energy", "Vitality", 0, 250, (0xED070F, 0x34FF14, 0xFFE114)),
    Preset("heartbeat", "Heartthrob", 2, 250, (0xFFDEAD, 0xFE90FD, 0xFF9E3D, 0xFCBAFD)),
    Preset("party", "Party", 3, 250, (0xFF8A47, 0xFF524D, 0xFF4DEE, 0x4DFF8C)),
    Preset("dynamic", "Dynamic", 4, 250, (0x4DFFFB, 0x4DFF4F, 0xFFBF4D)),
    Preset("mystery", "Mystery", 5, 250, (0xF660F6, 0xF6D460, 0xC6F660)),
    Preset("lightning", "Lightning", 52, 250, (0xFFD700,)),
    Preset("rock", "Rock", 9, 250, (0xB0F660, 0x6864FC, 0xFFBC3D)),
    Preset("starlight", "Starlight", 10, 100, (0xFF8C00,)),
    Preset("valentine_day", "Valentine's Day", 12, 250, (0xFDE0FF, 0xFFCC8A, 0xD7FF8A)),
    Preset("dream", "Dream", 14, 250, (0xA3E5FF, 0x73F019, 0xFFA8E5)),
    Preset("alarm", "Alarm", 62, 250, (0xFF0000,)),
    Preset("fireworks", "Fireworks", 17, 250, (0xFFAA33, 0xFFE233, 0xFF5CDF)),
    Preset("waves", "Waves", 61, 250, (0x1E90FF,)),
    Preset("christmas", "Christmas", 56, 100, (0xDC143C, 0x228B22, 0xDAA520, 0x32CD32)),
    Preset("rainbow", "Rainbow", 22, 250,
           (0xFF0000, 0xFF7F00, 0xFFFF00, 0x00FF00, 0x0000FF, 0x9400D3)),
    Preset("game", "Game", 26, 100, (0xD05CFF, 0x668FFF, 0xFFEFD5, 0xFFC55C)),
    Preset("halloween", "Halloween", 50, 100, (0xFF8C00, 0x9370DB, 0x32CD32)),
    Preset("meditation", "Meditation", 53, 100, (0x1E90FF, 0x9370DB)),
    Preset("starlit_sky", "Starlit Sky", 13, 100, (0x99C8FF,)),
    Preset("sleep", "Sleep", 55, 100, (0xFF8C00, 0x2E4E3E, 0x3E3E5E)),
    Preset("movie", "Film", 54, 100, (0x191970, 0x4B0082)),
    Preset("sunrise", "Sunrise", 63, 250, (0xFFD700, 0xFF4500)),
    Preset("sunset", "Sunset", 57, 100, (0xFF4500, 0xFFA500, 0x483D8B)),
    Preset("new_year", "New Year", 63, 100, (0xFF0000, 0xFFD700, 0x228B22)),
    Preset("cherry_blossom", "Cherry Blossom", 64, 100, (0xFFB3C1, 0xFF69B4)),
)

# Light Strip (built into the app too), Strip Light 3, Floor Lamp, Neon Lamp.
# ``mode`` = animation: 1 fade in, 2 fade out, 3 gradual, 4 breath, 5 flash.
STRIP_SCENES: tuple[Preset, ...] = (
    Preset("christmas", "Christmas", 3, 1,
           (0x009902, 0x006D0E, 0xFF0021, 0x009902, 0x006D0E, 0xFF0021)),
    Preset("halloween", "Halloween", 5, 4, (0xFF6A00, 0x9E00ED, 0x00EA0F)),
    Preset("sunset", "Sunset", 3, 60, (0xFF9000, 0xED8C04, 0xDD5800, 0xFF2E00, 0x8E0B00,
                                       0x4F0500, 0x3F0010, 0x270056, 0x140033)),
    Preset("vitality", "Vitality", 5, 2,
           (0xC5003F, 0xD9530A, 0xEC9800, 0xFFDF00, 0x008955, 0x00468B)),
    Preset("flashing", "Flash", 5, 2,
           (0x0000FF, 0x00FF00, 0xFF0000, 0xFFFF00, 0x00FFFF, 0xA020F0)),
    Preset("strobe", "Strobe", 4, 2, (0xFF00E1, 0x9D70FF, 0xFF0515)),
    Preset("fade", "Fade", 4, 4, (0xFF5481, 0xFF00E1, 0x9D70FF, 0xFF0515, 0xFF7FEB)),
    Preset("smooth", "Smooth", 3, 2,
           (0x0036FC, 0x00F6FF, 0x00ED13, 0xF6FF00, 0xFF8300, 0xFF0800, 0xFF00E1)),
    Preset("forest", "Forest", 3, 6, (0x006400, 0x228B22, 0x3CB371, 0x90EE90)),
    Preset("ocean", "Ocean", 3, 6,
           (0x4400FF, 0x0061FF, 0x007BFF, 0x009DFF, 0x00B2FF, 0x00CBFF, 0x00E9FF)),
    Preset("autumn", "Autumn", 4, 5,
           (0xD10035, 0x922D13, 0xA16501, 0xAB9100, 0xDD8C00, 0xF4AA29, 0xE8D000)),
    Preset("cool", "Cool", 4, 4, (0x001A63, 0x006C9A, 0x00468B, 0x009DA5, 0x0089BE, 0x4378B6)),
    Preset("flow", "Flow", 3, 2, (0xFF00D8, 0xE100FF, 0xAA00FF, 0x7F00FF, 0x5000FF, 0x1900FF)),
    Preset("relax", "Relax", 3, 3, (0xFF8C00, 0xFF7200, 0xFF1D00, 0xFF5500)),
    Preset("modern", "Modern", 4, 3,
           (0x89231A, 0x5F8969, 0x829E5A, 0xBCB05E, 0xEDBE5A, 0xFF9D60)),
    Preset("rose", "Rose", 4, 4, (0xFF1969, 0xBC215F, 0x7C0225, 0x600C2B, 0x35040C)),
)


def _packets(colors: tuple[int, ...]) -> list[tuple[int, str]]:
    """(offset, RGB hex) of every packet, ``COLOURS_PER_PACKET`` colours each."""
    return [
        (offset, "".join(f"{c:06X}" for c in colors[offset:offset + COLOURS_PER_PACKET]))
        for offset in range(0, len(colors), COLOURS_PER_PACKET)
    ]


def scene_frames(scene: Preset, brightness: int, rate: int | None = None) -> list[str]:
    """``570F4907 02 00 {anim} {brightness} {rate}``, then the colour packets
    ``570F4907 01 00 {count} {offset}`` + RGB.

    The legacy Light Strip app packs 4 colours per packet and Strip Light 3 /
    Floor Lamp 3; the offset is explicit, so 3 is used for all (?).
    """
    count = len(scene.colors)
    return [
        f"{SCENE}0200{scene.mode:02X}{brightness:02X}{scene.rate if rate is None else rate:02X}",
        *(f"{SCENE}0100{count:02X}{offset:02X}{rgb}" for offset, rgb in _packets(scene.colors)),
    ]


def effect_frames(effect: Preset) -> list[str]:
    """Colour packets ``570F490D01 {id & FF} {(id >> 8) << 4 | count} {offset}`` + RGB,
    then the effect's own speed ``570F490D03 {rate}`` once, as the app sends them."""
    count = len(effect.colors)
    head = f"{EFFECT}01{effect.mode & 0xFF:02X}{(effect.mode >> 8 & 0x0F) << 4 | count & 0x0F:02X}"
    return [
        *(f"{head}{offset:02X}{rgb}" for offset, rgb in _packets(effect.colors)),
        f"{EFFECT}03{effect.rate:02X}",
    ]


def by_key(presets: tuple[Preset, ...], key: str) -> Preset | None:
    """Exact key first (own effects are keyed by their name), then lower case."""
    return next((p for p in presets if p.key == key), None) \
        or next((p for p in presets if p.key == key.lower()), None)


def match(presets: tuple[Preset, ...], mode: int | None, colors: list[int]) -> Preset | None:
    """The first preset with this animation / effect id and these colours (speed is
    left out: it is a setting); None when none matches."""
    return next((p for p in presets if p.mode == mode and list(p.colors) == colors), None)
