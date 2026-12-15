import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import {
  mdiChevronLeft,
  mdiChevronRight,
  mdiClose,
  mdiContentCopy,
  mdiDeleteOutline,
  mdiPencilOutline,
  mdiPlay,
  mdiPlus,
} from "@mdi/js";

import { SbElement, errorMessage, safeElement } from "../../base";
import { lightEffects } from "../../api";
import { findEntity } from "../../devices";
import { sharedStyles } from "../../styles";
import type { StringKey } from "../../localize";
import type { LightEffect, LightEffectsPayload, SwitchbotDevice } from "../../types";
import "../sb-icon";

interface Form {
  key?: string;
  name: string;
  mode: number;
  speed: number;
  colors: string[];
}

const NEW_COLOURS = ["#FF4500", "#FFD700", "#1E90FF"];

/**
 * Own effects of an RGBIC light: kept in Home Assistant (the light keeps no list) and
 * added to the light's effect list by name. Animation, 1-15 colours in order, speed.
 */
@safeElement("sb-light-effects")
export class SbLightEffects extends SbElement {
  @property({ attribute: false }) device!: SwitchbotDevice;
  @state() private _data?: LightEffectsPayload;
  @state() private _form?: Form;
  @state() private _busy = false;
  @state() private _error?: string;
  @state() private _message?: string;

  override connectedCallback(): void {
    super.connectedCallback();
    this._op("list");
  }

  /** The light the effects play on (RGBICWW Ceiling Light: the colour ring). */
  private get _light() {
    const find = (key?: string) =>
      findEntity(this.hass, this.device, (e) =>
        e.domain === "light" && e.category === null && (!key || e.translation_key === key || e.entity_id.endsWith(`_${key}`)));
    return find("ring") ?? find();
  }

  private async _op<T = unknown>(op: string, data: Record<string, unknown> = {}): Promise<T | undefined> {
    this._busy = true;
    this._error = undefined;
    try {
      const res = await lightEffects<T>(this.hass, this.device.entry_id, op, data);
      const { result, ...payload } = res;
      this._data = payload;
      return result;
    } catch (err) {
      this._error = errorMessage(err);
      return undefined;
    } finally {
      this._busy = false;
    }
  }

  private _animation(mode: number): string {
    const a = this._data?.animations.find((x) => x.mode === mode);
    return a ? this.t(`effects.animation_${a.key}` as StringKey) : String(mode);
  }

  private _patch(p: Partial<Form>) {
    this._form = { ...this._form!, ...p };
  }

  private _new() {
    this._message = undefined;
    this._form = { name: "", mode: this._data?.animations[0]?.mode ?? 50, speed: 50, colors: [...NEW_COLOURS] };
  }

  private _edit(e: LightEffect) {
    this._message = undefined;
    this._form = { key: e.key, name: e.name, mode: e.mode, speed: e.speed, colors: [...e.colors] };
  }

  private async _copy() {
    this._message = undefined;
    const running = await this._op<{ mode: number; colors: string[]; speed: number; own_animation: boolean; known: string | null }>("copy");
    if (!running) return;
    if (!running.own_animation) {
      this._error = this.t("effects.copy_builtin");
      return;
    }
    if (running.known) this._message = this.t("effects.copy_known", { name: running.known });
    this._form = { name: "", mode: running.mode, speed: running.speed, colors: running.colors.slice(0, this._data?.max_colors ?? 15) };
  }

  private _formData() {
    const f = this._form!;
    return { key: f.key, name: f.name.trim(), mode: f.mode, speed: f.speed, colors: f.colors };
  }

  private async _save() {
    const name = this._form!.name.trim();
    if (await this._op("save", this._formData()) !== undefined) {
      this._form = undefined;
      this._message = this.t("effects.saved", { name });
    }
  }

  private async _delete(e: LightEffect) {
    if (!confirm(this.t("effects.delete_confirm", { name: e.name }))) return;
    await this._op("delete", { key: e.key });
    if (this._form?.key === e.key) this._form = undefined;
  }

  private async _play(e: LightEffect) {
    const light = this._light;
    if (!light) return;
    this._busy = true;
    this._error = undefined;
    try {
      await this.hass.callService("light", "turn_on", { entity_id: light.entity_id, effect: e.name });
    } catch (err) {
      this._error = errorMessage(err);
    } finally {
      this._busy = false;
    }
  }

