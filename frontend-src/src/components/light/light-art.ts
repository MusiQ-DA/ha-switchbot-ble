/**
 * Original illustrations of the light strips, one per family, drawn from
 * scratch in the theme's colours (like lock-art.ts and cover-art.ts):
 *  - strip: the tape itself, on its reel with the end unrolled to the controller
 *    (Light Strip, Strip Light 3, RGBICWW Strip Light);
 *  - floor_lamp: a slim corner lamp on a round foot (Floor Lamp, RGBICWW Floor Lamp);
 *  - bars: a pair of light bars beside a monitor (RGBICWW Light Bars);
 *  - neon: a neon rope bent into a wave on the wall (Neon Lamp, RGBIC neon ropes);
 *  - outdoor: pucks along the eaves of a house (Permanent Outdoor Light);
 *  - candle: a warmer lamp over a jar candle (Candle Warmer Lamp);
 *  - ceiling: a small domed round lamp (Ceiling Light);
 *  - ceiling_pro: a wide, slim round panel with a frame and a groove (Ceiling Light Pro);
 *  - ceiling_rgbic: a white centre inside a ring of colour LEDs (RGBICWW Ceiling Light);
 *  - bulb: a pear-shaped bulb hanging on its cord from the ceiling (Color Bulb); the glass
 *    takes the light's colour (several colours of a dynamic preset as a gradient).
 * The ceiling lights are seen from below at an angle, their light falling to the floor
 * in the colour of their colour temperature; the night light is a small amber glow.
 * The LEDs take the light's colours (RGBIC: each segment its own); they glow
 * with the brightness and shimmer while an effect runs. One <svg viewBox="0 0 320 200">.
 */

import { css, svg, type SVGTemplateResult } from "lit";

export type LightVariant =
  | "strip"
  | "floor_lamp"
  | "bars"
  | "neon"
  | "outdoor"
  | "candle"
  | "ceiling"
  | "ceiling_pro"
  | "ceiling_rgbic"
  | "bulb";

export interface LightScene {
  on: boolean;
  /** 0..1 */
  brightness: number;
  /** colours of the LEDs, #RRGGBB, repeated along the light */
  colours: string[];
  /** every LED its own colour (RGBIC) instead of the first colour only */
  segmented?: boolean;
  /** an effect or scene runs: the LEDs shimmer */
  animated?: boolean;
  /** ceiling lights: colour temperature of the white light, K */
  kelvin?: number;
  /** Ceiling Light (Pro): the night light is on */
  night?: boolean;
  /** RGBICWW Ceiling Light: the white main light (on / brightness / colours above are the ring's) */
  white?: { on: boolean; brightness: number; kelvin?: number };
}

/**
 * Model -> drawing; null for lights without one. Takes the
 * backend's model value ("WoStrip", "RGBICWW Floor Lamp") or a slug ("floor_lamp").
 */
export function lightVariant(model: string): LightVariant | null {
  const m = model.toLowerCase().replace(/[^a-z0-9]+/g, "_");
  if (m === "wobulb" || m === "bulb" || m === "color_bulb") return "bulb";
  if (m.includes("floor_lamp")) return "floor_lamp";
  if (m.includes("light_bars")) return "bars";
  if (m.includes("neon")) return "neon";
  if (m.includes("outdoor")) return "outdoor";
  if (m.includes("candle")) return "candle";
  if (m === "woceilingpro" || m === "ceiling_light_pro") return "ceiling_pro";
  if (m === "woceiling" || m === "ceiling_light") return "ceiling";
  if (m.includes("ceiling")) return "ceiling_rgbic";
  if (["wostrip", "light_strip", "strip_light_3", "rgbicww_strip_light"].includes(m)) return "strip";
  return null;
}

const OFF = "var(--la-off)";

/** Colour of LED ``i`` of ``n``. */
function led(scene: LightScene, i: number, n: number): string {
  if (!scene.on || !scene.colours.length) return OFF;
  if (!scene.segmented) return scene.colours[0];
  // spread the colours along the light, as the RGBIC segments do
  return scene.colours[Math.floor((i / n) * scene.colours.length) % scene.colours.length];
}

