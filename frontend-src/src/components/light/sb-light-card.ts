import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";

import { SbElement, errorMessage, safeElement } from "../../base";
import { findEntity } from "../../devices";
import { sharedStyles } from "../../styles";
import type { HassEntityState, SwitchbotDevice } from "../../types";
import { lightArt, lightArtStyles, lightVariant } from "./light-art";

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
 * Light strips (and the other lights of the strip family): the device drawn in
 * its colours, brightness and the effect list. On/off stays in the controls list.
 */
@safeElement("sb-light-card")
export class SbLightCard extends SbElement {
  @property({ attribute: false }) device!: SwitchbotDevice;
  @state() private _busy = false;
  @state() private _error?: string;

  private get _light() {
    return findEntity(this.hass, this.device, (e) => e.domain === "light" && e.category === null);
  }

  private async _turnOn(data: Record<string, unknown>) {
    const entity = this._light;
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
    return this.hass.formatEntityAttributeValue ? this.hass.formatEntityAttributeValue(st, "effect", effect) : effect;
  }

  protected override render() {
    const variant = lightVariant(this.device.model);
    const st = this._light?.state;
    if (!variant || !st) return nothing;
    const a = st.attributes;
    const on = st.state === "on";
    const unavailable = st.state === "unavailable";
    const brightness = Math.round(((a.brightness as number | undefined) ?? 0) / 2.55);
    const effects = (a.effect_list as string[] | undefined) ?? [];
    const segmented = (a.color_preview as string[] | undefined)?.length !== undefined;
    return html`<section class="card">
      <div class="art">
        ${lightArt(variant, {
          on,
          brightness: on ? Math.max(brightness, 5) / 100 : 0,
          colours: colours(st),
          segmented,
          animated: on && !!a.effect,
        })}
      </div>
      <div class="rows">
        <div class="row">
          <span class="label">${this.t("light.brightness")}</span>
          <span class="slider">
            <input type="range" min="1" max="100" .value=${String(on ? brightness : 0)}
              ?disabled=${this._busy || unavailable} aria-label=${this.t("light.brightness")}
              @change=${(ev: Event) => this._turnOn({ brightness_pct: Number((ev.target as HTMLInputElement).value) })} />
            <span class="value">${on ? `${brightness} %` : "—"}</span>
          </span>
        </div>
        ${effects.length
          ? html`<div class="row">
              <span class="label">${this.t("light.effect")}</span>
              <select ?disabled=${this._busy || unavailable} aria-label=${this.t("light.effect")}
                @change=${(ev: Event) => {
                  const v = (ev.target as HTMLSelectElement).value;
                  if (v) this._turnOn({ effect: v });
                }}>
                <option value="" ?selected=${!a.effect}>${this.t("light.no_effect")}</option>
                ${effects.map((e) => html`<option value=${e} ?selected=${e === a.effect}>${this._effectLabel(st, e)}</option>`)}
              </select>
            </div>`
          : nothing}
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
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "sb-light-card": SbLightCard;
  }
}
