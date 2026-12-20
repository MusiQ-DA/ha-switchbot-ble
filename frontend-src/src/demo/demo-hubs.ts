/**
 * Demo hubs (docs/hubs.md): Hub 2 with an active humidity alert, Hub Mini
 * Matter with its sensor cable missing and Hub 3 with its screen settings.
 * Their Correction tab is served by the sensor simulator in demo-sensors.ts.
 */

import type { SensorPayload } from "../types";
import { FEATURES, PROBLEM, demoDevice, entity, now, type DemoFamily, type Text } from "./demo-core";

const SENSOR = { ...FEATURES, correction: true, device_calibration: true };

const DEVICES = [
  demoDevice({
    entry_id: "demo_hub2", device_id: "demo-hub2", name: "Hub 2 (demo)",
    address: "DE:MO:00:00:00:08", available: true, kind: "sensor", features: SENSOR,
  }, "hub2", ["WoHub2", "Hub 2"]),
  demoDevice({
    entry_id: "demo_hub3", device_id: "demo-hub3", name: "Hub 3 (demo)",
    address: "DE:MO:00:00:00:09", available: true, kind: "sensor", features: SENSOR,
  }, "hub3", ["Hub3", "Hub 3"]),
  demoDevice({
    entry_id: "demo_hubmini", device_id: "demo-hubmini", name: "Hub Mini Matter (demo)",
    address: "DE:MO:00:00:00:0A", available: true, kind: "sensor", features: SENSOR,
  }, "hubmini_matter", ["HubMini Matter", "Hub Mini Matter"]),
];

/** The hubs' readings, for the sensor simulator. */
export const HUB_SENSORS: Record<string, SensorPayload> = {
  demo_hub2: {
    entry_id: "demo_hub2", name: "Hub 2 (demo)", model: "WoHub2", available: true,
    device_calibration: true,
    device_calibration_value: null,
    values: {
      temperature: { raw: 21.9, offset: 0, entity_id: "sensor.hub2_demo_temperature" },
      humidity: { raw: 64, offset: 0, entity_id: "sensor.hub2_demo_humidity" },
    },
  },
  demo_hub3: {
    entry_id: "demo_hub3", name: "Hub 3 (demo)", model: "Hub3", available: true,
    device_calibration: true,
    device_calibration_value: null,
    values: {
      temperature: { raw: 22.4, offset: 0, entity_id: "sensor.hub3_demo_temperature" },
      humidity: { raw: 48, offset: 0, entity_id: "sensor.hub3_demo_humidity" },
    },
  },
  demo_hubmini: {
    // the sensor cable is not plugged in: no reading to correct
    entry_id: "demo_hubmini", name: "Hub Mini Matter (demo)", model: "HubMini Matter", available: true,
    device_calibration: true,
    device_calibration_value: null,
    values: {
      temperature: { raw: null, offset: 0, entity_id: "sensor.hubmini_demo_temperature" },
      humidity: { raw: null, offset: 0, entity_id: "sensor.hubmini_demo_humidity" },
    },
  },
};

