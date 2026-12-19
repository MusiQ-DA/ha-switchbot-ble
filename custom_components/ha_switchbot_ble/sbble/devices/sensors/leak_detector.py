"""Water Leak Detector (docs/water-leak-detector.md).

Manufacturer data:
7 bits 0-6 battery; 8 bit 7 alarm mode (1 = alarm on water, 0 = on dry),
bit 6 water present, bit 5 buzzer ringing, bits 3-4 alarm volume, bit 2 Wi-Fi
fault, bits 0-1 alarm round counter; 13 alarm duration (s), 14 interval (min).

Commands over a plain connection:

* ``57 0f 61 01``             read -> ``SS BB MM VV DD II WW TTTTTTTT``: battery,
                              mode, volume, duration (s), interval (min), wet, last alarm
* ``57 0f 60 01 MM VV DD II`` write mode / volume / duration / interval; ``ff`` keeps a field
* ``57 0f 60 02``             mute the alarm that is sounding
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.device import Device, code_of
from ...core.errors import OperationError

ALARM_VOLUMES = {0: "quiet", 1: "low", 2: "medium", 3: "high"}
ALARM_MODES = {1: "leak", 0: "dry"}
DURATION_RANGE = (1, 180)  # seconds
INTERVAL_RANGE = (0, 60)  # minutes

READ_SETTINGS = "570f6101"
WRITE_SETTINGS = "570f6001"
MUTE = "570f6002"
KEEP = 0xFF


def parse_leak(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if mfr is None or len(mfr) < 9:
        return {}
    flags = mfr[8]
    wet, leak_mode = bool(flags & 0x40), bool(flags & 0x80)
    data: dict[str, Any] = {
        "leak": wet,
        "alarm_mode": ALARM_MODES[leak_mode],
        "alarm_active": wet == leak_mode,  # the app's "Water leak" / "Dry" state
        "buzzer_ringing": bool(flags & 0x20),
        "alarm_volume": ALARM_VOLUMES[(flags >> 3) & 0x03],
        "wifi_fault": bool(flags & 0x04),
        "alarm_count": flags & 0x03,
        "battery": mfr[7] & 0x7F,
    }
    if len(mfr) >= 15:
        data |= {"alarm_duration": mfr[13], "alarm_interval": mfr[14]}
    return data


@device("Water Leak Detector", "&", b"\x06")
class LeakDetector(Device):
    model = Model.LEAK
    parse = staticmethod(parse_leak)

    async def read_settings(self) -> dict[str, Any]:
        """Battery and the alarm settings, merged into the data."""
        r = await self.command(READ_SETTINGS, "reading the alarm settings", min_length=7)
        if r[2] not in ALARM_MODES or r[3] not in ALARM_VOLUMES:
            raise OperationError(f"{self.name}: unexpected alarm settings ({r.hex()})")
        settings = {
            "battery": r[1],
            "alarm_mode": ALARM_MODES[r[2]],
            "alarm_volume": ALARM_VOLUMES[r[3]],
            "alarm_duration": r[4],
            "alarm_interval": r[5],
        }
        self.merge(settings)
        return settings

    async def _write(self, what: str, mode: int = KEEP, volume: int = KEEP,
                     duration: int = KEEP, interval: int = KEEP) -> None:
        await self.command(f"{WRITE_SETTINGS}{mode:02x}{volume:02x}{duration:02x}{interval:02x}",
                           f"setting the {what}")

    async def set_alarm_mode(self, mode: str) -> None:
        """``leak``: alarm when wet; ``dry``: alarm when the probe is out of water."""
        await self._write("alarm mode", mode=code_of(ALARM_MODES, mode))
        self.merge({"alarm_mode": mode})

    async def set_alarm_volume(self, volume: str) -> None:
        await self._write("alarm volume", volume=code_of(ALARM_VOLUMES, volume))
        updates: dict[str, Any] = {"alarm_volume": volume}
        if volume == "quiet":  # the device stops a sounding buzzer too
            updates["buzzer_ringing"] = False
        self.merge(updates)

    async def set_alarm_duration(self, seconds: int) -> None:
        _check_range("alarm duration", seconds, DURATION_RANGE)
        await self._write("alarm duration", duration=seconds)
        self.merge({"alarm_duration": seconds})

    async def set_alarm_interval(self, minutes: int) -> None:
        _check_range("alarm interval", minutes, INTERVAL_RANGE)
        await self._write("alarm interval", interval=minutes)
        self.merge({"alarm_interval": minutes})

    async def mute(self) -> None:
        """Stop the buzzer of the current alarm."""
        await self.command(MUTE, "muting the alarm", retry=0)
        self.merge({"buzzer_ringing": False})


def _check_range(what: str, value: int, limits: tuple[int, int]) -> None:
    if not limits[0] <= value <= limits[1]:
        raise ValueError(f"{what} {value} not in {limits[0]} … {limits[1]}")
