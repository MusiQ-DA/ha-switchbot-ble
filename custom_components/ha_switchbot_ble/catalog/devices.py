"""Bot, plugs and relays (docs/plugs-relays.md); lights: lights.py."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass as B
from homeassistant.components.number import NumberDeviceClass
from homeassistant.components.sensor import SensorDeviceClass as S, SensorStateClass
from homeassistant.components.switch import SwitchDeviceClass
from homeassistant.const import Platform, UnitOfEnergy, UnitOfPower, UnitOfTime

from ..button import BotPressButton
from ..cover import RelayRollerEntity
from ..entity import ButtonDesc, SwitchDesc
from ..sbble import Model as M
from ..sbble.devices.buttons.bot import Bot
from ..sbble.devices.plugs.relay_base import (
    POWER_ON_STATES,
    RELAY_MODES,
    RELAY_POWER_ON_STATES,
    power_on_options,
)
from ..sbble.devices.plugs.relay_switch_2pm import OBSTACLE_ACTIONS, WALL_SWITCH_TYPES
from ..switch import BotModeSwitch, BotSwitch, ChannelSwitch
from .base import (
    DIAG,
    RELAY_ALARMS,
    ModelSpec,
    binary,
    diag,
    dynamic,
    main,
    problem,
    sensor,
    setting_number,
    setting_select,
    setting_switch,
)
from .common import COMMON_SENSORS


async def _read_bot_settings(device: Bot, _first: bool) -> None:
    await device.update()


async def _read_settings(device: Any, _first: bool) -> None:
    await device.read_settings()


BOT = main(Platform.SWITCH, BotSwitch)

# --- metering -----------------------------------------------------------------

# the advertisement has the live power, only the energy and the rest wait for this
METER_INTERVAL = timedelta(minutes=5)
# all metering waits for a read
POWER_INTERVAL = timedelta(minutes=2)

_ENERGY = {"device_class": S.ENERGY, "native_unit_of_measurement": UnitOfEnergy.KILO_WATT_HOUR}

METER = dynamic(  # details of the day, off by default
    sensor("energy_yesterday", cat=DIAG, on=False, **_ENERGY),
    sensor("time_on", cat=DIAG, on=False, device_class=S.DURATION,
           native_unit_of_measurement=UnitOfTime.MINUTES),
)
GENERATION = dynamic(
    sensor("power_generated", device_class=S.POWER, native_unit_of_measurement=UnitOfPower.WATT,
           state_class=SensorStateClass.MEASUREMENT),
    sensor("energy_generated", state_class=SensorStateClass.TOTAL_INCREASING, **_ENERGY),
)

# --- settings -------------------------------------------------------------------

LED = setting_switch("led_enabled", lambda d, v: d.set_led(v))
PLUG_SETTINGS = (
    LED,
    setting_select("power_on_state", POWER_ON_STATES.values(),
                   lambda d, v: d.set_power_on_state(v)),
)
RELAY_SETTINGS = (  # per channel on the 2PM
    setting_select("relay_mode", RELAY_MODES.values(), lambda d, v, *ch: d.set_relay_mode(v, *ch)),
    setting_number("auto_off", 0, 60, lambda d, v, *ch: d.set_auto_off(v, *ch),
                   available_fn=lambda data: data.get("relay_mode") == "momentary"),
    setting_select("power_on_state", RELAY_POWER_ON_STATES.values(),
                   lambda d, v, *ch: d.set_power_on_state(v, *ch),
                   options_fn=lambda _d, data: power_on_options(data)),
)


def _obstacle_on(data: dict[str, Any]) -> bool:
    return bool(data.get("obstacle_detection"))


# reported in roller mode only, by the device as a whole
ROLLER = tuple(replace(item, per_channel=False) for item in (
    problem("stuck", cat=None),
    setting_switch("obstacle_detection", lambda d, v: d.set_obstacle_detection(v)),
    setting_select("obstacle_action", OBSTACLE_ACTIONS.values(),
                   lambda d, v: d.set_obstacle_action(v), available_fn=_obstacle_on),
    setting_number("obstacle_power", 31, 2400, lambda d, v: d.set_obstacle_power(v),
                   unit=UnitOfPower.WATT, device_class=NumberDeviceClass.POWER,
                   available_fn=_obstacle_on),
    setting_select("wall_switch_type", WALL_SWITCH_TYPES.values(),
                   lambda d, v: d.set_wall_switch_type(v)),
))


def _two_channels(coordinator) -> bool:
    return coordinator.channels != (None,)


def _roller(coordinator) -> bool:
    return not _two_channels(coordinator)


SPECS = (
    ModelSpec(
        "bot",
        M.BOT,
        (
            main(Platform.SWITCH, BotModeSwitch),
            ButtonDesc(key="press", translation_key="press", add="always", cls=BotPressButton,
                       press_fn=lambda d: d.press()),
            setting_select("operating_mode", ("press", "switch"),
                           lambda d, v: d.set_operating_mode(v),
                           data_key="switchMode", value_fn=lambda _d, v: "switch" if v else "press"),
            setting_number("hold_duration", 0, 60, lambda d, v: d.set_hold_duration(v)),
            setting_switch("reverse_direction", lambda d, v: d.set_reverse_direction(v)),
            *dynamic(diag("motor_strength", on=False)),
        ),
        refresh=_read_bot_settings,
    ),
    ModelSpec("relay_switch_1", M.RELAY_SWITCH_1, (BOT, *RELAY_ALARMS, *RELAY_SETTINGS),
              refresh=_read_settings),
    ModelSpec("relay_switch_1pm", M.RELAY_SWITCH_1PM,
              (BOT, *RELAY_ALARMS, *METER, *RELAY_SETTINGS),
              refresh=_read_settings, poll_interval=METER_INTERVAL),
    *(
        ModelSpec(type_, model,
                  (BOT, problem("overload"), LED, *METER,
                   *dynamic(*(COMMON_SENSORS[key] for key in ("energy", "voltage", "current")))),
                  refresh=_read_settings, poll_interval=METER_INTERVAL, panel_kind="plug")
        for type_, model in (("plug_mini_us", M.PLUG_MINI_US), ("plug_mini_jp", M.PLUG_MINI_JP))
    ),
    *(
        ModelSpec(type_, model, (BOT, *RELAY_ALARMS, *METER, *extra, *PLUG_SETTINGS),
                  refresh=_read_settings, poll_interval=interval, panel_kind="plug")
        for type_, model, extra, interval in (
            ("plug_mini_eu", M.PLUG_MINI_EU, (), METER_INTERVAL),
            ("plug_mini_it", M.PLUG_MINI_IT, (), METER_INTERVAL),
            ("outdoor_plug_eu", M.OUTDOOR_PLUG_EU, GENERATION, POWER_INTERVAL),
        )
    ),
    ModelSpec(
        "relay_switch_2pm",
        M.RELAY_SWITCH_2PM,
        (
            SwitchDesc(key="channel", name=None, uid="-{channel}", add=_two_channels,
                       device_class=SwitchDeviceClass.SWITCH, cls=ChannelSwitch),
            main(Platform.COVER, RelayRollerEntity, when=_roller),
            problem("overload"),
            binary("overheating", B.HEAT, add="always", per_channel=False),
            *METER,
            *RELAY_SETTINGS,
            *ROLLER,
        ),
        channels=2,
        one_unit=lambda d: d.roller_mode,
        refresh=_read_settings,
        poll_interval=POWER_INTERVAL,
        panel_kind="switch",
    ),
)
