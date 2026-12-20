/** Demo air purifiers, fans and the Evaporative Humidifier, with the purifier schedules. */

import { WS } from "../api";
import type { PurifierSchedule } from "../types";
import { BATTERY, FEATURES, PROBLEM, delay, demoDevice, entity, type DemoFamily, type Text } from "./demo-core";

const DEVICES = [
  demoDevice({
    entry_id: "demo_humidifier", device_id: "demo-humidifier", name: "Evaporative Humidifier (demo)", address: "DE:MO:00:00:01:04",
    available: true, kind: "appliance", features: FEATURES,
  }, "evaporative_humidifier", ["Evaporative Humidifier", "Evaporative Humidifier"]),
  demoDevice({
    entry_id: "demo_fan", device_id: "demo-fan", name: "Battery Circulator Fan (demo)", address: "DE:MO:00:00:01:05",
    available: true, kind: "appliance", features: FEATURES,
  }, "circulator_fan", ["Circulator Fan", "Circulator Fan"]),
  demoDevice({
    entry_id: "demo_standingfan", device_id: "demo-standingfan", name: "Standing Circulator Fan (demo)", address: "DE:MO:00:00:01:06",
    available: true, kind: "appliance", features: FEATURES,
  }, "standing_fan", ["Standing Fan", "Standing Fan"]),
  demoDevice({
    entry_id: "demo_fanpro", device_id: "demo-fanpro", name: "Battery Circulator Fan 2 Pro (demo)", address: "DE:MO:00:00:01:07",
    available: true, kind: "appliance", features: FEATURES,
  }, "circulator_fan_pro", ["Circulator Fan Pro", "Circulator Fan Pro"]),
  demoDevice({
    entry_id: "demo_purifier", device_id: "demo-purifier", name: "Air Purifier (demo)", address: "DE:MO:00:00:01:08",
    available: true, kind: "appliance", features: { ...FEATURES, purifier_schedule: true },
  }, "air_purifier_us", ["Air Purifier US", "Air Purifier US"]),
  demoDevice({
    entry_id: "demo_purifiertable", device_id: "demo-purifiertable", name: "Air Purifier Table (demo)", address: "DE:MO:00:00:01:09",
    available: true, kind: "appliance", features: FEATURES,
  }, "air_purifier_table_us", ["Air Purifier Table US", "Air Purifier Table US"]),
];

const purifierSchedules: PurifierSchedule[] = [
  { enabled: true, days: [0, 1, 2, 3, 4], start: 480, power: true, mode: 2, speed: 0 },
  { enabled: false, days: [], start: 703, power: true, mode: 1, speed: 0 },
];

function setup() {
  const ON_OFF: Record<string, Text> = { off: ["Off", "Wyłączona"], on: ["On", "Włączona"] };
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

async function schedules(msg: Record<string, any>) {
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
}

export const airFamily: DemoFamily = {
  devices: DEVICES,
  setup,
  ws: { [`${WS}/purifier/schedules`]: schedules },
};
