"""Lights: Color Bulb, Ceiling Light (Pro) and the light strips.

Color Bulb follows docs/color-bulb.md: effects from the presets stored on the bulb,
power loss, sleep timer with fade and the usage counters, read with the settings.

RGBICWW Ceiling Light: a main (white) light and a colour ring entity.
Ceiling Light / Pro follow docs/ceiling-lights.md: night light switch, the
built-in scenes as effects, key sound; the sleep timer and the power-loss
behaviour are not on the app's ceiling pages (?) and start disabled.

Strip settings follow the app 10.12 (docs/light-strips.md sections 2-4,
docs/candle-warmer-lamp.md); they are read after startup, every 6 h and with
the "Refresh settings" button (``read_settings``), not on advertisements.
Nothing here was tested on a device: values marked (?) in the docs stay so.
"""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberMode
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.components.switch import SwitchDeviceClass
from homeassistant.const import PERCENTAGE, Platform, UnitOfEnergy, UnitOfTime

from ..button import refresh_button
from ..entity import Main, SelectDesc, SensorDesc, SwitchDesc
from ..light import (
    SwitchbotBulbLightEntity,
    SwitchbotCeilingMainLightEntity,
    SwitchbotCeilingRingEntity,
    SwitchbotLightEntity,
)
from ..sbble import Model as M
from ..sbble.devices.lights.ceiling_light_base import (
    POWER_ON_STATES as CEILING_POWER_ON_STATES,
    TIMER_MAX_MINUTES as CEILING_TIMER_MAX_MINUTES,
    CeilingLightBase,
)
from ..sbble.devices.lights.color_bulb import ColorBulb
from ..sbble.devices.lights.light_base import POWER_ON_STATES, TIMER_FADES, TIMER_MAX_MINUTES
from ..sbble.devices.lights.rgbic_base import MUSIC_STYLES
from ..sbble.devices.lights.strip_base import LightStripBase, StripLightColorMode
from ..select import RestoredSelect
from .base import (
    CONFIG,
    ModelSpec,
    binary,
    diag,
    main,
    setting_number,
    setting_select,
    setting_switch,
)

LIGHT = main(Platform.LIGHT, SwitchbotLightEntity)
BULB_LIGHT = main(Platform.LIGHT, SwitchbotBulbLightEntity)


async def _read_settings(device: LightStripBase | CeilingLightBase | ColorBulb,
                         _first: bool) -> None:
    await device.read_settings()


def _percent(byte: int | None) -> int | None:
    """Effect speed byte -> %, as the app shows it."""
    return None if byte is None else round(byte / 2.55)


# --- every strip and the Candle ---------------------------------------------------

BASE = (
    setting_select("power_on_state", POWER_ON_STATES.values(),
                   lambda d, v: d.set_power_on_state(v)),
    # a number that starts the timer when set (0 cancels), like the purifiers'
    # off timer: usable in automations and dashboards without a service call
    setting_number("off_timer", 0, TIMER_MAX_MINUTES, lambda d, v: d.set_off_timer(int(v)),
                   unit=UnitOfTime.MINUTES, entity_category=None),
    # not stored on the light until a timer is set: kept by Home Assistant
    SelectDesc(key="timer_fade", translation_key="timer_fade", entity_category=CONFIG,
               add="always", options=[str(s) for s in TIMER_FADES],
               set_fn=lambda d, v: d.set_timer_fade(v), cls=RestoredSelect,
               entity_registry_enabled_default=False),
    binary("timer_running", on=False),
    refresh_button("-refresh_settings", lambda d: d.read_settings()),
)

# --- music (all but the Candle) ------------------------------------------------------

MUSIC = (
    SwitchDesc(key="music", translation_key="music", data_key="color_mode", add="dynamic",
               device_class=SwitchDeviceClass.SWITCH,
               value_fn=lambda _d, v: None if v is None else v == StripLightColorMode.MUSIC.value,
               set_fn=lambda d, v: d.set_music(v)),
    setting_number("music_sensitivity", 0, 100, lambda d, v: d.set_music_sensitivity(int(v)),
                   unit=PERCENTAGE, device_class=None, mode=NumberMode.SLIDER,
                   entity_registry_enabled_default=False),
)

# Light Strip, Strip Light 3, Floor Lamp, Neon Lamp: 4907 scenes
SCENES = (
    LIGHT, *BASE, *MUSIC,
    setting_number("scene_speed", 0, 60, lambda d, v: d.set_scene_speed(int(v)),
                   device_class=NumberDeviceClass.DURATION, mode=NumberMode.SLIDER),
)

# RGBIC lights: 490D effects, music styles
RGBIC = (
    LIGHT, *BASE, *MUSIC,
    setting_number("effect_speed", 0, 100, lambda d, v: d.set_effect_speed(round(v * 2.55)),
                   unit=PERCENTAGE, device_class=None, mode=NumberMode.SLIDER,
                   value_fn=lambda _d, v: _percent(v)),
    setting_select("music_style", MUSIC_STYLES, lambda d, v: d.set_music_style(v)),
)

# RGBICWW Strip Light, Permanent Outdoor Light: LED group count (firmware >= 7)
RGBIC_BEADS = (
    *RGBIC,
    setting_number("bead_count", 1, 72, lambda d, v: d.set_bead_count(int(v)),
                   unit=None, device_class=None, entity_registry_enabled_default=False),
)


