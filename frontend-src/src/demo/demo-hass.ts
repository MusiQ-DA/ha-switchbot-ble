/**
 * Demo mode: simulated locks, keypad, plug, lights and sensors that live only in the
 * browser. Every SwitchBot websocket call, entity state and service of the
 * panel is answered here; real devices are not shown and nothing is sent to
 * any device.
 */

import { WS } from "../api";
import { LIGHT_DEVICES, lightEffectLabel, lightService, setupLightDemo } from "./demo-lights";
import { COVER_DEVICES, coverAction, coverEvent, coverService, coverSubscribe, setupCoverDemo } from "./demo-covers";
import {
  LOCK_DEVICES,
  LOCK_SLUGS,
  demoKeypadUnlock,
  demoLockAction,
  demoLockEvent,
  demoLockService,
  demoLockSubscribe,
  setupLockDemo,
} from "./demo-locks";
import type {
  Credential,
  HassEntityRegistryEntry,
  HassEntityState,
  HomeAssistant,
  HistoryRecord,
  KeypadPayload,
  SchedulePeriod,
  PurifierSchedule,
  SensorPayload,
  SwitchbotDevice,
} from "../types";

const DAY = 86400000;
const iso = (ms: number) => new Date(ms).toISOString();
const listeners = new Set<() => void>();
const changed = () => listeners.forEach((cb) => cb());

