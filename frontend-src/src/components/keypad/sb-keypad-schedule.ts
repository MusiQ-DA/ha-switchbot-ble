import { css, html, nothing } from "lit";
import { state } from "lit/decorators.js";
import { mdiDeleteOutline, mdiPlus, mdiRefresh } from "@mdi/js";

import { safeElement } from "../../base";
import { localizeList } from "../../localize";
import { sharedStyles } from "../../styles";
import type { SchedulePeriod } from "../../types";
import { KeypadPart, hhmm, minutes } from "./keypad-base";
import "../sb-icon";
import "../sb-switch";

const MAX_PERIODS = 16;
const EVERY_DAY = [0, 1, 2, 3, 4, 5, 6];
// the app's defaults for a new period
const NEW_PERIOD: SchedulePeriod = { enabled: true, days: EVERY_DAY, start: 8 * 60, end: 22 * 60 };

/** Recognition schedule of a Keypad Vision ("Custom" trigger): edit the periods, save them. */
@safeElement("sb-keypad-schedule")
export class SbKeypadSchedule extends KeypadPart {
  /** periods being edited; undefined = show what the keypad has */
  @state() private _draft?: SchedulePeriod[];

  private _asked = false;

  protected override updated(): void {
    // read once when the tab opens and nothing is known yet
    if (!this._asked && this.keypad && this.keypad.schedule == null) {
      this._asked = true;
      this.run(() => this.op("schedule_read"));
    }
  }

  private get _periods(): SchedulePeriod[] {
    return this._draft ?? this.keypad.schedule ?? [];
  }

  private _edit(index: number, patch: Partial<SchedulePeriod>) {
    this._draft = this._periods.map((p, i) => (i === index ? { ...p, ...patch } : p));
  }

  private _save(use: boolean) {
    const periods = this._periods;
    this.run(async () => {
      await this.op("schedule_write", { periods, use });
      this._draft = undefined;
      this.message(this.t(use ? "keypad.schedule.saved_used" : "keypad.schedule.saved"));
    });
  }

  protected override render() {
    const k = this.keypad;
    const using = k.state.detection_trigger === "schedule";
    const periods = this._periods;
    const enabled = periods.some((p) => p.enabled);
    return html`<section class="card">
      <div class="card-content intro">
        <div>
          <div class="headline">${this.t(using ? "keypad.schedule.in_use" : "keypad.schedule.not_in_use")}</div>
          <div class="supporting">${this.t("keypad.schedule.explain")}</div>
        </div>
        <button class="icon-btn" data-act="schedule-read" title=${this.t("keypad.schedule.reload")}
          aria-label=${this.t("keypad.schedule.reload")} ?disabled=${this.busy}
          @click=${() => this.run(async () => { await this.op("schedule_read"); this._draft = undefined; })}>
          <sb-icon .path=${mdiRefresh}></sb-icon>
        </button>
      </div>
      ${k.schedule == null && !this._draft
        ? nothing
        : periods.length
          ? html`<div class="list">${periods.map((p, i) => this._row(p, i))}</div>`
          : html`<div class="card-content secondary">${this.t("keypad.schedule.empty")}</div>`}
      ${using && !enabled && this._draft
        ? html`<div class="alert warning"><div class="text">${this.t("keypad.schedule.needs_enabled")}</div></div>`
        : nothing}
      <div class="card-actions">
        <button class="btn" data-act="period-add" ?disabled=${periods.length >= MAX_PERIODS || k.schedule == null}
          @click=${() => (this._draft = [...periods, { ...NEW_PERIOD }])}>
          <sb-icon .path=${mdiPlus} .size=${18}></sb-icon>${this.t("keypad.schedule.add")}
        </button>
        <span class="spacer"></span>
        ${this._draft
          ? html`<button class="btn" data-act="schedule-cancel" @click=${() => (this._draft = undefined)}>${this.t("common.cancel")}</button>
              <button class="btn ${using ? "filled" : ""}" data-act="schedule-save" ?disabled=${this.busy || (using && !enabled)}
                @click=${() => this._save(false)}>${this.t("common.save")}</button>`
          : nothing}
        ${!using
          ? html`<button class="btn filled" data-act="schedule-use" ?disabled=${this.busy || !enabled}
              @click=${() => this._save(true)}>${this.t(this._draft ? "keypad.schedule.save_use" : "keypad.schedule.use")}</button>`
          : nothing}
      </div>
    </section>`;
  }

