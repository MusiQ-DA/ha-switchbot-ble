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
from .keypad_base import PASSCODE, packets, passcode_digits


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


class KeypadVisionBase(EncryptedDevice):
    """Keypad Vision / Vision Pro."""

    charging_mask: ClassVar[int]  # basic info byte 14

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
