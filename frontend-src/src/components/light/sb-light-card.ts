import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";

import { lightEffects } from "../../api";
import { SbElement, errorMessage, safeElement } from "../../base";
import { entityName, findEntity } from "../../devices";
import { sharedStyles } from "../../styles";
import type { HassEntityState, SwitchbotDevice } from "../../types";
import { kelvinColour, lightArt, lightArtStyles, lightVariant } from "./light-art";

/** Colours of the RGBIC effects (presets.py), for the ring's drawing: it has no colour preview. */
const RGBIC_COLOURS: Record<string, string[]> = {
  romance: ["#FF10EE"], energy: ["#ED070F", "#34FF14", "#FFE114"],
  heartbeat: ["#FFDEAD", "#FE90FD", "#FF9E3D", "#FCBAFD"], party: ["#FF8A47", "#FF524D", "#FF4DEE", "#4DFF8C"],
  dynamic: ["#4DFFFB", "#4DFF4F", "#FFBF4D"], mystery: ["#F660F6", "#F6D460", "#C6F660"], lightning: ["#FFD700"],
  rock: ["#B0F660", "#6864FC", "#FFBC3D"], starlight: ["#FF8C00"], valentine_day: ["#FDE0FF", "#FFCC8A", "#D7FF8A"],
  dream: ["#A3E5FF", "#73F019", "#FFA8E5"], alarm: ["#FF0000"], fireworks: ["#FFAA33", "#FFE233", "#FF5CDF"],
  waves: ["#1E90FF"], christmas: ["#DC143C", "#228B22", "#DAA520", "#32CD32"],
  rainbow: ["#FF0000", "#FF7F00", "#FFFF00", "#00FF00", "#0000FF", "#9400D3"],
  game: ["#D05CFF", "#668FFF", "#FFEFD5", "#FFC55C"], halloween: ["#FF8C00", "#9370DB", "#32CD32"],
  meditation: ["#1E90FF", "#9370DB"], starlit_sky: ["#99C8FF"], sleep: ["#FF8C00", "#2E4E3E", "#3E3E5E"],
  movie: ["#191970", "#4B0082"], sunrise: ["#FFD700", "#FF4500"], sunset: ["#FF4500", "#FFA500", "#483D8B"],
  new_year: ["#FF0000", "#FFD700", "#228B22"], cherry_blossom: ["#FFB3C1", "#FF69B4"],
};
const effectColours = (effect: string): string[] | undefined => RGBIC_COLOURS[effect];

/** Color Bulb: the built-in rainbow (preset 0, BulbCommonUtils.q: 7 colours red to violet). */
const BULB_RAINBOW = ["#FF0000", "#FF7F00", "#FFFF00", "#00FF00", "#00FFFF", "#0000FF", "#8B00FF"];
/** Color Bulb: the user's presets and the loop (their colours are not read). */
const BULB_PRESET = ["#FF4DA6", "#7A5CFF", "#33C3FF"];

const toHex = (rgb: number[]) => `#${rgb.map((c) => Math.round(c).toString(16).padStart(2, "0")).join("")}`;

/** Colours of the LEDs: the advertised preview (RGBIC segments), else the light's colour. */
function colours(st: HassEntityState): string[] {
  const preview = st.attributes.color_preview as string[] | undefined;
  if (preview?.length) return preview;
  const rgb = st.attributes.rgb_color as number[] | undefined;
  if (rgb?.length === 3) return [toHex(rgb)];
  return ["#ffd9a0"]; // white / colour temperature
}

/**
 * Lights with a drawing: the device in its colours, brightness, colour temperature
 * (ceiling lights) and the effect list. On/off stays in the controls list. The
 * RGBICWW Ceiling Light has two lights: the main (white) light and the colour ring.
 */
@safeElement("sb-light-card")
export class SbLightCard extends SbElement {
  @property({ attribute: false }) device!: SwitchbotDevice;
  @state() private _busy = false;
  @state() private _error?: string;
  /** Colours of the light's own effects by name (panel/lights.py); the ring draws them. */
  @state() private _own: Record<string, string[]> = {};
  private _ownList?: string;

