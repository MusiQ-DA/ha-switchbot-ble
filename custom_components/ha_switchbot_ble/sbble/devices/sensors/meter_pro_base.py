"""What Meter Pro and Meter Pro CO2 share: calibration, the clock and the display settings.

Advertisement: thermo_hygrometer_base.parse_climate_pro. The calibration has the
bytes of the other meters in its own frames (``570f6903`` / ``570f6803``), as in the
app, not tried on a real unit.
Commands over a plain connection, every reply starts with ``01``:

* ``57 0f 69 05 06``                     read the display time offset
                                         -> ``01 SS OOOOOO`` (SS 80 = minus, seconds)
* ``57 0f 68 05 06 SS OOOOOO``           write it
* ``57 0f 69 01``                        read the clock -> ``01 TTTTTTTT FF YYYY MM DD hh mm ss``
                                         (FF bit 7 = 12 h display; T temperature, ignored)
* ``57 00 05 03 ZZ <u64 seconds> MM``    set the clock: ZZ = UTC offset hours + 12,
                                         MM = offset minutes (added to the seconds too)
* ``57 0f 68 05 05 FF``                  12 h (80) / 24 h (00) display
* ``57 0f 69 07 01``                     read the display settings (``read_display``)
* ``57 0f 68 07 01 NN …``                write one: 05 update interval, 06 button,
                                         07 date format, 08 battery icon
* ``57 0f 69 02 04`` / ``57 0f 68 02 04``  alarm volume

The display settings and the alarm volume come from the app 10.12 (docs/meters.md)
and were not tried on a real unit.
"""

from __future__ import annotations

import contextlib
from typing import Any, ClassVar

from ...core.device import BASIC_INFO, Device, code_of
from ...core.errors import OperationError
from .thermo_hygrometer_base import AlarmSignal, parse_climate_pro

GET_TIME_OFFSET = "570f690506"
SET_TIME_OFFSET = "570f680506"
GET_DATETIME = "570f6901"
SET_DATETIME = "57000503"
SET_DISPLAY_FORMAT = "570f680505"
GET_DISPLAY = "570f690701"
SET_DISPLAY = "570f680701"  # + 05 interval, 06 button, 07 date format, 08 battery icon
MAX_TIME_OFFSET = (1 << 24) - 1

UPDATE_INTERVALS = (300, 600, 1800)  # seconds, the app's choices
DATE_FORMATS = {0: "mm_dd", 1: "dd_mm"}
# the firmware (byte of 5702) the app asks for
DATE_FORMAT_FIRMWARE = 15
BATTERY_ICON_FIRMWARE = 16


def interval_option(raw: bytes) -> str | None:
    """Two bytes of seconds as an option of :data:`UPDATE_INTERVALS`."""
    seconds = int.from_bytes(raw, "big")
    return str(seconds) if seconds in UPDATE_INTERVALS else None


