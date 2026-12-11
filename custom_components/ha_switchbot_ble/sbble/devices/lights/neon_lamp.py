"""RGB Neon Rope Light ("Neon Lamp", W1102002): Strip Light 3 protocol, RGB only.

The app's page has colour, scene and music tabs but no white one
(``NeonLampControlActivity``); advertisement rule group floorLamp.
"""

from __future__ import annotations

from ...core.advertisement import device
from ...core.const import Model
from .light_base import ColorMode
from .strip_light_3 import StripLight3


@device("RGB Neon Rope Light", b"\x00\x10\xd0\xb2", b"\x01\x10\xd0\xb2")
class NeonLamp(StripLight3):
    model = Model.NEON_LAMP
    color_modes = frozenset({ColorMode.RGB})
    color_temp_command = ""
