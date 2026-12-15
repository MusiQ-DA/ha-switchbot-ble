/**
 * Demo lights: one simulated device per light-strip model (Light Strip, Strip
 * Light 3, Floor Lamp, Neon Lamp, RGBICWW Strip Light, RGBICWW Light Bars,
 * Permanent Outdoor Light, RGBICWW Floor Lamp, RGBIC Neon Wire Rope Light,
 * RGBIC Neon Rope Light, Candle Warmer Lamp) and the
 * three ceiling lights (Ceiling Light, Ceiling Light Pro, RGBICWW Ceiling Light)
 * with the entities catalog/lights.py gives them (those disabled by default left out).
 * Effects, speed, music, the off timer and power follow the services; the
 * colour preview follows the running effect like the advertisement does.
 * Effect lists, names and colours come from sbble/devices/lights/presets.py.
 * The Color Bulb (its device is in demo-hass.ts) has the dynamic presets of a bulb
 * as color_bulb.py reads them: the rainbow, two user presets and the loop.
 * The RGBIC lights have own effects (panel/lights.py), kept here in memory.
 */

import type { LightEffect, LightEffectsPayload, SwitchbotDevice } from "../types";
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
  type: string; // catalog type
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
  { id: "lightstrip", name: "Light Strip", model: "WoStrip", type: "light_strip", family: "scenes", modes: ["rgb"],
    on: true, brightness: 70, rgb: [255, 120, 40] },
  { id: "striplight3", name: "Strip Light 3", model: "Strip Light 3", type: "strip_light_3", family: "scenes", modes: ["color_temp", "rgb"],
    on: true, brightness: 80, effect: "ocean" },
  { id: "floorlamp", name: "Floor Lamp", model: "Floor Lamp", type: "floor_lamp", family: "scenes", modes: ["color_temp", "rgb"],
    on: true, brightness: 60, effect: "sunset" },
  { id: "neonlamp", name: "Neon Lamp", model: "RGB Neon Rope Light", type: "rgb_neon_rope_light", family: "scenes", modes: ["rgb"],
    on: true, brightness: 90, rgb: [255, 0, 170] },
  { id: "rgbicwwstrip", name: "RGBICWW Strip Light", model: "RGBICWW Strip Light", type: "rgbicww_strip_light", family: "rgbic", beads: true,
    modes: ["color_temp", "rgb"], on: true, brightness: 75, effect: "rainbow" },
  { id: "lightbars", name: "RGBICWW Light Bars", model: "RGBICWW Light Bars", type: "rgbicww_light_bars", family: "rgbic",
    modes: ["color_temp", "rgb"], on: true, brightness: 65, effect: "game" },
  { id: "outdoor", name: "Permanent Outdoor Light", model: "Permanent Outdoor Light", type: "permanent_outdoor_light", family: "rgbic", beads: true,
    modes: ["color_temp", "rgb"], on: true, brightness: 85, effect: "christmas" },
  { id: "rgbicwwfloor", name: "RGBICWW Floor Lamp", model: "RGBICWW Floor Lamp", type: "rgbicww_floor_lamp", family: "rgbic",
    modes: ["color_temp", "rgb"], on: true, brightness: 70, effect: "halloween" },
  { id: "neonwire", name: "RGBIC Neon Wire Rope Light", model: "RGBIC Neon Wire Rope Light", type: "rgbic_neon_wire_rope_light",
    family: "rgbic", modes: ["rgb"], on: true, brightness: 80, effect: "rainbow" },
  { id: "neonrope", name: "RGBIC Neon Rope Light", model: "RGBIC Neon Rope Light", type: "rgbic_neon_rope_light", family: "rgbic",
    modes: ["rgb"], on: false, brightness: 50, effect: "party" },
  { id: "candle", name: "Candle Warmer Lamp", model: "Candle Warmer Lamp", type: "candle_warmer_lamp", family: "candle",
    modes: ["brightness"], on: true, brightness: 40 },
];