  private _moveColour(i: number, by: number) {
    const colors = [...this._form!.colors];
    [colors[i], colors[i + by]] = [colors[i + by], colors[i]];
    this._patch({ colors });
  }

  /* ---------------- rendering */

  private _swatches(colors: string[]) {
    return html`<span class="swatches" aria-hidden="true">${colors.map((c) => html`<span style="background:${c}"></span>`)}</span>`;
  }

  private _row(e: LightEffect) {
    return html`<div class="item" data-key=${e.key}>
      ${this._swatches(e.colors)}
      <span class="text">
        <span class="headline">${e.name}</span>
        <span class="supporting">${this._animation(e.mode)} · ${this.t("effects.speed")} ${e.speed} %</span>
      </span>
      <button class="icon-btn" title=${this.t("effects.play")} aria-label=${this.t("effects.play")} data-act="play"
        ?disabled=${this._busy || !this._light} @click=${() => this._play(e)}><sb-icon .path=${mdiPlay}></sb-icon></button>
      <button class="icon-btn" title=${this.t("effects.edit")} aria-label=${this.t("effects.edit")} data-act="edit"
        @click=${() => this._edit(e)}><sb-icon .path=${mdiPencilOutline}></sb-icon></button>
      <button class="icon-btn danger" title=${this.t("common.delete")} aria-label=${this.t("common.delete")} data-act="delete"
        ?disabled=${this._busy} @click=${() => this._delete(e)}><sb-icon .path=${mdiDeleteOutline}></sb-icon></button>
    </div>`;
  }

  private _colourEditor() {
    const f = this._form!;
    const max = this._data?.max_colors ?? 15;
    return html`<div class="field">${this.t("effects.colors", { n: f.colors.length, max })}
      <div class="colours">
        ${f.colors.map(
          (c, i) => html`<span class="colour" data-colour=${i}>
            <input type="color" .value=${c.toLowerCase()} aria-label=${this.t("effects.colour_n", { n: i + 1 })}
              @input=${(ev: Event) => {
                const colors = [...f.colors];
                colors[i] = (ev.target as HTMLInputElement).value.toUpperCase();
                this._patch({ colors });
              }} />
            <span class="tools">
              <button class="icon-btn" ?disabled=${i === 0} title=${this.t("effects.earlier")} aria-label=${this.t("effects.earlier")}
                @click=${() => this._moveColour(i, -1)}><sb-icon .path=${mdiChevronLeft} .size=${18}></sb-icon></button>
              <button class="icon-btn" ?disabled=${f.colors.length === 1} title=${this.t("effects.remove_colour")}
                aria-label=${this.t("effects.remove_colour")} data-act="remove-colour"
                @click=${() => this._patch({ colors: f.colors.filter((_, j) => j !== i) })}><sb-icon .path=${mdiClose} .size=${18}></sb-icon></button>
              <button class="icon-btn" ?disabled=${i === f.colors.length - 1} title=${this.t("effects.later")} aria-label=${this.t("effects.later")}
                @click=${() => this._moveColour(i, 1)}><sb-icon .path=${mdiChevronRight} .size=${18}></sb-icon></button>
            </span>
          </span>`,
        )}
        ${f.colors.length < max
          ? html`<button class="add-colour" data-act="add-colour" title=${this.t("effects.add_colour")} aria-label=${this.t("effects.add_colour")}
              @click=${() => this._patch({ colors: [...f.colors, f.colors[f.colors.length - 1] ?? "#FFFFFF"] })}>
              <sb-icon .path=${mdiPlus}></sb-icon></button>`
          : nothing}
      </div>
    </div>`;
  }

