import { css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { mdiAlertCircleOutline, mdiCheckCircleOutline } from "@mdi/js";

import { keypadOp, subscribeKeypads, unsubscribeLater } from "../../api";
import { SbElement, errorMessage, safeElement } from "../../base";
import { sharedStyles } from "../../styles";
import type { KeypadPayload, SwitchbotDevice, Unsubscribe } from "../../types";
import "../sb-icon";
import "./sb-keypad-status";
import "./sb-keypad-credentials";
import "./sb-keypad-schedule";
import "./sb-keypad-biometrics";

export type KeypadSection = "status" | "passcodes" | "cards" | "biometrics" | "schedule";

/** Runs one keypad operation; `quiet` ones do not show the busy line. */
export type KeypadOp = <T = any>(op: string, data?: Record<string, unknown>, opts?: { quiet?: boolean }) => Promise<T>;

/** One keypad section; holds the live keypad data and runs operations for its children. */
@safeElement("sb-keypad-view")
export class SbKeypadView extends SbElement {
  @property({ attribute: false }) device!: SwitchbotDevice;
  @property() section: KeypadSection = "status";

  @state() private _keypad?: KeypadPayload;
  @state() private _busy = false;
  @state() private _error?: string;
  @state() private _msg?: string;

  private _sub?: Promise<Unsubscribe>;

  override connectedCallback(): void {
    super.connectedCallback();
    if (this.hass && !this._sub) this._subscribe();
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    unsubscribeLater(this._sub);
    this._sub = undefined;
  }

  protected override firstUpdated(): void {
    if (!this._sub) this._subscribe();
  }

  protected override willUpdate(changed: Map<string, unknown>): void {
    if (changed.has("section")) this._msg = undefined;
  }

  private _subscribe() {
    this._sub = subscribeKeypads(this.hass, (msg) => {
      const mine = msg.keypads.find((k) => k.entry_id === this.device.entry_id);
      if (mine) this._keypad = mine;
    });
  }

  private _op: KeypadOp = async (op, data = {}, { quiet = false } = {}) => {
    if (!quiet) {
      this._busy = true;
      this._error = undefined;
      this._msg = undefined;
    }
    try {
      const res = await keypadOp(this.hass, this.device.entry_id, op, data);
      if (res.keypad) this._keypad = res.keypad;
      return res.result;
    } catch (err) {
      this._error = errorMessage(err);
      throw err;
    } finally {
      if (!quiet) this._busy = false;
    }
  };

  private _onMessage = (ev: CustomEvent<string>) => {
    this._msg = ev.detail;
  };

  private _onWarning = (ev: CustomEvent<string>) => {
    this._error = ev.detail;
  };

  protected override render() {
    const k = this._keypad;
    if (!k) return html`<div class="card"><div class="card-content busy"><span class="spinner"></span>${this.t("common.loading")}</div></div>`;
    const common = { hass: this.hass, keypad: k, op: this._op, busy: this._busy };
    if (["passcodes", "cards", "biometrics"].includes(this.section) && k.credentials_manager !== "ha")
      return html`${this._feedback()} ${this._managerGate(k.credentials_manager)}`;
    return html`
      ${this._feedback()}
      ${this.section === "status"
        ? html`<sb-keypad-status .hass=${common.hass} .keypad=${k} .op=${this._op} .busy=${this._busy}
            @keypad-message=${this._onMessage}></sb-keypad-status>`
        : this.section === "biometrics"
        ? html`<sb-keypad-biometrics .hass=${common.hass} .keypad=${k} .op=${this._op} .busy=${this._busy}
            @keypad-message=${this._onMessage} @keypad-warning=${this._onWarning}></sb-keypad-biometrics>`
        : this.section === "schedule"
        ? html`<sb-keypad-schedule .hass=${common.hass} .keypad=${k} .op=${this._op} .busy=${this._busy}
            @keypad-message=${this._onMessage}></sb-keypad-schedule>`
        : html`<sb-keypad-credentials .hass=${common.hass} .keypad=${k} .op=${this._op} .busy=${this._busy}
            .kind=${this.section} @keypad-message=${this._onMessage} @keypad-warning=${this._onWarning}></sb-keypad-credentials>`}
      ${["passcodes", "cards", "biometrics"].includes(this.section)
        ? html`<div class="manager-switch"><button class="link" data-act="manager-app" ?disabled=${this._busy}
            @click=${() => this._setManager("app")}>${this.t("keypad.manager.switch_app")}</button></div>`
        : nothing}
    `;
  }

  /** Credentials live in one place: the keypad has only slot numbers, the app its cloud list. */
  private _managerGate(manager?: string | null) {
    const app = manager === "app";
    return html`<section class="card gate" data-manager=${manager ?? "none"}>
      <div class="card-content">
        <div class="title">${this.t("keypad.manager.title")}</div>
        <p>${this.t("keypad.manager.explain")}</p>
        ${app ? html`<p class="secondary">${this.t("keypad.manager.app_chosen")}</p>` : nothing}
        <p class="secondary">${this.t("keypad.manager.import_hint")}</p>
      </div>
      <div class="card-actions">
        ${app
          ? nothing
          : html`<button class="btn outlined" data-act="manager-app" ?disabled=${this._busy}
              @click=${() => this._setManager("app")}>${this.t("keypad.manager.use_app")}</button>`}
        <button class="btn filled" data-act="manager-ha" ?disabled=${this._busy}
          @click=${() => this._setManager("ha")}>${this.t(app ? "keypad.manager.switch_ha" : "keypad.manager.use_ha")}</button>
      </div>
    </section>`;
  }

  private async _setManager(manager: "ha" | "app") {
    const chosen = this._keypad?.credentials_manager;
    // leaving HA hides the lists; choosing HA means managing only here from now on
    if (manager === "ha" && !confirm(this.t("keypad.manager.confirm_ha"))) return;
    if (manager === "app" && chosen === "ha" && !confirm(this.t("keypad.manager.confirm_app"))) return;
    try {
      await this._op("set_manager", { manager });
    } catch {
      /* shown in the feedback line */
    }
  }

  private _feedback() {
    if (this._busy) return html`<div class="alert"><span class="spinner"></span><div class="text">${this.t("keypad.busy")}</div></div>`;
    if (this._error)
      return html`<div class="alert error"><sb-icon .path=${mdiAlertCircleOutline}></sb-icon><div class="text">${this._error}</div></div>`;
    if (this._msg)
      return html`<div class="alert success"><sb-icon .path=${mdiCheckCircleOutline}></sb-icon><div class="text">${this._msg}</div></div>`;
    return nothing;
  }

  static override styles = [
    sharedStyles,
    css`
      :host {
        display: flex;
        flex-direction: column;
        gap: 16px;
      }
      .gate .title {
        font-size: 1.15em;
        font-weight: 500;
        margin-bottom: 8px;
      }
      .gate p {
        margin: 8px 0 0;
        line-height: 1.5;
      }
      .manager-switch {
        display: flex;
        justify-content: flex-end;
      }
      .link {
        background: none;
        border: none;
        padding: 4px 0;
        font: inherit;
        font-size: 0.9em;
        color: var(--secondary-text-color);
        text-decoration: underline;
        cursor: pointer;
      }
      .busy {
        display: flex;
        align-items: center;
        gap: 10px;
        color: var(--secondary-text-color);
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
    "sb-keypad-view": SbKeypadView;
  }
}
