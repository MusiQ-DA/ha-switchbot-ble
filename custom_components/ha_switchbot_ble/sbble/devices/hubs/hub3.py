"""Hub 3: temperature, humidity, light level 1-10, alerts (hub_base), motion and its settings.

Manufacturer data (17+ bytes): 6 sequence number, 12-15 as hub_base, 16 bit 7 motion.

Plain commands (docs/hubs.md, section 3; SwitchBot app 10.12, no hub tested): settings
read ``570F7301`` (12+ bytes), written ``570F7202 {group} …`` with ``FF`` for the
fields left alone; 12-hour clock ``570F570B08`` / ``570F560F06 {80|00} {style}``;
units, calibration and do-not-disturb as the other hubs (``HubCommands``), the
humidity unit in bit 2 of the unit byte. Changing the language restarts the hub.
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.device import Device, code_of
from .hub_base import HUMIDITY_UNITS, HubCommands, parse_hub_climate

# light level 1-10 -> lux (SwitchBot after-sales chart)
LUX = {1: 0, 2: 50, 3: 90, 4: 205, 5: 317, 6: 510, 7: 610, 8: 707, 9: 801, 10: 1023}

LANGUAGES = {0: "chinese", 1: "english", 2: "japanese", 4: "german", 5: "french", 6: "italian",
             7: "spanish", 8: "dutch", 11: "chinese_traditional"}
STANDBY_VIEWS = {1: "home", 2: "clock"}
STANDBY_TIMES = {30: "30", 60: "60", 90: "90", 120: "120"}  # seconds
AUTO_DIM_TIMES = {15: "15", 30: "30", 60: "60", 120: "120", 0: "never"}  # seconds
SENSITIVITIES = {1: "low", 2: "medium", 3: "high"}  # the app's slider, 2 by default
BRIGHTNESS_RANGE = (1, 100)

READ_SETTINGS = "570f7301"
READ_CLOCK = "570f570b08"
WRITE = "570f7202"  # + group + fields (FF = unchanged)
SET_CLOCK_FORMAT = "570f560f06"


def parse_hub3(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if mfr is None or len(mfr) < 17:
        return {}
    # the app caps the 5-bit level at 10
    level = min(mfr[12] & 0x1F, 10)
    return parse_hub_climate(mfr) | {
        "sequence_number": mfr[6],
        "lightLevel": level,
        "illuminance": LUX.get(level, 0),
        # The SwitchBot app 10.12 reads nothing past byte 15 (?); kept until a
        # real Hub 3 shows whether this bit is motion.
        "motion_detected": bool(mfr[16] & 0x80),
    }


def parse_settings(r: bytes) -> dict[str, Any]:
    """The ``570F7301`` reply (status byte first)."""
    return {
        "language": LANGUAGES.get(r[1]),
        "auto_brightness": r[2] == 1,
        "screen_brightness": r[3],
        "button_brightness": r[4],
        "beep_enabled": r[5] == 1,
        "standby_screen": bool(r[6] & 0x80),
        "standby_view": STANDBY_VIEWS.get(r[6] & 0x03),
        "standby_time": STANDBY_TIMES.get(r[7]),
        "approach_wake": r[8] == 1,
        "detection_sensitivity": SENSITIVITIES.get(r[9] & 0x0F),
        "auto_dim": AUTO_DIM_TIMES.get(r[10]),
        "dim_in_dark": r[11] == 1,
    }


@device("Hub 3", b"\x00\x10\xb9@", b"\x01\x10\xb9@")
class Hub3(HubCommands, Device):
    model = Model.HUB3
    parse = staticmethod(parse_hub3)

    def _humidity_unit(self, unit_byte: int) -> dict[str, Any]:
        return {"humidity_unit": HUMIDITY_UNITS[(unit_byte >> 2) & 1]}

    async def read_settings(self) -> dict[str, Any]:
        """Everything the settings refresh reads, merged into the data."""
        settings: dict[str, Any] = {}
        if r := await self.try_read(READ_SETTINGS, "reading the settings", 12):
            settings |= parse_settings(r)
        if r := await self.try_read(READ_CLOCK, "reading the clock format", 3):
            settings |= {"time_format": "12h" if r[1] == 0x80 else "24h", "clock_style": r[2]}
        self.merge(settings)
        return settings | await self.read_common_settings()

    async def _write(self, group: int, fields: str, what: str, updates: dict[str, Any]) -> None:
        await self.command(f"{WRITE}{group:02x}{fields}", what)
        self.merge(updates)

    async def set_language(self, language: str) -> None:
        await self._write(1, f"{code_of(LANGUAGES, language):02x}", "setting the language",
                          {"language": language})

    async def set_auto_brightness(self, enabled: bool) -> None:
        await self._write(2, f"{int(enabled):02x}ffff", "setting auto brightness",
                          {"auto_brightness": enabled})

    async def set_brightness(self, key: str, value: int) -> None:
        """``screen_brightness`` or ``button_brightness``, 1-100 %."""
        lo, hi = BRIGHTNESS_RANGE
        if not lo <= value <= hi:
            raise ValueError(f"{key} {value} not in {lo}-{hi}")
        fields = f"ff{value:02x}ff" if key == "screen_brightness" else f"ffff{value:02x}"
        await self._write(2, fields, f"setting {key}", {key: value})

    async def set_key_sound(self, enabled: bool) -> None:
        await self._write(3, f"{int(enabled):02x}", "setting the key sound",
                          {"beep_enabled": enabled})

    async def set_standby(self, enabled: bool | None = None, view: str | None = None) -> None:
        """Standby screen on / off and what it shows (both in one byte)."""
        enabled = bool(self.data.get("standby_screen")) if enabled is None else enabled
        view = view or self.data.get("standby_view") or "home"
        value = (0x80 if enabled else 0) | code_of(STANDBY_VIEWS, view)
        await self._write(4, f"{value:02x}ff", "setting the standby screen",
                          {"standby_screen": enabled, "standby_view": view})

    async def set_standby_time(self, seconds: str) -> None:
        await self._write(4, f"ff{code_of(STANDBY_TIMES, seconds):02x}",
                          "setting the standby time", {"standby_time": seconds})

    async def set_approach_wake(self, enabled: bool) -> None:
        await self._write(5, f"{int(enabled):02x}ff", "setting wake on approach",
                          {"approach_wake": enabled})

    async def set_detection_sensitivity(self, level: str) -> None:
        # bit 7 set, as the app always does
        await self._write(5, f"ff{0x80 | code_of(SENSITIVITIES, level):02x}",
                          "setting the detection sensitivity", {"detection_sensitivity": level})

    async def set_auto_dim(self, seconds: str) -> None:
        await self._write(6, f"{code_of(AUTO_DIM_TIMES, seconds):02x}ff", "setting auto dim",
                          {"auto_dim": seconds})

    async def set_dim_in_dark(self, enabled: bool) -> None:
        await self._write(6, f"ff{int(enabled):02x}", "setting dim in the dark",
                          {"dim_in_dark": enabled})

    async def set_time_format(self, is_12h: bool) -> None:
        """12 / 24 h; the time style (chosen by the app from the language) is kept."""
        style = self.data.get("clock_style", 0)
        await self.command(f"{SET_CLOCK_FORMAT}{'80' if is_12h else '00'}{style:02x}",
                           "setting the time format")
        self.merge({"time_format": "12h" if is_12h else "24h"})
