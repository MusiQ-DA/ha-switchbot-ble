/**
 * Demo mode: simulated devices that live only in the browser. Every SwitchBot
 * websocket call, entity state and service of the panel is answered here;
 * real devices are not shown and nothing is sent to any device.
 *
 * Only the generic parts are in this file: the hass wrapper and the services
 * every entity of a domain answers the same way. Devices, their entities and
 * their simulated backend are in one module per family (demo-<family>.ts).
 */

import { WS } from "../api";
import type { HassEntityRegistryEntry, HassEntityState, HomeAssistant } from "../types";
import { airFamily } from "./demo-air";
import { buttonsFamily } from "./demo-buttons";
import { climateFamily } from "./demo-climate";
import { ENTITIES, delay, demoApi, iso, now, setEntity, type DemoEntity, type DemoFamily, type Text } from "./demo-core";
import { coverEvent, coversFamily } from "./demo-covers";
import { hubsFamily } from "./demo-hubs";
import { keypadsFamily } from "./demo-keypads";
import { lightsFamily } from "./demo-lights";
import { demoLockEvent, locksFamily } from "./demo-locks";
import { plugsFamily } from "./demo-plugs";
import { OFFSET_LIMITS, sensorsFamily } from "./demo-sensors";

export { onDemoChange } from "./demo-core";

const FAMILIES: DemoFamily[] = [
  locksFamily, keypadsFamily, coversFamily, lightsFamily, plugsFamily, buttonsFamily, airFamily, climateFamily, sensorsFamily, hubsFamily,
];

const DEVICES = FAMILIES.flatMap((f) => f.devices);
for (const f of FAMILIES) f.setup?.(demoApi);

const WS_HANDLERS = Object.assign({}, ...FAMILIES.map((f) => f.ws ?? {})) as NonNullable<DemoFamily["ws"]>;
const firstOf = <T>(fn: (f: DemoFamily) => T | undefined | null): T | undefined => {
  for (const f of FAMILIES) {
    const v = fn(f);
    if (v !== undefined && v !== null) return v;
  }
  return undefined;
};

/** Language of the demo texts, set from hass when the wrapper is built. */
let pl = false;
const tr = (t: Text) => (typeof t === "string" ? t : t[pl ? 1 : 0]);

function toState(id: string, e: DemoEntity): HassEntityState {
  const device = DEVICES.find((d) => d.device_id === e.device)!.name;
  const name = tr(e.name);
  return {
    entity_id: id,
    state: e.state,
    attributes: { ...e.attributes, friendly_name: name ? `${device} ${name}` : device },
    last_changed: now,
    last_updated: now,
  };
}

const isDemoEntry = (id: unknown) => typeof id === "string" && id.startsWith("demo_");

/** A service call on a demo entity: the family's own simulation first, then what every entity of the domain does. */
function demoService(domain: string, service: string, data: Record<string, any>) {
  const id = data.entity_id as string;
  if (!ENTITIES[id]) return false;
  if (FAMILIES.some((f) => f.service?.(domain, service, data))) return true;
  if (domain === "switch") setEntity(id, service === "turn_on" ? "on" : "off");
  else if (domain === "select") setEntity(id, data.option);
  else if (domain === "number") setEntity(id, String(data.value));
  else if (domain === "time") setEntity(id, data.time);
  else if (domain === "button") setEntity(id, iso(Date.now()));
  else if (["light", "fan", "humidifier"].includes(domain)) setEntity(id, service === "turn_on" ? "on" : "off");
  return true;
}

