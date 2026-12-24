"""Contact, motion, presence and leak sensors, remotes (advertisements; leak and
presence settings over BLE).

Protocol notes: docs/contact-sensor.md, motion-sensor.md, presence-sensor.md,
water-leak-detector.md.
"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass as B
from homeassistant.components.number import NumberMode
from homeassistant.const import EntityCategory, UnitOfLength, UnitOfTime

from ..entity import ButtonDesc
from ..sbble import Model as M
from ..sbble.devices.sensors.leak_detector import (
    ALARM_MODES,
    ALARM_VOLUMES,
    DURATION_RANGE,
    INTERVAL_RANGE,
    LeakDetector,
)
from ..sbble.devices.sensors.motion_sensor import DETECTION_DISTANCES
from ..sbble.devices.sensors.presence_sensor import (
    RANGE_LIMITS,
    RANGE_STEP,
    TIMEOUT_RANGE,
    PresenceSensor,
)
from .base import (
    ModelSpec,
    always,
    binary,
    diag,
    dynamic,
    enum,
    problem,
    setting_number,
    setting_select,
    setting_switch,
)
from .common import COMMON_SENSORS


def _passive(type_: str, model: M, *entities) -> ModelSpec:
    return ModelSpec(type_, model, entities=entities, connectable=False, passive=True)


async def _read_leak_settings(device: LeakDetector, _first: bool) -> None:
    await device.read_settings()


async def _read_presence_settings(device: PresenceSensor, _first: bool) -> None:
    await device.read_settings()


SPECS = (
    _passive("contact", M.CONTACT_SENSOR),
    _passive(
        "motion",
        M.MOTION_SENSOR,
        *dynamic(
            binary("led_enabled", B.LIGHT, on=False),
            enum("detection_distance", DETECTION_DISTANCES.values()),
        ),
    ),
    ModelSpec(
        "presence_sensor",
        M.PRESENCE_SENSOR,
        (
            setting_number("unoccupied_timeout", *TIMEOUT_RANGE,
                           lambda d, v: d.set_unoccupied_timeout(int(v))),
            setting_number("detection_range", *RANGE_LIMITS,
                           lambda d, v: d.set_detection_range(int(v)),
                           unit=UnitOfLength.MILLIMETERS, device_class=None, step=RANGE_STEP,
                           mode=NumberMode.SLIDER),
            setting_switch("led_state", lambda d, v: d.set_led(v),
                           translation_key="led_enabled"),
            ButtonDesc(key="auto_adjust", translation_key="auto_adjust",
                       entity_category=EntityCategory.DIAGNOSTIC, add="always",
                       per_channel=False, press_fn=lambda d: d.auto_adjust()),
            *always(COMMON_SENSORS["battery_range"]),
            *dynamic(binary("adaptive_state")),
        ),
        passive=True,
        refresh=_read_presence_settings,
    ),
    ModelSpec(
        "leak",
        M.LEAK,
        (
            setting_select("alarm_mode", ALARM_MODES.values(),
                           lambda d, v: d.set_alarm_mode(v), entity_category=None),
            setting_select("alarm_volume", ALARM_VOLUMES.values(),
                           lambda d, v: d.set_alarm_volume(v)),
            setting_number("alarm_duration", *DURATION_RANGE,
                           lambda d, v: d.set_alarm_duration(int(v)), mode=NumberMode.SLIDER),
            setting_number("alarm_interval", *INTERVAL_RANGE,
                           lambda d, v: d.set_alarm_interval(int(v)), unit=UnitOfTime.MINUTES,
                           mode=NumberMode.SLIDER),
            ButtonDesc(key="mute_alarm", translation_key="mute_alarm", add="always",
                       press_fn=lambda d: d.mute()),
            *dynamic(
                problem("alarm_active", cat=None),
                binary("buzzer_ringing", B.SOUND, cat=None),
                problem("wifi_fault"),
                diag("alarm_count", on=False),
            ),
        ),
        passive=True,
        refresh=_read_leak_settings,
    ),
    _passive("remote", M.REMOTE),
    _passive("universal_remote", M.UNIVERSAL_REMOTE),
)

