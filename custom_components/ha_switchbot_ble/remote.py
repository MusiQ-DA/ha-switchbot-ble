"""Remote: the infrared remotes the SwitchBot app stored on a Hub 2 (docs/hubs.md, section 6)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any, override

from homeassistant.components.remote import (
    ATTR_DELAY_SECS,
    ATTR_DEVICE,
    ATTR_NUM_REPEATS,
    DEFAULT_DELAY_SECS,
    RemoteEntity,
)
from homeassistant.const import Platform
from homeassistant.exceptions import ServiceValidationError

from .const import CONF_HUB_REMOTES, DOMAIN
from .entity import DescribedEntity, RemoteDesc, exception_handler, platform_setup

PARALLEL_UPDATES = 0


class StoredRemotes(DescribedEntity, RemoteEntity):
    """``remote.send_command``: ``device`` is a remote's name (or id), ``command`` its keys.

    The hub sends a key's code from its own memory, over Bluetooth, without Wi-Fi or
    the cloud. Which remotes and keys there are comes from the account (reconfigure)."""

    entity_description: RemoteDesc
    _unrecorded_attributes = frozenset({"remotes"})

    @property
    def _remotes(self) -> dict[str, dict[str, Any]]:
        return self.coordinator.config_entry.data.get(CONF_HUB_REMOTES, {})

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"remotes": {r["name"]: list(r["keys"]) for r in self._remotes.values()}}

    def _remote(self, name: str | None) -> tuple[str, dict[str, Any]]:
        for remote_id, remote in self._remotes.items():
            if name in (remote_id, remote["name"]):
                return remote_id, remote
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="remote_unknown",
                                     translation_placeholders={"remote": str(name)})

    @override
    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        remote_id, remote = self._remote(kwargs.get(ATTR_DEVICE))
        keys = list(command)
        for key in keys:
            if key not in remote["keys"]:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="remote_key_unknown",
                    translation_placeholders={"key": key, "remote": remote["name"]})
        await self._send(remote_id, [remote["keys"][key] for key in keys]
                         * kwargs.get(ATTR_NUM_REPEATS, 1),
                         kwargs.get(ATTR_DELAY_SECS, DEFAULT_DELAY_SECS))

    @exception_handler
    async def _send(self, remote_id: str, codes: list[list[int]], delay: float) -> None:
        for i, (start, length) in enumerate(codes):
            if i:
                await asyncio.sleep(delay)
            await self._device.send_stored_key(remote_id, start, length)


async_setup_entry = platform_setup(Platform.REMOTE, StoredRemotes)
