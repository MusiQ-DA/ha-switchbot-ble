import { css, html, nothing } from "lit";
import { state } from "lit/decorators.js";
import {
  mdiDeleteOutline,
  mdiFaceRecognition,
  mdiFingerprint,
  mdiHandBackRightOutline,
  mdiMagnify,
  mdiPencilOutline,
  mdiPlus,
} from "@mdi/js";

import { safeElement } from "../../base";
import { formatDateTime } from "../../localize";
import { sharedStyles } from "../../styles";
import type { Credential } from "../../types";
import { KeypadPart, localInput } from "./keypad-base";
import "../sb-icon";

const DAY = 86400000;
const ICONS: Record<string, string> = { fingerprint: mdiFingerprint, face: mdiFaceRecognition, palm_vein: mdiHandBackRightOutline };
// how long the app waits for the keypad to read the credential
const SECONDS: Record<string, number> = { fingerprint: 60, face: 30, palm_vein: 30 };
const PRESSES = 4;

type Phase = "form" | "enroll" | "name" | "error";

interface Run {
  kind: string;
  phase: Phase;
  type: string;
  start: string;
  end: string;
  name: string;
  index?: number;
  left: number;
  step: number;
  stepError?: boolean;
  hint?: string | null;
  status?: string;
}

interface Status {
  status: string;
  step?: number;
  step_error?: boolean;
  hint?: string | null;
}

/** Fingerprints, faces and palm veins: list, rename, delete, enroll at the keypad, find slots. */
@safeElement("sb-keypad-biometrics")
export class SbKeypadBiometrics extends KeypadPart {
  @state() private _run?: Run;
  @state() private _rename?: { kind: string; index: string; name: string };