/* ---------------------------------------------------------------- ceiling lights */

/** Ceiling Light / Pro built-in scenes (ceiling_light_base.CEILING_SCENES), app order. */
const CEILING_SCENES: [key: string, name: [en: string, pl: string], brightness: number, kelvin: number][] = [
  ["full_light", ["Full light", "Pełne światło"], 100, 6200],
  ["midnight", ["Midnight", "Północ"], 1, 2700],
  ["sleeping", ["Sleeping", "Zasypianie"], 20, 2700],
  ["reading", ["Reading", "Czytanie"], 100, 6200],
  ["leisure", ["Leisure", "Odpoczynek"], 50, 2700],
  ["dining", ["Dining", "Posiłek"], 70, 3000],
];

interface CeilingSpec {
  id: string;
  name: string;
  model: string; // backend model value
  type: string; // catalog type
  rgbic: boolean;
}

const CEILINGS: CeilingSpec[] = [
  { id: "ceiling", name: "Ceiling Light", model: "WoCeiling", type: "ceiling_light", rgbic: false },
  { id: "ceilingpro", name: "Ceiling Light Pro", model: "WoCeilingPro", type: "ceiling_light_pro", rgbic: false },
  { id: "ceilingrgbic", name: "RGBICWW Ceiling Light", model: "RGBICWW Ceiling Light", type: "rgbicww_ceiling_light", rgbic: true },
];

const FEATURES = { correction: false, device_calibration: false, lock_calibration: false, half_lock: false,
  auto_calibration: false, keypad: false };
const RGBIC_FEATURES = { ...FEATURES, own_effects: true };

/* ---------------------------------------------------------------- own effects */

/** The own-effect animations (presets.OWN_EFFECT_ANIMATIONS). */
const ANIMATIONS = [[50, "flow"], [52, "bounce"], [53, "breath"], [55, "overlay"], [57, "stack"], [61, "wave"],
  [62, "flash"], [63, "comet"]].map(([mode, key]) => ({ mode: mode as number, key: key as string }));
const OWN: Record<string, LightEffect[]> = {
  demo_ceilingrgbic: [
    { key: "custom_1", name: "Evening", mode: 53, colors: ["#FF8C00", "#FF4500", "#8B0000"], speed: 30 },
    { key: "custom_2", name: "Aurora", mode: 50, colors: ["#00FF9C", "#00B3FF", "#7B2CFF", "#00FF9C"], speed: 55 },
  ],
  demo_rgbicwwstrip: [{ key: "custom_1", name: "Pool party", mode: 61, colors: ["#00E5FF", "#FF2E97"], speed: 70 }],
};
const own = (entry: string): Effect[] => (OWN[entry] ?? []).map((e) => [e.name, [e.name, e.name], e.colors]);

export const LIGHT_DEVICES: SwitchbotDevice[] = [
  ...LIGHTS.map((l, i): SwitchbotDevice => ({
    entry_id: `demo_${l.id}`, device_id: `demo-${l.id}`, name: `${l.name} (demo)`, model: l.model, type: l.type,
    model_name: l.name === "Neon Lamp" ? l.model : l.name, address: `DE:MO:00:00:05:${String(i).padStart(2, "0")}`,
    available: true, kind: "light", features: l.family === "rgbic" ? RGBIC_FEATURES : FEATURES,
  })),
  ...CEILINGS.map((c, i): SwitchbotDevice => ({
    entry_id: `demo_${c.id}`, device_id: `demo-${c.id}`, name: `${c.name} (demo)`, model: c.model, type: c.type,
    model_name: c.name, address: `DE:MO:00:00:06:${String(i).padStart(2, "0")}`, available: true, kind: "light",
    features: c.rgbic ? RGBIC_FEATURES : FEATURES,
  })),
];

