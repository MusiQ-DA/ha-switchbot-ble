"""Weather Station (advertisements only, docs/meters.md)."""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.device import Device
from .thermo_hygrometer_base import parse_climate_pro


def parse_weather_station(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    data = parse_climate_pro(service, mfr)
    if data and mfr and len(mfr) >= 11:
        data["battery"] = mfr[7] & 0x7F  # preferred over the service data
    return data


@device("Weather Station", b"\x00\x10S\xb0", b"\x01\x10S\xb0")
class WeatherStation(Device):
    model = Model.WEATHER_STATION
    parse = staticmethod(parse_weather_station)
