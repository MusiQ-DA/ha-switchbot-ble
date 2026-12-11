/**
 * Demo lights: one simulated device per light-strip family (Light Strip, Strip
 * Light 3, Floor Lamp, Neon Lamp, RGBICWW Strip Light, RGBICWW Light Bars,
 * Permanent Outdoor Light, RGBIC Neon Rope Light, Candle Warmer Lamp) with the
 * entities catalog/lights.py gives them (those disabled by default left out).
 * Effects, speed, music, the off timer and power follow the services; the
 * colour preview follows the running effect like the advertisement does.
 * Effect lists, names and colours come from sbble/devices/lights/presets.py.
 */

import type { SwitchbotDevice } from "../types";
import type { DemoApi } from "./demo-covers";

type Text = string | [en: string, pl: string];
type Effect = [key: string, name: [en: string, pl: string], colours: string[]];

/** Strip scenes (570F4907), app order. */
const SCENES: Effect[] = [
  ["christmas", ["Christmas", "Boże Narodzenie"], ["#009902", "#006D0E", "#FF0021", "#009902", "#006D0E", "#FF0021"]],
  ["halloween", ["Halloween", "Halloween"], ["#FF6A00", "#9E00ED", "#00EA0F"]],
  ["sunset", ["Sunset", "Zachód słońca"], ["#FF9000", "#ED8C04", "#DD5800", "#FF2E00", "#8E0B00", "#4F0500", "#3F0010", "#270056", "#140033"]],
  ["vitality", ["Vitality", "Witalność"], ["#C5003F", "#D9530A", "#EC9800", "#FFDF00", "#008955", "#00468B"]],
  ["flashing", ["Flashing", "Błyskanie"], ["#0000FF", "#00FF00", "#FF0000", "#FFFF00", "#00FFFF", "#A020F0"]],
  ["strobe", ["Strobe", "Stroboskop"], ["#FF00E1", "#9D70FF", "#FF0515"]],
  ["fade", ["Fade", "Przenikanie"], ["#FF5481", "#FF00E1", "#9D70FF", "#FF0515", "#FF7FEB"]],
  ["smooth", ["Smooth", "Płynny"], ["#0036FC", "#00F6FF", "#00ED13", "#F6FF00", "#FF8300", "#FF0800", "#FF00E1"]],
  ["forest", ["Forest", "Las"], ["#006400", "#228B22", "#3CB371", "#90EE90"]],
  ["ocean", ["Ocean", "Ocean"], ["#4400FF", "#0061FF", "#007BFF", "#009DFF", "#00B2FF", "#00CBFF", "#00E9FF"]],
  ["autumn", ["Autumn", "Jesień"], ["#D10035", "#922D13", "#A16501", "#AB9100", "#DD8C00", "#F4AA29", "#E8D000"]],
  ["cool", ["Cool", "Chłodny"], ["#001A63", "#006C9A", "#00468B", "#009DA5", "#0089BE", "#4378B6"]],
  ["flow", ["Flow", "Przepływ"], ["#FF00D8", "#E100FF", "#AA00FF", "#7F00FF", "#5000FF", "#1900FF"]],
  ["relax", ["Relax", "Relaks"], ["#FF8C00", "#FF7200", "#FF1D00", "#FF5500"]],
  ["modern", ["Modern", "Nowoczesny"], ["#89231A", "#5F8969", "#829E5A", "#BCB05E", "#EDBE5A", "#FF9D60"]],
  ["rose", ["Rose", "Róża"], ["#FF1969", "#BC215F", "#7C0225", "#600C2B", "#35040C"]],
];
/** RGBIC effects (570F490D), app order. */
const EFFECTS: Effect[] = [
  ["romance", ["Romance", "Romantyczny"], ["#FF10EE"]],
  ["energy", ["Energy", "Energia"], ["#ED070F", "#34FF14", "#FFE114"]],
  ["heartbeat", ["Heartbeat", "Bicie serca"], ["#FFDEAD", "#FE90FD", "#FF9E3D", "#FCBAFD"]],
  ["party", ["Party", "Impreza"], ["#FF8A47", "#FF524D", "#FF4DEE", "#4DFF8C"]],
  ["dynamic", ["Dynamic", "Dynamiczny"], ["#4DFFFB", "#4DFF4F", "#FFBF4D"]],
  ["mystery", ["Mystery", "Tajemnica"], ["#F660F6", "#F6D460", "#C6F660"]],
  ["lightning", ["Lightning", "Błyskawica"], ["#FFD700"]],
  ["rock", ["Rock", "Rock"], ["#B0F660", "#6864FC", "#FFBC3D"]],
  ["starlight", ["Starlight", "Blask gwiazd"], ["#FF8C00"]],
  ["valentine_day", ["Valentine's Day", "Walentynki"], ["#FDE0FF", "#FFCC8A", "#D7FF8A"]],
  ["dream", ["Dream", "Marzenie"], ["#A3E5FF", "#73F019", "#FFA8E5"]],
  ["alarm", ["Alarm", "Alarm"], ["#FF0000"]],
  ["fireworks", ["Fireworks", "Fajerwerki"], ["#FFAA33", "#FFE233", "#FF5CDF"]],
  ["waves", ["Waves", "Fale"], ["#1E90FF"]],
  ["christmas", ["Christmas", "Boże Narodzenie"], ["#DC143C", "#228B22", "#DAA520", "#32CD32"]],
  ["rainbow", ["Rainbow", "Tęcza"], ["#FF0000", "#FF7F00", "#FFFF00", "#00FF00", "#0000FF", "#9400D3"]],
  ["game", ["Game", "Gra"], ["#D05CFF", "#668FFF", "#FFEFD5", "#FFC55C"]],
  ["halloween", ["Halloween", "Halloween"], ["#FF8C00", "#9370DB", "#32CD32"]],
  ["meditation", ["Meditation", "Medytacja"], ["#1E90FF", "#9370DB"]],
  ["starlit_sky", ["Starlit Sky", "Gwiaździste niebo"], ["#99C8FF"]],
  ["sleep", ["Sleep", "Sen"], ["#FF8C00", "#2E4E3E", "#3E3E5E"]],
  ["movie", ["Movie", "Film"], ["#191970", "#4B0082"]],
  ["sunrise", ["Sunrise", "Wschód słońca"], ["#FFD700", "#FF4500"]],
  ["sunset", ["Sunset", "Zachód słońca"], ["#FF4500", "#FFA500", "#483D8B"]],
  ["new_year", ["New Year", "Nowy Rok"], ["#FF0000", "#FFD700", "#228B22"]],
  ["cherry_blossom", ["Cherry Blossom", "Kwiat wiśni"], ["#FFB3C1", "#FF69B4"]],
];