  protected override willUpdate(): void {
    // reload when the effect list changes (an own effect added, renamed or deleted)
    if (!this.device?.features.own_effects) return;
    const list = ((this._light?.state?.attributes.effect_list as string[] | undefined) ?? []).join("\n");
    if (list === this._ownList) return;
    this._ownList = list;
    lightEffects(this.hass, this.device.entry_id, "list")
      .then((res) => (this._own = Object.fromEntries(res.effects.map((e) => [e.name, e.colors]))))
      .catch(() => undefined);
  }

  private _find(key?: string) {
    return findEntity(this.hass, this.device, (e) =>
      e.domain === "light" && e.category === null &&
      (!key || e.translation_key === key || e.entity_id.endsWith(`_${key}`)));
  }

  /** The device's light; with a separate main light (RGBICWW Ceiling Light): the colour ring. */
  private get _light() {
    return this._find("ring") ?? this._find();
  }

  /** The white main light next to the colour ring (RGBICWW Ceiling Light). */
  private get _main() {
    return this._find("ring") ? this._find("main_light") : undefined;
  }

  /** Ceiling Light (Pro): the night light switch. */
  private get _night() {
    return findEntity(this.hass, this.device, (e) =>
      e.domain === "switch" && (e.translation_key === "night_light" || e.entity_id.endsWith("_night_light")));
  }

  private async _turnOn(data: Record<string, unknown>, entity = this._light) {
    if (!entity) return;
    this._busy = true;
    this._error = undefined;
    try {
      await this.hass.callService("light", "turn_on", { entity_id: entity.entity_id, ...data });
    } catch (err) {
      this._error = errorMessage(err);
    } finally {
      this._busy = false;
    }
  }

  private _effectLabel(st: HassEntityState, effect: string): string {
    const name = this.hass.formatEntityAttributeValue ? this.hass.formatEntityAttributeValue(st, "effect", effect) : effect;
    // Color Bulb: each dynamic preset's transition modes, as the app lists them
    const modes = (st.attributes.preset_modes as Record<string, string[]> | undefined)?.[effect];
    return modes?.length ? `${name} · ${modes.map((m) => this.t(`light.mode_${m}`)).join(", ")}` : name;
  }

  /** Colours to draw: Color Bulb white in its colour temperature, presets as a gradient. */
  private _colours(variant: string, st: HassEntityState): string[] {
    const a = st.attributes;
    const effect = a.effect as string | undefined;
    if (variant === "ceiling_rgbic" && effect) return effectColours(effect) ?? this._own[effect] ?? colours(st);
    if (variant !== "bulb") return colours(st);
    if (effect === "colorful") return BULB_RAINBOW;
    if (effect) return BULB_PRESET;
    if (a.color_mode === "color_temp") return [kelvinColour(a.color_temp_kelvin as number | undefined)];
    return colours(st);
  }

  private _brightnessRow(st: HassEntityState, entity: ReturnType<SbLightCard["_find"]>) {
    const on = st.state === "on";
    const brightness = Math.round(((st.attributes.brightness as number | undefined) ?? 0) / 2.55);
    return html`<div class="row">
      <span class="label">${this.t("light.brightness")}</span>
      <span class="slider">
        <input type="range" min="1" max="100" .value=${String(on ? brightness : 0)}
          ?disabled=${this._busy || st.state === "unavailable"} aria-label=${this.t("light.brightness")}
          @change=${(ev: Event) => this._turnOn({ brightness_pct: Number((ev.target as HTMLInputElement).value) }, entity)} />
        <span class="value">${on ? `${brightness} %` : "—"}</span>
      </span>
    </div>`;
  }

  private _kelvinRow(st: HassEntityState, entity: ReturnType<SbLightCard["_find"]>) {
    const a = st.attributes;
    if (!((a.supported_color_modes as string[] | undefined) ?? []).includes("color_temp")) return nothing;
    const min = (a.min_color_temp_kelvin as number | undefined) ?? 2700;
    const max = (a.max_color_temp_kelvin as number | undefined) ?? 6500;
    const kelvin = a.color_temp_kelvin as number | undefined;
    return html`<div class="row">
      <span class="label">${this.t("light.color_temp")}</span>
      <span class="slider">
        <input type="range" class="kelvin" min=${min} max=${max} step="100" .value=${String(kelvin ?? min)}
          ?disabled=${this._busy || st.state === "unavailable"} aria-label=${this.t("light.color_temp")}
          @change=${(ev: Event) => this._turnOn({ color_temp_kelvin: Number((ev.target as HTMLInputElement).value) }, entity)} />
        <span class="value">${kelvin && st.state === "on" ? `${kelvin} K` : "—"}</span>
      </span>
    </div>`;
  }

