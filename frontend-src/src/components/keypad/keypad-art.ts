/**
 * Original illustrations of the keypads, one per model, drawn from scratch in the
 * theme's colours, modelled on the devices and the app's line drawings of them:
 *  - Keypad: a slim body with eight round buttons in two columns;
 *  - Keypad Touch: the same body, eight touch dots and a round fingerprint reader;
 *  - Keypad Vision: a light body; at the top a framed head with the dark camera bar,
 *    twelve round keys (1 2 3 lock / 4 5 6 0 / 7 8 9 check), the fingerprint reader,
 *    a strip across the bottom;
 *  - Keypad Vision Pro: a dark body, a dark glass head above the camera bar (the
 *    camera also reads the palm vein, held in front of it), the NFC mark between
 *    the keys, a large fingerprint reader and a light bar in the bottom strip.
 * The status light turns red on a lockout or tamper alarm; a bolt shows charging.
 */

import { css, svg, type SVGTemplateResult } from "lit";

export interface KeypadScene {
  alarm?: boolean;
  charging?: boolean;
  disabled?: boolean;
}

const VISION_KEYS = ["1", "2", "3", "lock", "4", "5", "6", "0", "7", "8", "9", "ok"];

function statusLight(cx: number, cy: number, s: KeypadScene) {
  return svg`<circle cx=${cx} cy=${cy} r="2.2" class=${`led ${s.alarm ? "alarm" : s.disabled ? "off" : ""}`}/>`;
}

function bolt(x: number, y: number, s: KeypadScene) {
  return s.charging ? svg`<path class="bolt" d="M${x + 3} ${y} l-4 7 h3 l-1 6 l5 -8 h-3 l1 -5 z"/>` : null;
}

/** Eight buttons (raised) or touch dots in two columns. */
function twoColumns(y: number, raised: boolean) {
  return [0, 1, 2, 3].flatMap((row) =>
    [52, 68].map((cx) =>
      raised
        ? svg`<circle cx=${cx} cy=${y + row * 20} r="6" class="button"/>`
        : svg`<circle cx=${cx} cy=${y + row * 20} r="2.6" class="dot"/>`,
    ),
  );
}

function fingerprint(cx: number, cy: number, r: number, filled = false) {
  return svg`<g class="reader">
    <circle cx=${cx} cy=${cy} r=${r} class=${filled ? "pad" : "ring"}/>
    ${filled ? null : svg`<path class="ridges" d="M${cx - 3.5} ${cy + 3} q0 -6.5 3.5 -6.5 q3.5 0 3.5 6.5 M${cx - 1.6} ${cy + 3.6} q0 -4.4 1.6 -4.4 q1.6 0 1.6 4.4"/>`}
  </g>`;
}

/** 4 × 3 round keys of the Vision family. */
function visionKeys(y: number) {
  return VISION_KEYS.map((k, i) => {
    const cx = 41.5 + (i % 4) * 12.4;
    const cy = y + Math.floor(i / 4) * 15;
    const mark =
      k === "lock"
        ? svg`<path class="glyph" d="M${cx - 2} ${cy} v-1.6 a2 2 0 0 1 4 0 v1.6 M${cx - 2.6} ${cy} h5.2 v3 h-5.2 z"/>`
        : k === "ok"
          ? svg`<path class="glyph" d="M${cx - 2.4} ${cy + 0.2} l1.8 1.8 l3.2 -3.4"/>`
          : svg`<text x=${cx} y=${cy + 2.6} class="digit">${k}</text>`;
    return svg`<circle cx=${cx} cy=${cy} r="5.3" class="key"/>${mark}`;
  });
}

function keypadPlain(s: KeypadScene) {
  return svg`
    <rect x="34" y="14" width="52" height="172" rx="13" class="body"/>
    ${statusLight(60, 30, s)}
    ${twoColumns(56, true)}
    ${bolt(76, 22, s)}`;
}

function keypadTouch(s: KeypadScene) {
  return svg`
    <rect x="34" y="14" width="52" height="172" rx="13" class="body"/>
    ${statusLight(60, 30, s)}
    ${twoColumns(52, false)}
    ${fingerprint(60, 150, 9)}
    ${bolt(76, 22, s)}`;
}

