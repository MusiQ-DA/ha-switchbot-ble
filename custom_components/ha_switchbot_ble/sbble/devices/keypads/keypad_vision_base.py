"""What Keypad Vision and Keypad Vision Pro add to the Keypad (docs/keypad-vision.md).

The Vision family speaks the Keypad protocol (``keypad_base``: basic info, clock,
alarms, passcodes, NFC cards, history). Extra here:

* the advertisement: high / low temperature, doorbell, motion sensor (per model)
* ``570f5301 <reg>`` / ``570f5201 <reg> …``  registers 08 (recognition sensitivity),
  0A (trigger), 0B (deactivation interval), 0C (volume), 0D (voice language)

Register 04 (backlight, key sound) is hidden in the app for both models, so it is
neither read nor offered here.

Firmware thresholds compare the raw firmware byte (``5702`` reply[2]), as the app does.
"""

from __future__ import annotations

import logging
from typing import Any

from ...core.device import code_of
from ...core.errors import OperationError
from .keypad_base import SETTING, KeypadBase, parse_keypad

_LOGGER = logging.getLogger(__name__)

SETTING_READ = "570f5301"
VOLUME_LEVELS = {1: "mute", 2: "low", 3: "medium", 4: "high"}
VOLUME_CHANNELS = {"signal_tone_volume": 1, "voice_volume": 2}
SENSITIVITIES = {1: "low", 2: "medium", 3: "high"}
TRIGGERS = {1: "auto", 2: "manual", 3: "schedule"}
INTERVALS = (0, 5, 15, 30, 60)
LANGUAGES = {1: "english", 2: "japanese", 4: "german", 6: "italian"}
# Register 04 values of the Keypad's basic info; the app hides them for Vision.
HIDDEN_BASIC_INFO = ("backlight_mode", "backlight_level", "sound_enabled")


def parse_keypad_vision_common(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """The Keypad fields plus temperature and doorbell (mfr 13+ bytes)."""
    if service is None or mfr is None or len(service) < 3 or len(mfr) < 14:
        return {}
    return parse_keypad(service, mfr) | {
        # (?) the app reads the battery from svc[2] like on every keypad; mfr[7]
        # has carried the same value so far (docs/keypad-vision.md, section 8)
        "battery": mfr[7] & 0x7F,
        "high_temperature": bool(mfr[8] & 0x40),
        # (?) low temperature and the doorbell bits are not read by the app
        "low_temperature": bool(mfr[8] & 0x80),
        "doorbell": bool(mfr[12] & 0x08),
        "doorbell_seq": mfr[12] & 0x07,
    }


class KeypadVisionBase(KeypadBase):
    """Keypad Vision / Vision Pro."""

    def firmware_at_least(self, raw: int) -> bool:
        """Whether the firmware byte is ``raw`` or newer (False while unknown)."""
        return round((self.data.get("firmware") or 0) * 10) >= raw

    @property
    def separate_volumes(self) -> bool:
        """Voice and signal tone have their own volume (else one level)."""
        return True

    @property
    def languages(self) -> dict[int, str]:
        """Voice language codes of this unit."""
        return LANGUAGES

    @property
    def periodic_passcode_firmware(self) -> int:
        return 30

    @property
    def passcode_types(self) -> tuple[str, ...]:
        types = super().passcode_types
        if self.firmware_at_least(self.periodic_passcode_firmware):
            return types
        return tuple(t for t in types if t != "periodic")

    @staticmethod
    def parse_basic_info(reply: bytes) -> dict[str, Any]:
        info = KeypadBase.parse_basic_info(reply)
        for key in HIDDEN_BASIC_INFO:
            info.pop(key, None)
        if len(reply) > 15:
            # the app shows a tip: recognition wakes up too often (battery)
            info["frequent_wakeups"] = reply[15] > 0
        return info

    # --- registers 08..0D ----------------------------------------------------------------

    def _decode(self, register: str, reply: bytes) -> dict[str, Any]:
        value = reply[1]
        match register:
            case "08":
                return {"detection_sensitivity": SENSITIVITIES.get(value)}
            case "0a":
                return {"detection_trigger": TRIGGERS.get(value)}
            case "0b":
                return {"deactivation_interval": value if value in INTERVALS else None}
            case "0c" if self.separate_volumes:
                if len(reply) < 3:
                    raise OperationError(f"{self.name}: short volume reply ({reply.hex()})")
                return {"voice_volume": VOLUME_LEVELS.get(value),
                        "signal_tone_volume": VOLUME_LEVELS.get(reply[2])}
            case "0c":
                return {"voice_volume": VOLUME_LEVELS.get(value)}
            case _:
                return {"voice_language": self.languages.get(value)}

    async def _read_register(self, register: str) -> dict[str, Any]:
        reply = await self.command(f"{SETTING_READ}{register}", f"reading setting {register}",
                                   min_length=2)
        return self._decode(register, reply)

    async def read_vision_settings(self) -> None:
        """Registers 08..0D; a group that fails keeps its known values, the others are read."""
        failed = []
        for register in ("08", "0a", "0b", "0c", "0d"):
            try:
                self.merge(await self._read_register(register))
            except OperationError as err:
                _LOGGER.debug("%s", err)
                failed.append(register)
        if failed:
            raise OperationError(f"{self.name}: reading settings {', '.join(failed)} failed")

    async def _write_register(self, register: str, payload: str, updates: dict[str, Any]) -> None:
        """Write, then read the register back: a write the keypad did not apply is an error.

        Seen on a real Vision (2026-12-11): one volume write was acknowledged but not
        applied; the read-back catches that.
        """
        await self.command(f"{SETTING}{register}{payload}", f"writing setting {register}",
                           retry=0)
        current = await self._read_register(register)
        self.merge(current)
        if any(current.get(k) != v for k, v in updates.items()):
            raise OperationError(f"{self.name}: the keypad did not apply setting {register}")

    async def set_volume(self, channel: str, level: str) -> None:
        code = code_of(VOLUME_LEVELS, level)
        if self.separate_volumes:
            await self._write_register("0c", f"{code:02x}{VOLUME_CHANNELS[channel]:02x}",
                                       {channel: level})
        elif channel == "voice_volume":
            await self._write_register("0c", f"{code:02x}", {channel: level})
        else:
            raise OperationError(f"{self.name}: this firmware has a single volume")

    async def set_detection_sensitivity(self, value: str) -> None:
        await self._write_register("08", f"{code_of(SENSITIVITIES, value):02x}",
                                   {"detection_sensitivity": value})

    async def set_detection_trigger(self, value: str) -> None:
        if value == "schedule":
            # needs the recognition schedule written first (docs/keypad-vision.md 2.3)
            raise OperationError(f"{self.name}: set the custom schedule in the SwitchBot app")
        await self._write_register("0a", f"{code_of(TRIGGERS, value):02x}",
                                   {"detection_trigger": value})

    async def set_deactivation_interval(self, seconds: int) -> None:
        if seconds not in INTERVALS:
            raise OperationError(f"{self.name}: unsupported interval {seconds}")
        await self._write_register("0b", f"{seconds:02x}", {"deactivation_interval": seconds})
