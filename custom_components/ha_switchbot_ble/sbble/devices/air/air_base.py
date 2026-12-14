"""What the air devices (purifiers, fans, humidifiers) and the radiator thermostat share.

* A changed ``sequence_number`` in the advertisement means the device did
  something: read the full state in the background (also once at startup).
* An operation must be answered with 01, else it raises; afterwards the state
  is read again, as the app does.
* Settings commands accept the statuses 01 / 06 / 0e.

``Operated`` is a mixin for a ``Device`` / ``EncryptedDevice`` subclass.
"""

from __future__ import annotations

from enum import Enum
import logging
from typing import Any

from ...core.device import OK
from ...core.errors import OperationError

_LOGGER = logging.getLogger(__name__)


def mode_names(modes: type[Enum]) -> list[str]:
    """The mode names of a mode enum, lower case, in its order."""
    return [mode.name.lower() for mode in modes]


class Operated:
    """Background state reads on a new sequence number, reads after operations."""

    refresh_on_sequence = True

    # --- operations -------------------------------------------------------------------------

    async def operate(self, command: bytes | str, what: str) -> None:
        """Send an operation (answered with 01), then read the state again."""
        await self.command(command, what, ok=OK)  # type: ignore[attr-defined]
        await self.update_quietly()  # type: ignore[attr-defined]

    async def setting(self, command: bytes | str, what: str, updates: dict[str, Any] | None = None
                      ) -> bytes:
        """A settings command (01 / 06 / 0e), then merge ``updates``."""
        reply = await self.command(command, what, ok=OK)  # type: ignore[attr-defined]
        if updates:
            self.merge(updates)  # type: ignore[attr-defined]
        return reply

    async def try_setting(self, command: bytes | str, what: str) -> bytes | None:
        """A settings read; None when the firmware rejects it (not supported)."""
        try:
            return await self.setting(command, what)
        except OperationError as err:
            _LOGGER.debug("%s", err)
            return None

    async def get_extra_settings(self) -> dict[str, Any]:
        """Settings the advertisement does not carry (refreshed every 6 h)."""
        return {}
