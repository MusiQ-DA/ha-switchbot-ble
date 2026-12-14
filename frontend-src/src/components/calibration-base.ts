import { html } from "lit";
import type { PropertyValues } from "lit";
import { property, state } from "lit/decorators.js";

import { unsubscribeLater } from "../api";
import { SbElement, errorMessage } from "../base";
import type { StringKey } from "../localize";
import type { SwitchbotDevice, Unsubscribe } from "../types";

interface Waiter<S> {
  check(st?: S): void;
}

/**
 * Shared plumbing of the calibration wizards (lock, cover): the live status
 * subscription and its lifecycle, waiting for a status, starting over for another
 * device and the demo buttons for the user's manual part of a step.
 */
export abstract class SbCalibrationBase<S extends object> extends SbElement {
  @property({ attribute: false }) device!: SwitchbotDevice;

  @state() status?: S;
  @state() protected _error?: string;

  private _waiters: Waiter<S>[] = [];
  private _sub?: Promise<Unsubscribe>;

  /** "lock" / "cover": the demo hook on hass and the demo texts */
  protected abstract readonly demoKind: "lock" | "cover";

  protected abstract subscribeStatus(cb: (status: S) => void): Promise<Unsubscribe>;

  /** The wizard leaves ``device`` (element removed or another device shown). */
  protected leaveDevice(_device: SwitchbotDevice): void {}

  /** Start over for another device: reset the wizard's own state. */
  protected abstract resetWizard(): void;

  /** A new status arrived (``old``: the previous one), before the waiters see it. */
  protected statusArrived(_status: S, _old?: S): void {}

  override connectedCallback(): void {
    super.connectedCallback();
    if (this.hass && !this._sub) this._subscribe();
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    this.leaveDevice(this.device);
    this._unsubscribe();
  }

  protected override firstUpdated(): void {
    if (!this._sub) this._subscribe();
  }

  /** Another device in the same element: leave the old one, start over. */
  protected override willUpdate(changed: PropertyValues<this>): void {
    const old = changed.get("device") as SwitchbotDevice | undefined;
    if (!old || old.entry_id === this.device.entry_id) return;
    this.leaveDevice(old);
    this._unsubscribe();
    this.status = undefined;
    this._error = undefined;
    this.resetWizard();
    if (this.hass) this._subscribe();
  }

  private _subscribe() {
    this._sub = this.subscribeStatus((status) => this.onStatus(status));
    this._sub.catch((err) => (this._error = errorMessage(err)));
  }

  private _unsubscribe() {
    unsubscribeLater(this._sub);
    this._sub = undefined;
    this.dropWaiters();
  }

  protected onStatus(status: S): void {
    const old = this.status;
    this.status = status;
    this.statusArrived(status, old);
    for (const w of [...this._waiters]) w.check(status);
  }

  /** Stop every pending wait (they never settle). */
  protected dropWaiters(): void {
    this._waiters = [];
  }

  /**
   * Wait for a status: ``test`` returns the status to resolve with, an Error to
   * reject with, or undefined to keep waiting; ``onTimeout`` gives the result after
   * ``timeoutMs``. The current status is tested at once.
   */
  protected waitStatus(test: (st: S) => S | Error | undefined, timeoutMs: number, onTimeout: () => S | Error): Promise<S> {
    return new Promise((resolve, reject) => {
      const settle = (result: S | Error) => {
        clearTimeout(timer);
        this._waiters = this._waiters.filter((w) => w !== waiter);
        if (result instanceof Error) reject(result);
        else resolve(result);
      };
      const waiter: Waiter<S> = {
        check: (st) => {
          if (!st) return;
          const result = test(st);
          if (result !== undefined) settle(result);
        },
      };
      const timer = setTimeout(() => settle(onTimeout()), timeoutMs);
      this._waiters.push(waiter);
      waiter.check(this.status);
    });
  }

  /** Demo mode: the user's manual part of the step (pull the curtain, turn the knob). */
  protected demoActions(events: readonly string[]) {
    const hook = this.demoKind === "lock" ? "sbDemoLockEvent" : "sbDemoEvent";
    return html`<div class="demo-acts">
      <span>${this.t(`${this.demoKind}.demo_hint` as StringKey)}</span>
      ${events.map(
        (ev) => html`<button class="btn outlined" data-demo-step=${ev}
          @click=${() => (this.hass as any)[hook](this.device.entry_id, ev)}>${this.t(`demo.${this.demoKind}.${ev}` as StringKey)}</button>`,
      )}
    </div>`;
  }

  /** The demo hook for this wizard's kind is installed (demo mode). */
  protected get demoMode(): boolean {
    return !!(this.hass as any)?.[this.demoKind === "lock" ? "sbDemoLockEvent" : "sbDemoEvent"];
  }
}
