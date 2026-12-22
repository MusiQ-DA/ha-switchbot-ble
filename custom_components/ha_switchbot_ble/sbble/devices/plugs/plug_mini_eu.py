"""Plug Mini (EU): a metered relay with an indicator light."""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from .relay_base import PlugRelayBase, advertised_power, parse_relay


def parse_plug_mini_eu(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if mfr is None:
        return {}
    return parse_relay(service, mfr) | advertised_power(mfr)


@device("Plug Mini (EU)", "?", b"\x1f")
class PlugMiniEU(PlugRelayBase):
    model = Model.PLUG_MINI_EU
    parse = staticmethod(parse_plug_mini_eu)