# --- Color Bulb (docs/color-bulb.md) ------------------------------------------------

def _usage(key: str, *, on: bool = False) -> SensorDesc:
    """A usage counter of the bulb's app page: lit time (minutes, shown in h) or
    energy (Wh, shown in kWh) over a rolling window (day, 7 days, month). No
    state class: a rolling window goes down as old days drop out, so it is
    neither a total for the Energy dashboard nor worth long-term statistics."""
    energy = key.endswith("_energy")
    return diag(key, on=on,
                device_class=SensorDeviceClass.ENERGY if energy else SensorDeviceClass.DURATION,
                native_unit_of_measurement=UnitOfEnergy.WATT_HOUR if energy
                else UnitOfTime.MINUTES,
                suggested_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR if energy
                else UnitOfTime.HOURS,
                suggested_display_precision=3 if energy else 1)


# effects: the dynamic presets read from the bulb with the settings; power loss
# and the sleep timer as on the strips; usage counters (the last day enabled)
BULB = (
    BULB_LIGHT, *BASE,
    _usage("usage_day_time", on=True), _usage("usage_day_energy", on=True),
    _usage("usage_week_time"), _usage("usage_week_energy"),
    _usage("usage_month_time"), _usage("usage_month_energy"),
)


# --- Ceiling Light / Pro (docs/ceiling-lights.md) ------------------------------------

CEILING = (
    LIGHT,
    # the app's second main button: a switch, as off has a meaning of its own (back
    # to the last daylight brightness and K), which an effect could not express
    SwitchDesc(key="night_light", translation_key="night_light", data_key="color_mode",
               add="always", device_class=SwitchDeviceClass.SWITCH,
               value_fn=lambda d, _v: d.is_night_light_on(),
               set_fn=lambda d, v: d.set_night_light(v)),
    setting_switch("sound", lambda d, v: d.set_key_sound(v)),
    # not on the app's ceiling pages in 10.12 (?): created disabled
    setting_number("off_timer", 0, CEILING_TIMER_MAX_MINUTES,
                   lambda d, v: d.set_off_timer(int(v)), unit=UnitOfTime.MINUTES,
                   entity_category=None, entity_registry_enabled_default=False),
    setting_select("power_on_state", CEILING_POWER_ON_STATES.values(),
                   lambda d, v: d.set_power_on_state(v), entity_registry_enabled_default=False),
    refresh_button("-refresh_settings", lambda d: d.read_settings()),
)


# --- RGBICWW Ceiling Light (docs/ceiling-lights.md section 3) ---------------------------

# two lights under one device: unique_id <device>-main_light and <device>-ring
RGBICWW_CEILING = (
    Main(Platform.LIGHT, SwitchbotCeilingMainLightEntity, key="main_light"),
    Main(Platform.LIGHT, SwitchbotCeilingRingEntity, key="ring"),
    setting_select("power_on_state", POWER_ON_STATES.values(),
                   lambda d, v: d.set_power_on_state(v)),
    setting_number("effect_speed", 0, 100, lambda d, v: d.set_effect_speed(round(v * 2.55)),
                   unit=PERCENTAGE, device_class=None, mode=NumberMode.SLIDER,
                   value_fn=lambda _d, v: _percent(v)),
    # the advertisement's timer flag; the timer itself is not offered (its
    # action codes are not in the APK)
    binary("timer_running", on=False),
    refresh_button("-refresh_settings", lambda d: d.read_settings()),
)


def _spec(type_: str, model: M, entities: tuple) -> ModelSpec:
    return ModelSpec(type_, model, entities, refresh=_read_settings)


SPECS = (
    _spec("bulb", M.COLOR_BULB, BULB),
    _spec("ceiling_light", M.CEILING_LIGHT, CEILING),
    _spec("ceiling_light_pro", M.CEILING_LIGHT_PRO, CEILING),
    _spec("light_strip", M.LIGHT_STRIP, SCENES),
    _spec("floor_lamp", M.FLOOR_LAMP, SCENES),
    _spec("strip_light_3", M.STRIP_LIGHT_3, SCENES),
    _spec("rgb_neon_rope_light", M.NEON_LAMP, SCENES),
    _spec("rgbicww_strip_light", M.RGBICWW_STRIP_LIGHT, RGBIC_BEADS),
    _spec("rgbicww_floor_lamp", M.RGBICWW_FLOOR_LAMP, RGBIC),
    _spec("rgbicww_light_bars", M.RGBICWW_LIGHT_BARS, RGBIC),
    _spec("permanent_outdoor_light", M.PERMANENT_OUTDOOR_LIGHT, RGBIC_BEADS),
    _spec("rgbic_neon_rope_light", M.RGBIC_NEON_ROPE_LIGHT, RGBIC),
    _spec("rgbic_neon_wire_rope_light", M.RGBIC_NEON_WIRE_ROPE_LIGHT, RGBIC),
    _spec("candle_warmer_lamp", M.CANDLE_WARMER_LAMP, (LIGHT, *BASE)),
    _spec("rgbicww_ceiling_light", M.RGBICWW_CEILING_LIGHT, RGBICWW_CEILING),
)
