"""Indoor/Outdoor Thermo-Hygrometer (docs/meters.md).

Besides the meters' bytes: mfr[7] bits 0-1 battery state (0 = low). Firmware 11 and
newer encrypts its commands (service data byte 1 bit 5).
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ..optional_encryption import OptionallyEncryptedDevice, parse_encrypted_flag
from .thermo_hygrometer_base import DeviceCalibration, climate_alerts, parse_climate


def parse_indoor_outdoor(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if not (data := parse_climate(service, mfr)):
        return {}
    data |= parse_encrypted_flag(service)
    if mfr and len(mfr) >= 11:
        data |= {"battery_low": not mfr[7] & 0x03} | climate_alerts(mfr[8])
    return data


@device("Indoor/Outdoor Thermo-Hygrometer", "w", "W")
class IndoorOutdoorThermoHygrometer(DeviceCalibration, OptionallyEncryptedDevice):
    model = Model.INDOOR_OUTDOOR_THERMO_HYGROMETER
    parse = staticmethod(parse_indoor_outdoor)

    async def verify_key(self) -> None:
        """With the calibration: the read the key is needed for."""
        await self.get_calibration()
