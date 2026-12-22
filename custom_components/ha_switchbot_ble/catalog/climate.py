"""Meters, thermo-hygrometers, hubs, weather station, climate panel, radiator thermostat."""

from __future__ import annotations

from dataclasses import replace
from datetime import time

from homeassistant.components.binary_sensor import BinarySensorDeviceClass as B
from homeassistant.components.number import NumberDeviceClass, NumberMode
from homeassistant.components.sensor import SensorDeviceClass as S
from homeassistant.const import (
    PERCENTAGE,
    Platform,
    UnitOfRatio,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.util import dt as dt_util

from ..climate import SwitchBotClimateEntity
from ..const import CONF_HUB_REMOTES
from ..entity import ButtonDesc, NumberDesc, RemoteDesc, SensorDesc, TimeDesc
from ..sbble import Model as M
from ..sbble.devices.climate.climate_panel import ClimatePanel
from ..sbble.devices.climate.radiator_thermostat import (
    CALIBRATION_RANGE,
    DEFAULT_TEMP_RANGE,
    FAST_HEAT_RANGE,
    MODE_TEMP_RANGE,
    RESPONSE_TIME_RANGE,
)
from ..sbble.devices.hubs.hub2 import LIGHT_OPTIONS, PANEL_BRIGHTNESS_RANGE, SCREEN_SOURCES
from ..sbble.devices.hubs.hub3 import (
    AUTO_DIM_TIMES,
    BRIGHTNESS_RANGE as HUB3_BRIGHTNESS_RANGE,
    LANGUAGES as HUB3_LANGUAGES,
    SENSITIVITIES as HUB3_SENSITIVITIES,
    STANDBY_TIMES,
    STANDBY_VIEWS,
    Hub3,
)
from ..sbble.devices.hubs.hub_base import (
    HUMIDITY_UNITS,
    STATUS_LIGHT_MODES,
    TEMPERATURE_UNITS,
    HubCommands,
    SensorHub,
)
from ..sbble.devices.sensors.meter_pro_base import (
    DATE_FORMATS,
    MAX_TIME_OFFSET,
    UPDATE_INTERVALS,
    MeterProBase,
)
from ..sbble.devices.sensors.meter_pro_co2 import (
    LEVEL_RANGE as CO2_LEVEL_RANGE,
    MAINS_INTERVAL_RANGE,
)
from ..sbble.devices.sensors.motion_sensor import DETECTION_DISTANCES
from ..sbble.devices.sensors.thermo_hygrometer_base import ALARM_VOLUME_OPTIONS, ALERT_STATES
from .base import (
    CONFIG,
    ModelSpec,
    binary,
    diag,
    duration,
    dynamic,
    enum,
    main,
    problem,
    setting_number,
    setting_select,
    setting_switch,
)
from .common import COMMON_SENSORS

# --- alarms of the meters, hubs and the Climate Panel (from advertisements) ---------

ALERTS = (
    enum("temperature_alert", ALERT_STATES.values(), cat=None),
    enum("humidity_alert", ALERT_STATES.values(), cat=None),
)
# a passive scan can lack the data they are in: created with the first value
METER_ALERTS = dynamic(*ALERTS)
CO2_ALERTS = dynamic(
    problem("co2_alarm", cat=None),
    diag("co2_level", on=False),  # 0-3, the scale is not known
)

# --- Meter Pro (CO2): clock and settings --------------------------------------------


async def _sync_clock(device: MeterProBase) -> None:
    now = dt_util.now()
    offset = int(now.utcoffset().total_seconds()) if now.utcoffset() else 0
    await device.set_datetime(
        timestamp=int(now.timestamp()),
        utc_offset_hours=offset // 3600,
        utc_offset_minutes=abs(offset % 3600) // 60,
    )


SYNC_CLOCK = ButtonDesc(key="sync_datetime", translation_key="sync_datetime", uid="_sync_datetime",
                        entity_category=CONFIG, add="always", press_fn=_sync_clock)


async def _read_settings(device: MeterProBase | ClimatePanel | SensorHub | Hub3,
                         _first: bool) -> None:
    await device.read_settings()


_OFF = {"entity_registry_enabled_default": False}
_INTERVALS = tuple(str(s) for s in UPDATE_INTERVALS)

ALARM_VOLUME = setting_select("alarm_volume", ALARM_VOLUME_OPTIONS,
                              lambda d, v: d.set_alarm_volume(v), **_OFF)

# All off by default: reading them every 6 h costs battery, and only an enabled
# one makes the integration do it. From the app 10.12, not tried on a unit but for
# the clock (README: beta).
METER_PRO_SETTINGS = (
    setting_number(
        "display_time_offset", -(MAX_TIME_OFFSET // 60), MAX_TIME_OFFSET // 60,
        lambda d, v: d.set_time_offset(round(v) * 60), unit=UnitOfTime.MINUTES,
        uid="_display_time_offset", entity_registry_enabled_default=False,
        value_fn=lambda _d, v: None if v is None else round(v / 60),  # stored in seconds
    ),
    setting_select("time_format", ("12h", "24h"),
                   lambda d, v: d.set_time_display_format(v == "12h"),
                   uid="_time_format", entity_registry_enabled_default=False),
    setting_select("date_format", DATE_FORMATS.values(), lambda d, v: d.set_date_format(v),
                   **_OFF),
    setting_select("update_interval", _INTERVALS, lambda d, v: d.set_update_interval(v), **_OFF),
    setting_switch("button_changes_unit", lambda d, v: d.set_button_changes_unit(v), **_OFF),
    setting_switch("battery_icon", lambda d, v: d.set_battery_icon(v), **_OFF),
    ALARM_VOLUME,
)


def _co2_limit(edge: str) -> NumberDesc:
    return setting_number(f"co2_{edge}_limit", *CO2_LEVEL_RANGE,
                          lambda d, v: d.set_co2_limits(**{edge: int(v)}), step=100,
                          unit=UnitOfRatio.PARTS_PER_MILLION, device_class=NumberDeviceClass.CO2,
                          **_OFF)


CO2_SETTINGS = (
    _co2_limit("good"),
    _co2_limit("moderate"),
    setting_select("co2_interval_battery", _INTERVALS,
                   lambda d, v: d.set_co2_interval_battery(v), **_OFF),
    setting_number("co2_interval_mains", *MAINS_INTERVAL_RANGE,
                   lambda d, v: d.set_co2_interval_mains(int(v)), **_OFF),
    setting_switch("button_changes_source", lambda d, v: d.set_button_changes_source(v), **_OFF),
)

# --- Climate Panel (docs/climate-panel.md) ------------------------------------------
# Needs the key; off by default for the same reasons as the Meter Pro's.

CLIMATE_PANEL = (
    *METER_ALERTS,
    setting_select("detection_distance", DETECTION_DISTANCES.values(),
                   lambda d, v: d.set_detection_distance(v), **_OFF),
    setting_switch("sound_enabled", lambda d, v: d.set_sound(v), **_OFF),
    setting_switch("backlight", lambda d, v: d.set_backlight(v), **_OFF),
    ALARM_VOLUME,
)

# --- hubs (docs/hubs.md) ------------------------------------------------------------
# From the SwitchBot app 10.12; no hub was tested, the writes are beta (README).


def _unless_sensor_fault(key: str):
    """The common reading, unknown while the hub flags its sensor (cable missing / error)."""
    return replace(COMMON_SENSORS[key],
                   value_fn=lambda d, v: None if d.data.get("climate_sensor_fault") else v)


async def _sync_hub_clock(device: HubCommands) -> None:
    now = dt_util.now()
    offset = now.utcoffset()
    await device.sync_clock(int(now.timestamp()), int(offset.total_seconds()) if offset else 0)


def _hub_dnd(edge: str) -> TimeDesc:
    """Start / end of do-not-disturb; the hub keeps them in its local time."""
    return TimeDesc(key=f"dnd_{edge}", translation_key=f"dnd_{edge}", entity_category=CONFIG,
                    add="dynamic",
                    value_fn=lambda _d, v: time.fromisoformat(v) if v else None,
                    set_fn=lambda d, v: d.set_dnd(**{edge: v.strftime("%H:%M")}))


def _alarm_limit(key: str, device_class: S, unit: str) -> SensorDesc:
    return diag(key, device_class=device_class, native_unit_of_measurement=unit)


HUB_CLIMATE = (
    _unless_sensor_fault("temperature"),
    _unless_sensor_fault("humidity"),
    problem("climate_sensor_fault"),
    *ALERTS,
)

# what every hub sets (HubCommands); calibration is in the panel, as for the meters
HUB_COMMON = (
    setting_select("temperature_unit", TEMPERATURE_UNITS.values(),
                   lambda d, v: d.set_units(temperature=v)),
    setting_switch("dnd_enabled", lambda d, v: d.set_dnd(enabled=v)),
    _hub_dnd("start"),
    _hub_dnd("end"),
)

# Hub 2 and Hub Mini Matter (SensorHub)
SENSOR_HUB = (
    *HUB_CLIMATE,
    *HUB_COMMON,
    replace(SYNC_CLOCK, press_fn=_sync_hub_clock),
    setting_select("status_light", STATUS_LIGHT_MODES.values(),
                   lambda d, v: d.set_status_light(v)),
    ButtonDesc(key="mute_alarm", translation_key="mute_alarm", add="always",
               press_fn=lambda d: d.silence_alarm()),
    *dynamic(
        problem("alarm_active", cat=None),
        # alert settings: read only until the open questions are settled on a hub
        binary("temperature_alarm_enabled"),
        binary("humidity_alarm_enabled"),
        _alarm_limit("temperature_alarm_high", S.TEMPERATURE, UnitOfTemperature.CELSIUS),
        _alarm_limit("temperature_alarm_low", S.TEMPERATURE, UnitOfTemperature.CELSIUS),
        _alarm_limit("humidity_alarm_high", S.HUMIDITY, PERCENTAGE),
        _alarm_limit("humidity_alarm_low", S.HUMIDITY, PERCENTAGE),
        diag("alarm_signal", on=False),
    ),
)

HUB2 = (
    *SENSOR_HUB,
    *(setting_switch(key, (lambda k: lambda d, v: d.set_light_option(k, v))(key))
      for key in LIGHT_OPTIONS),
    setting_number("panel_brightness", *PANEL_BRIGHTNESS_RANGE,
                   lambda d, v: d.set_panel_brightness(int(v)), unit=PERCENTAGE,
                   device_class=None, mode=NumberMode.SLIDER,
                   available_fn=lambda data: data.get("auto_brightness") is False),
    setting_select("screen_source", SCREEN_SOURCES, lambda d, v: d.set_screen_source(v)),
    setting_switch("rounded_values", lambda d, v: d.set_rounded_values(v)),
    # remotes the app stored on the hub, once read from the account (reconfigure)
    RemoteDesc(key="stored_remotes", translation_key="stored_remotes",
               add=lambda c: bool(c.config_entry.data.get(CONF_HUB_REMOTES))),
)


def _hub3_brightness(key: str) -> NumberDesc:
    return setting_number(key, *HUB3_BRIGHTNESS_RANGE, lambda d, v: d.set_brightness(key, int(v)),
                          unit=PERCENTAGE, device_class=None, mode=NumberMode.SLIDER)


HUB3 = (
    *HUB_CLIMATE,
    *HUB_COMMON,
    setting_select("humidity_unit", HUMIDITY_UNITS.values(),
                   lambda d, v: d.set_units(humidity=v)),
    setting_select("language", HUB3_LANGUAGES.values(), lambda d, v: d.set_language(v)),
    setting_switch("auto_brightness", lambda d, v: d.set_auto_brightness(v)),
    _hub3_brightness("screen_brightness"),
    _hub3_brightness("button_brightness"),
    setting_switch("beep_enabled", lambda d, v: d.set_key_sound(v),
                   translation_key="sound_enabled"),
    setting_switch("standby_screen", lambda d, v: d.set_standby(enabled=v)),
    setting_select("standby_view", STANDBY_VIEWS.values(), lambda d, v: d.set_standby(view=v)),
    setting_select("standby_time", STANDBY_TIMES.values(), lambda d, v: d.set_standby_time(v)),
    setting_switch("approach_wake", lambda d, v: d.set_approach_wake(v)),
    setting_select("detection_sensitivity", HUB3_SENSITIVITIES.values(),
                   lambda d, v: d.set_detection_sensitivity(v)),
    setting_select("auto_dim", AUTO_DIM_TIMES.values(), lambda d, v: d.set_auto_dim(v)),
    setting_switch("dim_in_dark", lambda d, v: d.set_dim_in_dark(v)),
    setting_select("time_format", ("12h", "24h"), lambda d, v: d.set_time_format(v == "12h")),
)

# --- Smart Radiator Thermostat (docs/radiator-thermostat.md) -----------------------


def _temperature(key: str, lo: float, hi: float, set_fn, **kw) -> NumberDesc:
    return setting_number(key, lo, hi, set_fn, unit=UnitOfTemperature.CELSIUS,
                          device_class=NumberDeviceClass.TEMPERATURE, **kw)


TRV = (
    main(Platform.CLIMATE, SwitchBotClimateEntity),
    *(
        setting_switch(key, (lambda k: lambda d, v: d.set_basic_function(k, v))(key))
        for key in ("child_lock", "window_detection", "anti_frost", "descaling")
    ),
    *(
        _temperature(key, lo, hi, (lambda k: lambda d, v: d.set_mode_temperature(k, float(v)))(key),
                     step=0.5)
        for key, (lo, hi) in (("comfort_target_temp", MODE_TEMP_RANGE["comfort"]),
                              ("economic_target_temp", MODE_TEMP_RANGE["eco"]),
                              ("manual_target_temp", DEFAULT_TEMP_RANGE))
    ),
    _temperature("temperature_calibration", *CALIBRATION_RANGE,
                 lambda d, v: d.set_temperature_calibration(int(v)), mode=NumberMode.SLIDER),
    setting_number("fast_heat_time", *FAST_HEAT_RANGE, lambda d, v: d.set_fast_heat_time(int(v)),
                   unit=UnitOfTime.MINUTES),
    setting_number("response_time", *RESPONSE_TIME_RANGE,
                   lambda d, v: d.set_response_time(int(v)), unit=UnitOfTime.MINUTES,
                   mode=NumberMode.SLIDER),
    *dynamic(
        binary("door_open", B.WINDOW, tk="window_open", cat=None),
        binary("valve_open", B.OPENING, cat=None),
        problem("fault"),
        problem("restarted"),
        binary("mcu_updating", B.UPDATE, on=False),
        duration("fast_heat_remaining", UnitOfTime.MINUTES),
        diag("mcu_version", on=False),
    ),
)


async def read_extra_settings(device, _first: bool) -> None:
    await device.get_extra_settings()


SPECS = (
    # connected to only for the calibration in the panel (and the clock)
    ModelSpec("meter", M.METER, METER_ALERTS, passive=True),
    ModelSpec("meter_plus", M.METER_PLUS, METER_ALERTS, passive=True),
    ModelSpec("indoor_outdoor_thermo_hygrometer", M.INDOOR_OUTDOOR_THERMO_HYGROMETER,
              (*METER_ALERTS, *dynamic(binary("battery_low", B.BATTERY, tk=None))), passive=True,
              key_optional=True),
    ModelSpec("meter_pro", M.METER_PRO, (SYNC_CLOCK, *METER_ALERTS, *METER_PRO_SETTINGS),
              passive=True, refresh=_read_settings),
    ModelSpec("meter_pro_co2", M.METER_PRO_CO2,
              (SYNC_CLOCK, *METER_ALERTS, *CO2_ALERTS, *METER_PRO_SETTINGS, *CO2_SETTINGS),
              passive=True, refresh=_read_settings),
    ModelSpec("hub2", M.HUB2, HUB2, refresh=_read_settings),
    ModelSpec("hub3", M.HUB3, HUB3, passive=True, refresh=_read_settings),
    ModelSpec("hubmini_matter", M.HUBMINI_MATTER, SENSOR_HUB, passive=True, refresh=_read_settings),
    ModelSpec("weather_station", M.WEATHER_STATION, METER_ALERTS, connectable=False, passive=True),
    ModelSpec("climate_panel", M.CLIMATE_PANEL, CLIMATE_PANEL, passive=True,
              refresh=_read_settings, key_optional=True),
    ModelSpec("smart_thermostat_radiator", M.SMART_THERMOSTAT_RADIATOR, TRV,
              refresh=read_extra_settings, refresh_delay=90),
)
# hubs that send keys of the infrared remotes stored on them
STORED_REMOTE_TYPES = frozenset(
    s.type for s in SPECS if any(isinstance(item, RemoteDesc) for item in s.entities))
