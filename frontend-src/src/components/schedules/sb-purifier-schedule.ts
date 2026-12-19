import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { mdiDelete, mdiPencil, mdiPlus, mdiRefresh } from "@mdi/js";

import { purifierSchedules } from "../../api";
import { SbElement, errorMessage, safeElement } from "../../base";
import { localizeList } from "../../localize";
import { sharedStyles } from "../../styles";
import type { PurifierSchedule, SwitchbotDevice } from "../../types";
import { hhmm, scheduleStyles, timeInput, weekdayButtons } from "./schedule-time";
import "../sb-icon";
import "../sb-switch";

@safeElement("sb-purifier-schedule")
export class SbPurifierSchedule extends SbElement {
  @property({ attribute: false }) device!: SwitchbotDevice;
  @state() private _items?: PurifierSchedule[];
  @state() private _draft?: PurifierSchedule;
  @state() private _index?: number;
  @state() private _busy = false;
  @state() private _error?: string;
  @state() private _saved?: "saved" | "deleted";

  protected override firstUpdated(): void {
    void this._load();
  }

  private async _load(): Promise<void> {
    this._busy = true;
    this._error = undefined;
    this._saved = undefined;
    try {
      this._items = await purifierSchedules(this.hass, this.device.entry_id);
    } catch (err) {
      this._error = errorMessage(err);
    } finally {
      this._busy = false;
    }
  }

  private async _save(): Promise<void> {
    const index = this._index;
    if (index === undefined || !this._draft || !this._items) return;
    const creating = index === this._items.length;
    if (!creating && !this._items[index]) return;
    this._busy = true;
    this._error = undefined;
    try {
      this._items = await purifierSchedules(this.hass, this.device.entry_id, creating
        ? { create: { expected: this._items, schedule: this._draft } }
        : { update: { index, expected: this._items[index], schedule: this._draft } });
      this._draft = undefined;
      this._index = undefined;
      this._saved = "saved";
    } catch (err) {
      this._error = errorMessage(err);
    } finally {
      this._busy = false;
    }
  }

  private async _delete(index: number): Promise<void> {
    if (!this._items || !confirm(this.t("purifier_schedule.confirm_delete", { time: hhmm(this._items[index].start) }))) return;
    this._busy = true;
    this._error = undefined;
    this._saved = undefined;
    try {
      this._items = await purifierSchedules(this.hass, this.device.entry_id, {
        delete: { index, expected: this._items },
      });
      this._saved = "deleted";
    } catch (err) {
      this._error = errorMessage(err);
    } finally {
      this._busy = false;
    }
  }

  private _add(): void {
    if (!this._items || this._items.length >= 5) return;
    this._index = this._items.length;
    this._draft = { enabled: true, days: [0, 1, 2, 3, 4, 5, 6], start: 480, power: true, mode: 2, speed: 0 };
    this._saved = undefined;
    this._error = undefined;
  }

  private _edit(patch: Partial<PurifierSchedule>): void {
    if (this._draft) this._draft = { ...this._draft, ...patch };
  }

  private _mode(p: PurifierSchedule): string {
    switch (p.mode) {
      case 1: return `${this.t("purifier_schedule.manual")} ${p.speed}%`;
      case 2: return this.t("purifier_schedule.auto");
      case 3: return this.t("purifier_schedule.sleep");
      case 4: return this.t("purifier_schedule.pet");
      default: return `${this.t("purifier_schedule.unknown")} (${p.mode})`;
    }
  }