  private _timer?: number;

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    this._stop();
    // leaving the page mid-enrollment: take the keypad out of enrollment mode
    if (this._run && ["enroll", "name"].includes(this._run.phase)) void this.op("bio_cancel", { kind: this._run.kind }, { quiet: true }).catch(() => undefined);
  }

  private _stop() {
    clearInterval(this._timer);
    this._timer = undefined;
  }

  private _patch(p: Partial<Run>) {
    this._run = { ...this._run!, ...p };
  }

  private _new(kind: string) {
    const now = new Date();
    this._run = {
      kind, phase: "form", type: "permanent", name: "", left: SECONDS[kind], step: 0,
      start: localInput(now), end: localInput(new Date(now.getTime() + DAY)),
    };
  }

  /* ---------------- actions */

  private _start() {
    const r = this._run!;
    this.run(async () => {
      const res = await this.op<{ index: number }>("bio_start", { kind: r.kind, type: r.type });
      this._patch({ phase: "enroll", index: res.index, left: SECONDS[r.kind], step: 0, hint: undefined, stepError: false });
      let polling = false;
      this._stop();
      this._timer = window.setInterval(async () => {
        if (polling || !this._run || this._run.phase !== "enroll") return;
        polling = true;
        try {
          const st = await this.op<Status>("bio_status", { kind: r.kind }, { quiet: true });
          if (this._run?.phase !== "enroll") return; // cancelled meanwhile
          const left = this._run.left - 1;
          if (st.status === "success") {
            this._stop();
            this._patch({ phase: "name", step: PRESSES, left });
          } else if (st.status !== "idle" || left <= 0) {
            this._fail(st.status === "idle" ? "timeout" : st.status);
          } else {
            this._patch({ left, step: st.step ?? 0, stepError: st.step_error, hint: st.hint });
          }
        } catch {
          if (this._run?.phase === "enroll") this._fail("failed");
        } finally {
          polling = false;
        }
      }, 1000);
    });
  }

  private _fail(status: string) {
    this._stop();
    const kind = this._run!.kind;
    this._patch({ phase: "error", status });
    this.run(() => this.op("bio_cancel", { kind }, { quiet: true }));
  }

  private _finish() {
    const r = this._run!;
    const data: Record<string, unknown> = { kind: r.kind, index: r.index, type: r.type, name: r.name };
    if (r.type === "time_limited") Object.assign(data, { start: r.start, end: r.end });
    this.run(async () => {
      await this.op("bio_finish", data);
      this._run = undefined;
      this.message(this.t("keypad.bio.saved", { index: r.index ?? "" }));
    });
  }

  private _cancel() {
    const r = this._run!;
    this._stop();
    this._run = undefined;
    if (["enroll", "name"].includes(r.phase)) this.run(() => this.op("bio_cancel", { kind: r.kind }));
  }

  private _scan(kind: string) {
    this.run(async () => {
      const res = await this.op<{ found: number[]; unreliable?: boolean }>("bio_scan", { kind });
      if (res.unreliable) this.warn(this.t("keypad.bio.scan_unreliable", { n: res.found.length }));
      else this.message(this.t("keypad.bio.scan_done", { n: res.found.length }));
    });
  }

  private _delete(kind: string, index: string, item: Credential) {
    if (!confirm(this.t("keypad.confirm_delete", { name: item.name || `#${index}` }))) return;
    this.run(() => this.op("bio_delete", { kind, index: Number(index) }));
  }

  private _saveRename() {
    const r = this._rename!;
    this.run(async () => {
      await this.op("rename", { kind: `${r.kind}s`, index: Number(r.index), name: r.name }, { quiet: true });
      this._rename = undefined;
    });
  }

  /* ---------------- rendering */

  protected override render() {
    const kinds = Object.keys(this.keypad.biometrics ?? {});
    return html`${kinds.map((kind) => this._kindCard(kind))}
      <div class="secondary note">${this.t("keypad.bio.note")}</div>`;
  }

  private _kindCard(kind: string) {
    const items = Object.entries(this.keypad.biometrics![kind].items || {}).sort((a, b) => Number(a[0]) - Number(b[0]));
    const mine = this._run?.kind === kind;
    return html`<section class="card" data-kind=${kind}>
      <div class="card-content head">
        <sb-icon .path=${ICONS[kind]}></sb-icon>
        <span class="headline">${this.t(`keypad.bio.kinds.${kind}`)}</span>
        <button class="btn small" data-act="bio-scan" ?disabled=${this.busy || !!this._run} title=${this.t("keypad.bio.scan_tip")}
          @click=${() => this._scan(kind)}><sb-icon .path=${mdiMagnify} .size=${18}></sb-icon>${this.t("keypad.bio.scan")}</button>
      </div>
      ${items.length
        ? html`<div class="list">${items.map(([idx, it]) => this._row(kind, idx, it))}</div>`
        : html`<div class="card-content secondary">${this.t("keypad.none_yet")}</div>`}
      ${mine ? this._wizard() : nothing}
      ${!this._run
        ? html`<div class="card-actions">
            <button class="btn filled" data-act="bio-new" @click=${() => this._new(kind)}>
              <sb-icon .path=${mdiPlus} .size=${18}></sb-icon>${this.t("common.add")}
            </button>
          </div>`
        : nothing}
    </section>`;
  }

  private _validity(item: Credential): string {
    if (item.type === "unknown") return this.t("keypad.bio.from_app");
    if (!item.end || item.end.startsWith("2100")) return this.t("keypad.always");
    return `${formatDateTime(this.hass, item.start)} – ${formatDateTime(this.hass, item.end)}`;
  }

  private _row(kind: string, idx: string, it: Credential) {
    const renaming = this._rename?.kind === kind && this._rename.index === idx;
    return html`<div class="item" data-index=${idx}>
      <span class="idx">#${idx}</span>
      ${renaming
        ? html`<span class="text rename">
            <input .value=${this._rename!.name} maxlength="40" aria-label=${this.t("keypad.name")}
              @input=${(e: Event) => (this._rename = { kind, index: idx, name: (e.target as HTMLInputElement).value })} />
            <button class="btn filled small" data-act="rename-save" @click=${this._saveRename}>${this.t("common.save")}</button>
            <button class="btn small" @click=${() => (this._rename = undefined)}>${this.t("common.cancel")}</button>
          </span>`
        : html`<span class="text">
              <span class="headline">${it.name || "—"}</span>
              <span class="supporting">${this.t(`keypad.types.${it.type || "unknown"}`)} · ${this._validity(it)}</span>
            </span>
            <button class="icon-btn" title=${this.t("common.rename")} aria-label=${this.t("common.rename")} data-act="rename"
              @click=${() => (this._rename = { kind, index: idx, name: it.name || "" })}><sb-icon .path=${mdiPencilOutline}></sb-icon></button>`}
      <button class="icon-btn danger" title=${this.t("common.delete")} aria-label=${this.t("common.delete")} data-act="delete"
        ?disabled=${this.busy || !!this._run} @click=${() => this._delete(kind, idx, it)}><sb-icon .path=${mdiDeleteOutline}></sb-icon></button>
    </div>`;
  }

  private _wizard() {
    const r = this._run!;
    const steps = ["form", "enroll", "name"];
    const at = r.phase === "error" ? 1 : steps.indexOf(r.phase);
    return html`<div class="wizard" data-phase=${r.phase}>
      <ol class="steps">
        ${steps.map((s, i) => html`<li class=${i < at ? "done" : i === at ? "now" : ""}>${this.t(`keypad.bio.steps.${s}`)}</li>`)}
      </ol>
      ${r.phase === "form" ? this._form() : r.phase === "name" ? this._name() : this._enroll()}
    </div>`;
  }

  private _form() {
    const r = this._run!;
    const types = this.keypad.biometrics![r.kind].types;
    return html`<div class="row">
        <label class="field">${this.t("keypad.type")}
          <select data-f="type" @change=${(e: Event) => this._patch({ type: (e.target as HTMLSelectElement).value })}>
            ${types.map((t) => html`<option value=${t} ?selected=${r.type === t}>${this.t(`keypad.bio.types.${t}`)}</option>`)}
          </select>
        </label>
        ${r.type === "time_limited"
          ? html`<label class="field">${this.t("keypad.valid_from")}
                <input type="datetime-local" .value=${r.start} @input=${(e: Event) => this._patch({ start: (e.target as HTMLInputElement).value })} />
              </label>
              <label class="field">${this.t("keypad.valid_to")}
                <input type="datetime-local" .value=${r.end} @input=${(e: Event) => this._patch({ end: (e.target as HTMLInputElement).value })} />
              </label>`
          : nothing}
      </div>
      <div class="secondary">${this.t(`keypad.bio.before.${r.kind}`)}</div>
      <div class="row end">
        <button class="btn" data-act="bio-cancel" @click=${this._cancel}>${this.t("common.cancel")}</button>
        <button class="btn filled" data-act="bio-start" ?disabled=${this.busy} @click=${this._start}>${this.t("keypad.bio.start")}</button>
      </div>`;
  }

  private _enroll() {
    const r = this._run!;
    const failed = r.phase === "error";
    const fp = r.kind === "fingerprint";
    let text: string;
    if (failed) text = this.t(`keypad.bio.status.${r.status}`) || this.t("keypad.bio.status.failed");
    else if (fp && r.stepError) text = this.t("keypad.bio.step_error");
    else if (fp) text = this.t("keypad.bio.press", { n: Math.min(r.step + 1, PRESSES), total: PRESSES });
    else text = (r.hint && this.t(`keypad.bio.hints.${r.hint}`)) || this.t(`keypad.bio.wait.${r.kind}`);
    return html`<div class="enroll ${failed ? "failed" : ""}">
        <span class="bigicon ${failed ? "" : "pulse"}"><sb-icon .path=${ICONS[r.kind]} .size=${48}></sb-icon></span>
        ${fp ? html`<div class="presses">${Array.from({ length: PRESSES }, (_, i) => html`<span class=${i < r.step ? "on" : ""}></span>`)}</div>` : nothing}
        <div class="enroll-text" data-f="enroll-text">${text}</div>
        ${failed ? nothing : html`<div class="secondary">${this.t("keypad.nfc_left", { s: r.left })}</div>`}
      </div>
      <div class="row end">
        ${failed
          ? html`<button class="btn" data-act="bio-cancel" @click=${this._cancel}>${this.t("common.close")}</button>
              <button class="btn filled" data-act="bio-retry" ?disabled=${this.busy} @click=${this._start}>${this.t("keypad.bio.retry")}</button>`
          : html`<button class="btn" data-act="bio-cancel" @click=${this._cancel}>${this.t("common.cancel")}</button>`}
      </div>`;
  }

  private _name() {
    const r = this._run!;
    return html`<div class="enroll">
        <span class="bigicon ok"><sb-icon .path=${ICONS[r.kind]} .size=${48}></sb-icon></span>
        <div class="enroll-text">${this.t("keypad.bio.status.success")}</div>
      </div>
      <div class="row">
        <label class="field grow">${this.t("keypad.name")}
          <input data-f="name" .value=${r.name} placeholder=${this.t("keypad.bio.name_ph")} maxlength="40"
            @input=${(e: Event) => this._patch({ name: (e.target as HTMLInputElement).value })} />
        </label>
      </div>
      <div class="row end">
        <button class="btn" data-act="bio-cancel" @click=${this._cancel}>${this.t("common.cancel")}</button>
        <button class="btn filled" data-act="bio-save" ?disabled=${this.busy} @click=${this._finish}>${this.t("common.save")}</button>
      </div>`;
  }

  static override styles = [
    sharedStyles,
    css`
      :host {
        display: flex;
        flex-direction: column;
        gap: 16px;
      }
      .head {
        display: flex;
        align-items: center;
        gap: 10px;
      }
      .head .headline {
        flex: 1;
        font-size: 16px;
        font-weight: 500;
      }
      .head > sb-icon {
        color: var(--primary-color);
      }
      .idx {
        width: 36px;
        color: var(--secondary-text-color);
        font-variant-numeric: tabular-nums;
        flex: none;
      }
      .rename {
        flex-direction: row;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
      }
      .rename input {
        flex: 1;
        min-width: 140px;
      }
      .icon-btn {
        color: var(--secondary-text-color);
      }
      .icon-btn.danger {
        color: var(--error-color, #db4437);
      }
      .wizard {
        border-top: 1px solid var(--divider-color);
        padding: 16px;
        display: flex;
        flex-direction: column;
        gap: 12px;
      }
      .steps {
        display: flex;
        gap: 8px;
        margin: 0;
        padding: 0;
        list-style: none;
        counter-reset: step;
        font-size: 13px;
        color: var(--secondary-text-color);
        flex-wrap: wrap;
      }
      .steps li {
        counter-increment: step;
        display: flex;
        align-items: center;
        gap: 6px;
      }
      .steps li::before {
        content: counter(step);
        width: 20px;
        height: 20px;
        border-radius: 50%;
        border: 1px solid var(--divider-color);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 12px;
      }
      .steps li.now {
        color: var(--primary-text-color);
        font-weight: 500;
      }
      .steps li.now::before,
      .steps li.done::before {
        background: var(--primary-color);
        border-color: var(--primary-color);
        color: var(--text-primary-color, #fff);
      }
      .steps li + li::after {
        content: none;
      }
      .enroll {
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 10px;
        text-align: center;
        padding: 8px 0;
      }
      .bigicon {
        width: 88px;
        height: 88px;
        border-radius: 50%;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        color: var(--primary-color);
        background: color-mix(in srgb, var(--primary-color) 14%, transparent);
      }
      .bigicon.ok {
        color: var(--success-color, #43a047);
        background: color-mix(in srgb, var(--success-color, #43a047) 16%, transparent);
      }
      .failed .bigicon {
        color: var(--error-color, #db4437);
        background: color-mix(in srgb, var(--error-color, #db4437) 14%, transparent);
      }
      .pulse {
        animation: pulse 1.6s ease-in-out infinite;
      }
      @keyframes pulse { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.06); } }
      @media (prefers-reduced-motion: reduce) { .pulse { animation: none; } }
      .presses {
        display: flex;
        gap: 6px;
      }
      .presses span {
        width: 28px;
        height: 6px;
        border-radius: 3px;
        background: var(--divider-color);
      }
      .presses span.on {
        background: var(--primary-color);
      }
      .enroll-text {
        font-size: 15px;
      }
      .note {
        font-size: 13px;
        padding: 0 4px;
      }
      @media (max-width: 600px) {
        :host {
          gap: 8px;
        }
      }
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "sb-keypad-biometrics": SbKeypadBiometrics;
  }
}
