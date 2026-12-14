"""Numbers from the catalog."""

from __future__ import annotations

from typing import override

from homeassistant.components.number import NumberEntity, RestoreNumber
from homeassistant.const import Platform

from .entity import DescribedEntity, platform_setup

PARALLEL_UPDATES = 0


class DescribedNumber(DescribedEntity, NumberEntity):
    @property
    @override
    def native_value(self) -> float | None:
        return self.value

    @override
    async def async_set_native_value(self, value: float) -> None:
        await self.async_write_setting(value)


class AssumedNumber(DescribedNumber, RestoreNumber):
    """A value the device does not report: the last one set, kept over a restart."""

    @override
    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) is not None:
            self._stored = last.native_value


async_setup_entry = platform_setup(Platform.NUMBER, DescribedNumber)
