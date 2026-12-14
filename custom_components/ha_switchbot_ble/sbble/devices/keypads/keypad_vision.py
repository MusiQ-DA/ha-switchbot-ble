"""Keypad Vision: camera keypad with a PIR motion sensor (mfr 13 bits 0-1)."""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from .keypad_vision_base import LANGUAGES, KeypadVisionBase, parse_keypad_vision_common

# Hardware revision 25 starts the voice language table with Chinese.
LANGUAGES_HW25 = {1: "chinese", 2: "english", 4: "german", 6: "italian"}
SEPARATE_VOLUMES_FIRMWARE = 18
# The app treats hardware 26 / 27 as a "Vision with radar" (one screen also lists 20 (?)).
RADAR_HARDWARE = (26, 27)


def parse_keypad_vision(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if not (data := parse_keypad_vision_common(service, mfr)):
        return data
    # (?) on a radar Vision (hardware 26/27) this may be a radar level instead
    return data | {"pir_triggered_level": mfr[13] & 0x03}


@device("Keypad Vision", b"\x00\x11\x03x", b"\x01\x11\x03x")
class KeypadVision(KeypadVisionBase):
    model = Model.KEYPAD_VISION
    parse = staticmethod(parse_keypad_vision)

    @property
    def separate_volumes(self) -> bool:
        return self.firmware_at_least(SEPARATE_VOLUMES_FIRMWARE)

    @property
    def periodic_passcode_firmware(self) -> int:
        return 30 if self.radar_vision else 29

    @property
    def radar_vision(self) -> bool:
        return self.data.get("hardware_revision") in RADAR_HARDWARE

    @property
    def languages(self) -> dict[int, str]:
        return LANGUAGES_HW25 if self.data.get("hardware_revision") == 25 else LANGUAGES
