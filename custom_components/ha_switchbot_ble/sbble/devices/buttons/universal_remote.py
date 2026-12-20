"""Universal Remote (the remote with a screen): battery from advertisements only.

The app reads the battery from service data [2] and no manufacturer data.
Its remotes, scenes and screen pages are out of scope, so we never connect:
a connection would only wake the remote for what the advertisement carries.
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.device import Device


def parse_universal_remote(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if service is None or len(service) < 3:
        return {"battery": None}
    return {"battery": service[2] & 0x7F}


@device("Universal Remote", b"\x07", "'")
class UniversalRemote(Device):
    model = Model.UNIVERSAL_REMOTE
    parse = staticmethod(parse_universal_remote)
