/**
 * Original illustrations of the remotes, one per model, drawn from scratch in the
 * theme's colours, modelled on how the devices look:
 *  - Remote: a small rounded fob with a status light and two large stacked
 *    buttons;
 *  - Universal Remote: a slim, tall remote with a screen at the top, a scroll
 *    ring around a centre key, and rows of small keys below.
 * The status light turns red when the battery is low.
 */

import { css, svg, type SVGTemplateResult } from "lit";

export interface RemoteScene {
  lowBattery?: boolean;
}

function statusLight(cx: number, cy: number, s: RemoteScene) {
  return svg`<circle cx=${cx} cy=${cy} r="2" class=${`led ${s.lowBattery ? "alarm" : ""}`}/>`;
}

function remote(s: RemoteScene) {
  return svg`
    <rect x="30" y="40" width="60" height="120" rx="18" class="body"/>
    ${statusLight(60, 54, s)}
    <rect x="40" y="64" width="40" height="40" rx="10" class="button"/>
    <rect x="40" y="110" width="40" height="40" rx="10" class="button"/>
    <path class="glyph" d="M60 77 v14"/>
    <circle class="glyph" cx="60" cy="130" r="6"/>`;
}

function universalRemote(s: RemoteScene) {
  const keys = [0, 1, 2].flatMap((row) =>
    [46, 60, 74].map((cx) => svg`<circle cx=${cx} cy=${136 + row * 15} r="4.6" class="key"/>`),
  );
  return svg`
    <rect x="34" y="6" width="52" height="188" rx="22" class="body"/>
    <rect x="42" y="20" width="36" height="34" rx="6" class="screen"/>
    <path class="line" d="M48 32 h16 M48 40 h24"/>
    ${statusLight(60, 62, s)}
    <circle cx="60" cy="94" r="20" class="ring"/>
    <circle cx="60" cy="94" r="8" class="button"/>
    ${keys}`;
}

const DRAW: Record<string, (s: RemoteScene) => SVGTemplateResult> = {
  remote,
  universal_remote: universalRemote,
};

/** Catalog types with a drawing. */
export const REMOTE_TYPES = new Set(Object.keys(DRAW));

export function remoteArt(type: string, scene: RemoteScene = {}): SVGTemplateResult {
  const draw = DRAW[type] ?? remote;
  return svg`<svg class=${`remoteart ${type}`} viewBox="0 0 120 200" role="img" aria-hidden="true">${draw(scene)}</svg>`;
}

export const remoteArtStyles = css`
  svg.remoteart {
    width: 100%;
    height: 100%;
  }
  .remoteart .body {
    fill: var(--card-background-color, #fff);
    stroke: var(--primary-text-color);
    stroke-width: 2.2;
  }
  .remoteart .button {
    fill: color-mix(in srgb, var(--primary-text-color) 8%, transparent);
    stroke: var(--primary-text-color);
    stroke-width: 1.4;
  }
  .remoteart .ring {
    fill: none;
    stroke: var(--primary-text-color);
    stroke-width: 6;
    opacity: 0.35;
  }
  .remoteart .key {
    fill: none;
    stroke: var(--primary-text-color);
    stroke-width: 1;
  }
  .remoteart .screen {
    fill: #1f2326; /* the screen is dark in either theme */
    stroke: var(--primary-text-color);
    stroke-width: 1;
  }
  .remoteart .line {
    stroke: #fff;
    stroke-width: 2;
    stroke-linecap: round;
    opacity: 0.7;
  }
  .remoteart .glyph {
    fill: none;
    stroke: var(--primary-text-color);
    stroke-width: 2;
    stroke-linecap: round;
  }
  .remoteart .led {
    fill: var(--success-color, #43a047);
  }
  .remoteart .led.alarm {
    fill: var(--error-color, #db4437);
  }
`;
