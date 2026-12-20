import type { TemplateResult } from "lit";

import type { Translate } from "../localize";
import type { HassEntityState, HomeAssistant } from "../types";

/** What a family's row control gets from <sb-entity-row>. */
export interface RowContext {
  hass: HomeAssistant;
  st: HassEntityState;
  busy: boolean;
  t: Translate;
  call(domain: string, service: string, data?: Record<string, unknown>): void;
}

/** The icon and control of one entity domain in a device's overview row. */
export interface RowControl {
  icon: string;
  render(ctx: RowContext): TemplateResult;
}
