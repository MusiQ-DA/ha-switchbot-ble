"""What the hubs with a temperature / humidity sensor share (docs/hubs.md).

From the SwitchBot app 10.12; nothing tested on a real hub, (?) marks what is not proven.

Manufacturer data (Hub 2, Hub Mini Matter, Hub 3):

* ``mfr[12]`` bit 5: Hub 2 / Hub Mini Matter: the sensor cable is not connected;
  Hub 3: sensor error. The app then shows no reading.
* ``mfr[12]`` bits 0-4: light level (Hub 2 and Hub 3)
* ``mfr[13]`` bits 6-7: temperature alert, bits 4-5: humidity alert (0 none,
  1 below the low limit, 2 above the high limit, 3 not known (?))
* ``mfr[13..15]``: the meters' 3 temperature / humidity bytes
  (sensors/thermo_hygrometer_base.decode_climate); ``mfr[15]`` bit 7: the hub
  shows °F

Service data (Hub 2, Hub Mini Matter): ``svc[1]`` bit 5: newer firmware that
encrypts its commands.

Commands shared by all three (``HubCommands``): units ``570F5703`` / ``570F5604``,
calibration ``570F5704`` / ``570F5605`` (the meters' bytes), do-not-disturb
``570F570B06`` / ``570F560F04``, clock ``570F560F00`` + ``570F560F01``.
Hub 2 and Hub Mini Matter (``SensorHub``) add the status ``570F5781``, the lights
``570F5701`` / ``570F5602``, the alert settings ``570F5702`` and ``570F5607``
(silence the alert).
"""

from __future__ import annotations

from typing import Any, ClassVar

from bleak.backends.device import BLEDevice

from ...core.device import DEFAULT_RETRY_COUNT, OK, Device, EncryptedDevice, code_of
from ...core.errors import OperationError
from ..sensors.thermo_hygrometer_base import DeviceCalibration, decode_climate

# alert state of the advertisement; what 3 means is not known (?)
ALERT_STATES = {0: "none", 1: "low", 2: "high", 3: "other"}
TEMPERATURE_UNITS = {1: "celsius", 2: "fahrenheit"}
HUMIDITY_UNITS = {0: "percent", 1: "absolute"}  # absolute: g/m³ (Hub 3)
STATUS_LIGHT_MODES = {1: "always", 2: "when_controlled", 3: "off"}

READ_STATUS = "570f5781"
READ_LIGHTS = "570f5701"
READ_ALERTS = "570f5702"
READ_UNITS = "570f5703"
READ_DND = "570f570b06"
SET_LIGHT = "570f5602"  # + option + 1 on / 2 off (status light: 1 / 2 / 3)
SET_UNITS = "570f5604"
SILENCE_ALERT = "570f5607"
SET_CLOCK = "570f560f00"  # + UTC seconds, 4 bytes
SET_TIME_ZONE = "570f560f01"  # + 00 east of UTC / 80 UTC and west + |offset| seconds, 3 bytes
SET_DND = "570f560f04"  # + on, start hour, start minute, end hour, end minute (local time)


def parse_hub_climate(mfr: bytes | None) -> dict[str, Any]:
    """Sensor flag, alerts, display unit and (when the sensor works) the reading."""
    if not mfr or len(mfr) < 16:
        return {}
    data: dict[str, Any] = {
        "climate_sensor_fault": bool(mfr[12] & 0x20),
        "temperature_alert": ALERT_STATES[mfr[13] >> 6],
        "humidity_alert": ALERT_STATES[(mfr[13] >> 4) & 0x03],
        "temperature_unit": TEMPERATURE_UNITS[2 if mfr[15] & 0x80 else 1],
    }
    if not data["climate_sensor_fault"]:
        # the flag marks a missing sensor, so 0.0 °C / 0 % is a real reading
        climate = decode_climate(mfr[13:16], drop_zero=False)
        data |= {"temperature": climate["temperature"] + 0.0, "humidity": climate["humidity"]}
    return data


