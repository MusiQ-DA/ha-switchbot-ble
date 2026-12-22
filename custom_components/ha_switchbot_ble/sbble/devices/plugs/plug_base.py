"""Shared by the plugs and relays: metering replies and the on / off state."""

from __future__ import annotations

import time
from typing import Any

from ...core.device import Device
from ...core.errors import OperationError

POWER_KEYS = ("voltage", "current", "power", "energy")


def power_value(data: bytes, offset: int, scale: float = 1.0, mask: int | None = None) -> float:
    """uint16 BE at ``offset`` divided by ``scale`` (ValueError when too short)."""
    if offset + 2 > len(data):
        raise ValueError(f"need {offset + 2} bytes, got {len(data)}")
    value = int.from_bytes(data[offset : offset + 2], "big")
    if mask is not None:
        value &= mask
    return value / scale


def meter_window() -> str:
    """Now and the local midnight today's energy counts from, both u32 UTC."""
    now = int(time.time())
    day = time.localtime(now)
    midnight = int(time.mktime((day.tm_year, day.tm_mon, day.tm_mday, 0, 0, 0, 0, 0, -1)))
    return f"{now:08x}{midnight:08x}"


def _small(value: float, floor: float, digits: int) -> float:
    """Round, but keep a tiny non-zero value visible as ``floor``."""
    return floor if 0 < value <= floor else round(value, digits)


def parse_meter(r: bytes, energy_size: int = 3) -> dict[str, Any]:
    """Metering reply: energy today and yesterday (kWh, ``energy_size`` bytes each),
    time on today (min), voltage (V), current (A), power (W)."""
    if len(r) < 9 + 2 * energy_size:
        raise ValueError(f"need {9 + 2 * energy_size} bytes, got {len(r)}")
    rest = 1 + 2 * energy_size
    today, yesterday = (
        _small(int.from_bytes(r[at : at + energy_size], "big") / 60000, 0.01, 2)
        for at in (1, 1 + energy_size)
    )
    voltage = power_value(r, rest + 2, 10.0)
    return {
        "energy": today,
        "energy_yesterday": yesterday,
        "time_on": int.from_bytes(r[rest : rest + 2], "big"),
        "voltage": 0.1 if 0 < voltage <= 0.1 else round(voltage),
        "current": _small(power_value(r, rest + 4, 1000.0), 0.1, 1),
        "power": _small(power_value(r, rest + 6, 10.0), 0.1, 1),
    }


class SwitchState(Device):
    """``is_on`` / ``switch_mode`` from the parsed data (the switch entity reads them)."""

    def is_on(self) -> bool | None:
        return self.data.get("isOn")

    def switch_mode(self) -> bool | None:
        return self.data.get("switchMode")

    async def _read_setting(self, command: str, what: str, min_length: int = 2) -> bytes | None:
        """The reply to a settings read, None when the firmware does not know it."""
        try:
            return await self.command(command, what, min_length=min_length)
        except OperationError as err:
            if type(err) is not OperationError:  # a rejected key
                raise
            return None


def ignore_while_connected(device: Device) -> bool:
    """For ``_accepts_advertisements``: some firmware keeps advertising the old
    state while connected, so the state read over the connection wins."""
    return not device._conn.connected