  private _editor() {
    const f = this._form!;
    return html`<div class="form">
      <div class="row">
        <label class="field grow">${this.t("effects.name")}
          <input data-f="name" .value=${f.name} maxlength="40" placeholder=${this.t("effects.name_ph")}
            @input=${(e: Event) => this._patch({ name: (e.target as HTMLInputElement).value })} />
        </label>
        <label class="field">${this.t("effects.animation")}
          <select data-f="mode" @change=${(e: Event) => this._patch({ mode: Number((e.target as HTMLSelectElement).value) })}>
            ${(this._data?.animations ?? []).map(
              (a) => html`<option value=${a.mode} ?selected=${a.mode === f.mode}>${this.t(`effects.animation_${a.key}` as StringKey)}</option>`,
            )}
          </select>
        </label>
      </div>
      <div class="row">
        <label class="field grow">${this.t("effects.speed")}
          <span class="slider">
            <input type="range" data-f="speed" min="0" max="100" .value=${String(f.speed)}
              @input=${(e: Event) => this._patch({ speed: Number((e.target as HTMLInputElement).value) })} />
            <span class="value">${f.speed} %</span>
          </span>
        </label>
      </div>
      ${this._colourEditor()}
      <div class="secondary hint">${this.t("effects.speed_hint")}</div>
      <div class="row end">
        <button class="btn" data-act="try" ?disabled=${this._busy || !f.colors.length} title=${this.t("effects.try_tip")}
          @click=${() => this._op("try", this._formData())}><sb-icon .path=${mdiPlay} .size=${18}></sb-icon>${this.t("effects.try")}</button>
        <span class="spacer"></span>
        <button class="btn" data-act="form-cancel" @click=${() => (this._form = undefined)}>${this.t("common.cancel")}</button>
        <button class="btn filled" data-act="save" ?disabled=${this._busy || !f.name.trim()} @click=${this._save}>${this.t("common.save")}</button>
      </div>
    </div>`;
  }

  protected override render() {
    const effects = this._data?.effects ?? [];
    return html`<section class="card">
      <div class="card-header">${this.t("effects.title")}</div>
      <div class="card-content secondary">${this.t("effects.intro")}</div>
      ${this._message ? html`<div class="card-content"><div class="alert success"><span class="text">${this._message}</span></div></div>` : nothing}
      ${this._error ? html`<div class="card-content"><div class="alert error"><span class="text">${this._error}</span></div></div>` : nothing}
      ${effects.length
        ? html`<div class="list">${effects.map((e) => this._row(e))}</div>`
        : this._data
          ? html`<div class="card-content secondary">${this.t("effects.none_yet")}</div>`
          : nothing}
      ${this._form
        ? this._editor()
        : html`<div class="card-actions">
            <button class="btn filled" data-act="new" @click=${this._new}>
              <sb-icon .path=${mdiPlus} .size=${18}></sb-icon>${this.t("effects.add")}
            </button>
            <button class="btn" data-act="copy" ?disabled=${this._busy} title=${this.t("effects.copy_tip")} @click=${this._copy}>
              <sb-icon .path=${mdiContentCopy} .size=${18}></sb-icon>${this.t("effects.copy")}
            </button>
          </div>`}
      <div class="card-content secondary hint">${this.t("effects.import_hint")}</div>
    </section>`;
  }

  static override styles = [
    sharedStyles,
    css`
      :host {
        display: block;
      }
      .swatches {
        display: inline-flex;
        flex: none;
        width: 56px;
        height: 24px;
        border-radius: 12px;
        overflow: hidden;
        border: 1px solid var(--divider-color);
      }
      .swatches span {
        flex: 1;
      }
      .form {
        display: flex;
        flex-direction: column;
        gap: 16px;
        padding: 16px;
        border-top: 1px solid var(--divider-color);
      }
      .slider {
        display: flex;
        align-items: center;
        gap: 8px;
      }
      .slider input {
        flex: 1;
      }
      .value {
        min-width: 3.5em;
        text-align: right;
        color: var(--primary-text-color);
        font-size: 14px;
      }
      .colours {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 4px;
      }
      .colour {
        display: inline-flex;
        flex-direction: column;
        align-items: center;
        gap: 2px;
      }
      .colour input[type="color"] {
        width: 52px;
        height: 40px;
        padding: 2px;
        border-radius: 8px;
        border: 1px solid var(--outline-color, var(--divider-color));
        background: none;
        cursor: pointer;
      }
      .colour .tools {
        display: inline-flex;
      }
      .colour .icon-btn {
        width: 24px;
        height: 24px;
      }
      .add-colour {
        width: 52px;
        height: 40px;
        border-radius: 8px;
        border: 1px dashed var(--outline-color, var(--divider-color));
        background: none;
        color: var(--primary-color);
        cursor: pointer;
        display: inline-flex;
        align-items: center;
        justify-content: center;
      }
      .hint {
        font-size: 13px;
      }
      .row.end .spacer {
        flex: 1;
      }
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "sb-light-effects": SbLightEffects;
  }
}
