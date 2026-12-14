"""Keypad Vision: camera keypad with a PIR motion sensor (mfr 13 bits 0-1)."""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.errors import OperationError
from .keypad_vision_base import (
    VISION_DETECTION_OPTIONS,
    VISION_SETTINGS,
    VISION_VOLUME_LEVELS,
    KeypadVisionBase,
    parse_vision_common,
)

VISION_VOLUME_CHANNELS = {"signal_tone_volume": 1, "voice_volume": 2}
VISION_DETECTION_GROUPS = {
    "detection_sensitivity": "sensitivity",
    "detection_trigger": "trigger",
    "deactivation_interval": "interval",
}


def parse_keypad_vision(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if not (data := parse_vision_common(mfr)):
        return {}
    return data | {"pir_triggered_level": mfr[13] & 0x03}


@device("Keypad Vision", b"\x00\x11\x03x", b"\x01\x11\x03x")
class KeypadVision(KeypadVisionBase):
    model = Model.KEYPAD_VISION
    parse = staticmethod(parse_keypad_vision)
    charging_mask = 0x06

    async def set_vision_volume(self, channel: str, value: str) -> None:
        if channel not in VISION_VOLUME_CHANNELS or value not in VISION_VOLUME_LEVELS:
            raise OperationError("Unsupported volume setting")
        await self._write_vision_setting(
            "0C",
            f"{VISION_VOLUME_LEVELS.index(value) + 1:02X}{VISION_VOLUME_CHANNELS[channel]:02X}",
            {channel: value},
            ("volume",),
        )

    async def set_vision_detection(self, field: str, option: str) -> None:
        options = VISION_DETECTION_OPTIONS.get(field, {})
        if option not in options or option == "schedule":
            raise OperationError("Unsupported recognition setting")
        value = options[option]
        stored: str | int = value if field == "deactivation_interval" else option
        await self._write_vision_setting(
            VISION_SETTINGS[VISION_DETECTION_GROUPS[field]][0],
            f"{value:02X}",
            {field: stored},
            ("sensitivity", "trigger", "interval"),
            protect_schedule=True,
        )
