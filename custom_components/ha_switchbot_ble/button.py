"""Buttons from the catalog."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, override

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory, Platform

from .entity import BotModeEntity, ButtonDesc, DescribedEntity, exception_handler, platform_setup
from .sbble import OperationError

PARALLEL_UPDATES = 0


def refresh_button(uid: str, read: Callable[[Any], Awaitable[Any]]) -> ButtonDesc:
    """Re-read the settings over Bluetooth."""
    return ButtonDesc(key="refresh_settings", translation_key="refresh_settings", uid=uid,
                      entity_category=EntityCategory.DIAGNOSTIC, add="always",
                      per_channel=False, press_fn=read)


class DescribedButton(DescribedEntity, ButtonEntity):
    entity_description: ButtonDesc

    @exception_handler
    @override
    async def async_press(self) -> None:
        await self.entity_description.press_fn(self._device)


class BotPressButton(BotModeEntity, DescribedButton):
    """The Bot's momentary control, visible in Press Mode."""

    bot_switch_mode = False

    @exception_handler
    @override
    async def async_press(self) -> None:
        if self._device.switch_mode() is True:
            raise OperationError("Bot is not in Press Mode", key="bot_not_in_press_mode")
        await self.entity_description.press_fn(self._device)


async_setup_entry = platform_setup(Platform.BUTTON, DescribedButton)
