import { css, html } from "lit";

import { localizeList } from "../../localize";
import type { HomeAssistant } from "../../types";

export const hhmm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

export const minutes = (v: string) => {
  const [h, mm] = (v || "0:0").split(":").map(Number);
  return h * 60 + mm;
};

export function timeInput(value: number, label: string, change: (value: number) => void) {
  return html`<input type="time" aria-label=${label} .value=${hhmm(value)}
    @change=${(e: Event) => change(minutes((e.target as HTMLInputElement).value))} />`;
}

export function weekdayButtons(hass: HomeAssistant, days: number[], change: (days: number[]) => void) {
  return localizeList(hass, "keypad.weekdays").map(
    (name, day) => html`<button class="chip ${days.includes(day) ? "on" : ""}" data-day=${day}
      aria-pressed=${days.includes(day)}
      @click=${() => change(days.includes(day) ? days.filter((d) => d !== day) : [...days, day].sort())}>${name}</button>`,
  );
}

export const scheduleStyles = css`
  .row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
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
`;
