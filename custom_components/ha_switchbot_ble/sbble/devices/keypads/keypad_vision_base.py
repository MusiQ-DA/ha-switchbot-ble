"""What Keypad Vision and Keypad Vision Pro share (encrypted like a lock).

Advertisement, manufacturer data (13+ bytes): 6 sequence number (changes with
every event), 7 bit 7 charging / bits 0-6 battery, 8 bit 0 lockout, bit 1
tamper, bit 2 duress, bit 6 high / bit 7 low temperature, 12 bit 3 doorbell,
bits 0-2 doorbell counter; 13 the motion sensor (per model).

``5702`` basic info: 1 battery, 2 firmware, 14 charging bits (per model); 9 and
11 are not decoded (meaning unconfirmed). Passcodes are added like on the
Keypad (``570f5202 02``, payload ``FF 00 <length> <digits>``).

Battery and charging come with every advertisement, so an event (doorbell,
code entry) does not open a connection.
"""

from __future__ import annotations

from typing import Any, ClassVar

from ...core.device import BASIC_INFO, EncryptedDevice
from ...core.errors import OperationError
from .keypad_base import PASSCODE, packets, passcode_digits

VISION_SETTINGS = {
    "backlight": ("04", 4),
    "sensitivity": ("08", 2),
    "trigger": ("0A", 2),
    "interval": ("0B", 2),
    "volume": ("0C", 3),
    "language": ("0D", 2),
}
VISION_VOLUME_LEVELS = ("mute", "low", "medium", "high")
VISION_DETECTION_OPTIONS = {
    "detection_sensitivity": {"low": 1, "medium": 2, "high": 3},
    "detection_trigger": {"auto": 1, "manual": 2, "schedule": 3},
    "deactivation_interval": {"0": 0, "5": 5, "15": 15, "30": 30, "60": 60},
}
_VOLUME_CODES = {"mute": 1, "low": 2, "medium": 3, "high": 4}
_LANGUAGE_CODES = {1: "english", 4: "german"}


def parse_vision_common(mfr: bytes | None) -> dict[str, Any]:
    if mfr is None or len(mfr) < 14:
        return {}
    return {
        "sequence_number": mfr[6],
        "battery_charging": bool(mfr[7] & 0x80),
        "battery": mfr[7] & 0x7F,
        "lockout_alarm": bool(mfr[8] & 0x01),
        "tamper_alarm": bool(mfr[8] & 0x02),
        "duress_alarm": bool(mfr[8] & 0x04),
        "low_temperature": bool(mfr[8] & 0x80),
        "high_temperature": bool(mfr[8] & 0x40),
        "doorbell": bool(mfr[12] & 0x08),
        "doorbell_seq": mfr[12] & 0x07,
    }


def _decode_setting(group: str, reply: bytes) -> dict[str, Any]:
    _, minimum = VISION_SETTINGS[group]
    if len(reply) < minimum or reply[0] != 1:
        raise OperationError(f"Keypad Vision {group} read failed")

    if group == "backlight":
        return {
            "backlight_mode": {1: "off", 2: "auto", 3: "on"}.get(reply[1]),
            "backlight_level": reply[2] if 1 <= reply[2] <= 5 else None,
            "sound_enabled": {1: False, 2: True}.get(reply[3]),
        }
    if group == "sensitivity":
        return {"detection_sensitivity": {1: "low", 2: "medium", 3: "high"}.get(reply[1])}
    if group == "trigger":
        return {"detection_trigger": {1: "auto", 2: "manual", 3: "schedule"}.get(reply[1])}
    if group == "interval":
        return {"deactivation_interval": reply[1] if reply[1] in {0, 5, 15, 30, 60} else None}
    if group == "volume":
        return {
            "voice_volume": {v: k for k, v in _VOLUME_CODES.items()}.get(reply[1]),
            "signal_tone_volume": {v: k for k, v in _VOLUME_CODES.items()}.get(reply[2]),
        }
    return {"voice_language": _LANGUAGE_CODES.get(reply[1])}


class KeypadVisionBase(EncryptedDevice):
    """Keypad Vision / Vision Pro."""

    charging_mask: ClassVar[int]  # basic info byte 14

    async def read_vision_settings(self) -> None:
        for group in VISION_SETTINGS:
            self.merge(await self._read_vision_group(group))

    async def _write_vision_setting(
        self,
        register: str,
        value: str,
        fields: dict[str, str | int],
        groups: tuple[str, ...],
        *,
        protect_schedule: bool = False,
    ) -> None:
        before: dict[str, Any] = {}
        for group in groups:
            before.update(await self._read_vision_group(group))
        self.merge(before)
        if any(value is None for value in before.values()):
            raise OperationError("Current settings could not be read")

        if protect_schedule and before.get("detection_trigger") == "schedule":
            raise OperationError("Custom recognition schedule is active; use the SwitchBot app")

        if all(before.get(key) == expected for key, expected in fields.items()):
            return

        reply = await self.request(f"570F5201{register}{value}", retry=0)
        if reply[:1] != b"\x01":
            raise OperationError("Keypad Vision setting write failed")

        after: dict[str, Any] = {}
        for group in groups:
            after.update(await self._read_vision_group(group))
        self.merge(after)
        expected = before | fields
        if any(after.get(key) != value for key, value in expected.items()):
            raise OperationError("Keypad Vision setting readback did not match")

    async def _read_vision_group(self, group: str) -> dict[str, Any]:
        register, _ = VISION_SETTINGS[group]
        reply = await self.request(f"570F5301{register}")
        return _decode_setting(group, reply)

    async def read_basic_info(self) -> dict[str, Any]:
        r = await self.command(BASIC_INFO, "reading basic info", min_length=15)
        return {
            "battery": r[1] & 0x7F,
            "firmware": r[2] / 10.0,
            "battery_charging": bool(r[14] & self.charging_mask),
        }

    async def add_password(self, password: str) -> None:
        """Add a permanent passcode (6-12 digits) in the next free slot."""
        digits = passcode_digits(password)
        # not retried: a resent packet would start a second code on a new connection
        await self.commands(packets(f"{PASSCODE}02", bytes((0xFF, 0x00, len(digits))) + digits),
                            "adding a passcode", retry=0)
