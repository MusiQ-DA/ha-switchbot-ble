"""Air purifiers, circulator fans, humidifiers.

Settings from the SwitchBot app 10.10: docs/air-purifier.md, circulator-fans.md,
evaporative-humidifier.md. Never send 570f4c0c to a purifier (MCU firmware update).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from homeassistant.components.binary_sensor import BinarySensorDeviceClass as B
from homeassistant.components.number import NumberDeviceClass, NumberMode
from homeassistant.components.sensor import SensorStateClass
from homeassistant.components.switch import SwitchDeviceClass
from homeassistant.const import DEGREE, PERCENTAGE, Platform, UnitOfTime
from homeassistant.util import dt as dt_util

from ..entity import ButtonDesc, NumberDesc, SelectDesc, SwitchDesc, TimeDesc
from ..fan import (
    SwitchBotAirPurifierEntity,
    SwitchBotFanEntity,
    SwitchBotStandingFanEntity,
)
from ..humidifier import SwitchBotEvaporativeHumidifier, SwitchBotHumidifier
from ..light import (
    SwitchbotAirPurifierLightEntity,
    SwitchbotCirculatorFanProLightEntity,
)
from ..number import AssumedNumber
from ..sbble import Model as M
from ..sbble.devices.air.air_purifier_base import INDICATOR_MODES, OFF_TIMER_MAX_MINUTES
from ..sbble.devices.air.evaporative_humidifier import (
    INDICATOR_LIGHTS,
    PROTECTION_THRESHOLD_RANGE,
)
from ..sbble.devices.air.fan_base import NightLightState
from ..sbble.devices.air.humidifier import (
    AUTO_TARGET_RANGE,
    OFF_TIMER_MAX_MINUTES as HUMIDIFIER_TIMER_MAX_MINUTES,
    Humidifier,
)
from ..time import local_to_utc_hhmm, utc_hhmm_to_local
from .base import (
    CONFIG,
    ModelSpec,
    always,
    binary,
    charging,
    diag,
    duration,
    dynamic,
    main,
    models,
    problem,
    setting_number,
    setting_select,
    setting_switch,
)
from .climate import read_extra_settings
from .common import COMMON_SENSORS


def _toggle(key: str, is_on, on, off, **kw) -> SwitchDesc:
    """A switch the built-in integration already had (state from the device object)."""
    return SwitchDesc(key=key, translation_key=key, device_class=SwitchDeviceClass.SWITCH,
                      add="always", value_fn=lambda d, _: is_on(d),
                      set_fn=lambda d, v: on(d) if v else off(d), **kw)


def _set(method: str, *args, **kwargs):
    """``set_fn`` calling ``device.<method>(*args, value)``."""
    return lambda d, v: getattr(d, method)(*args, v, **kwargs)


# the same setting on several models: one entity description, one name
CHILD_LOCK_SETTING = setting_switch("child_lock", _set("set_child_lock"))
KEY_TONE = setting_switch("beep_enabled", _set("set_beep"), translation_key="sound_enabled")

# --- air purifiers ----------------------------------------------------------------

CHILD_LOCK = _toggle("child_lock", lambda d: d.is_child_lock_on(),
                     lambda d: d.open_child_lock(), lambda d: d.close_child_lock())

RESET_FILTER_USAGE = ButtonDesc(
    key="reset_filter_usage", translation_key="reset_filter_usage", uid="_reset_filter_usage",
    entity_category=CONFIG, add="always", press_fn=lambda d: d.reset_filter_usage())

PURIFIER = (
    main(Platform.FAN, SwitchBotAirPurifierEntity),
    main(Platform.LIGHT, SwitchbotAirPurifierLightEntity),
    CHILD_LOCK,
    RESET_FILTER_USAGE,
    KEY_TONE,
    setting_select("indicator_mode", INDICATOR_MODES.values(), _set("set_indicator_mode")),
    setting_number("off_timer", 0, OFF_TIMER_MAX_MINUTES, lambda d, v: d.set_off_timer(int(v)),
                   unit=UnitOfTime.MINUTES, entity_category=None),
    *dynamic(
        binary("filter_door_open", B.DOOR, cat=None),
        problem("voc_sensor_fault"),
        problem("pm25_sensor_fault"),
        problem("fan_fault"),
        binary("dnd_active", on=False),
    ),
)
TABLE = _toggle("wireless_charging", lambda d: d.is_wireless_charging_on(),
                lambda d: d.open_wireless_charging(), lambda d: d.close_wireless_charging())
PM25 = always(COMMON_SENSORS["pm25"])  # US models

# --- fans -------------------------------------------------------------------------

NIGHT_LIGHT_TO_STATE = {"off": NightLightState.OFF, "soft": NightLightState.LEVEL_2,
                        "bright": NightLightState.LEVEL_1}
# the advertisement reports "off" as 0 (the OFF command byte is 3)
NIGHT_LIGHT_FROM_STATE = {0: "off"} | {s.value: o for o, s in NIGHT_LIGHT_TO_STATE.items()}

NIGHT_LIGHT = SelectDesc(
    key="night_light", translation_key="night_light", uid="_night_light",
    entity_category=CONFIG, add="always", options=["off", "soft", "bright"],
    value_fn=lambda d, _: NIGHT_LIGHT_FROM_STATE.get(d.get_night_light_state()),
    set_fn=lambda d, v: d.set_night_light(NIGHT_LIGHT_TO_STATE[v]),
)
FAN_CHARGING = dynamic(charging(uid="-charging"))  # released as "charging"


def _oscillation(axis: str) -> SwitchDesc:
    return _toggle(f"{axis}_oscillation", lambda d: getattr(d, f"get_{axis}_oscillating_state")(),
                   lambda d: getattr(d, f"set_{axis}_oscillation")(True),
                   lambda d: getattr(d, f"set_{axis}_oscillation")(False),
                   uid=f"-{axis}-oscillation")


def _oscillation_angle(axis: str) -> NumberDesc:
    """The fan does not report the angle: the last set value is kept."""
    return NumberDesc(key=f"{axis}_oscillation_angle", translation_key=f"{axis}_oscillation_angle",
                      uid="_{key}", entity_category=CONFIG, add="always", assumed=True,
                      native_min_value=30, native_max_value=90, native_step=30, cls=AssumedNumber,
                      set_fn=lambda d, v: getattr(d, f"set_{axis}_oscillation_angle")(int(v)))

STANDING_FAN = (
    main(Platform.FAN, SwitchBotStandingFanEntity),
    NIGHT_LIGHT,
    *FAN_CHARGING,
    *(_oscillation(axis) for axis in ("horizontal", "vertical")),
    *(_oscillation_angle(axis) for axis in ("horizontal", "vertical")),
    CHILD_LOCK_SETTING,
    setting_switch("display", _set("set_display")),
    setting_switch("sound", _set("set_sound"), translation_key="sound_enabled"),
    setting_switch("auto_recenter", _set("set_auto_recenter")),
)

FAN_PRO = (
    main(Platform.FAN, SwitchBotFanEntity),
    main(Platform.LIGHT, SwitchbotCirculatorFanProLightEntity),
    *FAN_CHARGING,
    _toggle("vertical_oscillation", lambda d: d.get_vertical_oscillating_state(),
            lambda d: d.set_vertical_oscillation(True), lambda d: d.set_vertical_oscillation(False)),
    CHILD_LOCK_SETTING,
    KEY_TONE,
    setting_switch("indicator_light", _set("set_indicator_light"), translation_key="led_enabled"),
    setting_switch("horizontal_recenter", lambda d, v: d.set_power_off_recenter(horizontal=v)),
    setting_switch("vertical_recenter", lambda d, v: d.set_power_off_recenter(vertical=v)),
    *dynamic(*(
        diag(f"{axis}_swing_angle", native_unit_of_measurement=DEGREE,
             state_class=SensorStateClass.MEASUREMENT)
        for axis in ("horizontal", "vertical")
    )),
)

# --- evaporative humidifier ----------------------------------------------------------


def _dnd(edge: str) -> TimeDesc:
    """Start / end of the do-not-disturb window; the device keeps it in UTC."""
    return TimeDesc(key=f"dnd_{edge}", translation_key=f"dnd_{edge}", data_key=f"dnd_{edge}_utc",
                    entity_category=CONFIG, add="dynamic",
                    value_fn=lambda _d, v: utc_hhmm_to_local(v),
                    set_fn=lambda d, v: d.set_dnd(**{f"{edge}_utc": local_to_utc_hhmm(v)}))


EVAPORATIVE_HUMIDIFIER = (
    main(Platform.HUMIDIFIER, SwitchBotEvaporativeHumidifier),
    CHILD_LOCK_SETTING,
    setting_switch("over_humidify_protection",
                   lambda d, v: d.set_over_humidify_protection(enabled=v)),
    setting_switch("prompt_sound", _set("set_prompt_sound"), translation_key="sound_enabled"),
    setting_switch("alarm_sound", _set("set_alarm_sound")),
    setting_switch("dnd_enabled", lambda d, v: d.set_dnd(enabled=v)),
    setting_number("over_humidify_threshold", *PROTECTION_THRESHOLD_RANGE,
                   lambda d, v: d.set_over_humidify_protection(threshold=int(v)),
                   unit=PERCENTAGE, device_class=NumberDeviceClass.HUMIDITY,
                   mode=NumberMode.SLIDER),
    _dnd("start"),
    _dnd("end"),
    # from the SwitchBot app 10.12, not tried on a unit (README: beta)
    setting_switch("auto_dry", _set("set_auto_dry")),
    setting_select("indicator_light", INDICATOR_LIGHTS.values(),
                   lambda d, v: d.set_indicator(light=v)),
    setting_switch("indicator_in_sleep", lambda d, v: d.set_indicator(in_sleep=v)),
    RESET_FILTER_USAGE,
    *dynamic(
        problem("tank_removed", cat=None),
        problem("tilted_alert", cat=None),
        problem("filter_missing", cat=None),
        binary("meter_online", B.CONNECTIVITY),
        binary("is_meter_binded", on=False),
        binary("dnd_active", on=False),
        binary("delay_active", on=False),
        duration("filter_hours_since_clean", UnitOfTime.HOURS),
        duration("filter_hours_since_replace", UnitOfTime.HOURS),
        duration("drying_remaining", UnitOfTime.SECONDS, on=False),
        duration("delay_remaining", UnitOfTime.SECONDS, on=False),
    ),
)

# --- humidifier (docs/humidifier.md) --------------------------------------------------
# From the SwitchBot app 10.12, not tried on a unit (README: beta).


async def _read_humidifier(device: Humidifier, _first: bool) -> None:
    await device.update()


async def _set_humidifier_timer(device: Humidifier, minutes: float) -> None:
    offset = dt_util.now().utcoffset()
    await device.set_off_timer(int(minutes), int(offset.total_seconds()) if offset else 0)


HUMIDIFIER = (
    main(Platform.HUMIDIFIER, SwitchBotHumidifier),
    setting_switch("light", _set("set_light")),
    setting_switch("sound", _set("set_sound"), translation_key="sound_enabled"),
    setting_number("auto_target", *AUTO_TARGET_RANGE, lambda d, v: d.set_auto_target(int(v)),
                   unit=PERCENTAGE, device_class=NumberDeviceClass.HUMIDITY,
                   mode=NumberMode.SLIDER),
    setting_number("off_timer", 0, HUMIDIFIER_TIMER_MAX_MINUTES, _set_humidifier_timer,
                   unit=UnitOfTime.MINUTES, entity_category=None),
    *dynamic(
        problem("tank_empty", cat=None),
        binary("child_lock"),  # the app does not write it either
        COMMON_SENSORS["humidity"],
        # off by default: the formula is not proven
        replace(COMMON_SENSORS["temperature"], entity_registry_enabled_default=False),
    ),
)

SETTINGS = {"refresh": read_extra_settings, "refresh_delay": 90}

SPECS = (
    *models(
        ModelSpec("air_purifier_jp", M.AIR_PURIFIER_JP, entities=PURIFIER),
        ModelSpec("air_purifier_us", M.AIR_PURIFIER_US, entities=(*PURIFIER, *PM25)),
        ModelSpec("air_purifier_table_jp", M.AIR_PURIFIER_TABLE_JP, entities=(*PURIFIER, TABLE)),
        ModelSpec("air_purifier_table_us", M.AIR_PURIFIER_TABLE_US,
                  entities=(*PURIFIER, TABLE, *PM25)),
        **SETTINGS,
    ),
    ModelSpec("circulator_fan", M.CIRCULATOR_FAN,
              (main(Platform.FAN, SwitchBotFanEntity), NIGHT_LIGHT, *FAN_CHARGING)),
    ModelSpec("standing_fan", M.STANDING_FAN, STANDING_FAN),
    ModelSpec("circulator_fan_pro", M.CIRCULATOR_FAN_PRO, FAN_PRO, **SETTINGS),
    ModelSpec("evaporative_humidifier", M.EVAPORATIVE_HUMIDIFIER, EVAPORATIVE_HUMIDIFIER,
              **SETTINGS),
    ModelSpec("humidifier", M.HUMIDIFIER, HUMIDIFIER, refresh=_read_humidifier,
              poll_interval=timedelta(minutes=5), panel_kind="appliance"),
)