type Family = "scenes" | "rgbic" | "candle";

interface Spec {
  id: string;
  name: string;
  model: string; // backend model value
  family: Family;
  modes: string[];
  beads?: boolean;
  /** initial state */
  on: boolean;
  brightness: number; // 0-100
  effect?: string;
  rgb?: [number, number, number];
}

const LIGHTS: Spec[] = [
  { id: "lightstrip", name: "Light Strip", model: "WoStrip", family: "scenes", modes: ["rgb"],
    on: true, brightness: 70, rgb: [255, 120, 40] },
  { id: "striplight3", name: "Strip Light 3", model: "Strip Light 3", family: "scenes", modes: ["color_temp", "rgb"],
    on: true, brightness: 80, effect: "ocean" },
  { id: "floorlamp", name: "Floor Lamp", model: "Floor Lamp", family: "scenes", modes: ["color_temp", "rgb"],
    on: true, brightness: 60, effect: "sunset" },
  { id: "neonlamp", name: "Neon Lamp", model: "RGB Neon Rope Light", family: "scenes", modes: ["rgb"],
    on: true, brightness: 90, rgb: [255, 0, 170] },
  { id: "rgbicwwstrip", name: "RGBICWW Strip Light", model: "RGBICWW Strip Light", family: "rgbic", beads: true,
    modes: ["color_temp", "rgb"], on: true, brightness: 75, effect: "rainbow" },
  { id: "lightbars", name: "RGBICWW Light Bars", model: "RGBICWW Light Bars", family: "rgbic",
    modes: ["color_temp", "rgb"], on: true, brightness: 65, effect: "game" },
  { id: "outdoor", name: "Permanent Outdoor Light", model: "Permanent Outdoor Light", family: "rgbic", beads: true,
    modes: ["color_temp", "rgb"], on: true, brightness: 85, effect: "christmas" },
  { id: "neonrope", name: "RGBIC Neon Rope Light", model: "RGBIC Neon Rope Light", family: "rgbic",
    modes: ["rgb"], on: false, brightness: 50, effect: "party" },
  { id: "candle", name: "Candle Warmer Lamp", model: "Candle Warmer Lamp", family: "candle",
    modes: ["brightness"], on: true, brightness: 40 },
];

