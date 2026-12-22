"""Relay Switch 1PM: on / off with power metering."""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from .relay_base import (
    RELAY_MODES,
    RelaySwitchBase,
    advertised_power,
    parse_relay_mode,
    zero_when_off,
)


def parse_relay_1pm(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if mfr is None:
        return {}
    return parse_relay_mode(service, mfr) | advertised_power(mfr)


@device("Relay Switch 1PM", "<", b"\x1c")
class RelaySwitch1PM(RelaySwitchBase):
    model = Model.RELAY_SWITCH_1PM
    parse = staticmethod(parse_relay_1pm)
    metering = True

    def _compose(self, raw: bytes, state: dict[str, Any], channel: dict[str, Any]) -> dict[str, Any]:
        return zero_when_off(state | channel | {"relay_mode": RELAY_MODES.get(raw[8] & 0x0F)})