const ON_STATES = { off: ["Off", "Wyłączona"], on: ["On", "Włączona"], last_state: ["Last state", "Ostatni stan"] } as Record<string, Text>;
const MUSIC_STYLES: Record<string, Text> = {
  beat: ["Beat", "Rytm"], audio_wave: ["Audio wave", "Fala dźwięku"], bloom: ["Bloom", "Rozkwit"],
  collision: ["Collision", "Zderzenie"], flow: ["Flow", "Przepływ"], energy: ["Energy", "Energia"],
};
const MUSIC_COLOURS = ["#FF0040", "#FF8000", "#FFE000", "#00FF60", "#0080FF", "#A000FF"];

const slug = (l: Spec) => `${l.id}_demo`;
const lightId = (l: Spec) => `light.${slug(l)}`;
const effects = (l: Spec) => (l.family === "rgbic" ? [...EFFECTS, ...own(`demo_${l.id}`)] : l.family === "scenes" ? SCENES : []);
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
  setupCeilingDemo();
  setupBulbDemo();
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

/** Ceiling Light / Pro: the last daylight brightness and K, as the library keeps them. */
const daylight: Record<string, { brightness: number; kelvin: number }> = {};
const cslug = (c: CeilingSpec) => `${c.id}_demo`;

/** The scene with exactly these values, the first one winning (CeilingCommonUtils.w). */
const sceneOf = (brightness: number, kelvin: number) =>
  CEILING_SCENES.find(([, , b, k]) => b === brightness && k === kelvin)?.[0] ?? null;

function ceilingAttrs(brightness: number, kelvin: number, night: boolean) {
  // the night light: brightness 20 in the frame; what the light reports then is not known (?)
  return {
    brightness: Math.round((night ? 20 : brightness) * 2.55),
    color_temp_kelvin: kelvin,
    color_mode: "color_temp",
    effect: night ? null : sceneOf(brightness, kelvin),
  };
}

function setupCeilingDemo(): void {
  for (const c of CEILINGS) {
    const dev = `demo-${c.id}`;
    const s = cslug(c);
    if (c.rgbic) {
      api.entity(`light.${s}_main_light`, dev, ["Main light", "Światło główne"], "on", {
        brightness: Math.round(80 * 2.55), color_temp_kelvin: 4000, color_mode: "color_temp",
        supported_color_modes: ["color_temp"], min_color_temp_kelvin: 2700, max_color_temp_kelvin: 6500,
      });
      api.entity(`light.${s}_ring`, dev, ["Colour ring", "Pierścień"], "on", {
        brightness: Math.round(60 * 2.55), supported_color_modes: ["rgb"], color_mode: "brightness",
        effect_list: [...EFFECTS, ...own(`demo_${c.id}`)].map((e) => e[0]), supported_features: 4, effect: "rainbow", rgb_color: null,
      });
      api.entity(`select.${s}_power_on_state`, dev, ["Power-on state", "Stan po zaniku prądu"], "last_state",
        { options: ["off", "on", "last_state"] }, "config", ON_STATES);
      api.entity(`number.${s}_effect_speed`, dev, ["Effect speed", "Prędkość efektu"], "98",
        { min: 0, max: 100, step: 1, mode: "slider", unit_of_measurement: "%" }, "config");
    } else {
      daylight[c.id] = { brightness: 70, kelvin: 3000 };
      api.entity(`light.${s}`, dev, "", "on", {
        supported_color_modes: ["color_temp"], min_color_temp_kelvin: 2700, max_color_temp_kelvin: 6500,
        effect_list: CEILING_SCENES.map((e) => e[0]), supported_features: 4,
        ...ceilingAttrs(70, 3000, false),
      });
      api.entity(`switch.${s}_night_light`, dev, ["Night light", "Światło nocne"], "off", { device_class: "switch" });
      api.entity(`switch.${s}_sound`, dev, ["Key tone", "Dźwięk przycisków"], "on", {}, "config");
    }
    api.entity(`button.${s}_refresh_settings`, dev, ["Refresh settings", "Odśwież ustawienia"],
      new Date(Date.now() - 2 * 3600000).toISOString(), {}, "diagnostic");
  }
}