export const LIGHT_DEVICES: SwitchbotDevice[] = LIGHTS.map((l, i) => ({
  entry_id: `demo_${l.id}`, device_id: `demo-${l.id}`, name: `${l.name} (demo)`, model: l.model,
  model_name: l.name === "Neon Lamp" ? l.model : l.name, address: `DE:MO:00:00:03:${String(i).padStart(2, "0")}`, available: true, kind: "light",
  features: { correction: false, device_calibration: false, lock_calibration: false, half_lock: false,
    auto_calibration: false, keypad: false },
}));

const ON_STATES = { off: ["Off", "Wyłączona"], on: ["On", "Włączona"], last_state: ["Last state", "Ostatni stan"] } as Record<string, Text>;
const MUSIC_STYLES: Record<string, Text> = {
  beat: ["Beat", "Rytm"], audio_wave: ["Audio wave", "Fala dźwięku"], bloom: ["Bloom", "Rozkwit"],
  collision: ["Collision", "Zderzenie"], flow: ["Flow", "Przepływ"], energy: ["Energy", "Energia"],
};
const MUSIC_COLOURS = ["#FF0040", "#FF8000", "#FFE000", "#00FF60", "#0080FF", "#A000FF"];

const slug = (l: Spec) => `${l.id}_demo`;
const lightId = (l: Spec) => `light.${slug(l)}`;
const effects = (l: Spec) => (l.family === "rgbic" ? EFFECTS : l.family === "scenes" ? SCENES : []);
const hex = (rgb: number[]) => `#${rgb.map((c) => c.toString(16).padStart(2, "0")).join("").toUpperCase()}`;

/** The advertised preview: 6 segments, 2 bits a channel ((c >> 6) + 1) * 64 - 1. */
function preview(colours: string[]): string[] {
  const q = (c: number) => ((c >> 6) + 1) * 64 - 1;
  return Array.from({ length: 6 }, (_, i) => {
    const v = parseInt(colours[i % colours.length].slice(1), 16);
    return hex([q(v >> 16), q((v >> 8) & 0xff), q(v & 0xff)]);
  });
}

let api: DemoApi;

function lightAttrs(l: Spec, effect: string | null, rgb: [number, number, number] | null, music = false) {
  const fx = effects(l).find((e) => e[0] === effect);
  const colours = music ? MUSIC_COLOURS : fx ? fx[2] : rgb ? [hex(rgb)] : null;
  return {
    effect: fx ? effect : null,
    rgb_color: rgb ?? (fx ? null : undefined),
    color_mode: l.family === "candle" ? "brightness" : fx || music ? "brightness" : "rgb",
    ...(l.family !== "candle" && colours ? { color_preview: preview(colours) } : {}),
  };
}

