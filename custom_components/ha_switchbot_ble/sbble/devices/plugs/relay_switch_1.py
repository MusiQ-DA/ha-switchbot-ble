"""Relay Switch 1: on / off, no metering."""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from .relay_base import RELAY_MODES, RelaySwitchBase, parse_relay_mode


@device("Relay Switch 1", ";", b"\x1b")
class RelaySwitch1(RelaySwitchBase):
    model = Model.RELAY_SWITCH_1
    parse = staticmethod(parse_relay_mode)

    def _compose(self, raw: bytes, state: dict[str, Any], channel: dict[str, Any]) -> dict[str, Any]:
        return state | {"relay_mode": RELAY_MODES.get(raw[8] & 0x0F)}  # no metering
