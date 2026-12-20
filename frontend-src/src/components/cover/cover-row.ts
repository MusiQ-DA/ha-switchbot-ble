import { html } from "lit";
import { mdiArrowDown, mdiArrowUp, mdiCurtains, mdiStop } from "@mdi/js";

import { formatState } from "../../devices";
import type { RowControl } from "../row-control";
import "../sb-icon";

/** Cover row: state with position and open / stop / close (tilt buttons for a tilt-only blind). */
export const coverRow: RowControl = {
  icon: mdiCurtains,
  render({ hass, st, busy, t, call }) {
    const a = st.attributes;
    const pos = a.current_position;
    const tilt = a.current_tilt_position;
    const value = pos ?? tilt;
    const svc = (base: string) => (pos === undefined && tilt !== undefined ? `${base}_cover_tilt` : `${base}_cover`);
    return html`<span class="secondary state">${formatState(hass, st)}${value !== undefined ? ` · ${value}%` : ""}</span>
      <span class="cover-btns">
        <button class="icon-btn" title=${t("controls.open")} aria-label=${t("controls.open")}
          ?disabled=${busy || st.state === "opening"} @click=${() => call("cover", svc("open"))}>
          <sb-icon .path=${mdiArrowUp}></sb-icon></button>
        <button class="icon-btn" title=${t("controls.stop")} aria-label=${t("controls.stop")}
          ?disabled=${busy} @click=${() => call("cover", svc("stop"))}>
          <sb-icon .path=${mdiStop}></sb-icon></button>
        <button class="icon-btn" title=${t("controls.close")} aria-label=${t("controls.close")}
          ?disabled=${busy || st.state === "closing"} @click=${() => call("cover", svc("close"))}>
          <sb-icon .path=${mdiArrowDown}></sb-icon></button>
      </span>`;
  },
};
