"""What the thermo-hygrometers share (docs/meters.md).

Advertisement (manufacturer data, MAC in bytes 0-5):

* mfr[8]  bits 6-7: temperature alarm, bits 4-5: humidity alarm (not on the Meter and
  Meter Plus), bits 0-3: tenths of a degree
* mfr[9]  bit 7: sign (1 = positive), bits 0-6: whole degrees Celsius
* mfr[10] bit 7: display in Fahrenheit, bits 0-6: humidity %

Older firmware without manufacturer data puts the same 3 bytes at service
data 3-5; the battery is service data byte 2. The Meter and Meter Plus have their
alarms in service data 3, in the same bits.

The Meter Pro (CO2) and the Weather Station (``parse_climate_pro``) also carry the
battery in mfr[7] bits 0-6.

On-device calibration ("compensation" in the app), over a plain connection:

* ``57 0f 37``           read  -> ``01 TT HH DD``
* ``57 0f 36 TT HH DD``  write

``TT`` bit 7 = positive, bits 0-6 whole °C; ``HH`` bit 7 = positive, bits 0-6
whole %; ``DD`` bits 0-3 tenths of a degree. The sensor applies it itself, so
display, app and advertisements all show corrected values.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from ...core.device import Device, code_of
from ...core.errors import OperationError

READ_CALIBRATION = "570f37"
WRITE_CALIBRATION = "570f36"

# two-bit alarm state; known from the hubs, for the meters by analogy (?)
ALERT_STATES = {0: "none", 1: "low", 2: "high", 3: "other"}

# signal of an alarm (Meter Pro, Climate Panel): volume byte; "off" is its mode byte 0
ALARM_VOLUMES = {2: "low", 3: "medium", 4: "high"}
ALARM_VOLUME_OPTIONS = ("off", *ALARM_VOLUMES.values())

MAX_TEMPERATURE_CALIBRATION = 20.0
MAX_HUMIDITY_CALIBRATION = 50


def decode_climate(raw: bytes, *, drop_zero: bool = True) -> dict[str, Any]:
    """The 3 temperature / humidity bytes; {} for the all-zero placeholder.

    ``drop_zero=False`` for devices that flag a missing sensor themselves, so a
    real 0.0 °C / 0 % reading is kept.
    """
    whole, humidity = raw[1] & 0x7F, raw[2] & 0x7F
    temperature = whole + (raw[0] & 0x0F) / 10
    if not raw[1] & 0x80:
        temperature = -temperature
    if drop_zero and temperature == 0 and humidity == 0:
        return {}
    return {"temperature": temperature, "humidity": humidity}


def climate_alerts(raw: int) -> dict[str, str]:
    """The alarm bits above the tenths of a degree."""
    return {"temperature_alert": ALERT_STATES[raw >> 6],
            "humidity_alert": ALERT_STATES[(raw >> 4) & 0x03]}


def parse_climate(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    raw = mfr[8:11] if mfr and len(mfr) >= 11 else None
    if raw is None and service and len(service) >= 6:
        raw = service[3:6]
    if raw is None or not (data := decode_climate(raw)):
        return {}
    data["battery"] = service[2] & 0x7F if service and len(service) >= 3 else None
    return data


def parse_meter(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """Meter / Meter Plus: the alarms are in the service data."""
    data = parse_climate(service, mfr)
    if data and service and len(service) >= 6:
        data |= climate_alerts(service[3])
    return data


def parse_climate_pro(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """Meter Pro (CO2) and Weather Station: alarms and, for a passive scan without
    service data, the battery in the manufacturer data."""
    data = parse_climate(service, mfr)
    if data and mfr and len(mfr) >= 11:
        data |= climate_alerts(mfr[8])
        if data["battery"] is None:
            data["battery"] = mfr[7] & 0x7F
    return data


@dataclass(frozen=True)
class Calibration:
    temperature: float  # °C, 0.1 resolution
    humidity: int  # %

    def as_dict(self) -> dict[str, float | int]:
        return asdict(self)


def encode_calibration(temperature: float, humidity: int) -> bytes:
    tenths = round(abs(temperature) * 10)
    whole, frac = divmod(tenths, 10)
    if whole > 0x7F or abs(humidity) > 0x7F:
        raise ValueError("calibration out of range")
    t_byte = (0x80 if tenths and temperature > 0 else 0) | whole
    h_byte = (0x80 if humidity > 0 else 0) | abs(humidity)
    return bytes((t_byte, h_byte, frac))


def decode_calibration(raw: bytes) -> Calibration:
    temperature = (raw[0] & 0x7F) + (raw[2] & 0x0F) / 10
    humidity = raw[1] & 0x7F
    return Calibration(
        round(temperature if raw[0] & 0x80 else -temperature, 1) + 0.0,
        humidity if raw[1] & 0x80 else -humidity,
    )


class DeviceCalibration:
    """On-device calibration: the meters' 3 bytes, read and written with the frames below.

    Mixin for a :class:`Device`; the hubs send the same bytes with their own frames.
    """

    calibration_frames: ClassVar[tuple[str, str]] = (READ_CALIBRATION, WRITE_CALIBRATION)
    calibration_ok: ClassVar[frozenset[int]] = frozenset({1})

    async def try_read(self, command: str, what: str, min_length: int) -> bytes | None:
        """A settings read; None when the firmware rejects it (not supported)."""
        try:
            return await self.command(command, what, min_length=min_length)  # type: ignore[attr-defined]
        except OperationError:
            return None

    async def get_calibration(self) -> Calibration:
        reply = await self.command(  # type: ignore[attr-defined]
            self.calibration_frames[0], "reading calibration", ok=self.calibration_ok,
            min_length=4)
        return decode_calibration(reply[1:4])

    async def set_calibration(self, temperature: float, humidity: int) -> Calibration:
        temperature, humidity = round(float(temperature), 1), int(humidity)
        if abs(temperature) > MAX_TEMPERATURE_CALIBRATION or abs(humidity) > MAX_HUMIDITY_CALIBRATION:
            raise ValueError(
                f"calibration {temperature} °C / {humidity} % out of range"
                f" (±{MAX_TEMPERATURE_CALIBRATION} °C, ±{MAX_HUMIDITY_CALIBRATION} %)"
            )
        await self.command(  # type: ignore[attr-defined]
            bytes.fromhex(self.calibration_frames[1]) + encode_calibration(temperature, humidity),
            "writing calibration", ok=self.calibration_ok,
        )
        return await self.get_calibration()


class AlarmSignal(DeviceCalibration):
    """How loud an alarm is: read ``-> 01 {volume} {mode}``, write ``{volume} {mode}``."""

    alarm_signal_frames: ClassVar[tuple[str, str]]

    async def read_alarm_volume(self) -> None:
        """Mode 0 off, 2 with sound; mode 1 is not known (?) and left out."""
        if r := await self.try_read(self.alarm_signal_frames[0], "reading the alarm volume", 3):
            volume = {0: "off", 2: ALARM_VOLUMES.get(r[1])}.get(r[2])
            self.merge({"alarm_volume": volume})  # type: ignore[attr-defined]

    async def set_alarm_volume(self, volume: str) -> None:
        value = "ff00" if volume == "off" else f"{code_of(ALARM_VOLUMES, volume):02x}02"
        await self.command(  # type: ignore[attr-defined]
            f"{self.alarm_signal_frames[1]}{value}", "setting the alarm volume")
        self.merge({"alarm_volume": volume})  # type: ignore[attr-defined]


class ThermoHygrometer(DeviceCalibration, Device):
    """Meter / Meter Plus."""

    parse = staticmethod(parse_meter)
