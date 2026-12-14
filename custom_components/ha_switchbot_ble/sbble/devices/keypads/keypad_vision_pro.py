"""Keypad Vision Pro: camera keypad with palm vein and a radar (mfr 13: bits 0-1 level,
2-3 distance)."""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from .keypad_vision_base import KeypadVisionBase, parse_keypad_vision_common

RADAR_FIRMWARE = 11  # the app reads the radar from firmware 11


def parse_keypad_vision_pro(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if not (data := parse_keypad_vision_common(service, mfr)):
        return data
    # (?) the app does not read mfr[13]
    return data | {
        "radar_triggered_level": mfr[13] & 0x03,
        "radar_triggered_distance": (mfr[13] >> 2) & 0x03,
    }


@device("Keypad Vision Pro", b"\x00\x11Q\x98", b"\x01\x11Q\x98")
class KeypadVisionPro(KeypadVisionBase):
    model = Model.KEYPAD_VISION_PRO
    parse = staticmethod(parse_keypad_vision_pro)

    @property
    def has_radar(self) -> bool:
        return self.firmware_at_least(RADAR_FIRMWARE)

    @property
    def quick_unlock_type_firmware(self) -> int:
        return 15

    @property
    def schedule_supported(self) -> bool:
        return True

    @property
    def biometric_kinds(self) -> tuple[str, ...]:
        return ("fingerprint", "face", "palm_vein")