export function demoHass(real: HomeAssistant): HomeAssistant {
  const callWS = async (msg: Record<string, any>): Promise<any> => {
    if (msg.type === `${WS}/panel/devices`) return { devices: DEVICES, offset_limits: OFFSET_LIMITS, demo: true };
    const handler = WS_HANDLERS[msg.type];
    if (handler) return handler(msg);
    if (msg.type === "history/history_during_period") {
      const ids: string[] = msg.entity_ids || [];
      if (!ids.every((id) => id in ENTITIES)) return {};
      const rows = firstOf((f) => f.history?.(ids[0])) ?? [];
      return {
        [ids[0]]: [...rows].reverse().map((r) => ({
          s: r.time,
          lu: new Date(r.time).getTime() / 1000,
          a: { event_type: r.type, ...r },
        })),
      };
    }
    // nothing of the integration reaches the real Home Assistant in demo mode
    if (isDemoEntry(msg.entry_id) || String(msg.type).startsWith(`${WS}/`)) {
      throw new Error("Not available in demo mode");
    }
    return real.callWS(msg);
  };

  const subscribeMessage = async (cb: (msg: any) => void, msg: Record<string, any>) => {
    const unsub = firstOf((f) => f.subscribe?.[msg.type]?.(msg, cb));
    if (unsub) return unsub;
    if (String(msg.type).startsWith(`${WS}/`)) throw new Error("Not available in demo mode");
    return real.connection.subscribeMessage(cb, msg);
  };

  pl = (real.locale?.language || real.language || "en").startsWith("pl");
  // the panel only looks at SwitchBot entities: in demo mode those are the demo ones
  const entities: Record<string, HassEntityRegistryEntry> = Object.fromEntries(
    Object.entries(real.entities ?? {}).filter(([, e]) => e.platform !== WS),
  );
  const states: Record<string, HassEntityState> = { ...real.states };
  for (const [id, e] of Object.entries(ENTITIES)) {
    states[id] = toState(id, e);
    entities[id] = { entity_id: id, device_id: e.device, platform: WS, entity_category: e.category,
      translation_key: e.key };
  }

  const formatEntityState = (stateObj: HassEntityState, state?: string): string => {
    const e = ENTITIES[stateObj.entity_id];
    if (!e) return real.formatEntityState ? real.formatEntityState(stateObj, state) : (state ?? stateObj.state);
    const value = state ?? stateObj.state;
    if (e.labels?.[value]) return tr(e.labels[value]);
    try {
      if (real.formatEntityState) return real.formatEntityState(stateObj, state);
    } catch {
      /* demo entity unknown to HA's formatters */
    }
    if (stateObj.attributes.device_class === "timestamp" && !Number.isNaN(Date.parse(value))) {
      return new Date(value).toLocaleString(pl ? "pl-PL" : "en-GB", { dateStyle: "medium", timeStyle: "short" });
    }
    const unit = stateObj.attributes.unit_of_measurement;
    return unit ? `${value} ${unit}` : value;
  };

  const formatEntityAttributeValue = (stateObj: HassEntityState, attribute: string, value?: unknown): string => {
    const v = value ?? stateObj.attributes[attribute];
    const label = firstOf((f) => f.attributeLabel?.(stateObj.entity_id, attribute, String(v)));
    if (label) return tr(label);
    if (real.formatEntityAttributeValue && !ENTITIES[stateObj.entity_id]) {
      return real.formatEntityAttributeValue(stateObj, attribute, value);
    }
    return String(v ?? "");
  };

  const connection = new Proxy(real.connection, {
    get(c, p) {
      if (p === "subscribeMessage") return subscribeMessage;
      const v = (c as any)[p];
      return typeof v === "function" ? v.bind(c) : v;
    },
  });

  return new Proxy(real, {
    get(target, prop) {
      switch (prop) {
        case "callWS":
          return callWS;
        case "connection":
          return connection;
        case "states":
          return states;
        case "entities":
          return entities;
        case "formatEntityState":
          return formatEntityState;
        case "formatEntityAttributeValue":
          return formatEntityAttributeValue;
        case "sbDemo":
          return true;
        case "sbDemoEvent":
          return coverEvent;
        case "sbDemoLockEvent":
          return demoLockEvent;
        case "callService":
          return async (domain: string, service: string, data: Record<string, any> = {}) => {
            if (demoService(domain, service, data)) {
              await delay(300);
              return;
            }
            return target.callService(domain, service, data);
          };
        default: {
          const v = (target as any)[prop];
          return typeof v === "function" ? v.bind(target) : v;
        }
      }
    },
  });
}