  private _row(p: SchedulePeriod, i: number) {
    const names = localizeList(this.hass, "keypad.weekdays");
    const once = p.days.length === 0;
    return html`<div class="item period" data-period=${i}>
      <sb-switch .checked=${p.enabled} label=${this.t("keypad.schedule.enabled")} data-act="period-enabled"
        @change=${(e: CustomEvent<{ checked: boolean }>) => this._edit(i, { enabled: e.detail.checked })}></sb-switch>
      <div class="text">
        <div class="row times">
          <input type="time" aria-label=${this.t("keypad.schedule.from")} .value=${hhmm(p.start)}
            @change=${(e: Event) => this._edit(i, { start: minutes((e.target as HTMLInputElement).value) })} />
          –
          <input type="time" aria-label=${this.t("keypad.schedule.to")} .value=${hhmm(p.end)}
            @change=${(e: Event) => this._edit(i, { end: minutes((e.target as HTMLInputElement).value) })} />
          ${p.end <= p.start ? html`<span class="supporting">${this.t("keypad.schedule.next_day")}</span>` : nothing}
        </div>
        <div class="row days">
          ${names.map(
            (d, day) => html`<button class="chip ${p.days.includes(day) ? "on" : ""}" data-day=${day}
              aria-pressed=${p.days.includes(day)}
              @click=${() => this._edit(i, { days: p.days.includes(day) ? p.days.filter((x) => x !== day) : [...p.days, day].sort() })}>${d}</button>`,
          )}
          <span class="supporting">${once ? this.t("keypad.schedule.once") : nothing}</span>
        </div>
      </div>
      <button class="icon-btn danger" data-act="period-delete" title=${this.t("common.delete")} aria-label=${this.t("common.delete")}
        @click=${() => (this._draft = this._periods.filter((_, x) => x !== i))}><sb-icon .path=${mdiDeleteOutline}></sb-icon></button>
    </div>`;
  }

  static override styles = [
    sharedStyles,
    css`
      .intro {
        display: flex;
        align-items: flex-start;
        gap: 12px;
      }
      .intro > div {
        flex: 1;
      }
      .intro .headline {
        font-size: 16px;
        font-weight: 500;
        color: var(--primary-text-color);
        margin-bottom: 4px;
      }
      .period {
        align-items: flex-start;
      }
      .period sb-switch {
        margin-top: 6px;
      }
      .period .text {
        display: flex;
        flex-direction: column;
        gap: 8px;
      }
      .row {
        display: flex;
        align-items: center;
        gap: 6px;
        flex-wrap: wrap;
      }
      .chip {
        border: 1px solid var(--divider-color);
        background: none;
        color: var(--primary-text-color);
        border-radius: 16px;
        padding: 4px 10px;
        font: inherit;
        font-size: 13px;
        cursor: pointer;
      }
      .chip.on {
        background: color-mix(in srgb, var(--primary-color) 18%, transparent);
        border-color: var(--primary-color);
        color: var(--primary-color);
      }
      .icon-btn {
        color: var(--secondary-text-color);
      }
      .icon-btn.danger {
        color: var(--error-color, #db4437);
      }
      .spacer {
        flex: 1;
      }
      .alert {
        margin: 0 16px;
      }
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "sb-keypad-schedule": SbKeypadSchedule;
  }
}
