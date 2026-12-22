"""Outdoor Plug (EU): one relay, metered in both directions.

``570f7106 00`` is what the load takes, ``01`` what a solar inverter on the
plug feeds back. The advertisement carries no power.
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from .relay_base import PlugRelayBase, parse_relay


@device("Outdoor Plug (EU)", b"\x00\x12\x18\xd0", b"\x01\x12\x18\xd0")
class OutdoorPlugEU(PlugRelayBase):
    model = Model.OUTDOOR_PLUG_EU
    parse = staticmethod(parse_relay)

    async def read_basic_info(self) -> dict[str, Any]:
        info = await super().read_basic_info()
        if info and (generated := await self._read_meter(1)) is not None:
            info |= {
                "power_generated": generated["power"] if info["isOn"] else 0,
                "energy_generated": generated["energy"],
            }
        return info
