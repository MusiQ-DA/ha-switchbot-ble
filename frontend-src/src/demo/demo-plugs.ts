/** Demo Plug Mini, Relay Switch 1PM and Garage Door Opener. */

import { FEATURES, demoDevice, entity, getEntity, setEntity, type DemoFamily } from "./demo-core";

const DEVICES = [
  demoDevice({
    entry_id: "demo_plug", device_id: "demo-plug", name: "Plug Mini (demo)",
    address: "DE:MO:00:00:00:04", available: true, kind: "plug", features: FEATURES,
  }, "plug_mini_eu", ["Plug Mini (EU)", "Plug Mini (EU)"]),
  demoDevice({
    entry_id: "demo_garage", device_id: "demo-garage", name: "Garage Door Opener (demo)",
    address: "DE:MO:00:00:01:00", available: true, kind: "switch", features: FEATURES,
  }, "garage_door_opener", ["Garage Door Opener", "Garage Door Opener"]),
  demoDevice({
    entry_id: "demo_relay", device_id: "demo-relay", name: "Relay Switch 1PM (demo)",
    address: "DE:MO:00:00:01:03", available: true, kind: "switch", features: FEATURES,
  }, "relay_switch_1pm", ["Relay Switch 1PM", "Relay Switch 1PM"]),
];

const GARAGE = "cover.garage_demo";

function setup() {
  entity("switch.plug_mini_demo", "demo-plug", "", "on");
  entity("sensor.plug_mini_demo_power", "demo-plug", ["Power", "Moc"], "41.2", { device_class: "power", unit_of_measurement: "W" });
  entity("sensor.plug_mini_demo_voltage", "demo-plug", ["Voltage", "Napięcie"], "231", { device_class: "voltage", unit_of_measurement: "V" });
  entity("sensor.plug_mini_demo_current", "demo-plug", ["Current", "Prąd"], "0.2", { device_class: "current", unit_of_measurement: "A" });
  entity("sensor.plug_mini_demo_energy", "demo-plug", ["Energy", "Energia"], "12.47",
    { device_class: "energy", unit_of_measurement: "kWh", state_class: "total_increasing" });
  entity("switch.plug_mini_demo_led", "demo-plug", ["LED", "Dioda LED"], "on", {}, "config");
  entity("select.plug_mini_demo_power_on_state", "demo-plug", ["Power-on state", "Stan po zaniku zasilania"], "last_state",
    { options: ["on", "off", "last_state"] }, "config", { off: ["Off", "Wyłączone"], on: ["On", "Włączone"], last_state: ["Last state", "Ostatni stan"] });
  entity("cover.garage_demo", "demo-garage", "", "closed", { supported_features: 3, device_class: "garage" });
  entity("switch.relay_demo", "demo-relay", "", "on");
  entity("sensor.relay_demo_power", "demo-relay", ["Power", "Moc"], "1240", { device_class: "power", unit_of_measurement: "W" });
  entity("sensor.relay_demo_voltage", "demo-relay", ["Voltage", "Napięcie"], "229", { device_class: "voltage", unit_of_measurement: "V" });
  entity("sensor.relay_demo_current", "demo-relay", ["Current", "Prąd"], "5.4", { device_class: "current", unit_of_measurement: "A" });
  entity("select.relay_demo_relay_mode", "demo-relay", ["Relay mode", "Tryb przekaźnika"], "toggle",
    { options: ["toggle", "edge", "detached", "momentary"] }, "config", {
      toggle: ["Toggle switch", "Łącznik bistabilny"], edge: ["Edge switch", "Każda zmiana łącznika"],
      detached: ["Detached switch", "Łącznik odłączony od przekaźnika"], momentary: ["Momentary switch", "Przycisk (chwilowy)"] });
  entity("sensor.relay_demo_energy", "demo-relay", ["Energy", "Energia"], "87.1", { device_class: "energy", unit_of_measurement: "kWh" });
}

let garageTimer: number | undefined;

/** The garage door has no position: opening / closing for 3 s. */
function garageService(domain: string, service: string, data: Record<string, any>): boolean {
  if (domain !== "cover" || data.entity_id !== GARAGE || !getEntity(GARAGE)) return false;
  clearTimeout(garageTimer);
  if (service.startsWith("stop")) {
    setEntity(GARAGE, "open");
    return true;
  }
  const opening = service.startsWith("open");
  setEntity(GARAGE, opening ? "opening" : "closing");
  garageTimer = window.setTimeout(() => setEntity(GARAGE, opening ? "open" : "closed"), 3000);
  return true;
}

export const plugsFamily: DemoFamily = { devices: DEVICES, setup, service: garageService };