/** LEDs at ``points``, with their glow underneath. */
function leds(scene: LightScene, points: [number, number][], r = 3.2): SVGTemplateResult {
  const glow = scene.on ? 0.25 + 0.6 * scene.brightness : 0;
  return svg`<g class=${scene.animated && scene.on ? "leds animated" : "leds"}>
    ${points.map(([x, y], i) => svg`<circle cx=${x} cy=${y} r=${r * 3} class="glow"
      style="fill:${led(scene, i, points.length)};opacity:${glow * 0.35}"/>`)}
    ${points.map(([x, y], i) => svg`<circle cx=${x} cy=${y} r=${r} class="led"
      style="fill:${led(scene, i, points.length)};animation-delay:${(i % 7) * -0.17}s"/>`)}
  </g>`;
}

function line(x1: number, y1: number, x2: number, y2: number, n: number): [number, number][] {
  return Array.from({ length: n }, (_, i) => [x1 + ((x2 - x1) * i) / (n - 1), y1 + ((y2 - y1) * i) / (n - 1)]);
}

function floor(y = 176) {
  return svg`<line x1="16" y1=${y} x2="304" y2=${y} class="floor"/>`;
}

/* ------------------------------------------------------------------ families */

/** Points along the reel's coil, from the hub out to where the tape leaves it (bottom, heading right). */
function coil(cx: number, cy: number, r0: number, r1: number, turns: number, step: number): [number, number][] {
  const pts: [number, number][] = [];
  const end = Math.PI / 2;
  const span = turns * 2 * Math.PI;
  for (let a = span; a >= 0; ) {
    const r = r1 - ((r1 - r0) * a) / span;
    pts.push([cx + r * Math.cos(end + a), cy + r * Math.sin(end + a)]);
    a -= step / r; // even spacing along the tape
  }
  return pts;
}

function strip(scene: LightScene) {
  // the tape itself: a reel of it, the outer end unrolled along the floor to the controller
  const cx = 92;
  const cy = 94;
  const R = 60; // outer turn of the coil
  const turn = coil(cx, cy, 24, R, 2.6, 1);
  const tape = [...turn, ...line(cx + 6, cy + R, 236, cy + R, 120)];
  const path = `M${tape.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join(" L")}`;
  const ledPts = [...coil(cx, cy, 24, R, 2.6, 12), ...line(cx + 16, cy + R, 230, cy + R, 11)];
  return svg`
    <ellipse cx=${cx + 70} cy=${cy + 12} rx="150" ry="74" class="halo"
      style="fill:${scene.on ? led(scene, 0, 1) : "none"};opacity:${scene.on ? 0.1 + 0.2 * scene.brightness : 0}"/>
    <circle cx=${cx} cy=${cy} r=${R + 8} class="reel"/>
    <path d=${path} class="tape-edge"/>
    <path d=${path} class="tape"/>
    <circle cx=${cx} cy=${cy} r="18" class="hub"/>
    <circle cx=${cx} cy=${cy} r="6" class="hole"/>
    ${leds(scene, ledPts, 2.6)}
    <rect x="236" y=${cy + R - 9} width="36" height="18" rx="3" class="box"/>
    <circle cx="254" cy=${cy + R} r="3" class="hole"/>
    <path d=${`M272 ${cy + R} C286 ${cy + R} 284 ${cy + R + 8} 298 ${cy + R + 8}`} class="cable"/>
    <rect x="298" y=${cy + R + 2} width="14" height="12" rx="2" class="box"/>
    ${floor(cy + R + 8)}`;
}

function floorLamp(scene: LightScene) {
  const pts = line(160, 34, 160, 150, 16);
  return svg`
    <path d="M118 176 L160 26 L202 176 Z" class="halo"
      style="fill:${scene.on ? led(scene, 0, 1) : "none"};opacity:${scene.on ? 0.08 + 0.2 * scene.brightness : 0}"/>
    <rect x="152" y="26" width="16" height="132" rx="8" class="pole"/>
    ${leds(scene, pts, 3.4)}
    <rect x="156" y="158" width="8" height="12" class="stand"/>
    <ellipse cx="160" cy="172" rx="30" ry="6" class="foot"/>
    <line x1="160" y1="178" x2="230" y2="178" class="cable"/>
    ${floor(178)}`;
}

