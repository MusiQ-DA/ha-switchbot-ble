import { html, nothing } from "lit";
import { mdiMinus, mdiPlus, mdiThermostat } from "@mdi/js";

import { formatState } from "../../devices";
import type { RowControl } from "../row-control";
import "../sb-icon";

/** Climate row: state with the room temperature and −/+ on the target. */
export const climateRow: RowControl = {
  icon: mdiThermostat,
  render({ hass, st, busy, call }) {
    const a = st.attributes;
    const target = a.temperature as number | undefined;
    const step = Number(a.target_temp_step ?? 0.5);
    const set = (delta: number) => {
      const v = Math.min(Number(a.max_temp ?? 35), Math.max(Number(a.min_temp ?? 4), (target ?? 0) + delta));
      call("climate", "set_temperature", { temperature: v });
    };
    const unit = (hass as { config?: { unit_system?: { temperature?: string } } }).config?.unit_system?.temperature ?? "°C";
    return html`<span class="secondary state">${formatState(hass, st)}${
      a.current_temperature !== undefined ? ` · ${a.current_temperature} ${unit}` : ""
    }</span>
      ${target !== undefined && target !== null
        ? html`<span class="cover-btns">
            <button class="icon-btn" title="−" aria-label="−" ?disabled=${busy} @click=${() => set(-step)}>
              <sb-icon .path=${mdiMinus}></sb-icon></button>
            <span class="temp">${target} ${unit}</span>
            <button class="icon-btn" title="+" aria-label="+" ?disabled=${busy} @click=${() => set(step)}>
              <sb-icon .path=${mdiPlus}></sb-icon></button>
          </span>`
        : nothing}`;
  },
};
