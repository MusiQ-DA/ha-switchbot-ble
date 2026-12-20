/**
 * Demo sensors: Hub 2, a thermo-hygrometer that stores its correction, Meter
 * Pro CO2, contact, motion and presence sensors and the water leak detector,
 * with a sensor simulator answering sensors/subscribe, sensors/set_offset and
 * sensors/device_calibration like panel/sensors.py (the Correction tab).
 */

import { WS } from "../api";
import type { SensorPayload } from "../types";
import { BATTERY, FEATURES, PROBLEM, delay, demoDevice, entity, now, setEntity, type DemoFamily } from "./demo-core";

const DEVICES = [
  ...(
    [
      ["contact", "Contact Sensor", "contact", 10, ["WoContact", "Contact Sensor"]],
      ["motion", "Motion Sensor", "motion", 11, ["WoPresence", "Motion Sensor"]],
      ["leak", "Water Leak Detector", "leak", 12, ["Leak Detector", "Water Leak Detector"]],
      ["presence", "Presence Sensor", "presence_sensor", 13, ["Presence Sensor", "Presence Sensor"]],
    ] as const
  ).map(([id, name, type, i, model]) =>
    demoDevice({
      entry_id: `demo_${id}`, device_id: `demo-${id}`, name: `${name} (demo)`,
      address: `DE:MO:00:00:01:${i}`, available: true, kind: "sensor", features: FEATURES,
    }, type, [...model]),
  ),
  demoDevice({
    entry_id: "demo_hub2", device_id: "demo-hub2", name: "Hub 2 (demo)",
    address: "DE:MO:00:00:00:08", available: true, kind: "sensor", features: { ...FEATURES, correction: true },
  }, "hub2", ["WoHub2", "Hub 2"]),
  demoDevice({
    entry_id: "demo_thermo", device_id: "demo-thermo", name: "Thermo-Hygrometer (demo)",
    address: "DE:MO:00:00:00:05", available: true, kind: "sensor",
    features: { ...FEATURES, correction: true, device_calibration: true },
  }, "indoor_outdoor_thermo_hygrometer", ["WoIOSensorTH", "Indoor/Outdoor Thermo-Hygrometer"]),
  demoDevice({
    entry_id: "demo_co2", device_id: "demo-co2", name: "Meter Pro CO2 (demo)",
    address: "DE:MO:00:00:00:06", available: true, kind: "sensor", features: { ...FEATURES, correction: true },
  }, "meter_pro_co2", ["WoTHPc", "Meter Pro CO2"]),
];

/** Limits of the Home Assistant offset, as panel/devices sends them. */
export const OFFSET_LIMITS: Record<string, [number, number]> = { temperature: [-10, 10], humidity: [-20, 20], co2: [-500, 500] };

function setup() {
  entity("binary_sensor.contact_demo", "demo-contact", ["Door", "Drzwi"], "off", { device_class: "door" });
  entity("binary_sensor.contact_demo_motion", "demo-contact", ["Motion", "Ruch"], "off", { device_class: "motion" });
  entity("sensor.contact_demo_battery", "demo-contact", ["Battery", "Bateria"], "88", BATTERY);
  entity("binary_sensor.motion_demo", "demo-motion", ["Motion", "Ruch"], "on", { device_class: "motion" });
  entity("binary_sensor.motion_demo_light", "demo-motion", ["Light", "Światło"], "on", { device_class: "light" });
  entity("sensor.motion_demo_battery", "demo-motion", ["Battery", "Bateria"], "67", BATTERY);
  entity("binary_sensor.leak_demo", "demo-leak", ["Leak", "Wyciek"], "off", { device_class: "moisture" });
  entity("sensor.leak_demo_battery", "demo-leak", ["Battery", "Bateria"], "90", BATTERY);
  extras();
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
}

/* ---------------- contact / motion / presence / leak extras */

function extras() {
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

export const sensorsFamily: DemoFamily = {
  devices: DEVICES,
  setup,
  ws: {
    [`${WS}/sensors/set_offset`]: async (msg) => {
      await delay(150);
      return sensorOp(msg);
    },
    [`${WS}/sensors/device_calibration`]: async (msg) => {
      await delay(700);
      return sensorOp(msg);
    },
  },
  subscribe: {
    [`${WS}/sensors/subscribe`]: (_msg, cb) => {
      sensorSubs.add(cb);
      setTimeout(() => cb({ sensors: Object.values(sensors).map((x) => structuredClone(x)), full: true }), 10);
      return () => {
        sensorSubs.delete(cb);
      };
    },
  },
};