  protected override render() {
    const days = localizeList(this.hass, "keypad.weekdays");
    return html`<section class="card">
      <div class="card-content intro">
        <div class="text"><div class="headline">${this.t("purifier_schedule.title")}</div>
          <div class="supporting">${this.t("purifier_schedule.explain")}</div></div>
        <button class="icon-btn" data-act="purifier-read" ?disabled=${this._busy || !!this._draft}
          title=${this.t("common.reload")} aria-label=${this.t("common.reload")}
          @click=${() => this._load()}><sb-icon .path=${mdiRefresh}></sb-icon></button>
      </div>
      ${this._error ? html`<div class="card-content error-text">${this._error}</div>` : nothing}
      ${this._saved ? html`<div class="card-content">${this.t(`purifier_schedule.${this._saved}`)}</div>` : nothing}
      ${this._items === undefined && this._busy ? html`<div class="card-content busy"><span class="spinner"></span>${this.t("common.loading")}</div>` : nothing}
      ${this._items?.length === 0 ? html`<div class="card-content secondary">${this.t("purifier_schedule.empty")}</div>` : nothing}
      <div class="list">${this._items?.map((p, i) => this._index === i && this._draft
        ? this._editor(this._draft)
        : html`<div class="item" data-schedule=${i}>
          <div class="text"><div>${hhmm(p.start)} · ${this.t(p.power ? "purifier_schedule.on" : "purifier_schedule.off")}</div>
            <div class="supporting">${p.days.length ? p.days.map((d) => days[d]).join(", ") : this.t("purifier_schedule.unknown_repeat")} ·
              ${this.t(p.enabled ? "keypad.schedule.enabled" : "purifier_schedule.disabled")}
              ${p.power ? html` · ${this._mode(p)}` : nothing}</div>
          </div>
          <button class="icon-btn" data-act="purifier-edit" ?disabled=${this._busy || !!this._draft}
            title=${this.t("purifier_schedule.edit")} aria-label=${this.t("purifier_schedule.edit")}
            @click=${() => { this._index = i; this._draft = { ...p, days: [...p.days] }; this._saved = undefined; this._error = undefined; }}>
            <sb-icon .path=${mdiPencil}></sb-icon></button>
          <button class="icon-btn" data-act="purifier-delete" ?disabled=${this._busy || !!this._draft || this._items?.length === 1}
            title=${this.t("purifier_schedule.delete")} aria-label=${this.t("purifier_schedule.delete")}
            @click=${() => this._delete(i)}><sb-icon .path=${mdiDelete}></sb-icon></button>
        </div>`)}</div>
      ${this._items?.length === 1 ? html`<div class="card-content secondary">${this.t("purifier_schedule.final_slot")}</div>` : nothing}
      ${this._index === this._items?.length && this._draft ? this._editor(this._draft) : nothing}
      <div class="card-content">
        <button class="btn" data-act="purifier-add"
          ?disabled=${this._busy || !!this._draft || !this._items || this._items.length >= 5}
          @click=${() => this._add()}><sb-icon .path=${mdiPlus}></sb-icon> ${this.t("purifier_schedule.add")}</button>
      </div>
    </section>`;
  }

  private _editor(p: PurifierSchedule) {
    return html`<div class="item editor" data-schedule=${this._index}>
      <sb-switch .checked=${p.enabled} label=${this.t("keypad.schedule.enabled")}
        @change=${(e: CustomEvent<{ checked: boolean }>) => this._edit({ enabled: e.detail.checked })}></sb-switch>
      <div class="details">
        ${timeInput(p.start, this.t("purifier_schedule.time"), (start) => this._edit({ start }))}
        ${!p.days.length ? html`<div class="supporting">${this.t("purifier_schedule.choose_days")}</div>` : nothing}
        <div class="row">${weekdayButtons(this.hass, p.days, (days) => this._edit({ days }))}</div>
        <label>${this.t("purifier_schedule.action")}
          <select data-act="purifier-action" .value=${p.power ? "on" : "off"}
            @change=${(e: Event) => this._edit({ power: (e.target as HTMLSelectElement).value === "on" })}>
            <option value="on">${this.t("purifier_schedule.on")}</option>
            <option value="off">${this.t("purifier_schedule.off")}</option>
          </select>
        </label>
        <label>${this.t("purifier_schedule.mode")}
          <select data-act="purifier-mode" .value=${String(p.mode)}
            @change=${(e: Event) => this._edit({ mode: Number((e.target as HTMLSelectElement).value), speed: 0 })}>
            ${p.mode !== 1 && p.mode !== 2 ? html`<option value=${p.mode} selected disabled>${this._mode(p)}</option>` : nothing}
            ${(["manual", "auto"] as const).map((m, i) =>
              html`<option value=${i + 1} ?selected=${p.mode === i + 1}>${this.t(`purifier_schedule.${m}`)}</option>`)}
          </select></label>
          ${p.mode === 1 ? html`<label>${this.t("purifier_schedule.speed")}
            <input data-act="purifier-speed" type="number" min="0" max="100" .value=${String(p.speed)}
              @change=${(e: Event) => this._edit({ speed: Number((e.target as HTMLInputElement).value) })} /></label>` : nothing}
        <div class="row">
          <button class="btn" data-act="purifier-cancel" ?disabled=${this._busy}
            @click=${() => { this._draft = undefined; this._index = undefined; }}>${this.t("common.cancel")}</button>
          <button class="btn filled" data-act="purifier-save"
            ?disabled=${this._busy || ![1, 2].includes(p.mode) || !p.days.length || p.start < 0 || p.start >= 1440 || p.speed < 0 || p.speed > 100}
            @click=${() => this._save()}>${this.t("common.save")}</button>
        </div>
      </div>
    </div>`;
  }

  static override styles = [sharedStyles, scheduleStyles, css`
    .intro, .editor { display: flex; align-items: flex-start; gap: 12px; }
    .intro .text, .details { flex: 1; }
    .details { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; }
    label { display: flex; align-items: center; gap: 8px; }
  `];
}

declare global {
  interface HTMLElementTagNameMap {
    "sb-purifier-schedule": SbPurifierSchedule;
  }
}