/** Services of the demo ceiling lights; false: not theirs. */
function ceilingService(domain: string, service: string, data: Record<string, any>): boolean {
  const id = data.entity_id as string;
  const c = CEILINGS.find((x) => id.split(".")[1].startsWith(cslug(x)));
  if (!c) return false;
  const s = cslug(c);
  const on = service === "turn_on";
  const pct = data.brightness_pct !== undefined ? Number(data.brightness_pct)
    : data.brightness !== undefined ? Math.round(Number(data.brightness) / 2.55) : undefined;
  if (c.rgbic) {
    if (domain !== "light") return false; // settings: the generic handlers
    if (!on) {
      api.setEntity(id, "off"); // each part on its own (570F490101 mask)
      return true;
    }
    const attrs: Record<string, any> = {};
    if (pct !== undefined) attrs.brightness = Math.round(pct * 2.55);
    if (id.endsWith("_main_light")) {
      if (data.color_temp_kelvin) attrs.color_temp_kelvin = Number(data.color_temp_kelvin);
    } else if (data.effect !== undefined) {
      Object.assign(attrs, { effect: data.effect, rgb_color: null, color_mode: "brightness" });
    } else if (data.rgb_color) {
      Object.assign(attrs, { effect: null, rgb_color: data.rgb_color, color_mode: "rgb" });
    }
    api.setEntity(id, "on", attrs);
    return true;
  }
  const light = `light.${s}`;
  const night = `switch.${s}_night_light`;
  const day = daylight[c.id];
  if (domain === "switch" && id === night) {
    // on: the night frame; off: back to the last daylight brightness and K
    api.setEntity(night, on ? "on" : "off");
    api.setEntity(light, "on", ceilingAttrs(day.brightness, day.kelvin, on));
    return true;
  }
  if (domain !== "light") return false;
  if (!on) {
    api.setEntity(light, "off");
    return true;
  }
  const scene = CEILING_SCENES.find((x) => x[0] === data.effect);
  const nightOn = api.getEntity(night)?.state === "on";
  if (scene) Object.assign(day, { brightness: scene[2], kelvin: scene[3] });
  else if (data.color_temp_kelvin) Object.assign(day, { kelvin: Number(data.color_temp_kelvin), brightness: pct ?? day.brightness });
  else if (pct !== undefined) day.brightness = pct;
  else {
    // plain on: the light keeps its mode
    api.setEntity(light, "on", ceilingAttrs(day.brightness, day.kelvin, nightOn));
    return true;
  }
  // scenes and sliders are daylight (type 00): they leave the night light
  api.setEntity(night, "off");
  api.setEntity(light, "on", ceilingAttrs(day.brightness, day.kelvin, false));
  return true;
}

/* ---------------------------------------------------------------- Color Bulb */

const BULB = "light.bulb_demo";
const BULB_DEV = "demo-bulb";
/** Dynamic presets of the demo bulb (color_bulb.py keys): rainbow, two user presets, loop. */
const BULB_EFFECTS: [key: string, name: [en: string, pl: string], modes: string[]][] = [
  ["colorful", ["Rainbow", "Tęcza"], ["fade_in"]],
  ["flickering", ["Preset 1", "Preset 1"], ["breath", "flash"]],
  ["breathing", ["Preset 2", "Preset 2"], ["fade_in", "fade_out"]],
  ["loop", ["Loop", "Pętla"], []],
];

