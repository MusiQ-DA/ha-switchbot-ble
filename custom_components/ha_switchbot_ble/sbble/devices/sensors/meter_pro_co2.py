"""Meter Pro CO2: the Meter Pro plus CO2.

Manufacturer data: 13-14 ppm, 15 bit 7 CO2 alarm, bits 5-6 CO2 level (scale not known).
Settings from the app 10.12, not tried on a real unit (docs/meters.md): the limits of the
CO2 levels, the CO2 update intervals and what the top button does.
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from .meter_pro_base import MeterProBase, interval_option
from .thermo_hygrometer_base import parse_climate_pro

# the sensor's range is 400-9999 ppm; higher values are parsing artefacts
CO2_MAX_PPM = 9999

GET_LEVELS = "570f69020302"  # -> 01 + good up to (u16) + moderate up to (u16)
SET_LEVELS = "570f68020302"
LEVEL_RANGE = (400, 2000)
GET_BUTTON = "570f690704"  # -> 01 {0 = changes the unit} {1 = changes the source}
GET_MAINS_INTERVAL, SET_MAINS_INTERVAL = "570f690b03", "570f68070b01"  # u16 seconds
GET_BATTERY_INTERVAL, SET_BATTERY_INTERVAL = "570f690b04", "570f68070b06"
MAINS_INTERVAL_RANGE = (1, 1800)  # the app offers 1-59 s and 1-30 min
# the firmware (byte of 5702) the app asks for
INTERVALS_FIRMWARE = 16
BUTTON_FIRMWARE = 17


def parse_co2(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    data = parse_climate_pro(service, mfr)
    if data and mfr and len(mfr) >= 15 and (co2 := int.from_bytes(mfr[13:15], "big")) <= CO2_MAX_PPM:
        data["co2"] = co2
    if data and mfr and len(mfr) >= 16:
        data |= {"co2_alarm": bool(mfr[15] & 0x80), "co2_level": (mfr[15] >> 5) & 0x03}
    return data


@device("Meter Pro CO2", "5", b"\x15")
class MeterProCO2(MeterProBase):
    model = Model.METER_PRO_CO2
    parse = staticmethod(parse_co2)

    @property
    def has_button_source(self) -> bool:
        return self.firmware_byte >= BUTTON_FIRMWARE

    async def read_settings(self) -> None:
        await super().read_settings()
        settings: dict[str, Any] = {}
        if r := await self.try_read(GET_LEVELS, "reading the CO2 levels", 5):
            settings["co2_good_limit"] = int.from_bytes(r[1:3], "big")
            settings["co2_moderate_limit"] = int.from_bytes(r[3:5], "big")
        if self.firmware_byte >= INTERVALS_FIRMWARE:
            if r := await self.try_read(GET_MAINS_INTERVAL, "reading the CO2 interval", 3):
                settings["co2_interval_mains"] = int.from_bytes(r[1:3], "big")
            if r := await self.try_read(GET_BATTERY_INTERVAL, "reading the CO2 interval", 3):
                settings["co2_interval_battery"] = interval_option(r[1:3])
        if self.has_button_source \
                and (r := await self.try_read(GET_BUTTON, "reading the button", 3)):
            settings |= {"button_changes_unit": r[1] == 0, "button_changes_source": r[2] == 1}
        self.merge(settings)

    async def set_co2_limits(self, good: int | None = None, moderate: int | None = None) -> None:
        """Up to ``good`` ppm the level is good, up to ``moderate`` moderate, above it poor."""
        good = self.data["co2_good_limit"] if good is None else good
        moderate = self.data["co2_moderate_limit"] if moderate is None else moderate
        if not LEVEL_RANGE[0] <= good < moderate <= LEVEL_RANGE[1]:
            raise ValueError(f"the good limit ({good} ppm) must be below the moderate one"
                             f" ({moderate} ppm), both {LEVEL_RANGE[0]}-{LEVEL_RANGE[1]} ppm")
        await self.command(f"{SET_LEVELS}{good:04x}{moderate:04x}", "setting the CO2 levels")
        self.merge({"co2_good_limit": good, "co2_moderate_limit": moderate})

    async def set_co2_interval_mains(self, seconds: int) -> None:
        lo, hi = MAINS_INTERVAL_RANGE
        if not lo <= seconds <= hi:
            raise ValueError(f"interval must be {lo}-{hi} s")
        await self.command(f"{SET_MAINS_INTERVAL}{seconds:04x}", "setting the CO2 interval")
        self.merge({"co2_interval_mains": seconds})

    async def set_co2_interval_battery(self, seconds: str) -> None:
        await self.command(f"{SET_BATTERY_INTERVAL}{int(seconds):04x}",
                           "setting the CO2 interval")
        self.merge({"co2_interval_battery": seconds})

    async def set_button_changes_unit(self, enabled: bool) -> None:
        if self.has_button_source:
            await self._set_button(enabled, self.data["button_changes_source"])
        else:
            await super().set_button_changes_unit(enabled)

    async def set_button_changes_source(self, enabled: bool) -> None:
        await self._set_button(self.data["button_changes_unit"], enabled)

    async def _set_button(self, unit: bool, source: bool) -> None:
        await self._set_display(f"06{int(not unit):02x}{int(source):02x}",
                                {"button_changes_unit": unit, "button_changes_source": source})