class MeterProBase(AlarmSignal, Device):
    """Meter Pro / Meter Pro CO2."""

    parse = staticmethod(parse_climate_pro)
    calibration_frames: ClassVar[tuple[str, str]] = ("570f6903", "570f6803")
    alarm_signal_frames: ClassVar[tuple[str, str]] = ("570f690204", "570f680204")

    @property
    def firmware_byte(self) -> int:
        """Firmware as the app compares it; 0 until read."""
        return round((self.data.get("firmware") or 0) * 10)

    @property
    def has_button_source(self) -> bool:
        """The button has its own read, with a second option (newer Meter Pro CO2)."""
        return False

    async def read_settings(self) -> None:
        """Everything the settings entities show; what the firmware rejects is skipped."""
        if r := await self.try_read(BASIC_INFO, "reading the firmware", 3):
            self.merge(self.parse_basic_info(r))
        for read in (self.get_time_offset, self.get_datetime):
            with contextlib.suppress(OperationError):
                await read()
        await self.read_display()
        await self.read_alarm_volume()

    async def read_display(self) -> None:
        """[15..16] update interval, [17] date format, [18] top button (0 = changes
        the unit), [19] battery icon."""
        if not (r := await self.try_read(GET_DISPLAY, "reading the display settings", 17)):
            return
        display: dict[str, Any] = {"update_interval": interval_option(r[15:17])}
        if len(r) > 17 and self.firmware_byte >= DATE_FORMAT_FIRMWARE:
            display["date_format"] = DATE_FORMATS.get(r[17] & 0x03)
        if len(r) > 18 and not self.has_button_source:
            display["button_changes_unit"] = r[18] & 0x03 == 0
        if len(r) > 19 and self.firmware_byte >= BATTERY_ICON_FIRMWARE:
            display["battery_icon"] = r[19] & 0x03 == 1
        self.merge(display)

    async def _set_display(self, payload: str, updates: dict[str, Any]) -> None:
        await self.command(f"{SET_DISPLAY}{payload}", "changing the display settings")
        self.merge(updates)

    async def set_update_interval(self, seconds: str) -> None:
        """Of the temperature and humidity; a shorter one costs battery."""
        await self._set_display(f"05{int(seconds):04x}", {"update_interval": seconds})

    async def set_date_format(self, date_format: str) -> None:
        await self._set_display(f"07{code_of(DATE_FORMATS, date_format):02x}",
                                {"date_format": date_format})

    async def set_button_changes_unit(self, enabled: bool) -> None:
        """The top button changes °C / °F and refreshes, or only refreshes."""
        await self._set_display(f"06{int(not enabled):02x}", {"button_changes_unit": enabled})

    async def set_battery_icon(self, enabled: bool) -> None:
        await self._set_display(f"08{int(enabled):02x}", {"battery_icon": enabled})

    async def get_time_offset(self) -> int:
        """Display time offset in seconds (can be negative)."""
        r = await self.command(GET_TIME_OFFSET, "reading the time offset", ok={1}, min_length=5)
        offset = int.from_bytes(r[2:5], "big")
        offset = -offset if r[1] & 0x80 else offset
        self.merge({"display_time_offset": offset})
        return offset

    async def set_time_offset(self, offset_seconds: int) -> None:
        """Shift the displayed time by up to ±2^24 - 1 seconds."""
        if abs(offset_seconds) > MAX_TIME_OFFSET:
            raise ValueError(f"time offset {offset_seconds} s out of ±{MAX_TIME_OFFSET}")
        sign = "80" if offset_seconds < 0 else "00"
        await self.command(f"{SET_TIME_OFFSET}{sign}{abs(offset_seconds):06x}",
                           "setting the time offset", ok={1})
        self.merge({"display_time_offset": offset_seconds})

    async def get_datetime(self) -> dict[str, Any]:
        """The displayed date and time (offset included) and the 12 h flag."""
        r = await self.command(GET_DATETIME, "reading the clock", ok={1}, min_length=13)
        self.merge({"time_format": "12h" if r[5] & 0x80 else "24h"})
        return {
            "12h_mode": bool(r[5] & 0x80),
            "year": (r[6] << 8) + r[7],
            "month": r[8],
            "day": r[9],
            "hour": r[10],
            "minute": r[11],
            "second": r[12],
        }

    async def set_datetime(self, timestamp: int, utc_offset_hours: int = 0,
                           utc_offset_minutes: int = 0) -> None:
        """Set the clock like the app: hours floor()ed (UTC-5:30 = -6 h + 30 min)."""
        if not -12 <= utc_offset_hours <= 14:
            raise ValueError(f"utc_offset_hours {utc_offset_hours} not in -12 … 14")
        if not 0 <= utc_offset_minutes < 60:
            raise ValueError(f"utc_offset_minutes {utc_offset_minutes} not in 0 … 59")
        # the device does not add the minutes itself
        seconds = timestamp + utc_offset_minutes * 60
        await self.command(
            f"{SET_DATETIME}{utc_offset_hours + 12:02x}{seconds:016x}{utc_offset_minutes:02x}",
            "setting the clock", ok={1},
        )

    async def set_time_display_format(self, is_12h_mode: bool = False) -> None:
        await self.command(f"{SET_DISPLAY_FORMAT}{'80' if is_12h_mode else '00'}",
                           "setting the time format", ok={1})
        self.merge({"time_format": "12h" if is_12h_mode else "24h"})