  private _effectRow(st: HassEntityState, entity: ReturnType<SbLightCard["_find"]>) {
    const a = st.attributes;
    const effects = (a.effect_list as string[] | undefined) ?? [];
    if (!effects.length) return nothing;
    const current = st.state === "on" ? (a.effect as string | undefined) : undefined; // HA: none when off
    return html`<div class="row">
      <span class="label">${this.t("light.effect")}</span>
      <select ?disabled=${this._busy || st.state === "unavailable"} aria-label=${this.t("light.effect")}
        @change=${(ev: Event) => {
          const v = (ev.target as HTMLSelectElement).value;
          if (v) this._turnOn({ effect: v }, entity);
        }}>
        <option value="" ?selected=${!current}>${this.t("light.no_effect")}</option>
        ${effects.map((e) => html`<option value=${e} ?selected=${e === current}>${this._effectLabel(st, e)}</option>`)}
      </select>
    </div>`;
  }

  protected override render() {
    const variant = lightVariant(this.device.type);
    const entity = this._light;
    const st = entity?.state;
    if (!variant || !st) return nothing;
    const a = st.attributes;
    const on = st.state === "on";
    const brightness = Math.round(((a.brightness as number | undefined) ?? 0) / 2.55);
    const segmented = (a.color_preview as string[] | undefined)?.length !== undefined;
    const main = this._main;
    const ms = main?.state;
    const white = ms
      ? {
          on: ms.state === "on",
          brightness: Math.max(5, Math.round(((ms.attributes.brightness as number | undefined) ?? 0) / 2.55)) / 100,
          kelvin: ms.attributes.color_temp_kelvin as number | undefined,
        }
      : undefined;
    const effect = a.effect as string | undefined;
    const ring = variant === "ceiling_rgbic";
    return html`<section class="card">
      <div class="art">
        ${lightArt(variant, {
          on,
          brightness: on ? Math.max(brightness, 5) / 100 : 0,
          colours: this._colours(variant, st),
          segmented: segmented || (ring && !!effect),
          animated: on && !!effect,
          kelvin: a.color_temp_kelvin as number | undefined,
          night: this._night?.state?.state === "on",
          white,
        })}
      </div>
      <div class="rows">
        ${ms && main
          ? html`<div class="part">${entityName(this.device, main)}</div>
              ${this._brightnessRow(ms, main)} ${this._kelvinRow(ms, main)}
              <div class="part">${entityName(this.device, entity)}</div>`
          : nothing}
        ${this._brightnessRow(st, entity)} ${ring ? nothing : this._kelvinRow(st, entity)}
        ${this._effectRow(st, entity)}
        ${this._error ? html`<div class="row error-text">${this._error}</div>` : nothing}
      </div>
    </section>`;
  }

  static override styles = [
    sharedStyles,
    lightArtStyles,
    css`
      :host {
        display: block;
      }
      .art {
        display: flex;
        justify-content: center;
        padding: 16px 16px 0;
      }
      .art svg {
        max-width: 420px;
      }
      .rows {
        padding: 8px 16px 12px;
      }
      .row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        min-height: 44px;
      }
      .label {
        flex: none;
      }
      .slider {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        flex: 1;
        justify-content: flex-end;
      }
      .slider input {
        width: min(260px, 100%);
      }
      .value {
        min-width: 3.5em;
        text-align: right;
        white-space: nowrap;
      }
      select {
        max-width: 240px;
      }
      .part {
        margin-top: 8px;
        font-weight: 500;
        color: var(--secondary-text-color);
      }
      input.kelvin {
        accent-color: #e0a050;
      }
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "sb-light-card": SbLightCard;
  }
}