/** Called whenever demo entity states change (the panel then re-renders). */
export function onDemoChange(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

/* ---------------- devices and entities */

const FEATURES = {
  correction: false,
  device_calibration: false,
  lock_calibration: false,
  half_lock: false,
  auto_calibration: true,
  keypad: false,
};

/** [library model value, product name] as the backend sends them, by catalog type. */
const MODELS: Record<string, [model: string, name: string]> = {
  keypad: ["WoKeypad", "Keypad"], keypad_vision: ["Keypad Vision", "Keypad Vision"],
  keypad_vision_pro: ["Keypad Vision Pro", "Keypad Vision Pro"], plug_mini_eu: ["Plug Mini (EU)", "Plug Mini (EU)"],
  garage_door_opener: ["Garage Door Opener", "Garage Door Opener"], bulb: ["WoBulb", "Color Bulb"],
  bot: ["WoHand", "Bot"], relay_switch_1pm: ["Relay Switch 1PM", "Relay Switch 1PM"],
  evaporative_humidifier: ["Evaporative Humidifier", "Evaporative Humidifier"],
  circulator_fan: ["Circulator Fan", "Circulator Fan"], standing_fan: ["Standing Fan", "Standing Fan"],
  circulator_fan_pro: ["Circulator Fan Pro", "Circulator Fan Pro"], air_purifier_us: ["Air Purifier US", "Air Purifier US"],
  air_purifier_table_us: ["Air Purifier Table US", "Air Purifier Table US"],
  k10_pro_vacuum: ["K10+ Pro Vacuum", "K10+ Pro Vacuum"], contact: ["WoContact", "Contact Sensor"],
  motion: ["WoPresence", "Motion Sensor"], leak: ["Leak Detector", "Water Leak Detector"],
  presence_sensor: ["Presence Sensor", "Presence Sensor"],
  smart_thermostat_radiator: ["Smart Thermostat Radiator", "Smart Radiator Thermostat"], hub2: ["WoHub2", "Hub 2"],
  indoor_outdoor_thermo_hygrometer: ["WoIOSensorTH", "Indoor/Outdoor Thermo-Hygrometer"],
  meter_pro_co2: ["WoTHPc", "Meter Pro CO2"],
};

/** A demo device of catalog ``type`` with the model values the backend sends for it. */
const device = (d: Omit<SwitchbotDevice, "type" | "model" | "model_name">, type: string): SwitchbotDevice => ({
  ...d, type, model: MODELS[type][0], model_name: MODELS[type][1],
});

const DEVICES: SwitchbotDevice[] = [
  ...LOCK_DEVICES,
  device({
    entry_id: "demo_keypad", device_id: "demo-keypad", name: "Keypad (demo)",
    address: "DE:MO:00:00:00:03", available: true, kind: "keypad", features: { ...FEATURES, keypad: true },
  }, "keypad"),
  device({
    entry_id: "demo_keypad_vision", device_id: "demo-keypad-vision", name: "Keypad Vision (demo)",
    address: "DE:MO:00:00:00:13", available: true, kind: "keypad", features: { ...FEATURES, keypad: true, recognition_schedule: true, biometrics: true },
  }, "keypad_vision"),
  device({
    entry_id: "demo_keypad_vision_pro", device_id: "demo-keypad-vision-pro", name: "Keypad Vision Pro (demo)",
    address: "DE:MO:00:00:00:14", available: true, kind: "keypad", features: { ...FEATURES, keypad: true, recognition_schedule: true, biometrics: true },
  }, "keypad_vision_pro"),
  device({
    entry_id: "demo_plug", device_id: "demo-plug", name: "Plug Mini (demo)",
    address: "DE:MO:00:00:00:04", available: true, kind: "plug", features: FEATURES,
  }, "plug_mini_eu"),
  ...(
    [
      ["garage", "Garage Door Opener", "garage_door_opener", "switch"],
      ["bulb", "Color Bulb", "bulb", "light"],
      ["bot", "Bot", "bot", "switch"],
      ["relay", "Relay Switch 1PM", "relay_switch_1pm", "switch"],
      ["humidifier", "Evaporative Humidifier", "evaporative_humidifier", "appliance"],
      ["fan", "Battery Circulator Fan", "circulator_fan", "appliance"],
      ["standingfan", "Standing Circulator Fan", "standing_fan", "appliance"],
      ["fanpro", "Battery Circulator Fan 2 Pro", "circulator_fan_pro", "appliance"],
      ["purifier", "Air Purifier", "air_purifier_us", "appliance"],
      ["purifiertable", "Air Purifier Table", "air_purifier_table_us", "appliance"],
      ["vacuum", "K10+ Pro Vacuum", "k10_pro_vacuum", "appliance"],
      ["contact", "Contact Sensor", "contact", "sensor"],
      ["motion", "Motion Sensor", "motion", "sensor"],
      ["leak", "Water Leak Detector", "leak", "sensor"],
      ["presence", "Presence Sensor", "presence_sensor", "sensor"],
      ["trv", "Smart Radiator Thermostat", "smart_thermostat_radiator", "appliance"],
    ] as const
  ).map(([id, name, type, kind], i) =>
    device({
      entry_id: `demo_${id}`, device_id: `demo-${id}`, name: `${name} (demo)`,
      address: `DE:MO:00:00:01:${String(i).padStart(2, "0")}`, available: true, kind, features: id === "purifier" ? { ...FEATURES, purifier_schedule: true } : FEATURES,
    }, type),
  ),
  ...COVER_DEVICES,
  ...LIGHT_DEVICES,
  device({
    entry_id: "demo_hub2", device_id: "demo-hub2", name: "Hub 2 (demo)",
    address: "DE:MO:00:00:00:08", available: true, kind: "sensor", features: { ...FEATURES, correction: true },
  }, "hub2"),
  device({
    entry_id: "demo_thermo", device_id: "demo-thermo", name: "Thermo-Hygrometer (demo)",
    address: "DE:MO:00:00:00:05", available: true, kind: "sensor",
    features: { ...FEATURES, correction: true, device_calibration: true },
  }, "indoor_outdoor_thermo_hygrometer"),
  device({
    entry_id: "demo_co2", device_id: "demo-co2", name: "Meter Pro CO2 (demo)",
    address: "DE:MO:00:00:00:06", available: true, kind: "sensor", features: { ...FEATURES, correction: true },
  }, "meter_pro_co2"),
];

const purifierSchedules: PurifierSchedule[] = [
  { enabled: true, days: [0, 1, 2, 3, 4], start: 480, power: true, mode: 2, speed: 0 },
  { enabled: false, days: [], start: 703, power: true, mode: 1, speed: 0 },
];

const OFFSET_LIMITS: Record<string, [number, number]> = { temperature: [-10, 10], humidity: [-20, 20], co2: [-500, 500] };

/** Language of the demo texts, set from hass when the wrapper is built. */
let pl = false;
type Text = string | [en: string, pl: string];
const tr = (t: Text) => (typeof t === "string" ? t : t[pl ? 1 : 0]);

interface DemoEntity {
  device: string;
  name: Text;
  category: "config" | "diagnostic" | null;
  state: string;
  attributes: Record<string, any>;
  labels?: Record<string, Text>;
  key?: string; // translation key in the entity registry
}

const now = iso(Date.now());
const ENTITIES: Record<string, DemoEntity> = {};

function entity(id: string, device: string, name: Text, state: string, attributes: Record<string, any> = {},
  category: DemoEntity["category"] = null, labels?: Record<string, Text>) {
  ENTITIES[id] = { device, name, category, state, attributes, labels };
}

/** The history event of a lock or keypad, found by its translation key like the real one. */
function historyEvent(id: string, device: string, state: string, attributes: Record<string, any>, key: string) {
  entity(id, device, ["History", "Historia"], state, attributes);
  ENTITIES[id].key = key;
}

const VOLUME = { min: 0, max: 4, step: 1, mode: "slider" };
for (const [dev, slug, model] of LOCK_SLUGS) {
  entity(`lock.${slug}`, dev, "", "locked");
  entity(`sensor.${slug}_battery`, dev, ["Battery", "Bateria"], "87", { device_class: "battery", unit_of_measurement: "%" });
  if (model !== "Lock Lite") entity(`binary_sensor.${slug}_door`, dev, ["Door", "Drzwi"], "off", { device_class: "door" });
  // the first-generation locks have no settings, history or firmware entities (catalog/locks.py _basic)
  if (model === "WoLock" || model === "Lock Lite") continue;
  historyEvent(`event.${slug}_history`, dev, now, { event_type: "locked", event_types: ["locked", "unlocked"] }, "history");
  entity(`switch.${slug}_led`, dev, ["LED", "Dioda LED"], "on", {}, "config");
  entity(`switch.${slug}_sound`, dev, ["Sound", "Dźwięk"], "on", {}, "config");
  entity(`switch.${slug}_auto_lock`, dev, ["Auto-lock", "Autozamykanie"], "on", {}, "config");
  entity(`number.${slug}_auto_lock_delay`, dev, ["Auto-lock delay", "Opóźnienie autozamykania"], "30",
    { min: 0, max: 3659, step: 1, mode: "box", unit_of_measurement: "s" }, "config");
  entity(`sensor.${slug}_firmware`, dev, "Firmware", "1.4", {}, "diagnostic");
}
entity("select.lock_ultra_demo_motor_speed", "demo-lock", ["Motor speed", "Prędkość silnika"], "standard",
  { options: ["standard", "gentle", "fast"] }, "config", { standard: ["Standard", "Standardowa"], gentle: ["Gentle", "Łagodna"], fast: ["Fast", "Szybka"] });
entity("number.lock_ultra_demo_beep_volume", "demo-lock", ["Beep volume", "Głośność sygnałów"], "2", VOLUME, "config");
entity("sensor.keypad_demo_battery", "demo-keypad", ["Battery", "Bateria"], "76", { device_class: "battery", unit_of_measurement: "%" });
historyEvent("event.keypad_demo_keypad_history", "demo-keypad", now, { event_type: "unlocked", event_types: ["unlocked", "locked"] }, "keypad_history");
entity("switch.keypad_demo_keypad_enabled", "demo-keypad", ["Keypad enabled", "Klawiatura włączona"], "on", {}, "config");
entity("switch.keypad_demo_tamper_alarm_enabled", "demo-keypad", ["Tamper alarm", "Alarm sabotażu"], "on", {}, "config");
entity("switch.keypad_demo_sound_enabled", "demo-keypad", ["Sound", "Dźwięk"], "on", {}, "config");
entity("select.keypad_demo_backlight_mode", "demo-keypad", ["Backlight", "Podświetlenie"], "auto",
  { options: ["off", "auto", "on"] }, "config", { off: ["Off", "Wyłączone"], auto: ["Auto", "Automatyczne"], on: ["On", "Włączone"] });
entity("select.keypad_demo_lock_button_mode", "demo-keypad", ["Lock button", "Przycisk zamykania"], "timed",
  { options: ["off", "always", "timed"] }, "config", { off: ["Off", "Wyłączony"], always: ["Always", "Zawsze"], timed: ["Timed", "Czasowo"] });
entity("number.keypad_demo_lock_button_time", "demo-keypad", ["Lock button time", "Czas przycisku zamykania"], "30",
  { min: 1, max: 600, step: 1, mode: "box", unit_of_measurement: "s" }, "config");
entity("button.keypad_demo_sync_time", "demo-keypad", ["Set clock", "Ustaw zegar"], now, {}, "config");
const VISION_HISTORY_TYPES = ["unlocked", "unlock_failed", "verification_failed", "expired_credential", "locked",
  "lock_failed", "low_battery", "locked_out", "tamper", "doorbell", "doorbell_scene", "unknown"];
const LEVELS: Record<string, [string, string]> = { mute: ["Mute", "Wyciszona"], low: ["Low", "Niska"], medium: ["Medium", "Średnia"], high: ["High", "Wysoka"] };
entity("sensor.keypad_vision_demo_battery", "demo-keypad-vision", ["Battery", "Bateria"], "64", { device_class: "battery", unit_of_measurement: "%" });
// the doorbell event sorts before the history event: the History tab must not pick it
entity("event.keypad_vision_demo_doorbell", "demo-keypad-vision", ["Doorbell", "Dzwonek"], "unknown", { device_class: "doorbell", event_types: ["ring"] });
historyEvent("event.keypad_vision_demo_keypad_history", "demo-keypad-vision", now, { event_type: "unlocked", event_types: VISION_HISTORY_TYPES }, "keypad_history");
entity("binary_sensor.keypad_vision_demo_lockout", "demo-keypad-vision", ["Lockout", "Blokada"], "off", { device_class: "problem" });
entity("binary_sensor.keypad_vision_demo_high_temperature", "demo-keypad-vision", ["High temperature", "Wysoka temperatura"], "off", { device_class: "heat" }, "diagnostic");
entity("select.keypad_vision_demo_voice_volume", "demo-keypad-vision", ["Voice volume", "Głośność głosu"], "medium",
  { options: ["mute", "low", "medium", "high"] }, "config", LEVELS);
entity("select.keypad_vision_demo_signal_tone_volume", "demo-keypad-vision", ["Signal tone volume", "Głośność sygnałów"], "low",
  { options: ["mute", "low", "medium", "high"] }, "config", LEVELS);
entity("select.keypad_vision_demo_detection_sensitivity", "demo-keypad-vision", ["Recognition sensitivity", "Czułość rozpoznawania"], "medium",
  { options: ["low", "medium", "high"] }, "config", { low: LEVELS.low, medium: LEVELS.medium, high: LEVELS.high });
entity("select.keypad_vision_demo_detection_trigger", "demo-keypad-vision", ["Recognition trigger", "Wyzwalanie rozpoznawania"], "auto",
  { options: ["auto", "manual", "schedule"] }, "config", { auto: ["Automatic", "Automatyczne"], manual: ["Manual", "Ręczne"], schedule: ["Custom", "Własne"] });
entity("select.keypad_vision_demo_voice_language", "demo-keypad-vision", ["Voice language", "Język komunikatów"], "english",
  { options: ["english", "japanese", "german", "italian", "chinese"] }, "config",
  { english: ["English", "Angielski"], japanese: ["Japanese", "Japoński"], german: ["German", "Niemiecki"], italian: ["Italian", "Włoski"], chinese: ["Chinese", "Chiński"] });
entity("switch.keypad_vision_demo_keypad_enabled", "demo-keypad-vision", ["Keypad enabled", "Klawiatura włączona"], "on", {}, "config");
entity("switch.keypad_vision_demo_tamper_alarm_enabled", "demo-keypad-vision", ["Tamper alarm", "Alarm sabotażu"], "on", {}, "config");
entity("switch.keypad_vision_demo_quick_unlock", "demo-keypad-vision", ["Quick unlock", "Szybkie odblokowanie"], "off", {}, "config");
entity("sensor.keypad_vision_demo_face_module_version", "demo-keypad-vision", ["Face module version", "Wersja modułu rozpoznawania twarzy"], "120305", {}, "diagnostic");
entity("button.keypad_vision_demo_sync_time", "demo-keypad-vision", ["Set clock", "Ustaw zegar"], now, {}, "config");
// Keypad Vision Pro: palm vein reader and radar; the same settings as the Vision
entity("sensor.keypad_vision_pro_demo_battery", "demo-keypad-vision-pro", ["Battery", "Bateria"], "88", { device_class: "battery", unit_of_measurement: "%" });
historyEvent("event.keypad_vision_pro_demo_keypad_history", "demo-keypad-vision-pro", now, { event_type: "unlocked", event_types: VISION_HISTORY_TYPES }, "keypad_history");
entity("binary_sensor.keypad_vision_pro_demo_lockout", "demo-keypad-vision-pro", ["Lockout", "Blokada"], "off", { device_class: "problem" });
entity("binary_sensor.keypad_vision_pro_demo_high_temperature", "demo-keypad-vision-pro", ["High temperature", "Wysoka temperatura"], "off", { device_class: "heat" }, "diagnostic");
entity("select.keypad_vision_pro_demo_voice_volume", "demo-keypad-vision-pro", ["Voice volume", "Głośność głosu"], "high",
  { options: ["mute", "low", "medium", "high"] }, "config", LEVELS);
entity("select.keypad_vision_pro_demo_signal_tone_volume", "demo-keypad-vision-pro", ["Signal tone volume", "Głośność sygnałów"], "medium",
  { options: ["mute", "low", "medium", "high"] }, "config", LEVELS);
entity("select.keypad_vision_pro_demo_detection_sensitivity", "demo-keypad-vision-pro", ["Recognition sensitivity", "Czułość rozpoznawania"], "high",
  { options: ["low", "medium", "high"] }, "config", { low: LEVELS.low, medium: LEVELS.medium, high: LEVELS.high });
entity("select.keypad_vision_pro_demo_detection_trigger", "demo-keypad-vision-pro", ["Recognition trigger", "Wyzwalanie rozpoznawania"], "schedule",
  { options: ["auto", "manual", "schedule"] }, "config", { auto: ["Automatic", "Automatyczne"], manual: ["Manual", "Ręczne"], schedule: ["Custom", "Własne"] });
entity("select.keypad_vision_pro_demo_deactivation_interval", "demo-keypad-vision-pro", ["Deactivation interval", "Czas wyłączenia"], "15",
  { options: ["0", "5", "15", "30", "60"] }, "config", { "0": ["0 s", "0 s"], "5": ["5 s", "5 s"], "15": ["15 s", "15 s"], "30": ["30 s", "30 s"], "60": ["60 s", "60 s"] });
entity("select.keypad_vision_pro_demo_voice_language", "demo-keypad-vision-pro", ["Voice language", "Język komunikatów"], "german",
  { options: ["english", "japanese", "german", "italian", "chinese"] }, "config",
  { english: ["English", "Angielski"], japanese: ["Japanese", "Japoński"], german: ["German", "Niemiecki"], italian: ["Italian", "Włoski"], chinese: ["Chinese", "Chiński"] });
entity("switch.keypad_vision_pro_demo_keypad_enabled", "demo-keypad-vision-pro", ["Keypad enabled", "Klawiatura włączona"], "on", {}, "config");
entity("switch.keypad_vision_pro_demo_tamper_alarm_enabled", "demo-keypad-vision-pro", ["Tamper alarm", "Alarm sabotażu"], "on", {}, "config");
entity("switch.keypad_vision_pro_demo_quick_unlock", "demo-keypad-vision-pro", ["Quick unlock", "Szybkie odblokowanie"], "on", {}, "config");
entity("sensor.keypad_vision_pro_demo_face_module_version", "demo-keypad-vision-pro", ["Face module version", "Wersja modułu rozpoznawania twarzy"], "130102", {}, "diagnostic");
entity("sensor.keypad_vision_pro_demo_radar_version", "demo-keypad-vision-pro", ["Radar module version", "Wersja modułu radaru"], "267", {}, "diagnostic");
entity("button.keypad_vision_pro_demo_sync_time", "demo-keypad-vision-pro", ["Set clock", "Ustaw zegar"], now, {}, "config");
entity("switch.plug_mini_demo", "demo-plug", "", "on");
entity("sensor.plug_mini_demo_power", "demo-plug", ["Power", "Moc"], "41.2", { device_class: "power", unit_of_measurement: "W" });
entity("sensor.plug_mini_demo_voltage", "demo-plug", ["Voltage", "Napięcie"], "231", { device_class: "voltage", unit_of_measurement: "V" });
entity("sensor.plug_mini_demo_current", "demo-plug", ["Current", "Prąd"], "0.2", { device_class: "current", unit_of_measurement: "A" });
entity("sensor.plug_mini_demo_energy", "demo-plug", ["Energy", "Energia"], "12.47",
  { device_class: "energy", unit_of_measurement: "kWh", state_class: "total_increasing" });
entity("switch.plug_mini_demo_led", "demo-plug", ["LED", "Dioda LED"], "on", {}, "config");
entity("select.plug_mini_demo_power_on_state", "demo-plug", ["Power-on state", "Stan po zaniku zasilania"], "last_state",
  { options: ["off", "on", "last_state"] }, "config", { off: ["Off", "Wyłączone"], on: ["On", "Włączone"], last_state: ["Last state", "Ostatni stan"] });

const BATTERY = { device_class: "battery", unit_of_measurement: "%" };
const PERCENT = { min: 0, max: 4, step: 1, mode: "slider" };
entity("number.lock_ultra_max_demo_voice_volume", "demo-ultramax", ["Voice volume", "Głośność głosu"], "3", PERCENT, "config");
entity("number.lock_ultra_max_demo_beep_volume", "demo-ultramax", ["Beep volume", "Głośność sygnałów"], "2", PERCENT, "config");
entity("select.lock_ultra_max_demo_voice_language", "demo-ultramax", ["Voice language", "Język komunikatów"], "english",
  { options: ["german", "english", "french", "italian"] }, "config",
  { german: ["German", "Niemiecki"], english: ["English", "Angielski"], french: ["French", "Francuski"], italian: ["Italian", "Włoski"] });
entity("select.lock_ultra_max_demo_weather", "demo-ultramax", ["Weather announcement", "Zapowiedź pogody"], "scheduled",
  { options: ["always", "scheduled", "off"] }, "config",
  { always: ["Always", "Zawsze"], scheduled: ["Scheduled", "W wybranych godzinach"], off: ["Off", "Wyłączona"] });

setupLockDemo({ setEntity: (id, st, attrs) => setEntity(id, st, attrs) });
setupCoverDemo({ entity, setEntity: (id, st, attrs) => setEntity(id, st, attrs), getEntity: (id) => ENTITIES[id] });
entity("cover.garage_demo", "demo-garage", "", "closed", { supported_features: 3, device_class: "garage" });
setupLightDemo({ entity, setEntity: (id, st, attrs) => setEntity(id, st, attrs), getEntity: (id) => ENTITIES[id] });
entity("switch.bot_demo", "demo-bot", "", "off");
entity("sensor.bot_demo_battery", "demo-bot", ["Battery", "Bateria"], "95", BATTERY);
entity("button.bot_demo_press", "demo-bot", ["Press", "Naciśnij"], now);
entity("select.bot_demo_operating_mode", "demo-bot", ["Operating mode", "Tryb pracy"], "press", { options: ["press", "switch"] }, "config",
  { press: ["Press", "Chwilowy"], switch: ["Switch", "Wciśnij/zwolnij"] });
entity("number.bot_demo_hold_duration", "demo-bot", ["Hold duration", "Czas przytrzymania"], "0",
  { min: 0, max: 60, step: 1, mode: "box", unit_of_measurement: "s", device_class: "duration" }, "config");
entity("switch.bot_demo_reverse_direction", "demo-bot", ["Reverse direction", "Odwrócony kierunek"], "off", {}, "config");
entity("button.bot_demo_refresh_settings", "demo-bot", ["Refresh settings", "Odśwież ustawienia"], now, {}, "config");
entity("switch.relay_demo", "demo-relay", "", "on");
entity("sensor.relay_demo_power", "demo-relay", ["Power", "Moc"], "1240", { device_class: "power", unit_of_measurement: "W" });
entity("sensor.relay_demo_voltage", "demo-relay", ["Voltage", "Napięcie"], "229", { device_class: "voltage", unit_of_measurement: "V" });
entity("sensor.relay_demo_current", "demo-relay", ["Current", "Prąd"], "5.4", { device_class: "current", unit_of_measurement: "A" });
entity("sensor.relay_demo_energy", "demo-relay", ["Energy", "Energia"], "87.1", { device_class: "energy", unit_of_measurement: "kWh" });
appliances();
entity("vacuum.vacuum_demo", "demo-vacuum", "", "docked", { battery_level: 100 });
entity("sensor.vacuum_demo_battery", "demo-vacuum", ["Battery", "Bateria"], "100", BATTERY);
entity("binary_sensor.contact_demo", "demo-contact", ["Door", "Drzwi"], "off", { device_class: "door" });
entity("binary_sensor.contact_demo_motion", "demo-contact", ["Motion", "Ruch"], "off", { device_class: "motion" });
entity("sensor.contact_demo_battery", "demo-contact", ["Battery", "Bateria"], "88", BATTERY);
entity("binary_sensor.motion_demo", "demo-motion", ["Motion", "Ruch"], "on", { device_class: "motion" });
entity("binary_sensor.motion_demo_light", "demo-motion", ["Light", "Światło"], "on", { device_class: "light" });
entity("sensor.motion_demo_battery", "demo-motion", ["Battery", "Bateria"], "67", BATTERY);
entity("binary_sensor.leak_demo", "demo-leak", ["Leak", "Wyciek"], "off", { device_class: "moisture" });
entity("sensor.leak_demo_battery", "demo-leak", ["Battery", "Bateria"], "90", BATTERY);
sensorsDemo();
entity("sensor.hub2_demo_temperature", "demo-hub2", ["Temperature", "Temperatura"], "21.9",
  { device_class: "temperature", unit_of_measurement: "°C" });
entity("sensor.hub2_demo_humidity", "demo-hub2", ["Humidity", "Wilgotność"], "44", { device_class: "humidity", unit_of_measurement: "%" });
entity("sensor.hub2_demo_light", "demo-hub2", ["Light level", "Poziom światła"], "12", {});

const TEMP = { device_class: "temperature", unit_of_measurement: "°C", state_class: "measurement" };
const HUM = { device_class: "humidity", unit_of_measurement: "%", state_class: "measurement" };
entity("sensor.thermo_demo_temperature", "demo-thermo", ["Temperature", "Temperatura"], "21.6", TEMP);
entity("sensor.thermo_demo_humidity", "demo-thermo", ["Humidity", "Wilgotność"], "47", HUM);
entity("sensor.thermo_demo_battery", "demo-thermo", ["Battery", "Bateria"], "64", { device_class: "battery", unit_of_measurement: "%" });
entity("sensor.co2_demo_temperature", "demo-co2", ["Temperature", "Temperatura"], "22.3", TEMP);
entity("sensor.co2_demo_humidity", "demo-co2", ["Humidity", "Wilgotność"], "41", HUM);
entity("sensor.co2_demo_co2", "demo-co2", "CO₂", "820", { device_class: "carbon_dioxide", unit_of_measurement: "ppm" });
entity("sensor.co2_demo_battery", "demo-co2", ["Battery", "Bateria"], "92", { device_class: "battery", unit_of_measurement: "%" });

/* ---------------- contact / motion / presence / leak extras and the TRV */

function sensorsDemo() {
  const PROBLEM = { device_class: "problem" };
  // motion sensor
  entity("sensor.motion_demo_distance", "demo-motion", ["Detection distance", "Zasięg wykrywania"], "medium",
    { device_class: "enum", options: ["long", "medium", "short"] }, "diagnostic",
    { long: ["Long (8 m)", "Daleki (8 m)"], medium: ["Medium (4 m)", "Średni (4 m)"], short: ["Short (2 m)", "Bliski (2 m)"] });
  entity("binary_sensor.motion_demo_led", "demo-motion", ["Indicator light", "Lampka wskaźnika"], "on", { device_class: "light" }, "diagnostic");
  // presence sensor
  const p = "demo-presence";
  entity("binary_sensor.presence_demo", p, ["Occupancy", "Obecność"], "on", { device_class: "occupancy" });
  entity("sensor.presence_demo_light", p, ["Light level", "Poziom światła"], "9", { state_class: "measurement" });
  entity("sensor.presence_demo_battery", p, ["Battery", "Bateria"], "81", BATTERY);
  entity("binary_sensor.presence_demo_adaptive", p, ["Auto-adjusted", "Autokalibracja wykonana"], "on", {}, "diagnostic");
  entity("binary_sensor.presence_demo_led", p, ["Indicator light", "Lampka wskaźnika"], "on", { device_class: "light" }, "diagnostic");
  // water leak detector
  const l = "demo-leak";
  entity("binary_sensor.leak_demo_alarm", l, ["Alarm", "Alarm"], "off", PROBLEM);
  entity("binary_sensor.leak_demo_buzzer", l, ["Buzzer", "Brzęczyk"], "off", { device_class: "sound" });
  entity("select.leak_demo_alarm_mode", l, ["Alarm mode", "Tryb alarmu"], "leak", { options: ["leak", "dry"] }, null,
    { leak: ["Leak alert", "Alarm zalania"], dry: ["Dry alert", "Alarm suchości"] });
  entity("button.leak_demo_mute", l, ["Mute alarm", "Wycisz alarm"], "unknown");
  entity("select.leak_demo_volume", l, ["Alarm volume", "Głośność alarmu"], "low", { options: ["quiet", "low", "medium", "high"] },
    "config", { quiet: ["Quiet", "Cichy"], low: ["Low", "Niska"], medium: ["Medium", "Średnia"], high: ["High", "Wysoka"] });
  entity("number.leak_demo_duration", l, ["Alarm duration", "Czas trwania alarmu"], "60",
    { min: 1, max: 180, step: 1, mode: "slider", unit_of_measurement: "s", device_class: "duration" }, "config");
  entity("number.leak_demo_interval", l, ["Alarm interval", "Odstęp alarmów"], "5",
    { min: 0, max: 60, step: 1, mode: "slider", unit_of_measurement: "min", device_class: "duration" }, "config");
  entity("button.leak_demo_refresh_settings", l, ["Refresh settings", "Odśwież ustawienia"], now, {}, "config");
  entity("binary_sensor.leak_demo_wifi", l, ["Wi-Fi fault", "Błąd Wi-Fi"], "off", PROBLEM, "diagnostic");
  // radiator thermostat
  const t = "demo-trv";
  const C = { unit_of_measurement: "°C", mode: "box" };
  entity("climate.trv_demo", t, "", "heat", {
    hvac_modes: ["heat", "off"], hvac_action: "heating", current_temperature: 20.5, temperature: 22,
    min_temp: 10, max_temp: 25, target_temp_step: 0.5, preset_mode: "comfort",
    preset_modes: ["schedule", "manual", "off", "eco", "comfort", "boost"],
  });
  entity("binary_sensor.trv_demo_valve", t, ["Valve", "Zawór"], "on", { device_class: "opening" });
  entity("binary_sensor.trv_demo_window", t, ["Window open", "Okno otwarte"], "off", { device_class: "window" });
  entity("sensor.trv_demo_temperature", t, ["Temperature", "Temperatura"], "20.5", { device_class: "temperature", unit_of_measurement: "°C" });
  entity("sensor.trv_demo_battery", t, ["Battery", "Bateria"], "74", BATTERY);
  entity("binary_sensor.trv_demo_fault", t, ["Fault", "Usterka"], "off", PROBLEM, "diagnostic");
  entity("sensor.trv_demo_fast_heat_remaining", t, ["Fast heating remaining", "Pozostały czas szybkiego grzania"], "0",
    { device_class: "duration", unit_of_measurement: "min" }, "diagnostic");
  entity("switch.trv_demo_child_lock", t, ["Child lock", "Blokada rodzicielska"], "off", {}, "config");
  entity("switch.trv_demo_window_detection", t, ["Open window detection", "Wykrywanie otwartego okna"], "on", {}, "config");
  entity("switch.trv_demo_anti_frost", t, ["Anti-frost", "Ochrona przed zamarzaniem"], "on", {}, "config");
  entity("switch.trv_demo_descaling", t, ["Descaling", "Odkamienianie"], "on", {}, "config");
  entity("number.trv_demo_comfort", t, ["Comfort temperature", "Temperatura komfortowa"], "22", { ...C, min: 10, max: 25, step: 0.5 }, "config");
  entity("number.trv_demo_eco", t, ["Eco temperature", "Temperatura eko"], "17", { ...C, min: 10, max: 20, step: 0.5 }, "config");
  entity("number.trv_demo_manual", t, ["Manual temperature", "Temperatura ręczna"], "20", { ...C, min: 4, max: 35, step: 0.5 }, "config");
  entity("number.trv_demo_fast_heat", t, ["Fast heating duration", "Czas szybkiego grzania"], "30",
    { min: 1, max: 180, step: 1, mode: "box", unit_of_measurement: "min" }, "config");
  entity("number.trv_demo_response", t, ["Response time", "Czas reakcji"], "3",
    { min: 1, max: 5, step: 1, mode: "slider", unit_of_measurement: "min" }, "config");
  entity("number.trv_demo_calibration", t, ["Temperature calibration", "Kalibracja temperatury"], "0",
    { min: -10, max: 10, step: 1, mode: "slider", unit_of_measurement: "°C" }, "config");
}

/* ---------------- purifiers, fans, humidifier */

function appliances() {
  const ON_OFF: Record<string, Text> = { off: ["Off", "Wyłączona"], on: ["On", "Włączona"] };
  const PROBLEM = { device_class: "problem" };
  const MIN = { min: 0, max: 1440, step: 1, mode: "box", unit_of_measurement: "min" };
  const HOURS = { device_class: "duration", unit_of_measurement: "h" };

  // Evaporative Humidifier
  const h = "demo-humidifier";
  entity("humidifier.humidifier_demo", h, "", "on",
    { humidity: 55, current_humidity: 46, min_humidity: 30, max_humidity: 80, mode: "auto" });
  entity("sensor.humidifier_demo_humidity", h, ["Humidity", "Wilgotność"], "46", { device_class: "humidity", unit_of_measurement: "%" });
  entity("sensor.humidifier_demo_temperature", h, ["Temperature", "Temperatura"], "21.5", { device_class: "temperature", unit_of_measurement: "°C" });
  entity("sensor.humidifier_demo_water", h, ["Water level", "Poziom wody"], "medium", {}, null,
    { empty: ["Empty", "Pusty"], low: ["Low", "Niski"], medium: ["Medium", "Średni"], high: ["High", "Wysoki"] });
  entity("binary_sensor.humidifier_demo_tank_removed", h, ["Water tank removed", "Zbiornik wody wyjęty"], "off", PROBLEM);
  entity("binary_sensor.humidifier_demo_tilted", h, ["Tilted", "Przechylenie"], "off", PROBLEM);
  entity("binary_sensor.humidifier_demo_filter_missing", h, ["Filter missing", "Brak filtra"], "off", PROBLEM);
  entity("binary_sensor.humidifier_demo_meter_online", h, ["Bound meter", "Powiązany termometr"], "on",
    { device_class: "connectivity" }, "diagnostic");
  entity("sensor.humidifier_demo_filter_clean", h, ["Time since filter cleaning", "Czas od czyszczenia filtra"], "148", HOURS, "diagnostic");
  entity("sensor.humidifier_demo_filter_replace", h, ["Time since filter replacement", "Czas od wymiany filtra"], "1730", HOURS, "diagnostic");
  entity("switch.humidifier_demo_child_lock", h, ["Child lock", "Blokada rodzicielska"], "off", {}, "config");
  entity("switch.humidifier_demo_protection", h, ["Over-humidify protection", "Ochrona przed przewilżeniem"], "on", {}, "config");
  entity("number.humidifier_demo_threshold", h, ["Over-humidify threshold", "Próg ochrony przed przewilżeniem"], "65",
    { min: 1, max: 99, step: 1, mode: "slider", unit_of_measurement: "%" }, "config");
  entity("switch.humidifier_demo_prompt_sound", h, ["Prompt sound", "Dźwięk powiadomień"], "on", {}, "config");
  entity("switch.humidifier_demo_alarm_sound", h, ["Alarm sound", "Dźwięk alarmu"], "on", {}, "config");
  entity("switch.humidifier_demo_dnd", h, ["Do not disturb", "Nie przeszkadzać"], "on", {}, "config");
  entity("time.humidifier_demo_dnd_start", h, ["Do not disturb start", "Nie przeszkadzać od"], "22:00:00", {}, "config");
  entity("time.humidifier_demo_dnd_end", h, ["Do not disturb end", "Nie przeszkadzać do"], "07:00:00", {}, "config");

  // fans
  const NIGHT = { options: ["off", "soft", "bright"] };
  const NIGHT_LABELS: Record<string, Text> = { off: ["Off", "Wyłączona"], soft: ["Soft", "Przyciemniona"], bright: ["Bright", "Jasna"] };
  const CHARGING = { device_class: "battery_charging" };
  const f = "demo-fan";
  entity("fan.fan_demo", f, "", "on", { percentage: 40, preset_mode: "natural", oscillating: true });
  entity("sensor.fan_demo_battery", f, ["Battery", "Bateria"], "100", BATTERY);
  entity("binary_sensor.fan_demo_charging", f, ["Charging", "Ładowanie"], "off", CHARGING, "diagnostic");
  entity("select.fan_demo_night_light", f, ["Night light", "Lampka nocna"], "off", NIGHT, "config", NIGHT_LABELS);

  const s = "demo-standingfan";
  entity("fan.standing_fan_demo", s, "", "off", { percentage: 30, preset_mode: "normal", oscillating: false });
  entity("sensor.standing_fan_demo_battery", s, ["Battery", "Bateria"], "64", BATTERY);
  entity("binary_sensor.standing_fan_demo_charging", s, ["Charging", "Ładowanie"], "on", CHARGING, "diagnostic");
  entity("switch.standing_fan_demo_horizontal", s, ["Horizontal oscillation", "Oscylacja pozioma"], "off");
  entity("switch.standing_fan_demo_vertical", s, ["Vertical oscillation", "Oscylacja pionowa"], "off");
  entity("select.standing_fan_demo_night_light", s, ["Night light", "Lampka nocna"], "soft", NIGHT, "config", NIGHT_LABELS);
  entity("number.standing_fan_demo_h_angle", s, ["Horizontal oscillation angle", "Kąt oscylacji poziomej"], "60",
    { min: 30, max: 90, step: 30, mode: "slider", unit_of_measurement: "°" }, "config");
  entity("switch.standing_fan_demo_child_lock", s, ["Child lock", "Blokada rodzicielska"], "off", {}, "config");
  entity("switch.standing_fan_demo_display", s, ["Display", "Wyświetlacz"], "on", {}, "config");
  entity("switch.standing_fan_demo_sound", s, ["Key tone", "Dźwięk przycisków"], "on", {}, "config");
  entity("switch.standing_fan_demo_recenter", s, ["Return to centre", "Powrót do środka"], "on", {}, "config");

  const p = "demo-fanpro";
  entity("fan.fan_pro_demo", p, "", "on", { percentage: 55, preset_mode: "hurricane", oscillating: true });
  entity("light.fan_pro_demo_night_light", p, ["Night light", "Lampka nocna"], "off", { color_mode: "onoff", supported_color_modes: ["onoff"] });
  entity("sensor.fan_pro_demo_battery", p, ["Battery", "Bateria"], "82", BATTERY);
  entity("binary_sensor.fan_pro_demo_charging", p, ["Charging", "Ładowanie"], "off", CHARGING, "diagnostic");
  entity("sensor.fan_pro_demo_h_swing", p, ["Horizontal swing angle", "Kąt obrotu w poziomie"], "90", { unit_of_measurement: "°" }, "diagnostic");
  entity("sensor.fan_pro_demo_v_swing", p, ["Vertical swing angle", "Kąt obrotu w pionie"], "60", { unit_of_measurement: "°" }, "diagnostic");
  entity("switch.fan_pro_demo_vertical", p, ["Vertical oscillation", "Oscylacja pionowa"], "on");
  entity("switch.fan_pro_demo_child_lock", p, ["Child lock", "Blokada rodzicielska"], "off", {}, "config");
  entity("switch.fan_pro_demo_beep", p, ["Beep", "Dźwięk"], "on", {}, "config");
  entity("switch.fan_pro_demo_indicator", p, ["Indicator light", "Lampka wskaźnika"], "on", {}, "config");
  entity("switch.fan_pro_demo_h_recenter", p, ["Horizontal return to centre on power-off", "Powrót do środka w poziomie po wyłączeniu"], "on", {}, "config");
  entity("switch.fan_pro_demo_v_recenter", p, ["Vertical return to centre on power-off", "Powrót do środka w pionie po wyłączeniu"], "off", {}, "config");

  // air purifiers
  for (const [dev, slug, table] of [["demo-purifier", "air_purifier_demo", false], ["demo-purifiertable", "air_purifier_table_demo", true]] as const) {
    entity(`fan.${slug}`, dev, "", table ? "off" : "on", { percentage: 50, preset_mode: "auto" });
    entity(`light.${slug}_light`, dev, ["Light", "Światło"], "on", { brightness: 128, color_mode: "rgb", supported_color_modes: ["rgb"] });
    entity(`sensor.${slug}_pm25`, dev, "PM2.5", table ? "4" : "12", { device_class: "pm25", unit_of_measurement: "µg/m³" });
    entity(`sensor.${slug}_air_quality`, dev, ["Air quality", "Jakość powietrza"], table ? "excellent" : "good", {}, null,
      { excellent: ["Excellent", "Doskonała"], good: ["Good", "Dobra"], moderate: ["Moderate", "Umiarkowana"], unhealthy: ["Poor", "Zła"] });
    entity(`binary_sensor.${slug}_filter_door`, dev, ["Filter door", "Klapka filtra"], "off", { device_class: "door" });
    entity(`binary_sensor.${slug}_voc_fault`, dev, ["VOC sensor fault", "Awaria czujnika VOC"], "off", PROBLEM, "diagnostic");
    entity(`binary_sensor.${slug}_pm25_fault`, dev, ["PM2.5 sensor fault", "Awaria czujnika PM2.5"], "off", PROBLEM, "diagnostic");
    entity(`binary_sensor.${slug}_fan_fault`, dev, ["Fan fault", "Awaria wentylatora"], "off", PROBLEM, "diagnostic");
    entity(`sensor.${slug}_filter`, dev, ["Filter usage", "Zużycie filtra"], "412", HOURS, "diagnostic");
    entity(`number.${slug}_off_timer`, dev, ["Off timer", "Wyłącznik czasowy"], table ? "0" : "45", MIN);
    entity(`switch.${slug}_child_lock`, dev, ["Child lock", "Blokada rodzicielska"], "off", {}, "config");
    entity(`switch.${slug}_beep`, dev, ["Beep", "Dźwięk"], "on", {}, "config");
    entity(`select.${slug}_indicator`, dev, ["Indicator light", "Lampka wskaźnika"], "auto",
      { options: ["off", "on", "auto"] }, "config", { ...ON_OFF, auto: ["Auto (light sensor)", "Auto (czujnik światła)"] });
    entity(`button.${slug}_reset_filter`, dev, ["Reset filter", "Zresetuj filtr"], "unknown", {}, "config");
    if (table) entity(`switch.${slug}_wireless_charging`, dev, ["Wireless charging", "Ładowanie bezprzewodowe"], "on", {}, "config");
  }
}

function setEntity(id: string, state: string, attributes: Record<string, any> = {}) {
  const e = ENTITIES[id];
  if (!e) return;
  e.state = state;
  Object.assign(e.attributes, attributes);
  changed();
}

function toState(id: string, e: DemoEntity): HassEntityState {
  const device = DEVICES.find((d) => d.device_id === e.device)!.name;
  const name = tr(e.name);
  return {
    entity_id: id,
    state: e.state,
    attributes: { ...e.attributes, friendly_name: name ? `${device} ${name}` : device },
    last_changed: now,
    last_updated: now,
  };
}

/* ---------------- simulated sensors (correction tab) */

type SensorCb = (msg: { sensors: SensorPayload[]; full?: boolean }) => void;

const sensors: Record<string, SensorPayload> = {
  demo_thermo: {
    entry_id: "demo_thermo", name: "Thermo-Hygrometer (demo)", model: "WoIOSensorTH", available: true,
    device_calibration: true,
    device_calibration_value: null,
    values: {
      temperature: { raw: 21.6, offset: 0, entity_id: "sensor.thermo_demo_temperature" },
      humidity: { raw: 47, offset: 0, entity_id: "sensor.thermo_demo_humidity" },
    },
  },
  demo_hub2: {
    entry_id: "demo_hub2", name: "Hub 2 (demo)", model: "WoHub2", available: true,
    device_calibration: false,
    device_calibration_value: null,
    values: {
      temperature: { raw: 21.9, offset: 0, entity_id: "sensor.hub2_demo_temperature" },
      humidity: { raw: 44, offset: 0, entity_id: "sensor.hub2_demo_humidity" },
    },
  },
  demo_co2: {
    entry_id: "demo_co2", name: "Meter Pro CO2 (demo)", model: "WoTHPc", available: true,
    device_calibration: false,
    device_calibration_value: null,
    values: {
      temperature: { raw: 22.3, offset: 0, entity_id: "sensor.co2_demo_temperature" },
      humidity: { raw: 41, offset: 0, entity_id: "sensor.co2_demo_humidity" },
      co2: { raw: 820, offset: 0, entity_id: "sensor.co2_demo_co2" },
    },
  },
};
/** correction stored "in" the demo thermo-hygrometer */
const devcal = { temperature: 0.3, humidity: 0 };
const sensorSubs = new Set<SensorCb>();
const pushSensor = (id: string) => sensorSubs.forEach((cb) => cb({ sensors: [structuredClone(sensors[id])] }));

/** Entity state = what HA would show: the reading plus the HA offset. */
function syncSensorEntities(id: string) {
  const s = sensors[id];
  for (const [key, v] of Object.entries(s.values)) {
    if (!v?.entity_id || v.raw === null) continue;
    const value = v.raw + v.offset;
    setEntity(v.entity_id, key === "temperature" ? value.toFixed(1) : String(Math.round(value)));
  }
}

function sensorOp(msg: Record<string, any>) {
  const s = sensors[msg.entry_id];
  if (!s) throw new Error("Device not found");
  if (msg.type === `${WS}/sensors/set_offset`) {
    const [lo, hi] = OFFSET_LIMITS[msg.key];
    const offset = Math.round(Math.max(lo, Math.min(hi, Number(msg.offset))) * 100) / 100;
    s.values[msg.key as "temperature"]!.offset = offset;
    syncSensorEntities(msg.entry_id);
    pushSensor(msg.entry_id);
    return { offset, sensor: structuredClone(s) };
  }
  // device_calibration: the sensor applies a new correction to what it advertises
  if (msg.action === "set" || msg.action === "reset") {
    for (const k of ["temperature", "humidity"] as const) {
      const next = msg.action === "reset" ? 0 : (msg[k] ?? devcal[k]);
      const v = s.values[k]!;
      v.raw = Math.round(((v.raw ?? 0) - devcal[k] + next) * 10) / 10;
      devcal[k] = next;
    }
    syncSensorEntities(msg.entry_id);
  }
  s.device_calibration_value = { ...devcal };
  pushSensor(msg.entry_id);
  return { calibration: { ...devcal }, sensor: structuredClone(s) };
}

/* ---------------- lock history (what the event entity would record) */

interface HistoryRow {
  time: string;
  type: string;
  source?: string;
  credential?: string;
  credential_id?: number;
}

const lockHistory: HistoryRow[] = [
  { time: iso(Date.now() - 2 * 3600e3), type: "unlocked", source: "keypad", credential: "passcode", credential_id: 3 },
  { time: iso(Date.now() - 3 * 3600e3), type: "locked", source: "auto_lock" },
  { time: iso(Date.now() - 26 * 3600e3), type: "door_left_open" },
  { time: iso(Date.now() - 27 * 3600e3), type: "unlocked", source: "manual" },
];

function lockEvent(type: string, extra: Partial<HistoryRow> = {}) {
  const row = { time: iso(Date.now()), type, ...extra };
  lockHistory.unshift(row);
  setEntity("event.lock_ultra_demo_history", row.time, { event_type: type, ...extra });
}

/* ---------------- simulated keypad */

const NO_END = "2100-01-01T00:00:00+00:00";
type KeypadCb = (msg: { keypads: KeypadPayload[]; full?: boolean }) => void;

const kp = {
  data: {
    entry_id: "demo_keypad", name: "Keypad (demo)", model: "WoKeypad", type: "keypad", available: true,
    credentials_manager: "ha" as "ha" | "app" | null,
    passcode_types: ["permanent", "time_limited", "one_time", "emergency", "periodic"],
    state: {
      battery: 76, firmware: 1.2, lockout: false, passcode_locked_out: false, nfc_locked_out: false,
      tamper_alarm: false, duress_alarm: false, keypad_enabled: true, tamper_alarm_enabled: true,
      sound_enabled: true, backlight_mode: "auto", backlight_level: 1, lock_button_mode: "timed",
      lock_button_time: 30, passcodes_count: 2, nfc_cards_count: 1,
    },
    passcodes: {
      3: { name: "Family", type: "permanent", start: iso(Date.now() - 90 * DAY), end: NO_END },
      5: { name: "Cleaner", type: "periodic", weekdays: [1, 4], begin_minute: 540, end_minute: 720 },
    } as Record<string, Credential>,
    cards: { 1: { name: "Key fob", type: "permanent", start: iso(Date.now() - 30 * DAY), end: NO_END } } as Record<string, Credential>,
  } as KeypadPayload,
  log: [
    { time: iso(Date.now() - 2 * 3600e3), type: "unlocked", source: "passcode", credential_id: 3, credential_name: "Family" },
    { time: iso(Date.now() - 5 * 3600e3), type: "verification_failed", source: "passcode", credential_id: null, unknown_credential: true },
    { time: iso(Date.now() - 9 * 3600e3), type: "unlocked", source: "nfc", credential_id: 1, credential_name: "Key fob" },
    { time: iso(Date.now() - 20 * 3600e3), type: "locked", source: "lock_button" },
  ] as HistoryRecord[],
  historyId: "event.keypad_demo_keypad_history",
  /** entity id prefix of the demo device ("select.<prefix>_detection_trigger") */
  prefix: "keypad_demo",
  subs: new Set<KeypadCb>(),
  nextIndex: 6,
  nfc: null as null | { polls: number; tapped?: boolean },
  bio: null as null | { kind: string; polls: number },
  push() {
    for (const cb of this.subs) cb({ keypads: [structuredClone(this.data)] });
  },
  record(type: string, source: string, extra: Partial<HistoryRecord> = {}) {
    const row = { time: iso(Date.now()), type, source, ...extra };
    this.log.unshift(row);
    setEntity(this.historyId, row.time, { event_type: type, ...row });
  },
  credential(d: Record<string, any>): Credential {
    return {
      name: d.name || "",
      type: d.type,
      start: d.start ? iso(new Date(d.start).getTime()) : iso(Date.now()),
      end: d.end ? iso(new Date(d.end).getTime()) : NO_END,
    };
  },
  op(op: string, d: Record<string, any>): unknown {
    const s = this.data.state;
    switch (op) {
      case "refresh":
        return { passcodes: s.passcodes_count, nfc_cards: s.nfc_cards_count };
      case "action":
        if (d.action === "cancel_passcode_lockout") s.passcode_locked_out = false;
        if (d.action === "cancel_nfc_lockout") s.nfc_locked_out = false;
        if (d.action === "clear_tamper_alarm") s.tamper_alarm = false;
        if (d.action === "cancel_duress_alarm") s.duress_alarm = false;
        s.lockout = !!(s.passcode_locked_out || s.nfc_locked_out);
        return null;
      case "add_passcode": {
        if (!/^\d{6,12}$/.test(String(d.code))) throw new Error("ValueError: passcode must be 6-12 digits");
        if (["time_limited", "one_time"].includes(d.type) && !d.end) throw new Error("ValueError: this passcode type needs an end time");
        if (d.type === "periodic" && !(d.weekdays || []).length) throw new Error("ValueError: select at least one weekday");
        const index = this.nextIndex++;
        this.data.passcodes[index] = {
          ...this.credential(d),
          ...(d.type === "periodic" ? { weekdays: d.weekdays, begin_minute: d.begin_minute, end_minute: d.end_minute } : {}),
        };
        s.passcodes_count = (s.passcodes_count ?? 0) + 1;
        return { index };
      }
      case "delete_passcode":
        delete this.data.passcodes[d.index];
        s.passcodes_count = Math.max(0, (s.passcodes_count ?? 1) - 1);
        return null;
      case "set_manager":
        this.data.credentials_manager = d.manager;
        return null;
      case "rename": {
        const list = this.data[d.kind as "passcodes" | "cards"];
        (list[d.index] ??= { name: "", type: "unknown" }).name = d.name;
        return null;
      }
      case "nfc_start":
        this.nfc = { polls: 0 };
        return { index: Math.max(1, ...Object.keys(this.data.cards).map(Number)) + 1 };
      case "nfc_status":
        // the card "arrives" after ~3 s, or right after the demo button is used
        if (this.nfc) this.nfc.polls++;
        return { status: !this.nfc ? "idle" : this.nfc.tapped || this.nfc.polls >= 4 ? "success" : "idle" };
      case "nfc_finish":
        this.data.cards[d.index] = this.credential(d);
        s.nfc_cards_count = (s.nfc_cards_count ?? 0) + 1;
        this.nfc = null;
        return { index: d.index };
      case "bio_start": {
        const items = this.data.biometrics![d.kind].items;
        this.bio = { kind: d.kind, polls: 0 };
        return { index: Math.max(-1, ...Object.keys(items).map(Number)) + 1 };
      }
      case "bio_status": {
        // the demo user presents the finger / face: a few polls, then success
        const b = this.bio!;
        b.polls++;
        if (b.kind === "fingerprint") return { status: b.polls > 4 ? "success" : "idle", step: Math.min(b.polls, 4), step_error: b.polls === 2 };
        const hints = b.kind === "palm_vein" ? [null, "palm_back", "dry_palm", null] : [null, "closer", "turn_left", null];
        return { status: b.polls > 3 ? "success" : "idle", hint: hints[b.polls] ?? null };
      }
      case "bio_finish":
        this.data.biometrics![d.kind].items[d.index] = this.credential(d);
        this.bio = null;
        return { index: d.index };
      case "bio_cancel":
        this.bio = null;
        return null;
      case "bio_delete":
        delete this.data.biometrics![d.kind].items[d.index];
        return null;
      case "passcode_scan":
      case "nfc_scan": {
        // the demo keypad also holds a passcode #4 added in the SwitchBot app
        const list = this.data[op === "nfc_scan" ? "cards" : "passcodes"];
        if (op === "passcode_scan") list[4] ??= { name: "", type: "unknown" };
        return { found: Object.keys(list).map(Number), count: Object.keys(list).length };
      }
      case "schedule_read":
        // what the demo keypad holds: weekday mornings and a disabled weekend period
        this.data.schedule ??= [
          { enabled: true, days: [0, 1, 2, 3, 4], start: 6 * 60 + 30, end: 9 * 60 },
          { enabled: false, days: [5, 6], start: 22 * 60, end: 2 * 60 },
        ];
        return null;
      case "schedule_write": {
        const periods = d.periods as SchedulePeriod[];
        if (s.detection_trigger === "schedule" && !d.use && !periods.some((p) => p.enabled))
          throw new Error("demo: the custom trigger needs an enabled period");
        this.data.schedule = structuredClone(periods);
        if (d.use) {
          if (!periods.some((p) => p.enabled)) throw new Error("demo: add an enabled schedule period first");
          s.detection_trigger = "schedule";
          setEntity(`select.${this.prefix}_detection_trigger`, "schedule");
        }
        return null;
      }
      case "nfc_delete":
        delete this.data.cards[d.index];
        s.nfc_cards_count = Math.max(0, (s.nfc_cards_count ?? 1) - 1);
        return null;
      default:
        throw new Error(`demo: unknown op ${op}`);
    }
  },
};

/** Keypad Vision on firmware 2.8: no periodic passcodes before firmware 2.9. */
const kpv: typeof kp = {
  ...kp,
  data: {
    entry_id: "demo_keypad_vision", name: "Keypad Vision (demo)", model: "Keypad Vision", type: "keypad_vision",
    available: true, passcode_types: ["permanent", "time_limited", "one_time", "emergency"],
    credentials_manager: null,  // not chosen yet: the tabs ask first
    schedule_supported: true, schedule: null,
    biometrics: {
      fingerprint: {
        types: ["permanent", "time_limited", "emergency"],
        items: { 1: { name: "Anna, right thumb", type: "permanent", start: iso(Date.now() - 30 * DAY), end: NO_END } } as Record<string, Credential>,
      },
      face: {
        types: ["permanent", "time_limited"],
        items: { 0: { name: "Marta", type: "time_limited", start: iso(Date.now() - DAY), end: iso(Date.now() + 20 * DAY) } } as Record<string, Credential>,
      },
    },
    state: {
      battery: 64, battery_charging: true, firmware: 2.8, lockout: false, passcode_locked_out: false,
      nfc_locked_out: false, fingerprint_locked_out: false, tamper_alarm: false, duress_alarm: false,
      keypad_enabled: true, tamper_alarm_enabled: true, lock_button_mode: "always", lock_button_time: 0,
      passcodes_count: 1, nfc_cards_count: 1, supports_fingerprint: true, high_temperature: false,
      frequent_wakeups: true, detection_trigger: "auto",
    },
    passcodes: { 1: { name: "Guests", type: "time_limited", start: iso(Date.now() - 2 * DAY), end: iso(Date.now() + 5 * DAY) } } as Record<string, Credential>,
    cards: { 2: { name: "Badge", type: "permanent", start: iso(Date.now() - 60 * DAY), end: NO_END } } as Record<string, Credential>,
  } as KeypadPayload,
  log: [
    { time: iso(Date.now() - 1 * 3600e3), type: "unlocked", source: "face", credential_id: 1 },
    { time: iso(Date.now() - 3 * 3600e3), type: "doorbell", source: "doorbell" },
    { time: iso(Date.now() - 4 * 3600e3), type: "verification_failed", source: "fingerprint", credential_id: null, unknown_credential: true },
    { time: iso(Date.now() - 6 * 3600e3), type: "unlocked", source: "fingerprint", credential_id: 3 },
    { time: iso(Date.now() - 8 * 3600e3), type: "unlocked", source: "nfc", credential_id: 2, credential_name: "Badge" },
    { time: iso(Date.now() - 12 * 3600e3), type: "expired_credential", source: "passcode", credential_id: 4 },
    { time: iso(Date.now() - 22 * 3600e3), type: "locked", source: "lock_button" },
  ] as HistoryRecord[],
  historyId: "event.keypad_vision_demo_keypad_history",
  prefix: "keypad_vision_demo",
  nextIndex: 5,
  nfc: null,
};
/** Keypad Vision Pro on firmware 3.2: periodic codes, palm veins, the schedule in use. */
const kpvp: typeof kp = {
  ...kp,
  data: {
    entry_id: "demo_keypad_vision_pro", name: "Keypad Vision Pro (demo)", model: "Keypad Vision Pro", type: "keypad_vision_pro",
    available: true, passcode_types: ["permanent", "time_limited", "one_time", "emergency", "periodic"],
    credentials_manager: "ha",
    schedule_supported: true,
    schedule: [
      { enabled: true, days: [0, 1, 2, 3, 4, 5, 6], start: 7 * 60, end: 23 * 60 },
    ],
    biometrics: {
      fingerprint: {
        types: ["permanent", "time_limited", "emergency"],
        items: { 0: { name: "Tomek, index", type: "permanent", start: iso(Date.now() - 90 * DAY), end: NO_END } } as Record<string, Credential>,
      },
      face: {
        types: ["permanent", "time_limited"],
        items: {} as Record<string, Credential>,
      },
      palm_vein: {
        types: ["permanent", "time_limited"],
        items: {
          0: { name: "Tomek", type: "permanent", start: iso(Date.now() - 90 * DAY), end: NO_END },
          1: { name: "Ola", type: "permanent", start: iso(Date.now() - 40 * DAY), end: NO_END },
        } as Record<string, Credential>,
      },
    },
    state: {
      battery: 88, battery_charging: false, firmware: 3.2, lockout: false, passcode_locked_out: false,
      nfc_locked_out: false, fingerprint_locked_out: false, tamper_alarm: false, duress_alarm: false,
      keypad_enabled: true, tamper_alarm_enabled: true, lock_button_mode: "timed", lock_button_time: 30,
      passcodes_count: 2, nfc_cards_count: 0, supports_fingerprint: true, high_temperature: false,
      frequent_wakeups: false, detection_trigger: "schedule",
    },
    passcodes: {
      1: { name: "Cleaner", type: "periodic", start: iso(Date.now() - 10 * DAY), end: NO_END, weekdays: [1, 3], begin_minute: 9 * 60, end_minute: 13 * 60 },
      2: { name: "Family", type: "permanent", start: iso(Date.now() - 90 * DAY), end: NO_END },
    } as Record<string, Credential>,
    cards: {} as Record<string, Credential>,
  } as KeypadPayload,
  log: [
    { time: iso(Date.now() - 0.5 * 3600e3), type: "unlocked", source: "palm_vein", credential_id: 1 },
    { time: iso(Date.now() - 2 * 3600e3), type: "unlocked", source: "palm_vein", credential_id: 0 },
    { time: iso(Date.now() - 5 * 3600e3), type: "verification_failed", source: "palm_vein", credential_id: null, unknown_credential: true },
    { time: iso(Date.now() - 7 * 3600e3), type: "unlocked", source: "passcode", credential_id: 1 },
    { time: iso(Date.now() - 9 * 3600e3), type: "unlocked", source: "fingerprint", credential_id: 0 },
    { time: iso(Date.now() - 20 * 3600e3), type: "locked", source: "lock_button" },
  ] as HistoryRecord[],
  historyId: "event.keypad_vision_pro_demo_keypad_history",
  prefix: "keypad_vision_pro_demo",
  nextIndex: 3,
  nfc: null,
  bio: null,
};
const KEYPADS: Record<string, typeof kp> = { demo_keypad: kp, demo_keypad_vision: kpv, demo_keypad_vision_pro: kpvp };

/* ---------------- demo bar buttons */

export type DemoEvent = "code" | "card" | "wrong" | "tamper";

export const DEMO_EVENTS: Record<DemoEvent, () => void> = {
  code: () => {
    const [idx, item] = Object.entries(kp.data.passcodes)[0] || [];
    kp.record("unlocked", "passcode", { credential_id: idx ? Number(idx) : null, credential_name: item?.name });
    demoKeypadUnlock();
    lockEvent("unlocked", { source: "keypad", credential: "passcode", credential_id: idx ? Number(idx) : undefined });
    kp.push();
  },
  card: () => {
    if (kp.nfc) {
      kp.nfc.tapped = true;
      return;
    }
    const [idx, item] = Object.entries(kp.data.cards)[0] || [];
    kp.record("unlocked", "nfc", { credential_id: idx ? Number(idx) : null, credential_name: item?.name });
    kp.push();
  },
  wrong: () => {
    for (let i = 0; i < 3; i++) kp.record("verification_failed", "passcode", { credential_id: null, unknown_credential: true });
    kp.record("locked_out", "alarm");
    Object.assign(kp.data.state, { lockout: true, passcode_locked_out: true });
    kp.push();
  },
  tamper: () => {
    kp.record("tamper", "alarm");
    kp.data.state.tamper_alarm = true;
    kp.push();
  },
};

/* ---------------- hass wrapper */

const isDemoEntry = (id: unknown) => typeof id === "string" && id.startsWith("demo_");

const coverTimers: Record<string, number> = {};

/** Cover moves 10 % every 300 ms; stop freezes it where it is. */
function moveCover(id: string, service: string) {
  const e = ENTITIES[id];
  clearInterval(coverTimers[id]);
  if (service.startsWith("stop")) {
    const value = e.attributes.current_position ?? e.attributes.current_tilt_position;
    setEntity(id, value === 0 ? "closed" : "open");
    return;
  }
  const opening = service.startsWith("open");
  const key = "current_position" in e.attributes ? "current_position" : "current_tilt_position" in e.attributes ? "current_tilt_position" : null;
  if (!key) {
    // garage door: no position, just opening / closing for 3 s
    setEntity(id, opening ? "opening" : "closing");
    coverTimers[id] = window.setTimeout(() => setEntity(id, opening ? "open" : "closed"), 3000);
    return;
  }
  setEntity(id, opening ? "opening" : "closing");
  coverTimers[id] = window.setInterval(() => {
    const next = Math.max(0, Math.min(100, e.attributes[key] + (opening ? 10 : -10)));
    if (next === 0 || next === 100) {
      clearInterval(coverTimers[id]);
      setEntity(id, next === 0 ? "closed" : "open", { [key]: next });
    } else setEntity(id, opening ? "opening" : "closing", { [key]: next });
  }, 300);
}

function demoService(domain: string, service: string, data: Record<string, any>) {
  const id = data.entity_id as string;
  const e = ENTITIES[id];
  if (!e) return false;
  if ((domain === "cover" || domain === "button") && coverService(domain, service, data)) return true;
  if (lightService(domain, service, data)) return true;
  if (domain === "switch") setEntity(id, service === "turn_on" ? "on" : "off");
  else if (domain === "select") setEntity(id, data.option);
  else if (domain === "number") setEntity(id, String(data.value));
  else if (domain === "time") setEntity(id, data.time);
  else if (domain === "button") setEntity(id, iso(Date.now()));
  else if (["light", "fan", "humidifier"].includes(domain)) setEntity(id, service === "turn_on" ? "on" : "off");
  else if (domain === "cover") moveCover(id, service);
  else if (domain === "climate") {
    if (service === "set_temperature") {
      setEntity(id, e.state, { temperature: data.temperature });
      // the valve follows: open while the room is colder than the target
      setEntity("binary_sensor.trv_demo_valve", data.temperature > e.attributes.current_temperature ? "on" : "off");
      setEntity(id, e.state, { hvac_action: data.temperature > e.attributes.current_temperature ? "heating" : "idle" });
    } else if (service === "set_hvac_mode") setEntity(id, data.hvac_mode, { hvac_action: data.hvac_mode === "off" ? "off" : "heating" });
  }
  else if (domain === "vacuum") {
    if (service === "start") setEntity(id, "cleaning");
    else {
      setEntity(id, "returning");
      setTimeout(() => setEntity(id, "docked"), 3000);
    }
  } else if (domain === "lock" && demoLockService(id, service)) {
    if (id === "lock.lock_ultra_demo") lockEvent(service === "lock" ? "locked" : "unlocked", { source: "app" });
  } else if (domain === "lock") setEntity(id, service === "lock" ? "locked" : "unlocked");
  return true;
}

export function demoHass(real: HomeAssistant): HomeAssistant {
  const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

  const callWS = async (msg: Record<string, any>): Promise<any> => {
    switch (msg.type) {
      case `${WS}/panel/devices`:
        return { devices: DEVICES, offset_limits: OFFSET_LIMITS, demo: true };
      case `${WS}/sensors/set_offset`:
      case `${WS}/sensors/device_calibration`:
        await delay(msg.type === `${WS}/sensors/set_offset` ? 150 : 700);
        return sensorOp(msg);
      case `${WS}/covers/action`:
        await delay(200);
        return coverAction(msg);
      case `${WS}/calibration/action`:
        await delay(250);
        return demoLockAction(msg as any);
      case `${WS}/purifier/schedules`:
        await delay(250);
        if (msg.delete) {
          if (purifierSchedules.length <= 1 || JSON.stringify(purifierSchedules) !== JSON.stringify(msg.delete.expected)
              || !purifierSchedules[msg.delete.index]) throw new Error("Schedules changed");
          const last = purifierSchedules.pop()!;
          if (msg.delete.index < purifierSchedules.length) purifierSchedules[msg.delete.index] = last;
        } else if (msg.create) {
          if (purifierSchedules.length >= 5 || JSON.stringify(purifierSchedules) !== JSON.stringify(msg.create.expected)) {
            throw new Error("Schedules changed or limit reached");
          }
          purifierSchedules.push(structuredClone(msg.create.schedule));
        } else if (msg.update) {
          if (JSON.stringify(purifierSchedules[msg.update.index]) !== JSON.stringify(msg.update.expected)) {
            throw new Error("Schedule changed");
          }
          purifierSchedules[msg.update.index] = structuredClone(msg.update.schedule);
        }
        return structuredClone(purifierSchedules);
      case `${WS}/keypad/op`: {
        await delay(msg.op === "nfc_status" || msg.op === "rename" ? 50 : 450);
        const sim = KEYPADS[msg.entry_id] ?? kp;
        const result = sim.op(msg.op, msg.data || {});
        setTimeout(() => sim.push(), 0);
        return { result, keypad: structuredClone(sim.data) };
      }
      case "history/history_during_period": {
        const ids: string[] = msg.entity_ids || [];
        if (!ids.every((id) => id in ENTITIES)) return {};
        const keypadLog = Object.values(KEYPADS).find((k) => k.historyId === ids[0])?.log;
        const rows = /^event\.lock_.*_history$/.test(ids[0]) ? lockHistory : keypadLog ?? [];
        return {
          [ids[0]]: [...rows].reverse().map((r) => ({
            s: r.time,
            lu: new Date(r.time).getTime() / 1000,
            a: { event_type: r.type, ...r },
          })),
        };
      }
      default:
        // nothing of the integration reaches the real Home Assistant in demo mode
        if (isDemoEntry(msg.entry_id) || String(msg.type).startsWith(`${WS}/`)) {
          throw new Error("Not available in demo mode");
        }
        return real.callWS(msg);
    }
  };

  const subscribeMessage = async (cb: (msg: any) => void, msg: Record<string, any>) => {
    if (msg.type === `${WS}/sensors/subscribe`) {
      sensorSubs.add(cb);
      setTimeout(() => cb({ sensors: Object.values(sensors).map((x) => structuredClone(x)), full: true }), 10);
      return () => {
        sensorSubs.delete(cb);
      };
    }
    if (msg.type === `${WS}/calibration/subscribe`) {
      const unsub = demoLockSubscribe(msg.entry_id, cb);
      if (unsub) return unsub;
    }
    if (msg.type === `${WS}/covers/subscribe`) {
      const unsub = coverSubscribe(msg.entry_id, cb);
      if (unsub) return unsub;
    }
    if (msg.type === `${WS}/keypad/subscribe`) {
      kp.subs.add(cb);
      setTimeout(() => cb({ keypads: Object.values(KEYPADS).map((k) => structuredClone(k.data)), full: true }), 10);
      return () => {
        kp.subs.delete(cb);
      };
    }
    if (String(msg.type).startsWith(`${WS}/`)) throw new Error("Not available in demo mode");
    return real.connection.subscribeMessage(cb, msg);
  };

  pl = (real.locale?.language || real.language || "en").startsWith("pl");
  // the panel only looks at SwitchBot entities: in demo mode those are the demo ones
  const entities: Record<string, HassEntityRegistryEntry> = Object.fromEntries(
    Object.entries(real.entities ?? {}).filter(([, e]) => e.platform !== WS),
  );
  const states: Record<string, HassEntityState> = { ...real.states };
  for (const [id, e] of Object.entries(ENTITIES)) {
    states[id] = toState(id, e);
    entities[id] = { entity_id: id, device_id: e.device, platform: WS, entity_category: e.category,
      translation_key: e.key };
  }

  const formatEntityState = (stateObj: HassEntityState, state?: string): string => {
    const e = ENTITIES[stateObj.entity_id];
    if (!e) return real.formatEntityState ? real.formatEntityState(stateObj, state) : (state ?? stateObj.state);
    const value = state ?? stateObj.state;
    if (e.labels?.[value]) return tr(e.labels[value]);
    try {
      if (real.formatEntityState) return real.formatEntityState(stateObj, state);
    } catch {
      /* demo entity unknown to HA's formatters */
    }
    if (stateObj.attributes.device_class === "timestamp" && !Number.isNaN(Date.parse(value))) {
      return new Date(value).toLocaleString(pl ? "pl-PL" : "en-GB", { dateStyle: "medium", timeStyle: "short" });
    }
    const unit = stateObj.attributes.unit_of_measurement;
    return unit ? `${value} ${unit}` : value;
  };

  const formatEntityAttributeValue = (stateObj: HassEntityState, attribute: string, value?: unknown): string => {
    const v = value ?? stateObj.attributes[attribute];
    const label = attribute === "effect" ? lightEffectLabel(stateObj.entity_id, String(v)) : undefined;
    if (label) return tr(label);
    if (real.formatEntityAttributeValue && !ENTITIES[stateObj.entity_id]) {
      return real.formatEntityAttributeValue(stateObj, attribute, value);
    }
    return String(v ?? "");
  };

  const connection = new Proxy(real.connection, {
    get(c, p) {
      if (p === "subscribeMessage") return subscribeMessage;
      const v = (c as any)[p];
      return typeof v === "function" ? v.bind(c) : v;
    },
  });

  return new Proxy(real, {
    get(target, prop) {
      switch (prop) {
        case "callWS":
          return callWS;
        case "connection":
          return connection;
        case "states":
          return states;
        case "entities":
          return entities;
        case "formatEntityState":
          return formatEntityState;
        case "formatEntityAttributeValue":
          return formatEntityAttributeValue;
        case "sbDemo":
          return true;
        case "sbDemoEvent":
          return coverEvent;
        case "sbDemoLockEvent":
          return demoLockEvent;
        case "callService":
          return async (domain: string, service: string, data: Record<string, any> = {}) => {
            if (demoService(domain, service, data)) {
              await delay(300);
              return;
            }
            return target.callService(domain, service, data);
          };
        default: {
          const v = (target as any)[prop];
          return typeof v === "function" ? v.bind(target) : v;
        }
      }
    },
  });
}
