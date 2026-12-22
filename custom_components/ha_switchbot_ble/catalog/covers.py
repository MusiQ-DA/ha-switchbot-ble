"""Curtains, Curtain 3, Curtain Track 4, Roller Shade, Blind Tilt, Garage Door Opener.

Settings follow the app's settings pages (docs/curtain-3.md, curtain-track-4.md,
roller-shade.md, blind-tilt.md); they are read after startup, every 6 h and
with the "Refresh settings" button (``read_settings``), not on advertisements.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass as B
from homeassistant.const import Platform

from ..const import CONF_CURTAIN_SPEED
from ..cover import (
    SwitchBotBlindTiltEntity,
    SwitchBotCurtainEntity,
    SwitchbotGarageDoorOpenerEntity,
    SwitchBotRollerShadeEntity,
)
from ..entity import ButtonDesc, SelectDesc
from ..sbble import Model as M
from ..sbble.devices.covers import blind_tilt, curtain_3_base, roller_shade
from ..sbble.devices.covers.cover_base import CHARGE_STATUS
from ..select import RestoredSelect
from .base import (
    CONFIG,
    RELAY_ALARMS,
    ModelSpec,
    battery,
    binary,
    charging,
    diag,
    dynamic,
    enum,
    main,
    problem,
    setting_number,
    setting_select,
    setting_switch,
)


async def _read_settings(device: Any, _first: bool) -> None:
    await device.read_settings()


async def _set_roller_mode(device: roller_shade.RollerShade, mode: str) -> None:
    device.set_default_mode(mode)


def charge_entities(statuses: dict[int, str]) -> tuple:
    """Charge status, charging, solar panel: created once a read reports them."""
    return dynamic(
        enum("charge_status", statuses.values()),
        charging(),
        binary("solar_panel", B.PLUG),
    )


CHAIN_LENGTH = diag("chain_length", on=False)
STUCK = problem("stuck", cat=None)
ALLOW_CONNECT = binary("allow_connect", on=False)


# --- Curtain 3 / Curtain Track 4 ----------------------------------------------

CURTAINS = (
    *charge_entities(CHARGE_STATUS),
    setting_select("motion_mode", curtain_3_base.MOTION_MODES.values(),
                   lambda d, v: d.set_motion_mode(v)),
    setting_switch("touch_and_go", lambda d, v: d.set_touch_and_go(v)),
    binary("overheating", B.HEAT),
    enum("mount_type", curtain_3_base.MOUNT_TYPES.values()),
    CHAIN_LENGTH,
)

CURTAIN_3 = (*CURTAINS, problem("magnet_alarm"))
TRACK_4 = (  # no positioning magnet
    *CURTAINS,
    *dynamic(
        battery("builtin_battery"),
        battery("extended_battery"),
        binary("extended_battery_installed", B.PLUG),
    ),
)

# --- Roller Shade ---------------------------------------------------------------

ROLLER = (
    *charge_entities(CHARGE_STATUS),
    # not stored on the shade: the mode of every move (the app's page switch)
    SelectDesc(key="motor_mode", translation_key="motor_mode", entity_category=CONFIG,
               add="always", options=list(roller_shade.MOTOR_MODES.values()),
               set_fn=_set_roller_mode, cls=RestoredSelect),
    STUCK,
    enum("motor_stop_reason", roller_shade.STOP_REASONS.values(), on=False),
    enum("crash_reason", roller_shade.CRASH_REASONS.values(), on=False),
    *dynamic(enum("roll_direction", roller_shade.DIRECTIONS.values())),
    CHAIN_LENGTH,
    ALLOW_CONNECT,
    ButtonDesc(key="locate", translation_key="locate", add="always",
               press_fn=lambda dev: dev.locate()),
    ButtonDesc(key="toggle", translation_key="toggle", add="always",
               press_fn=lambda dev: dev.toggle()),
)

# --- Blind Tilt -----------------------------------------------------------------

BLIND = (
    *charge_entities(CHARGE_STATUS),
    setting_select("motor_mode", blind_tilt.MOTOR_MODES.values(),
                   lambda d, v: d.set_motor_mode(v)),
    STUCK,
    *dynamic(enum("slat_direction", ("horizontal", "vertical"))),
    CHAIN_LENGTH,
    ALLOW_CONNECT,
)


def _cover(type_: str, model: M, cls, extra: tuple = (), **kw) -> ModelSpec:
    if kw.get("refresh"):
        kw["refresh_uid"] = "_refresh_settings"  # released with this suffix
    return ModelSpec(type_, model, (main(Platform.COVER, cls), *extra), **kw)


SPECS = (
    _cover("curtain", M.CURTAIN, SwitchBotCurtainEntity),
    _cover("curtain_3", M.CURTAIN_3, SwitchBotCurtainEntity, CURTAIN_3,
           refresh=_read_settings, options=(CONF_CURTAIN_SPEED,)),
    _cover("curtain_track_4", M.CURTAIN_TRACK_4, SwitchBotCurtainEntity, TRACK_4,
           refresh=_read_settings, options=(CONF_CURTAIN_SPEED,)),
    _cover("roller_shade", M.ROLLER_SHADE, SwitchBotRollerShadeEntity, ROLLER,
           refresh=_read_settings),
    _cover("blind_tilt", M.BLIND_TILT, SwitchBotBlindTiltEntity, BLIND, refresh=_read_settings),
    # a relay with a door sensor: the panel lists it with the switches
    _cover("garage_door_opener", M.GARAGE_DOOR_OPENER, SwitchbotGarageDoorOpenerEntity,
           (*RELAY_ALARMS,
            setting_number("press_duration", 1, 3, lambda d, v: d.set_press_duration(v))),
           refresh=_read_settings, panel_kind="switch"),
)
