"""RGBIC lights: the user's own effects (docs/light-strips.md section 5).

The light keeps no effect list, so own effects live in Home Assistant (storage.py,
section "effects": ``{custom_<n>: {name, mode, colors, rate}}``) and are added to the
light's effect list by their name. The key stays when an effect is renamed. They are
made in the panel or imported from the SwitchBot app's list (reconfigure, or while
the light is added with a sign-in).
"""

from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant, callback
import voluptuous as vol

from ..sbble.devices.lights.presets import (
    MAX_EFFECT_COLOURS,
    OWN_EFFECT_ANIMATIONS,
    RGBIC_EFFECTS,
    Preset,
    match,
)
from ..sbble.devices.lights.rgbic_base import RgbicLightBase
from ..storage import entry_store
from . import entry_command, notify

_LOGGER = logging.getLogger(__name__)

SECTION = "effects"
CONF_IMPORTED_EFFECTS = "imported_effects"  # entry data: the app's list, fetched while adding
DEFAULT_RATE = 128  # 50 %, as the app's editor starts
MAX_NAME = 40
BUILT_IN_KEYS = frozenset(p.key for p in RGBIC_EFFECTS)
HEX_COLOUR = re.compile(r"#?[0-9A-Fa-f]{6}")


def has_own_effects(entry: ConfigEntry) -> bool:
    return isinstance(entry.runtime_data.device, RgbicLightBase)


def _stored(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, dict[str, Any]]:
    """The stored effects in the order they were made (custom_1, custom_2, …)."""
    items = entry_store(hass).section(entry.entry_id, SECTION)
    return dict(sorted(items.items(), key=lambda kv: int(kv[0].rpartition("_")[2] or 0)))


