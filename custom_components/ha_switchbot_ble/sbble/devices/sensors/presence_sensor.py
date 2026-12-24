"""mmWave Presence Sensor (docs/presence-sensor.md).

Advertisements carry the live values. The settings (indicator light,
unoccupied timer, detection range) are read and written over an encrypted
connection with the key from the SwitchBot account, as on the keypads; the
class sends no other frames than the ones below.

Manufacturer data (12+ bytes): 7 bit 7 adaptive
state, bit 6 presence, bits 2-3 battery range; 11 bit 7 LED, bits 0-4 light
level. Battery %: service data 2.
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.device import EncryptedDevice

BATTERY_RANGES = {0: "<10%", 1: "10-19%", 2: "20-59%", 3: ">=60%"}

STATUS = "570f7781"        # -> battery, LED, adaptive state, unoccupied timer
READ_RANGE = "570f770401"  # -> detection range in mm
SET_RANGE = "570f7604"     # + 01 + the range in mm as uint16
SET_TIMEOUT = "570f7605"   # + the unoccupied timer in seconds as uint16
SET_LED = "570f7606"       # + 01 (on) / 00 (off)
AUTO_ADJUST = "570f760101000f20"  # 570f7601 + fixed payload 01 000f20 (01 = start):
#                                   the radar re-learns its baseline (auto-adjust)

TIMEOUT_RANGE = (0, 239)    # seconds; the app's picker goes to 3 min 59 s
RANGE_LIMITS = (250, 8000)  # mm, in steps of RANGE_STEP
RANGE_STEP = 250


def parse_presence(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if mfr is None or len(mfr) < 12:
        return {}
    data: dict[str, Any] = {
        "sequence_number": mfr[6],
        "adaptive_state": bool(mfr[7] & 0x80),
        "motion_detected": bool(mfr[7] & 0x40),
        "battery_range": BATTERY_RANGES[(mfr[7] >> 2) & 0x03],
        "led_state": bool(mfr[11] & 0x80),
        "lightLevel": mfr[11] & 0x1F,
    }
    if service:
        data["battery"] = service[2] & 0x7F
    return data


@device("Presence Sensor", b"\x00\x10\xcc\xc8", b"\x01\x10\xcc\xc8")
class PresenceSensor(EncryptedDevice):
    model = Model.PRESENCE_SENSOR
    parse = staticmethod(parse_presence)

    @staticmethod
    def parse_status(reply: bytes) -> dict[str, Any]:
        """The 570f7781 reply (docs/presence-sensor.md §3)."""
        return {
            "battery": reply[1],
            "led_state": bool(reply[3] & 0x01),
            "adaptive_state": bool(reply[3] & 0x04),
            "unoccupied_timeout": int.from_bytes(reply[5:7], "big"),
        }

    async def read_basic_info(self) -> dict[str, Any]:
        """The status read: what key verification and update() use.

        The 5702 reply layout of this model is not confirmed (docs §3);
        the app reads the status of its settings screens with 570f7781.
        """
        reply = await self.command(STATUS, "reading the status", min_length=12)
        return self.parse_status(reply)

    async def read_settings(self) -> dict[str, Any]:
        """Status and detection range, merged into the data."""
        settings = await self.read_basic_info()
        reply = await self.command(READ_RANGE, "reading the detection range", min_length=3)
        # the app clamps a longer answer to the product limit
        settings["detection_range"] = min(int.from_bytes(reply[1:3], "big"), RANGE_LIMITS[1])
        self.merge(settings)
        return settings

    async def set_unoccupied_timeout(self, seconds: int) -> None:
        _check_range("unoccupied timer", seconds, TIMEOUT_RANGE)
        await self.command(f"{SET_TIMEOUT}{seconds:04x}", "setting the unoccupied timer")
        self.merge({"unoccupied_timeout": seconds})

    async def set_detection_range(self, mm: int) -> None:
        _check_range("detection range", mm, RANGE_LIMITS)
        if mm % RANGE_STEP:
            raise ValueError(f"detection range {mm} is not a multiple of {RANGE_STEP}")
        await self.command(f"{SET_RANGE}01{mm:04x}", "setting the detection range")
        self.merge({"detection_range": mm})

    async def set_led(self, enabled: bool) -> None:
        await self.command(f"{SET_LED}{1 if enabled else 0:02x}", "setting the indicator light")
        self.merge({"led_state": enabled})

    async def auto_adjust(self) -> None:
        """Start auto-adjust: the radar re-learns its baseline.

        Nothing is read back (the app polls an adjust status; the
        integration does not): the outcome shows in the adaptive_state
        of the advertisements.
        """
        await self.command(AUTO_ADJUST, "starting auto-adjust")


def _check_range(what: str, value: int, limits: tuple[int, int]) -> None:
    if not limits[0] <= value <= limits[1]:
        raise ValueError(f"{what} {value} not in {limits[0]} … {limits[1]}")