function setup() {
  const TEMP = { device_class: "temperature", unit_of_measurement: "°C", state_class: "measurement" };
  const HUM = { device_class: "humidity", unit_of_measurement: "%", state_class: "measurement" };
  const ALERT = { device_class: "enum", options: ["none", "low", "high", "other"] };
  const ALERT_LABELS: Record<string, Text> = {
    none: ["None", "Brak"], low: ["Below the low limit", "Poniżej dolnego progu"],
    high: ["Above the high limit", "Powyżej górnego progu"], other: ["Other", "Inny"],
  };
  const UNIT = { options: ["celsius", "fahrenheit"] };
  const UNIT_LABELS: Record<string, Text> = { celsius: "°C", fahrenheit: "°F" };
  const PANEL = { min: 1, max: 100, step: 1, mode: "slider", unit_of_measurement: "%" };
  /** What every hub has: the reading with the sensor flag, alerts, unit, do-not-disturb. */
  const common = (dev: string, slug: string, temp: string, hum: string, fault: boolean,
    alerts: [string, string]) => {
    entity(`sensor.${slug}_temperature`, dev, ["Temperature", "Temperatura"], temp, TEMP);
    entity(`sensor.${slug}_humidity`, dev, ["Humidity", "Wilgotność"], hum, HUM);
    entity(`sensor.${slug}_temperature_alert`, dev, ["Temperature alert", "Alarm temperatury"], alerts[0], ALERT, null, ALERT_LABELS);
    entity(`sensor.${slug}_humidity_alert`, dev, ["Humidity alert", "Alarm wilgotności"], alerts[1], ALERT, null, ALERT_LABELS);
    entity(`binary_sensor.${slug}_climate_sensor_fault`, dev, ["Temperature and humidity sensor", "Czujnik temperatury i wilgotności"],
      fault ? "on" : "off", PROBLEM, "diagnostic");
    entity(`select.${slug}_temperature_unit`, dev, ["Temperature unit", "Jednostka temperatury"], "celsius", UNIT, "config", UNIT_LABELS);
    entity(`switch.${slug}_dnd`, dev, ["Do not disturb", "Nie przeszkadzać"], "on", {}, "config");
    entity(`time.${slug}_dnd_start`, dev, ["Do not disturb start", "Nie przeszkadzać od"], "22:00:00", {}, "config");
    entity(`time.${slug}_dnd_end`, dev, ["Do not disturb end", "Nie przeszkadzać do"], "07:00:00", {}, "config");
    entity(`button.${slug}_refresh_settings`, dev, ["Refresh settings", "Odśwież ustawienia"], now, {}, "diagnostic");
  };
  /** Hub 2 and Hub Mini Matter: status light, alert settings (read only), silence, clock. */
  const sensorHub = (dev: string, slug: string, alarm: boolean) => {
    entity(`binary_sensor.${slug}_alarm`, dev, ["Alarm", "Alarm"], alarm ? "on" : "off", PROBLEM);
    entity(`button.${slug}_mute_alarm`, dev, ["Mute alarm", "Wycisz alarm"], "unknown");
    entity(`select.${slug}_status_light`, dev, ["Status light", "Dioda statusu"], "when_controlled",
      { options: ["always", "when_controlled", "off"] }, "config",
      { always: ["Always on", "Zawsze włączona"], when_controlled: ["Only when controlled", "Tylko przy sterowaniu"], off: ["Off", "Wyłączona"] });
    entity(`button.${slug}_sync_datetime`, dev, ["Sync date and time", "Synchronizuj datę i czas"], now, {}, "config");
    entity(`binary_sensor.${slug}_temperature_alarm_enabled`, dev, ["Temperature alert enabled", "Alarm temperatury włączony"], "on", {}, "diagnostic");
    entity(`binary_sensor.${slug}_humidity_alarm_enabled`, dev, ["Humidity alert enabled", "Alarm wilgotności włączony"], "on", {}, "diagnostic");
    entity(`sensor.${slug}_temperature_alarm_high`, dev, ["Temperature alert high limit", "Alarm temperatury: górny próg"], "28.0", TEMP, "diagnostic");
    entity(`sensor.${slug}_temperature_alarm_low`, dev, ["Temperature alert low limit", "Alarm temperatury: dolny próg"], "16.0", TEMP, "diagnostic");
    entity(`sensor.${slug}_humidity_alarm_high`, dev, ["Humidity alert high limit", "Alarm wilgotności: górny próg"], "60", HUM, "diagnostic");
    entity(`sensor.${slug}_humidity_alarm_low`, dev, ["Humidity alert low limit", "Alarm wilgotności: dolny próg"], "30", HUM, "diagnostic");
  };

  // Hub 2: humidity above the alert limit, the alert sounding
  const h2 = "demo-hub2";
  common(h2, "hub2_demo", "21.9", "64", false, ["none", "high"]);
  sensorHub(h2, "hub2_demo", true);
  entity("sensor.hub2_demo_light", h2, ["Light level", "Poziom światła"], "12", { state_class: "measurement" });
  entity("sensor.hub2_demo_illuminance", h2, ["Illuminance", "Natężenie oświetlenia"], "205",
    { device_class: "illuminance", unit_of_measurement: "lx" });
  entity("switch.hub2_demo_reading_backlight", h2, ["Reading backlight", "Podświetlenie odczytów"], "on", {}, "config");
  entity("switch.hub2_demo_button_backlight", h2, ["Touch button light", "Podświetlenie przycisków dotykowych"], "on", {}, "config");
  entity("switch.hub2_demo_auto_brightness", h2, ["Auto brightness", "Automatyczna jasność"], "off", {}, "config");
  entity("number.hub2_demo_panel_brightness", h2, ["Panel brightness", "Jasność panelu"], "60", PANEL, "config");
  entity("switch.hub2_demo_alarm_sound", h2, ["Alarm sound", "Dźwięk alarmu"], "on", {}, "config");
  entity("switch.hub2_demo_button_backlight_control", h2, ["Touch buttons switch the backlight", "Przyciski dotykowe włączają podświetlenie"], "off", {}, "config");
  entity("select.hub2_demo_screen_source", h2, ["Screen shows", "Ekran pokazuje"], "own_reading",
    { options: ["own_reading", "clock", "other_meter"] }, "config",
    { own_reading: ["Its own reading", "Własny odczyt"], clock: ["Clock", "Zegar"], other_meter: ["Another meter (set in the app)", "Inny miernik (ustawiony w aplikacji)"] });
  entity("switch.hub2_demo_rounded_values", h2, ["Rounded values", "Zaokrąglanie wartości"], "off", {}, "config");

  // Hub Mini Matter: its sensor cable is not plugged in, so there is no reading
  const hm = "demo-hubmini";
  common(hm, "hubmini_demo", "unknown", "unknown", true, ["none", "none"]);
  sensorHub(hm, "hubmini_demo", false);

  // Hub 3: screen, buttons and standby
  const h3 = "demo-hub3";
  common(h3, "hub3_demo", "22.4", "48", false, ["none", "none"]);
  entity("sensor.hub3_demo_light", h3, ["Light level", "Poziom światła"], "6", { state_class: "measurement" });
  entity("binary_sensor.hub3_demo_motion", h3, ["Motion", "Ruch"], "off", { device_class: "motion" });
  entity("select.hub3_demo_humidity_unit", h3, ["Humidity unit", "Jednostka wilgotności"], "percent",
    { options: ["percent", "absolute"] }, "config", { percent: "%", absolute: "g/m³" });
  entity("select.hub3_demo_language", h3, ["Language", "Język"], "english",
    { options: ["chinese", "english", "japanese", "german", "french", "italian", "spanish", "dutch", "chinese_traditional"] }, "config",
    { chinese: ["Chinese (simplified)", "Chiński (uproszczony)"], english: ["English", "Angielski"], japanese: ["Japanese", "Japoński"],
      german: ["German", "Niemiecki"], french: ["French", "Francuski"], italian: ["Italian", "Włoski"], spanish: ["Spanish", "Hiszpański"],
      dutch: ["Dutch", "Niderlandzki"], chinese_traditional: ["Chinese (traditional)", "Chiński (tradycyjny)"] });
  entity("switch.hub3_demo_auto_brightness", h3, ["Auto brightness", "Automatyczna jasność"], "on", {}, "config");
  entity("number.hub3_demo_screen_brightness", h3, ["Screen brightness", "Jasność ekranu"], "80", PANEL, "config");
  entity("number.hub3_demo_button_brightness", h3, ["Button brightness", "Jasność przycisków"], "50", PANEL, "config");
  entity("switch.hub3_demo_sound", h3, ["Sound", "Dźwięk"], "on", {}, "config");
  entity("switch.hub3_demo_standby_screen", h3, ["Standby screen", "Ekran czuwania"], "on", {}, "config");
  entity("select.hub3_demo_standby_view", h3, ["Standby screen view", "Widok ekranu czuwania"], "clock",
    { options: ["home", "clock"] }, "config", { home: ["Home", "Ekran główny"], clock: ["Clock", "Zegar"] });
  entity("select.hub3_demo_standby_time", h3, ["Standby after", "Czuwanie po"], "60",
    { options: ["30", "60", "90", "120"] }, "config", { "30": "30 s", "60": "60 s", "90": "90 s", "120": "120 s" });
  entity("switch.hub3_demo_approach_wake", h3, ["Wake on approach", "Budzenie przy podejściu"], "on", {}, "config");
  entity("select.hub3_demo_detection_sensitivity", h3, ["Detection sensitivity", "Czułość wykrywania"], "medium",
    { options: ["low", "medium", "high"] }, "config", { low: ["Low", "Niska"], medium: ["Medium", "Średnia"], high: ["High", "Wysoka"] });
  entity("select.hub3_demo_auto_dim", h3, ["Screen timeout", "Wygaszanie ekranu"], "30",
    { options: ["15", "30", "60", "120", "never"] }, "config", { "15": "15 s", "30": "30 s", "60": "60 s", "120": "120 s", never: ["Never", "Nigdy"] });
  entity("switch.hub3_demo_dim_in_dark", h3, ["Dim in the dark", "Przyciemnianie w ciemności"], "on", {}, "config");
  entity("select.hub3_demo_time_format", h3, ["Time format", "Format czasu"], "24h",
    { options: ["12h", "24h"] }, "config", { "12h": ["12-hour (AM/PM)", "12-godzinny (AM/PM)"], "24h": ["24-hour", "24-godzinny"] });
}

export const hubsFamily: DemoFamily = { devices: DEVICES, setup };