@callback
def apply_effects(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Give the light its own effects (setup, and after every change)."""
    if not has_own_effects(entry):
        return
    entry.runtime_data.device.own_effects = tuple(
        Preset(item["name"], item["name"], item["mode"], item["rate"], tuple(item["colors"]))
        for item in _stored(hass, entry).values()
    )


def _payload(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    return {
        "effects": [
            {"key": key, "name": item["name"], "mode": item["mode"],
             "colors": [f"#{c:06X}" for c in item["colors"]], "speed": round(item["rate"] / 2.55)}
            for key, item in _stored(hass, entry).items()
        ],
        "animations": [{"mode": mode, "key": key} for mode, key in OWN_EFFECT_ANIMATIONS.items()],
        "max_colors": MAX_EFFECT_COLOURS,
    }


def _colour(value: Any) -> int:
    if isinstance(value, int) and 0 <= value <= 0xFFFFFF:
        return value
    if isinstance(value, str) and HEX_COLOUR.fullmatch(value):
        return int(value.lstrip("#"), 16)
    raise ValueError(f"not a colour: {value!r}")


def _effect(data: dict[str, Any]) -> Preset:
    """An effect from the editor: animation, 1-15 colours, speed 0-100 %."""
    if (mode := data.get("mode")) not in OWN_EFFECT_ANIMATIONS:
        raise ValueError(f"unknown animation {mode!r}")
    colors = tuple(_colour(c) for c in data.get("colors") or ())
    if not 1 <= len(colors) <= MAX_EFFECT_COLOURS:
        raise ValueError(f"an effect has 1-{MAX_EFFECT_COLOURS} colours")
    speed = float(data.get("speed", 50))
    if not 0 <= speed <= 100:
        raise ValueError("speed must be 0-100 %")
    name = str(data.get("name") or "").strip()
    return Preset(name, name, mode, round(speed * 2.55), colors)


def _check_name(hass: HomeAssistant, entry: ConfigEntry, name: str, key: str | None) -> None:
    if not 1 <= len(name) <= MAX_NAME:
        raise ValueError(f"the name has 1-{MAX_NAME} characters")
    if name.casefold() in BUILT_IN_KEYS:
        raise ValueError(f"{name} is a built-in effect")
    if any(item["name"].casefold() == name.casefold()
           for k, item in _stored(hass, entry).items() if k != key):
        raise ValueError(f"an effect named {name} already exists")


def _next_key(hass: HomeAssistant, entry: ConfigEntry) -> str:
    used = [int(k.rpartition("_")[2]) for k in _stored(hass, entry)]
    return f"custom_{max(used, default=0) + 1}"


@callback
def _store(hass: HomeAssistant, entry: ConfigEntry, key: str, effect: Preset | None) -> None:
    entry_store(hass).async_set(entry.entry_id, SECTION, key, effect and {
        "name": effect.name, "mode": effect.mode, "colors": list(effect.colors),
        "rate": effect.rate})
    apply_effects(hass, entry)
    notify(entry)  # the light's effect list


# --- import from the SwitchBot app -------------------------------------------------


def _app_effect(item: dict[str, Any]) -> Preset | None:
    """An own effect of the app's list; None for a built-in or an unusable entry."""
    try:
        colors = tuple(_colour(c) for c in item.get("color") or ())[:MAX_EFFECT_COLOURS]
    except ValueError:
        return None
    mode = item.get("mode")
    if not isinstance(mode, int) or not colors or match(RGBIC_EFFECTS, mode, list(colors)):
        return None
    rate = next((v for k in ("speed", "rate") if isinstance(v := item.get(k), int)
                 and 0 <= v <= 255), DEFAULT_RATE)
    name = str(item.get("name") or "").strip()[:MAX_NAME] or f"Effect {mode}"
    return Preset(name, name, mode, rate, colors)


@callback
def merge_imported_effects(hass: HomeAssistant, entry: ConfigEntry, items: list) -> int:
    """Copy the app's own effects into the store: an effect with the same name is
    updated (its key stays), the others are added. Returns how many were imported."""
    count = 0
    for item in items:
        if not isinstance(item, dict) or (effect := _app_effect(item)) is None:
            continue
        name = effect.name
        if name.casefold() in BUILT_IN_KEYS:
            name = f"{name} (app)"
        stored = _stored(hass, entry)
        key = next((k for k, v in stored.items() if v["name"].casefold() == name.casefold()),
                   None) or _next_key(hass, entry)
        _store(hass, entry, key, Preset(name, name, effect.mode, effect.rate, effect.colors))
        count += 1
    return count


async def async_fetch_effects(account, address: str) -> list[dict[str, Any]]:
    return await account.light_effects(address)


async def async_import_effects(hass: HomeAssistant, entry: ConfigEntry, account) -> int:
    """Reconfigure: fetch the app's effect list and merge its own effects."""
    return merge_imported_effects(
        hass, entry, await async_fetch_effects(account, entry.data[CONF_ADDRESS]))


@callback
def async_apply_setup_import(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The light's own effects at setup, with the list fetched while it was added."""
    if (items := entry.data.get(CONF_IMPORTED_EFFECTS)) is not None:
        count = merge_imported_effects(hass, entry, items)
        hass.config_entries.async_update_entry(
            entry, data={k: v for k, v in entry.data.items() if k != CONF_IMPORTED_EFFECTS})
        _LOGGER.info("%s: %d own effects imported from the SwitchBot app", entry.title, count)
    apply_effects(hass, entry)


# --- websocket ---------------------------------------------------------------------


async def _list(hass, entry, dev, data):
    return None


async def _save(hass, entry, dev, data):
    effect = _effect(data)
    key = data.get("key")
    if key is not None and key not in _stored(hass, entry):
        raise ValueError(f"unknown effect {key}")
    _check_name(hass, entry, effect.name, key)
    key = key or _next_key(hass, entry)
    _store(hass, entry, key, effect)
    return key


async def _delete(hass, entry, dev, data):
    if (key := data.get("key")) not in _stored(hass, entry):
        raise ValueError(f"unknown effect {key}")
    _store(hass, entry, key, None)


async def _try(hass, entry, dev: RgbicLightBase, data):
    await dev.try_effect(_effect(data))


async def _copy(hass, entry, dev: RgbicLightBase, data):
    """The running effect, for the editor: animation, colours, speed, and whether it
    can be an own effect (one of the eight animations) or is a known one."""
    if (running := await dev.read_running_effect()) is None:
        raise ValueError("the light did not report its effect")
    known = match(dev.all_effects(), running.mode, list(running.colors))
    return {
        "mode": running.mode, "colors": [f"#{c:06X}" for c in running.colors],
        "speed": round(running.rate / 2.55),
        "own_animation": running.mode in OWN_EFFECT_ANIMATIONS,
        "known": known.key if known else None,
    }


OPS = {"list": _list, "save": _save, "delete": _delete, "try": _try, "copy": _copy}


@entry_command("lights/effects", {
    vol.Required("op"): vol.In(tuple(OPS)),
    vol.Optional("data", default={}): dict,
}, has_own_effects)
async def ws_effects(hass: HomeAssistant, entry: ConfigEntry, msg: dict) -> dict:
    result = await OPS[msg["op"]](hass, entry, entry.runtime_data.device, msg["data"])
    return {"result": result, **_payload(hass, entry)}


COMMANDS = (ws_effects,)
