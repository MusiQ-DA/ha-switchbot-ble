"""Models, lock states and the names the SwitchBot cloud uses for them.

The ``Model`` values are shown as the device model in Home Assistant, so they
must not change.
"""

from __future__ import annotations

from enum import Enum, StrEnum


class Model(StrEnum):
    """Every model the integration knows."""

    BOT = "WoHand"
    CURTAIN = "WoCurtain"
    CURTAIN_3 = "WoCurtain3"
    HUMIDIFIER = "WoHumi"
    PLUG_MINI_US = "WoPlugUS"
    PLUG_MINI_JP = "WoPlugJP"
    CONTACT_SENSOR = "WoContact"
    LIGHT_STRIP = "WoStrip"
    METER = "WoSensorTH"
    METER_PLUS = "WoMeterPlus"
    METER_PRO = "WoTHP"
    METER_PRO_CO2 = "WoTHPc"
    INDOOR_OUTDOOR_THERMO_HYGROMETER = "WoIOSensorTH"
    MOTION_SENSOR = "WoPresence"
    COLOR_BULB = "WoBulb"
    CEILING_LIGHT = "WoCeiling"
    CEILING_LIGHT_PRO = "WoCeilingPro"
    LOCK = "WoLock"
    LOCK_PRO = "WoLockPro"
    BLIND_TILT = "WoBlindTilt"
    HUB2 = "WoHub2"
    LEAK = "Leak Detector"
    KEYPAD = "WoKeypad"
    KEYPAD_TOUCH = "WoKeypadTouch"
    RELAY_SWITCH_1PM = "Relay Switch 1PM"
    RELAY_SWITCH_1 = "Relay Switch 1"
    REMOTE = "WoRemote"
    UNIVERSAL_REMOTE = "WoUniversalRemote"
    EVAPORATIVE_HUMIDIFIER = "Evaporative Humidifier"
    ROLLER_SHADE = "Roller Shade"
    HUB_MINI = "WoLinkMini"
    HUBMINI_MATTER = "HubMini Matter"
    CIRCULATOR_FAN = "Circulator Fan"
    CIRCULATOR_FAN_PRO = "Circulator Fan Pro"
    STANDING_FAN = "Standing Fan"
    K20_VACUUM = "K20 Vacuum"
    S10_VACUUM = "S10 Vacuum"
    K10_VACUUM = "K10+ Vacuum"
    K10_PRO_VACUUM = "K10+ Pro Vacuum"
    K10_PRO_COMBO_VACUUM = "K10+ Pro Combo Vacuum"
    AIR_PURIFIER_US = "Air Purifier US"
    AIR_PURIFIER_JP = "Air Purifier JP"
    AIR_PURIFIER_TABLE_US = "Air Purifier Table US"
    AIR_PURIFIER_TABLE_JP = "Air Purifier Table JP"
    HUB3 = "Hub3"
    LOCK_ULTRA = "Lock Ultra"
    LOCK_LITE = "Lock Lite"
    GARAGE_DOOR_OPENER = "Garage Door Opener"
    RELAY_SWITCH_2PM = "Relay Switch 2PM"
    STRIP_LIGHT_3 = "Strip Light 3"
    FLOOR_LAMP = "Floor Lamp"
    NEON_LAMP = "RGB Neon Rope Light"  # the app's "Neon Lamp"
    CANDLE_WARMER_LAMP = "Candle Warmer Lamp"
    PLUG_MINI_EU = "Plug Mini (EU)"
    RGBICWW_STRIP_LIGHT = "RGBICWW Strip Light"
    RGBICWW_FLOOR_LAMP = "RGBICWW Floor Lamp"
    RGBICWW_LIGHT_BARS = "RGBICWW Light Bars"
    RGBICWW_CEILING_LIGHT = "RGBICWW Ceiling Light"
    PERMANENT_OUTDOOR_LIGHT = "Permanent Outdoor Light"
    RGBIC_NEON_ROPE_LIGHT = "RGBIC Neon Rope Light"
    RGBIC_NEON_WIRE_ROPE_LIGHT = "RGBIC Neon Wire Rope Light"
    K11_VACUUM = "K11+ Vacuum"
    CLIMATE_PANEL = "Climate Panel"
    SMART_THERMOSTAT_RADIATOR = "Smart Thermostat Radiator"
    S20_VACUUM = "S20 Vacuum"
    PRESENCE_SENSOR = "Presence Sensor"
    KEYPAD_VISION = "Keypad Vision"
    KEYPAD_VISION_PRO = "Keypad Vision Pro"
    LOCK_VISION_PRO = "Lock Vision Pro"
    LOCK_VISION = "Lock Vision"
    LOCK_PRO_WIFI = "Lock Pro Wifi"
    LOCK_ULTRA_MAX = "Lock Ultra Max"
    WEATHER_STATION = "Weather Station"
    CURTAIN_TRACK_4 = "Curtain Track 4"


class LockStatus(Enum):
    """Lock state from the advertisement / status reply (3 or 4 bits)."""

    LOCKED = 0
    UNLOCKED = 1
    LOCKING = 2
    UNLOCKING = 3
    LOCKING_STOP = 4  # jammed while locking
    UNLOCKING_STOP = 5  # jammed while unlocking
    NOT_FULLY_LOCKED = 6  # latch locked, EU locks only
    HALF_LOCKED = 7  # Lock Ultra EU only
