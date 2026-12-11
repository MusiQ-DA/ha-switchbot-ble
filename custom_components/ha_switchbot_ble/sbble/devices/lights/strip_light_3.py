"""Strip Light 3: encrypted strip with RGB and colour temperature."""

from __future__ import annotations

from ...core.advertisement import device
from ...core.const import Model
from .light_base import ColorMode
from .strip_base import EncryptedStripBase, strip_parser


@device("Strip Light 3", b"\x00\x10\xd0\xb1", b"\x01\x10\xd0\xb1")
class StripLight3(EncryptedStripBase):
    model = Model.STRIP_LIGHT_3
    parse = staticmethod(strip_parser(cw_at=16, preview=True))  # rule group floorLamp
    color_modes = frozenset({ColorMode.RGB, ColorMode.COLOR_TEMP})
