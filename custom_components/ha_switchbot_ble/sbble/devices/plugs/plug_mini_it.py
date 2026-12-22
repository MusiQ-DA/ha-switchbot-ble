"""Plug Mini (IT): the Plug Mini (EU) with an Italian plug."""

from __future__ import annotations

from ...core.advertisement import device
from ...core.const import Model
from .plug_mini_eu import parse_plug_mini_eu
from .relay_base import PlugRelayBase


@device("Plug Mini (IT)", b"\x00\x12\x43\xc8", b"\x01\x12\x43\xc8")
class PlugMiniIT(PlugRelayBase):
    model = Model.PLUG_MINI_IT
    parse = staticmethod(parse_plug_mini_eu)
