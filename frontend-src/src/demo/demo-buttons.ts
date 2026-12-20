/** Demo Bot with its settings; the two remotes (battery only). */

import { BATTERY, FEATURES, demoDevice, entity, now, type DemoFamily } from "./demo-core";

const DEVICES = [
  demoDevice({
    entry_id: "demo_bot", device_id: "demo-bot", name: "Bot (demo)",
    address: "DE:MO:00:00:01:02", available: true, kind: "switch", features: FEATURES,
  }, "bot", ["WoHand", "Bot"]),
  demoDevice({
    entry_id: "demo_remote", device_id: "demo-remote", name: "Remote (demo)",
    address: "DE:MO:00:00:01:03", available: true, kind: "sensor", features: FEATURES,
  }, "remote", ["WoRemote", "Remote"]),
  demoDevice({
    entry_id: "demo_universal_remote", device_id: "demo-universal-remote", name: "Universal Remote (demo)",
    address: "DE:MO:00:00:01:04", available: true, kind: "sensor", features: FEATURES,
  }, "universal_remote", ["WoUniversalRemote", "Universal Remote"]),
];

function setup() {
  entity("switch.bot_demo", "demo-bot", "", "off");
  entity("sensor.bot_demo_battery", "demo-bot", ["Battery", "Bateria"], "95", BATTERY);
  entity("button.bot_demo_press", "demo-bot", ["Press", "Naciśnij"], now);
  entity("select.bot_demo_operating_mode", "demo-bot", ["Operating mode", "Tryb pracy"], "press", { options: ["press", "switch"] }, "config",
    { press: ["Press", "Chwilowy"], switch: ["Switch", "Wciśnij/zwolnij"] });
  entity("number.bot_demo_hold_duration", "demo-bot", ["Hold duration", "Czas przytrzymania"], "0",
    { min: 0, max: 60, step: 1, mode: "box", unit_of_measurement: "s", device_class: "duration" }, "config");
  entity("switch.bot_demo_reverse_direction", "demo-bot", ["Reverse direction", "Odwrócony kierunek"], "off", {}, "config");
  entity("button.bot_demo_refresh_settings", "demo-bot", ["Refresh settings", "Odśwież ustawienia"], now, {}, "config");
  entity("sensor.remote_demo_battery", "demo-remote", ["Battery", "Bateria"], "80", BATTERY, "diagnostic");
  entity("sensor.universal_remote_demo_battery", "demo-universal-remote", ["Battery", "Bateria"], "12", BATTERY, "diagnostic");
}

export const buttonsFamily: DemoFamily = { devices: DEVICES, setup };