def parse_encrypted_flag(service: bytes | None) -> dict[str, Any]:
    """Hub 2 / Hub Mini Matter: newer firmware encrypts the commands."""
    return {"encrypted": bool(service[1] & 0x20)} if service and len(service) >= 2 else {}


def _signed_degrees(whole: int, tenths: int) -> float:
    """Bit 7 = positive, bits 0-6 whole degrees, plus tenths."""
    value = (whole & 0x7F) + (tenths & 0x0F) / 10
    return round(value if whole & 0x80 else -value, 1) + 0.0


def parse_alert_settings(p: bytes) -> dict[str, Any]:
    """The 7 bytes of the alert settings (``570F5702`` reply bytes 1-7).

    Byte 0 bits 0-2 / 4-6: temperature / humidity alert, 0 off, 3 or 4 on: one of
    them alerts outside the range, the other inside it (?). Byte 6 bits 0-1:
    0 off, 1 and 2 "flash only" and "flash and sound" in an order not known (?).
    """
    return {
        "temperature_alarm_enabled": bool(p[0] & 0x07),
        "humidity_alarm_enabled": bool(p[0] & 0x70),
        "temperature_alarm_high": _signed_degrees(p[1], p[3] >> 4),
        "temperature_alarm_low": _signed_degrees(p[4], p[3]),
        "humidity_alarm_high": p[2] & 0x7F,
        "humidity_alarm_low": p[5] & 0x7F,
        "alarm_signal": p[6] & 0x03,
    }


def _hhmm(text: str) -> tuple[int, int]:
    hour, minute = (int(x) for x in text.split(":"))
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError(f"time {text!r} out of range")
    return hour, minute


class HubCommands(DeviceCalibration):
    """Units, calibration, do-not-disturb and clock: the same frames on every hub.

    Mixin for a :class:`Device`. Replies start with 01 / 06 / 0E.
    """

    calibration_frames: ClassVar[tuple[str, str]] = ("570f5704", "570f5605")
    calibration_ok: ClassVar[frozenset[int]] = OK

    async def try_read(self, command: str, what: str, min_length: int) -> bytes | None:
        """A settings read; None when the firmware rejects it (not supported)."""
        try:
            return await self.command(command, what, min_length=min_length)  # type: ignore[attr-defined]
        except OperationError:
            return None

    async def read_common_settings(self) -> dict[str, Any]:
        """Units and do-not-disturb, merged into the data."""
        settings: dict[str, Any] = {}
        if r := await self.try_read(READ_UNITS, "reading the units", 2):
            settings["temperature_unit"] = TEMPERATURE_UNITS.get(r[1] & 0x03)
            settings |= self._humidity_unit(r[1])
        if r := await self.try_read(READ_DND, "reading do-not-disturb", 6):
            settings |= {
                "dnd_enabled": r[1] > 0,
                "dnd_start": f"{r[2] & 0x1F:02d}:{r[3] & 0x3F:02d}",
                "dnd_end": f"{r[4] & 0x1F:02d}:{r[5] & 0x3F:02d}",
            }
        self.merge(settings)  # type: ignore[attr-defined]
        return settings

    def _humidity_unit(self, unit_byte: int) -> dict[str, Any]:
        """Hub 3 also reports the humidity unit (bit 2)."""
        return {}

    async def set_units(self, temperature: str | None = None, humidity: str | None = None) -> None:
        """Temperature (and Hub 3 humidity) unit in one byte: t + 1 + (h << 2)."""
        data = self.data  # type: ignore[attr-defined]
        temperature = temperature or data.get("temperature_unit") or "celsius"
        humidity = humidity or data.get("humidity_unit") or "percent"
        value = code_of(TEMPERATURE_UNITS, temperature) + (code_of(HUMIDITY_UNITS, humidity) << 2)
        await self.command(f"{SET_UNITS}{value:02x}", "setting the units")  # type: ignore[attr-defined]
        self.merge({"temperature_unit": temperature}  # type: ignore[attr-defined]
                   | ({"humidity_unit": humidity} if "humidity_unit" in data else {}))

    async def set_dnd(self, enabled: bool | None = None, start: str | None = None,
                      end: str | None = None) -> None:
        """Do-not-disturb window in the hub's local time ("HH:MM")."""
        data = self.data  # type: ignore[attr-defined]
        enabled = bool(data.get("dnd_enabled")) if enabled is None else enabled
        start = start or data.get("dnd_start") or "22:00"
        end = end or data.get("dnd_end") or "07:00"
        (sh, sm), (eh, em) = _hhmm(start), _hhmm(end)
        await self.command(  # type: ignore[attr-defined]
            f"{SET_DND}{int(enabled):02x}{sh:02x}{sm:02x}{eh:02x}{em:02x}",
            "setting do-not-disturb")
        self.merge({"dnd_enabled": enabled, "dnd_start": f"{sh:02d}:{sm:02d}",  # type: ignore[attr-defined]
                    "dnd_end": f"{eh:02d}:{em:02d}"})

    async def sync_clock(self, timestamp: int, utc_offset_seconds: int) -> None:
        """Set the clock (UTC) and the time zone, as the app does after do-not-disturb.

        The app sends the offset in whole hours; the field holds seconds, so a
        half-hour zone is sent exactly (?).
        """
        sign = "00" if utc_offset_seconds > 0 else "80"
        await self.commands(  # type: ignore[attr-defined]
            (f"{SET_CLOCK}{timestamp & 0xFFFFFFFF:08x}",
             f"{SET_TIME_ZONE}{sign}{abs(utc_offset_seconds):06x}"),
            "setting the clock")


