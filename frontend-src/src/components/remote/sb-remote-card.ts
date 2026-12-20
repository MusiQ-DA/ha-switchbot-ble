import { css, html, nothing } from "lit";
import { property } from "lit/decorators.js";

import { SbElement, safeElement } from "../../base";
import { batteryLevel } from "../../devices";
import { sharedStyles } from "../../styles";
import type { SwitchbotDevice } from "../../types";
import { remoteArt, remoteArtStyles } from "./remote-art";

/** Remotes: the drawing, the battery and what Home Assistant can (not) see of them. */
@safeElement("sb-remote-card")
export class SbRemoteCard extends SbElement {
  @property({ attribute: false }) device!: SwitchbotDevice;

  protected override render() {
    const battery = batteryLevel(this.hass, this.device);
    return html`<section class="card status">
      <div class="art">${remoteArt(this.device.type, { lowBattery: battery !== null && battery <= 15 })}</div>
      <div class="list">
        ${battery !== null
          ? html`<div class="item"><span class="text">${this.t("remote.battery")}</span>
              <span class="meta ${battery <= 15 ? "error-text" : ""}">${battery}%</span></div>`
          : nothing}
        <div class="item"><span class="text"><span class="supporting">${this.t(
          this.device.type === "universal_remote" ? "remote.universal_note" : "remote.note",
        )}</span></span></div>
      </div>
    </section>`;
  }

  static override styles = [
    sharedStyles,
    remoteArtStyles,
    css`
      .status {
        display: flex;
        align-items: center;
        gap: 8px;
      }
      .art {
        flex: none;
        width: 112px;
        height: 186px;
        padding: 12px 0 12px 16px;
      }
      .status .list {
        flex: 1;
        min-width: 0;
      }
      .item {
        min-height: 48px;
      }
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "sb-remote-card": SbRemoteCard;
  }
}
