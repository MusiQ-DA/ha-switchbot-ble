/** Demo Smart Radiator Thermostat. */

import { BATTERY, FEATURES, PROBLEM, demoDevice, entity, getEntity, setEntity, type DemoFamily } from "./demo-core";

const DEVICES = [
  demoDevice({
    entry_id: "demo_trv", device_id: "demo-trv", name: "Smart Radiator Thermostat (demo)",
    address: "DE:MO:00:00:01:14", available: true, kind: "appliance", features: FEATURES,
  }, "smart_thermostat_radiator", ["Smart Thermostat Radiator", "Smart Radiator Thermostat"]),
];

const TRV = "climate.trv_demo";

function setup() {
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

function climateService(domain: string, service: string, data: Record<string, any>): boolean {
  const e = getEntity(data.entity_id);
  if (domain !== "climate" || data.entity_id !== TRV || !e) return false;
  if (service === "set_temperature") {
    setEntity(TRV, e.state, { temperature: data.temperature });
    // the valve follows: open while the room is colder than the target
    setEntity("binary_sensor.trv_demo_valve", data.temperature > e.attributes.current_temperature ? "on" : "off");
    setEntity(TRV, e.state, { hvac_action: data.temperature > e.attributes.current_temperature ? "heating" : "idle" });
  } else if (service === "set_hvac_mode") setEntity(TRV, data.hvac_mode, { hvac_action: data.hvac_mode === "off" ? "off" : "heating" });
  return true;
}

export const climateFamily: DemoFamily = { devices: DEVICES, setup, service: climateService };