function setupBulbDemo(): void {
  api.entity(BULB, BULB_DEV, "", "on", {
    brightness: Math.round(70 * 2.55), supported_color_modes: ["color_temp", "rgb"],
    min_color_temp_kelvin: 2700, max_color_temp_kelvin: 6500, supported_features: 4,
    effect_list: BULB_EFFECTS.map((e) => e[0]), effect: "colorful", color_mode: "brightness", rgb_color: null,
    preset_modes: Object.fromEntries(BULB_EFFECTS.filter((e) => e[2].length).map((e) => [e[0], e[2]])),
  });
  api.entity("select.bulb_demo_power_on_state", BULB_DEV, ["Power-on state", "Stan po zaniku prądu"], "last_state",
    { options: ["off", "on", "last_state"] }, "config", ON_STATES);
  api.entity("number.bulb_demo_off_timer", BULB_DEV, ["Off timer", "Wyłącznik czasowy"], "0",
    { min: 0, max: 1440, step: 1, mode: "box", unit_of_measurement: "min" });
  // usage counters (570F480601): the last day; 7 days and month are disabled by default
  api.entity("sensor.bulb_demo_usage_day_time", BULB_DEV, ["Lit time (last day)", "Czas świecenia (ostatni dzień)"],
    "3.5", { device_class: "duration", unit_of_measurement: "h" }, "diagnostic");
  api.entity("sensor.bulb_demo_usage_day_energy", BULB_DEV, ["Energy (last day)", "Energia (ostatni dzień)"],
    "0.028", { device_class: "energy", unit_of_measurement: "kWh" }, "diagnostic");
  api.entity("button.bulb_demo_refresh_settings", BULB_DEV, ["Refresh settings", "Odśwież ustawienia"],
    new Date(Date.now() - 4 * 3600000).toISOString(), {}, "diagnostic");
}

/** Services of the demo bulb, as color_bulb.py keeps the state; false: not its own. */
function bulbService(domain: string, service: string, data: Record<string, any>): boolean {
  const id = data.entity_id as string;
  if (!id?.startsWith("light.bulb_demo") && id !== "number.bulb_demo_off_timer") return false;
  if (domain === "number") {
    const minutes = Number(data.value);
    api.setEntity(id, String(minutes));
    if (minutes > 0) {
      window.setTimeout(() => {
        if (api.getEntity(id)?.state !== String(minutes)) return;
        api.setEntity(id, "0");
        api.setEntity(BULB, "off");
      }, Math.min(minutes, 6) * 10000);
    }
    return true;
  }
  if (service !== "turn_on") {
    api.setEntity(id, "off");
    return true;
  }
  const attrs: Record<string, any> = {};
  if (data.brightness_pct !== undefined) attrs.brightness = Math.round(Number(data.brightness_pct) * 2.55);
  if (data.brightness !== undefined) attrs.brightness = Number(data.brightness);
  if (data.effect !== undefined) {
    // modes 3 (preset) / 4 (loop): an effect, no colour or K of its own
    Object.assign(attrs, { effect: data.effect, color_mode: "brightness", rgb_color: null, color_temp_kelvin: null });
  } else if (data.rgb_color) {
    Object.assign(attrs, { effect: null, color_mode: "rgb", rgb_color: data.rgb_color, color_temp_kelvin: null });
  } else if (data.color_temp_kelvin) {
    Object.assign(attrs, { effect: null, color_mode: "color_temp", color_temp_kelvin: Number(data.color_temp_kelvin),
      rgb_color: null });
  }
  api.setEntity(id, "on", attrs);
  return true;
}

const bySlug = (id: string) => LIGHTS.find((l) => id.split(".")[1].startsWith(`${slug(l)}`));

/** Effect name of a demo light, for formatEntityAttributeValue. */
export function lightEffectLabel(entityId: string, value: string): Text | undefined {
  if (entityId === BULB) return BULB_EFFECTS.find((e) => e[0] === value)?.[1];
  const l = LIGHTS.find((x) => lightId(x) === entityId);
  if (l) return effects(l).find((e) => e[0] === value)?.[1];
  const c = CEILINGS.find((x) => entityId.split(".")[1]?.startsWith(cslug(x)));
  if (!c) return undefined;
  return c.rgbic ? [...EFFECTS, ...own(`demo_${c.id}`)].find((e) => e[0] === value)?.[1] : CEILING_SCENES.find((e) => e[0] === value)?.[1];
}

