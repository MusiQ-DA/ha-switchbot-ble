"""Devices whose newer firmware encrypts its commands (hubs, Indoor/Outdoor meter)."""

from __future__ import annotations

from typing import Any

from bleak.backends.device import BLEDevice

from ..core.device import DEFAULT_RETRY_COUNT, Device, EncryptedDevice
from ..core.errors import OperationError


def parse_encrypted_flag(service: bytes | None) -> dict[str, Any]:
    """Service data byte 1 bit 5: this firmware encrypts the commands."""
    return {"encrypted": bool(service[1] & 0x20)} if service and len(service) >= 2 else {}


class OptionallyEncryptedDevice(EncryptedDevice):
    """Encrypted only when the advertisement says so.

    Older firmware takes plain commands, newer firmware wants them encrypted with
    the key from the SwitchBot account. Entries added before have no key: they keep
    working as long as the device does not encrypt.
    """

    def __init__(self, ble_device: BLEDevice, *, key_id: str = "", encryption_key: str = "",
                 retry_count: int = DEFAULT_RETRY_COUNT) -> None:
        if key_id or encryption_key:
            super().__init__(ble_device, key_id=key_id, encryption_key=encryption_key,
                             retry_count=retry_count)
        else:
            self._key = None
            self._session = None
            Device.__init__(self, ble_device, retry_count=retry_count)

    @property
    def key_missing(self) -> bool:
        """The firmware encrypts, but the entry has no key: only advertisements work."""
        return self._key is None and bool(self.data.get("encrypted"))

    async def _exchange(self, payload: bytes) -> bytes:
        if self._key is None:
            if self.key_missing:
                raise OperationError(
                    f"{self.name}: this firmware encrypts its commands; add the device again"
                    " with its encryption key", key="encryption_key_needed")
            return await Device._exchange(self, payload)
        if self.data.get("encrypted") is False:
            return await Device._exchange(self, payload)
        return await super()._exchange(payload)
