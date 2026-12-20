import { html } from "lit";
import { mdiLock } from "@mdi/js";

import { formatState } from "../../devices";
import type { RowControl } from "../row-control";

/** Lock row: state and a lock / unlock button. */
export const lockRow: RowControl = {
  icon: mdiLock,
  render({ hass, st, busy, t, call }) {
    const locked = st.state === "locked";
    return html`<span class="secondary">${formatState(hass, st)}</span>
      <button class="btn outlined" ?disabled=${busy} @click=${() => call("lock", locked ? "unlock" : "lock")}>
        ${t(locked ? "common.unlock" : "common.lock")}
      </button>`;
  },
};