/** Light services of the demo lights; false: not ours. */
export function lightService(domain: string, service: string, data: Record<string, any>): boolean {
  if (ceilingService(domain, service, data)) return true;
  if (bulbService(domain, service, data)) return true;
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

/** The light that plays the own effects of a demo entry (RGBICWW Ceiling Light: the ring). */
function effectLight(entry: string): string | undefined {
  const l = LIGHTS.find((x) => `demo_${x.id}` === entry);
  if (l) return lightId(l);
  const c = CEILINGS.find((x) => `demo_${x.id}` === entry && x.rgbic);
  return c ? `light.${cslug(c)}_ring` : undefined;
}

/** ``lights/effects`` of the demo RGBIC lights, as panel/lights.py answers it. */
export function lightEffectsOp(msg: Record<string, any>): LightEffectsPayload & { result: unknown } {
  const entry = msg.entry_id as string;
  const list = (OWN[entry] ??= []);
  const data = (msg.data ?? {}) as Partial<LightEffect>;
  const light = effectLight(entry);
  if (!light) throw new Error("Device not found or not loaded");
  let result: unknown = null;
  const check = () => {
    if (!data.colors?.length || data.colors.length > 15) throw new Error("ValueError: an effect has 1-15 colours");
    if (!ANIMATIONS.some((a) => a.mode === data.mode)) throw new Error(`ValueError: unknown animation ${data.mode}`);
  };
  switch (msg.op) {
    case "save": {
      check();
      const name = (data.name ?? "").trim();
      if (!name) throw new Error("ValueError: the name has 1-40 characters");
      if (EFFECTS.some((e) => e[0] === name.toLowerCase())) throw new Error(`ValueError: ${name} is a built-in effect`);
      if (list.some((e) => e.key !== data.key && e.name.toLowerCase() === name.toLowerCase()))
        throw new Error(`ValueError: an effect named ${name} already exists`);
      const key = data.key ?? `custom_${Math.max(0, ...list.map((e) => Number(e.key.split("_")[1]))) + 1}`;
      const effect = { key, name, mode: data.mode!, colors: data.colors!, speed: data.speed ?? 50 };
      const i = list.findIndex((e) => e.key === key);
      if (i >= 0) list[i] = effect;
      else list.push(effect);
      result = key;
      break;
    }
    case "delete":
      OWN[entry] = list.filter((e) => e.key !== data.key);
      break;
    case "try":
      check();
      api.setEntity(light, "on", { effect: null, rgb_color: null, color_mode: "brightness" });
      break;
    case "copy": {
      const running = api.getEntity(light)?.attributes.effect as string | undefined;
      const mine = (OWN[entry] ?? []).find((e) => e.name === running);
      result = mine
        ? { mode: mine.mode, colors: mine.colors, speed: mine.speed, own_animation: true, known: mine.name }
        : running === "romance" || running === "meditation"
          ? { mode: 53, colors: EFFECTS.find((e) => e[0] === running)![2], speed: 39, own_animation: true, known: running }
          : { mode: 22, colors: EFFECTS[15][2], speed: 98, own_animation: false, known: running ?? null };
      break;
    }
  }
  const st = api.getEntity(light)!;
  const builtIn = st.attributes.effect_list.filter((e: string) => EFFECTS.some((x) => x[0] === e));
  api.setEntity(light, st.state, { effect_list: [...builtIn, ...(OWN[entry] ?? []).map((e) => e.name)] });
  return { result, effects: structuredClone(OWN[entry] ?? []), animations: ANIMATIONS, max_colors: 15 };
}
