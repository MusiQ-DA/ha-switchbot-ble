"""Timed actions on air purifiers."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import voluptuous as vol

from ..sbble.devices.air.air_purifier_base import AirPurifierBase
from ..sbble.schedules import schedule_offset, shift_schedule
from . import entry_command

SCHEDULE = {
    vol.Required("enabled"): bool,
    vol.Required("days"): [vol.All(int, vol.Range(min=0, max=6))],
    vol.Required("start"): vol.All(int, vol.Range(min=0, max=1439)),
    vol.Required("power"): bool,
    vol.Required("mode"): vol.All(int, vol.Range(min=0, max=255)),
    vol.Required("speed"): vol.All(int, vol.Range(min=0, max=255)),
}


def supports_schedule(entry: ConfigEntry) -> bool:
    device = entry.runtime_data.device
    return isinstance(device, AirPurifierBase) and device.schedule_supported


@entry_command("purifier/schedules", {
    vol.Exclusive("update", "schedule_operation"): {
        vol.Required("index"): vol.All(int, vol.Range(min=0, max=4)),
        vol.Required("expected"): SCHEDULE,
        vol.Required("schedule"): SCHEDULE,
    },
    vol.Exclusive("delete", "schedule_operation"): {
        vol.Required("index"): vol.All(int, vol.Range(min=0, max=4)),
        vol.Required("expected"): [SCHEDULE],
    },
    vol.Exclusive("create", "schedule_operation"): {
        vol.Required("expected"): [SCHEDULE],
        vol.Required("schedule"): SCHEDULE,
    },
}, supports_schedule)
async def ws_schedules(hass: HomeAssistant, entry: ConfigEntry, msg: dict) -> list[dict]:
    device = entry.runtime_data.device
    offset = schedule_offset(dt_util.now())
    if delete := msg.get("delete"):
        schedules = await device.delete_schedule(
            delete["index"], [shift_schedule(p, p["start"] - offset) for p in delete["expected"]],
        )
    elif create := msg.get("create"):
        item = create["schedule"]
        schedules = await device.create_schedule(
            [shift_schedule(p, p["start"] - offset) for p in create["expected"]],
            shift_schedule(item, item["start"] - offset),
        )
    elif update := msg.get("update"):
        expected, item = update["expected"], update["schedule"]
        schedules = await device.update_schedule(
            update["index"], shift_schedule(expected, expected["start"] - offset),
            shift_schedule(item, item["start"] - offset),
        )
    else:
        schedules = await device.read_schedules()
    return [shift_schedule(item, item["start"] + offset) for item in schedules]


COMMANDS = (ws_schedules,)