class SensorHub(HubCommands, EncryptedDevice):
    """Hub 2 / Hub Mini Matter: encrypted only when the advertisement says so.

    Older firmware takes plain commands, newer firmware (service data bit) wants
    them encrypted with the key from the SwitchBot account. Entries added before
    have no key: they keep working as long as the hub does not encrypt.
    """

    def __init__(self, ble_device: BLEDevice, *, key_id: str = "", encryption_key: str = "",
                 retry_count: int = DEFAULT_RETRY_COUNT) -> None:
        if key_id or encryption_key:
            super().__init__(ble_device, key_id=key_id, encryption_key=encryption_key,
                             retry_count=retry_count)
        else:
            self._key = None
            self._session = None
            Device.__init__(self, ble_device, retry_count=retry_count)

    async def _exchange(self, payload: bytes) -> bytes:
        encrypted = self.data.get("encrypted")
        if self._key is None:
            if encrypted:
                raise OperationError(
                    f"{self.name}: this firmware encrypts its commands; add the hub again"
                    " with its encryption key", key="encryption_key_needed")
            return await Device._exchange(self, payload)
        if encrypted is False:
            return await Device._exchange(self, payload)
        return await super()._exchange(payload)

    async def read_settings(self) -> dict[str, Any]:
        """Everything the settings refresh reads, merged into the data."""
        settings: dict[str, Any] = {}
        if r := await self.try_read(READ_STATUS, "reading the status", 6):
            settings |= self.parse_status(r)
        if r := await self.try_read(READ_LIGHTS, "reading the lights", 6):
            settings |= self.parse_lights(r)
        if r := await self.try_read(READ_ALERTS, "reading the alert settings", 8):
            settings |= parse_alert_settings(r[1:8])
        self.merge(settings)
        settings |= await self.read_common_settings()
        return settings

    @staticmethod
    def parse_status(r: bytes) -> dict[str, Any]:
        return {"alarm_active": bool(r[1] & 0x20), "climate_sensor_fault": bool(r[1] & 0x10)}

    @staticmethod
    def parse_lights(r: bytes) -> dict[str, Any]:
        """The status light: 1 always on, 2 only when controlled, anything else off."""
        return {"status_light": STATUS_LIGHT_MODES.get(r[1], "off")}

    async def set_status_light(self, mode: str) -> None:
        await self.command(f"{SET_LIGHT}01{code_of(STATUS_LIGHT_MODES, mode):02x}",
                           "setting the status light")
        self.merge({"status_light": mode})

    async def silence_alarm(self) -> None:
        await self.command(SILENCE_ALERT, "silencing the alert")
        self.merge({"alarm_active": False})
