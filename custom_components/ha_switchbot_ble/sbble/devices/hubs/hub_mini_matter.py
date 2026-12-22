"""Hub Mini (Matter): temperature and humidity of its sensor cable, alerts and settings.

The ``SensorHub`` frames only (docs/hubs.md, section 3): its status light is the
only light; no panel brightness, screen source or rounded values.
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ..optional_encryption import parse_encrypted_flag
from .hub_base import SensorHub, parse_hub_climate


def parse_hub_mini_matter(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if not (data := parse_hub_climate(mfr)):
        return {}
    return data | parse_encrypted_flag(service)


@device("Hub Mini Matter", "%", b"\x05")
class HubMiniMatter(SensorHub):
    model = Model.HUBMINI_MATTER
    parse = staticmethod(parse_hub_mini_matter)