function keypadVision(s: KeypadScene, pro: boolean) {
  return svg`
    <g class=${pro ? "pro" : ""}>
      <rect x="28" y="8" width="64" height="184" rx="15" class="body"/>
      ${pro
        ? svg`<path d="M33 30 v-7 a10 10 0 0 1 10 -10 h34 a10 10 0 0 1 10 10 v7 z" class="glass"/>
            <rect x="33" y="30" width="54" height="22" rx="4" class="head"/>`
        : svg`<rect x="33" y="14" width="54" height="38" rx="10" class="head"/>`}
      <rect x="38" y="35" width="44" height="11" rx="3" class="glass"/>
      ${statusLight(77, 40.5, s)}
      ${visionKeys(66)}
      ${pro ? svg`<path class="glyph" d="M57.5 79.5 h5 v3 h-5 z M59 79.5 v-1 a1 1 0 0 1 2 0 v1"/>` : null}
      ${fingerprint(60, 120, pro ? 9 : 7.5, pro)}
      <path d="M28 ${pro ? 152 : 160} h64" class="strip"/>
      ${pro ? svg`<rect x="51" y="171" width="18" height="2.4" rx="1.2" class="lightbar"/>` : null}
      ${bolt(80, 140, s)}
    </g>`;
}

const DRAW: Record<string, (s: KeypadScene) => SVGTemplateResult> = {
  keypad: keypadPlain,
  keypad_touch: keypadTouch,
  keypad_vision: (s) => keypadVision(s, false),
  keypad_vision_pro: (s) => keypadVision(s, true),
};

/** The keypad of catalog type `type` (unknown types get the plain keypad). */
export function keypadArt(type: string, scene: KeypadScene = {}): SVGTemplateResult {
  const draw = DRAW[type] ?? keypadPlain;
  return svg`<svg class=${`keypadart ${type}`} viewBox="0 0 120 200" role="img" aria-hidden="true">${draw(scene)}</svg>`;
}

export const keypadArtStyles = css`
  svg.keypadart {
    width: 100%;
    height: 100%;
  }
  .keypadart .body {
    fill: var(--card-background-color, #fff);
    stroke: var(--primary-text-color);
    stroke-width: 2.2;
  }
  .keypadart .pro .body {
    fill: color-mix(in srgb, var(--primary-text-color) 72%, var(--card-background-color, #fff));
  }
  .keypadart .head {
    fill: none;
    stroke: var(--primary-text-color);
    stroke-width: 1.6;
  }
  .keypadart .pro .head {
    stroke: color-mix(in srgb, var(--card-background-color, #fff) 55%, transparent);
  }
  .keypadart .glass {
    fill: color-mix(in srgb, var(--primary-text-color) 88%, #000);
  }
  .keypadart .button {
    fill: color-mix(in srgb, var(--primary-text-color) 8%, transparent);
    stroke: var(--primary-text-color);
    stroke-width: 1.4;
  }
  .keypadart .dot {
    fill: var(--primary-text-color);
  }
  .keypadart .key {
    fill: none;
    stroke: var(--primary-text-color);
    stroke-width: 1;
  }
  .keypadart .pro .key {
    fill: color-mix(in srgb, #000 35%, transparent);
    stroke: color-mix(in srgb, var(--card-background-color, #fff) 45%, transparent);
  }
  .keypadart .digit {
    font: 400 7px var(--paper-font-body1_-_font-family, Roboto, sans-serif);
    fill: var(--primary-text-color);
    text-anchor: middle;
  }
  .keypadart .glyph,
  .keypadart .ridges {
    fill: none;
    stroke: var(--primary-text-color);
    stroke-width: 0.9;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .keypadart .pro .digit {
    fill: var(--card-background-color, #fff);
  }
  .keypadart .pro .glyph {
    stroke: var(--card-background-color, #fff);
  }
  .keypadart .ring {
    fill: none;
    stroke: var(--primary-text-color);
    stroke-width: 1.4;
  }
  .keypadart .pad {
    fill: color-mix(in srgb, #000 55%, transparent);
  }
  .keypadart .strip {
    stroke: var(--primary-text-color);
    stroke-width: 1;
    opacity: 0.5;
  }
  .keypadart .lightbar {
    fill: var(--card-background-color, #fff);
  }
  .keypadart .led {
    fill: var(--success-color, #43a047);
  }
  .keypadart .led.alarm {
    fill: var(--error-color, #db4437);
  }
  .keypadart .led.off {
    fill: var(--disabled-text-color, #bdbdbd);
  }
  .keypadart .bolt {
    fill: var(--warning-color, #ffa600);
  }
`;