function bars(scene: LightScene) {
  const left = line(84, 60, 84, 150, 10);
  const right = line(236, 60, 236, 150, 10);
  return svg`
    <ellipse cx="160" cy="90" rx="130" ry="70" class="halo"
      style="fill:${scene.on ? led(scene, 0, 1) : "none"};opacity:${scene.on ? 0.06 + 0.16 * scene.brightness : 0}"/>
    <rect x="110" y="56" width="100" height="66" rx="4" class="tv"/>
    <rect x="115" y="61" width="90" height="56" rx="2" class="screen"/>
    <path d="M152 122 L148 150 H172 L168 122" class="stand"/>
    ${[76, 228].map((x) => svg`<rect x=${x} y="52" width="16" height="106" rx="7" class="pole"/>
      <rect x=${x - 4} y="156" width="24" height="6" rx="2" class="foot"/>`)}
    ${leds(scene, [...left, ...right] as [number, number][], 3.4)}
    <rect x="40" y="162" width="240" height="8" rx="3" class="desk"/>
    ${floor()}`;
}

function neon(scene: LightScene) {
  // one wave of rope: the colour runs along a thick rounded stroke
  const d = "M40 120 C70 40, 110 40, 140 100 S210 160, 240 90 S280 50, 292 70";
  const n = 9;
  const stops = Array.from({ length: n }, (_, i) => led(scene, i, n));
  const id = "la-neon";
  return svg`
    <defs><linearGradient id=${id} x1="0" x2="1" y1="0" y2="0">
      ${stops.map((c, i) => svg`<stop offset=${i / (n - 1)} style="stop-color:${c}"/>`)}
    </linearGradient></defs>
    <rect x="20" y="20" width="280" height="150" rx="6" class="wallpanel"/>
    <path d=${d} class="rope-glow" style="stroke:url(#${id});opacity:${scene.on ? 0.2 + 0.4 * scene.brightness : 0}"/>
    <path d=${d} class=${scene.animated && scene.on ? "rope animated" : "rope"}
      style="stroke:${scene.on ? `url(#${id})` : OFF}"/>
    <path d="M40 120 C36 140, 30 160, 30 176" class="cable"/>
    <rect x="24" y="168" width="14" height="8" rx="2" class="box"/>
    ${floor()}`;
}

function outdoor(scene: LightScene) {
  // gable roof: the pucks follow both eaves
  const pts = [...line(46, 92, 152, 34, 9), ...line(168, 34, 274, 92, 9)];
  return svg`
    <rect x="0" y="0" width="320" height="200" class="night"/>
    <path d="M30 100 L160 26 L290 100" class="roof"/>
    <rect x="58" y="96" width="204" height="80" class="house"/>
    <rect x="96" y="118" width="34" height="30" rx="2" class="window"/>
    <rect x="190" y="118" width="34" height="30" rx="2" class="window"/>
    <rect x="146" y="130" width="28" height="46" rx="2" class="door"/>
    ${leds(scene, pts as [number, number][], 3.6)}
    ${pts.map(([x, y], i) => svg`<path d="M${x - 10} ${y + 8} Q${x} ${y + 40} ${x + 10} ${y + 8} Z" class="beam"
      style="fill:${led(scene, i, pts.length)};opacity:${scene.on ? 0.06 + 0.14 * scene.brightness : 0}"/>`)}
    ${floor()}`;
}

function candle(scene: LightScene) {
  const warm = scene.on ? "#ffb347" : OFF;
  return svg`
    <path d="M118 86 L92 170 H228 L202 86 Z" class="halo"
      style="fill:${warm};opacity:${scene.on ? 0.1 + 0.3 * scene.brightness : 0}"/>
    <path d="M110 86 Q160 50 210 86 Z" class="shade"/>
    <circle cx="160" cy="86" r="7" class="bulb" style="fill:${warm}"/>
    <path d="M160 64 V34 Q160 22 172 22 H232 Q244 22 244 34 V170" class="arm"/>
    <ellipse cx="244" cy="172" rx="26" ry="5" class="foot"/>
    <rect x="132" y="122" width="56" height="48" rx="8" class="jar"/>
    <rect x="132" y="134" width="56" height="34" rx="6" class="wax"/>
    <line x1="160" y1="134" x2="160" y2="126" class="wick"/>
    ${floor(178)}`;
}

/* ------------------------------------------------------------------ ceiling lights */

const NIGHT = "#ffb347";

/** Colour of white light at ``kelvin``: warm amber at 2700 K to cool blue-white at 6500 K. */
export function kelvinColour(kelvin = 4000): string {
  const t = Math.max(0, Math.min(1, (kelvin - 2700) / 3800));
  const warm = [255, 184, 108];
  const cool = [222, 234, 255];
  return `#${warm.map((w, i) => Math.round(w + (cool[i] - w) * t).toString(16).padStart(2, "0")).join("")}`;
}

function ceilingLine() {
  return svg`<rect x="0" y="0" width="320" height="22" class="ceilingplane"/>
    <line x1="0" y1="22" x2="320" y2="22" class="floor"/>`;
}

/** The light falling from a lamp of half-width ``w`` at height ``y``. */
function cone(colour: string, opacity: number, w: number, y: number) {
  return svg`<path d=${`M${160 - w} ${y} L22 178 H298 L${160 + w} ${y} Z`} class="halo"
    style="fill:${colour};opacity:${opacity}"/>`;
}

/** Fill of a lit diffuser: the light's colour over the theme's fill. */
function lit(colour: string, on: boolean, brightness: number) {
  return on ? `fill:color-mix(in srgb, ${colour} ${Math.round(45 + 55 * brightness)}%, var(--la-fill))` : "";
}

/** Ceiling Light / Pro: daylight in its colour temperature, or the night light. */
function whiteLight(scene: LightScene): { colour: string; glow: number; face: string } {
  if (!scene.on) return { colour: "none", glow: 0, face: "" };
  if (scene.night) return { colour: NIGHT, glow: 0.12, face: "" };
  const colour = kelvinColour(scene.kelvin);
  return { colour, glow: 0.12 + 0.3 * scene.brightness, face: lit(colour, true, scene.brightness) };
}

function nightDot(scene: LightScene, cy: number) {
  if (!scene.on || !scene.night) return svg``;
  return svg`<circle cx="160" cy=${cy} r="16" class="glow" style="fill:${NIGHT};opacity:.6"/>
    <circle cx="160" cy=${cy} r="5" class="led" style="fill:${NIGHT}"/>`;
}

function ceiling(scene: LightScene) {
  // a small dome: mounting plate, short shell, the round diffuser seen from below
  const w = whiteLight(scene);
  return svg`
    ${cone(w.colour, w.glow, 62, 44)}
    ${ceilingLine()}
    <path d="M92 22 V36 A68 24 0 0 0 228 36 V22 Z" class="shell"/>
    <ellipse cx="160" cy="36" rx="68" ry="24" class="diffuser" style=${w.face}/>
    <ellipse cx="160" cy="33" rx="40" ry="12" class="sheen"/>
    ${nightDot(scene, 38)}
    ${floor(178)}`;
}

function ceilingPro(scene: LightScene) {
  // wide and slim: a framed panel with a decorative groove
  const w = whiteLight(scene);
  return svg`
    ${cone(w.colour, w.glow, 100, 36)}
    ${ceilingLine()}
    <path d="M48 22 V30 A112 26 0 0 0 272 30 V22 Z" class="shell"/>
    <ellipse cx="160" cy="30" rx="112" ry="26" class="frame"/>
    <ellipse cx="160" cy="30" rx="98" ry="21" class="diffuser" style=${w.face}/>
    <ellipse cx="160" cy="30" rx="62" ry="13" class="groove"/>
    ${nightDot(scene, 30)}
    ${floor(178)}`;
}

function ellipsePoints(cx: number, cy: number, rx: number, ry: number, n: number): [number, number][] {
  return Array.from({ length: n }, (_, i) => {
    const a = (i / n) * 2 * Math.PI + Math.PI / 2;
    return [cx + rx * Math.cos(a), cy + ry * Math.sin(a)];
  });
}

function ceilingRgbic(scene: LightScene) {
  // white centre (main light) inside a ring of RGBIC LEDs (the colour ring)
  const white = scene.white ?? { on: false, brightness: 0 };
  const wc = kelvinColour(white.kelvin);
  const ring = scene.on && scene.colours.length ? led(scene, 0, 1) : "none";
  return svg`
    ${cone(white.on ? wc : "none", white.on ? 0.1 + 0.3 * white.brightness : 0, 70, 34)}
    <ellipse cx="160" cy="70" rx="150" ry="50" class="halo"
      style="fill:${ring};opacity:${scene.on ? 0.08 + 0.18 * scene.brightness : 0}"/>
    ${ceilingLine()}
    <path d="M48 22 V32 A112 26 0 0 0 272 32 V22 Z" class="shell"/>
    <ellipse cx="160" cy="32" rx="112" ry="26" class="frame"/>
    <ellipse cx="160" cy="32" rx="102" ry="23" class="ringtrack"/>
    <ellipse cx="160" cy="32" rx="74" ry="16" class="diffuser" style=${lit(wc, white.on, white.brightness)}/>
    ${leds(scene, ellipsePoints(160, 32, 90, 20, 28), 3)}
    ${floor(178)}`;
}

function bulb(scene: LightScene) {
  // a bare bulb on a pendant cord: ceiling rose, cord, socket, pear-shaped glass
  const colours = scene.on && scene.colours.length ? scene.colours : [];
  const main = colours[0] ?? "none";
  const glow = scene.on ? 0.1 + 0.3 * scene.brightness : 0;
  // narrow neck under the socket, widening into a round globe below
  const glass = "M149 92 H171 C171 104 176 110 184 117 C196 127 198 138 198 144 A38 38 0 0 1 122 144 C122 138 124 127 136 117 C144 110 149 104 149 92 Z";
  const fill = colours.length > 1 ? "url(#la-bulb-grad)"
    : colours.length ? `color-mix(in srgb, ${main} ${Math.round(45 + 55 * scene.brightness)}%, var(--la-fill))` : "";
  return svg`
    <defs>
      <linearGradient id="la-bulb-grad" x1="0" y1="0" x2="1" y2="1">
        ${colours.map((c, i) => svg`<stop offset=${`${(i / Math.max(1, colours.length - 1)) * 100}%`} stop-color=${c}/>`)}
      </linearGradient>
    </defs>
    ${cone(colours.length > 1 ? colours[1] : main, glow * 0.8, 30, 160)}
    <circle cx="160" cy="142" r=${50} class="halo" style="fill:${main};opacity:${glow * 1.6}"/>
    ${ceilingLine()}
    <path d="M140 22 V28 A20 6 0 0 0 180 28 V22 Z" class="shell"/>
    <line x1="160" y1="30" x2="160" y2="70" class="cord"/>
    <path d="M150 70 H170 L172 92 H148 Z" class="socket"/>
    <line x1="149" y1="78" x2="171" y2="78" class="groove"/>
    <line x1="148.5" y1="85" x2="171.5" y2="85" class="groove"/>
    <path d=${glass} class=${scene.animated && scene.on ? "glass animated" : "glass"} style=${fill ? `fill:${fill}` : ""}/>
    <path d="M136 134 C133 142 134 150 138 157" class="sheen-line"/>
    ${floor(192)}`;
}

const DRAW: Record<LightVariant, (s: LightScene) => SVGTemplateResult> = {
  strip,
  floor_lamp: floorLamp,
  bars,
  neon,
  outdoor,
  candle,
  ceiling,
  ceiling_pro: ceilingPro,
  ceiling_rgbic: ceilingRgbic,
  bulb,
};

export function lightArt(variant: LightVariant, scene: LightScene): SVGTemplateResult {
  return svg`<svg class=${`lightart ${variant}`} viewBox="0 0 320 200" role="img" aria-hidden="true">
    ${DRAW[variant](scene)}
  </svg>`;
}

export const lightArtStyles = css`
  svg.lightart {
    width: 100%;
    max-height: 220px;
    --la-line: var(--primary-text-color);
    --la-soft: var(--secondary-text-color);
    --la-fill: var(--card-background-color);
    --la-fill2: var(--secondary-background-color);
    --la-off: color-mix(in srgb, var(--la-soft) 45%, var(--la-fill));
  }
  .lightart * { vector-effect: non-scaling-stroke; }
  .lightart .floor { stroke: var(--la-soft); stroke-width: 2; opacity: .45; }
  .lightart .tv, .lightart .pole, .lightart .house { fill: var(--la-fill2); stroke: var(--la-line); stroke-width: 1.5; }
  .lightart .screen { fill: color-mix(in srgb, var(--la-line) 78%, var(--la-fill)); }
  .lightart .stand, .lightart .desk, .lightart .foot, .lightart .box, .lightart .arm-foot {
    fill: var(--la-fill2); stroke: var(--la-line); stroke-width: 1.2;
  }
  .lightart .halo { filter: blur(10px); transition: opacity .4s ease; }
  .lightart .led { stroke: color-mix(in srgb, var(--la-line) 30%, transparent); stroke-width: .6; transition: fill .4s ease; }
  .lightart .glow { filter: blur(3px); transition: opacity .4s ease; }
  .lightart .leds.animated .led { animation: la-shimmer 1.6s ease-in-out infinite; }
  .lightart .reel { fill: color-mix(in srgb, var(--la-fill2) 60%, transparent); stroke: var(--la-soft); stroke-width: 1.2; }
  .lightart .hub { fill: var(--la-fill2); stroke: var(--la-line); stroke-width: 1.5; }
  .lightart .hole { fill: var(--la-fill); stroke: var(--la-line); stroke-width: 1; }
  .lightart .tape-edge { fill: none; stroke: var(--la-line); stroke-width: 8; stroke-linejoin: round; opacity: .55; }
  .lightart .tape { fill: none; stroke: var(--la-fill2); stroke-width: 6; stroke-linejoin: round; }
  .lightart .cable { fill: none; stroke: var(--la-soft); stroke-width: 2; stroke-linecap: round; }
  .lightart .wallpanel { fill: color-mix(in srgb, var(--la-fill2) 70%, var(--la-fill)); }
  .lightart .rope { fill: none; stroke-width: 9; stroke-linecap: round; }
  .lightart .rope.animated { animation: la-shimmer 2.4s ease-in-out infinite; }
  .lightart .rope-glow { fill: none; stroke-width: 26; stroke-linecap: round; filter: blur(8px); }
  .lightart .night { fill: color-mix(in srgb, #1a2340 60%, var(--la-fill)); }
  .lightart .roof { fill: none; stroke: var(--la-line); stroke-width: 5; stroke-linejoin: round; stroke-linecap: round; }
  .lightart .window { fill: color-mix(in srgb, #ffd27a 40%, var(--la-fill2)); stroke: var(--la-line); stroke-width: 1.2; }
  .lightart .door { fill: var(--la-fill); stroke: var(--la-line); stroke-width: 1.2; }
  .lightart .beam { filter: blur(4px); }
  .lightart .shade { fill: var(--la-fill2); stroke: var(--la-line); stroke-width: 1.5; }
  .lightart .arm { fill: none; stroke: var(--la-line); stroke-width: 4; stroke-linecap: round; }
  .lightart .jar { fill: color-mix(in srgb, var(--la-fill) 60%, transparent); stroke: var(--la-line); stroke-width: 1.5; }
  .lightart .wax { fill: color-mix(in srgb, #f3e3c3 80%, var(--la-fill)); }
  .lightart .wick { stroke: var(--la-line); stroke-width: 2; }
  .lightart .ceilingplane { fill: color-mix(in srgb, var(--la-fill2) 70%, var(--la-fill)); }
  .lightart .shell, .lightart .frame { fill: var(--la-fill2); stroke: var(--la-line); stroke-width: 1.4; }
  .lightart .diffuser { fill: var(--la-fill); stroke: var(--la-line); stroke-width: 1.2; transition: fill .4s ease; }
  .lightart .sheen { fill: var(--la-fill); opacity: .35; }
  .lightart .groove { fill: none; stroke: var(--la-soft); stroke-width: 1; opacity: .6; }
  .lightart .ringtrack { fill: color-mix(in srgb, var(--la-line) 12%, var(--la-fill2)); stroke: var(--la-soft); stroke-width: 1; }
  .lightart .cord { stroke: var(--la-line); stroke-width: 2; }
  .lightart .socket { fill: var(--la-fill2); stroke: var(--la-line); stroke-width: 1.3; }
  .lightart .glass { fill: var(--la-fill); stroke: var(--la-line); stroke-width: 1.4; transition: fill .4s ease; }
  .lightart .glass.animated { animation: la-shimmer 2.4s ease-in-out infinite; }
  .lightart .sheen-line { fill: none; stroke: var(--la-fill); stroke-width: 4; stroke-linecap: round; opacity: .55; }
  @keyframes la-shimmer { 0%, 100% { opacity: 1; } 50% { opacity: .45; } }
  @media (prefers-reduced-motion: reduce) {
    .lightart .leds.animated .led, .lightart .rope.animated, .lightart .glass.animated { animation: none; }
  }
`;