export function setupLightDemo(demo: DemoApi): void {
  api = demo;
  for (const l of LIGHTS) {
    const dev = `demo-${l.id}`;
    const s = slug(l);
    const list = effects(l);
    api.entity(lightId(l), dev, "", l.on ? "on" : "off", {
      brightness: Math.round(l.brightness * 2.55),
      supported_color_modes: l.modes,
      ...(l.modes.includes("color_temp") ? { min_color_temp_kelvin: 2700, max_color_temp_kelvin: 6500 } : {}),
      ...(list.length ? { effect_list: list.map((e) => e[0]), supported_features: 4 } : {}),
      ...lightAttrs(l, l.effect ?? null, l.rgb ?? null),
    });
    api.entity(`number.${s}_off_timer`, dev, ["Off timer", "Wyłącznik czasowy"], "0",
      { min: 0, max: 1440, step: 1, mode: "box", unit_of_measurement: "min" });
    api.entity(`select.${s}_power_on_state`, dev, ["Power-on state", "Stan po zaniku prądu"], "last_state",
      { options: ["off", "on", "last_state"] }, "config", ON_STATES);
    api.entity(`button.${s}_refresh_settings`, dev, ["Refresh settings", "Odśwież ustawienia"],
      new Date(Date.now() - 3 * 3600000).toISOString(), {}, "config");
    if (l.family === "candle") {
      // advertised timer flag (mfr[8] bit 7); disabled by default in Home Assistant
      api.entity(`binary_sensor.${s}_timer_running`, dev, ["Timer running", "Wyłącznik czasowy działa"], "off",
        {}, "diagnostic");
      continue;
    }
    api.entity(`switch.${s}_music`, dev, ["Music mode", "Tryb muzyki"], "off", { device_class: "switch" });
    if (l.family === "scenes") {
      api.entity(`number.${s}_scene_speed`, dev, ["Scene speed", "Tempo sceny"], "6",
        { min: 0, max: 60, step: 1, mode: "slider", unit_of_measurement: "s", device_class: "duration" }, "config");
    } else {
      api.entity(`number.${s}_effect_speed`, dev, ["Effect speed", "Prędkość efektu"], "50",
        { min: 0, max: 100, step: 1, mode: "slider", unit_of_measurement: "%" }, "config");
      api.entity(`select.${s}_music_style`, dev, ["Music style", "Styl muzyki"], "beat",
        { options: Object.keys(MUSIC_STYLES) }, "config", MUSIC_STYLES);
    }
  }
}

const bySlug = (id: string) => LIGHTS.find((l) => id.split(".")[1].startsWith(`${slug(l)}`));

/** Effect name of a demo light, for formatEntityAttributeValue. */
export function lightEffectLabel(entityId: string, value: string): Text | undefined {
  const l = LIGHTS.find((x) => lightId(x) === entityId);
  return l && effects(l).find((e) => e[0] === value)?.[1];
}

/** Light services of the demo lights; false: not ours. */
export function lightService(domain: string, service: string, data: Record<string, any>): boolean {
  const id = data.entity_id as string;
  const l = bySlug(id);
  if (!l) return false;
  const light = api.getEntity(lightId(l))!;
  const music = `switch.${slug(l)}_music`;
  if (domain === "light") {
    if (service !== "turn_on") {
      api.setEntity(id, "off");
      return true;
    }
    const attrs: Record<string, any> = {};
    if (data.brightness_pct !== undefined) attrs.brightness = Math.round(Number(data.brightness_pct) * 2.55);
    if (data.brightness !== undefined) attrs.brightness = Number(data.brightness);
    if (data.effect !== undefined) {
      Object.assign(attrs, lightAttrs(l, data.effect, null));
      api.setEntity(music, "off");
    } else if (data.rgb_color) {
      Object.assign(attrs, lightAttrs(l, null, data.rgb_color));
      api.setEntity(music, "off");
    } else if (data.color_temp_kelvin) {
      Object.assign(attrs, { effect: null, rgb_color: null, color_mode: "color_temp",
        color_temp_kelvin: data.color_temp_kelvin, color_preview: preview(["#FFD9A0"]) });
      api.setEntity(music, "off");
    }
    api.setEntity(id, "on", attrs);
    return true;
  }
  if (domain === "switch" && id === music) {
    const on = service === "turn_on";
    api.setEntity(id, on ? "on" : "off");
    // music on: the light reacts to sound; off: back to the last colour, as the library does (?)
    const rgb = (light.attributes.rgb_color as [number, number, number] | null) ?? [255, 255, 255];
    api.setEntity(lightId(l), "on", on ? lightAttrs(l, null, null, true) : lightAttrs(l, null, rgb));
    return true;
  }
  if (domain === "number" && id.endsWith("_off_timer")) {
    const minutes = Number(data.value);
    const flag = `binary_sensor.${slug(l)}_timer_running`;
    const setFlag = (on: boolean) => api.getEntity(flag) && api.setEntity(flag, on ? "on" : "off");
    api.setEntity(id, String(minutes));
    setFlag(minutes > 0);
    if (minutes > 0) {
      // ten demo seconds a minute, then the light goes off
      window.setTimeout(() => {
        if (api.getEntity(id)?.state !== String(minutes)) return;
        api.setEntity(id, "0");
        setFlag(false);
        api.setEntity(lightId(l), "off");
      }, Math.min(minutes, 6) * 10000);
    }
    return true;
  }
  return false;
}
