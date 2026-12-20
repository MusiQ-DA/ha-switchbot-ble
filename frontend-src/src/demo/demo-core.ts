/**
 * What every demo family module shares: the entity store, the helpers to fill
 * it and the shape of a family. demo-hass.ts holds only the generic parts (the
 * hass wrapper, plain entity services) and asks the families for the rest, so a
 * device change stays inside its family's module.
 */

import type { SwitchbotDevice } from "../types";

export type Text = string | [en: string, pl: string];
export type Category = "config" | "diagnostic" | null;

export const DAY = 86400000;
export const iso = (ms: number) => new Date(ms).toISOString();
/** load time of the demo, the "last changed" of every demo entity */
export const now = iso(Date.now());
export const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

export const BATTERY = { device_class: "battery", unit_of_measurement: "%" };
export const PROBLEM = { device_class: "problem" };

/** Panel features of a demo device without any extra view. */
export const FEATURES = {
  correction: false,
  device_calibration: false,
  lock_calibration: false,
  half_lock: false,
  auto_calibration: true,
  keypad: false,
};

/** A demo device of catalog ``type``, with the library model value and product name the backend sends. */
export const demoDevice = (
  d: Omit<SwitchbotDevice, "type" | "model" | "model_name">,
  type: string,
  [model, modelName]: [model: string, name: string],
): SwitchbotDevice => ({ ...d, type, model, model_name: modelName });

export interface DemoEntity {
  device: string;
  name: Text;
  category: Category;
  state: string;
  attributes: Record<string, any>;
  labels?: Record<string, Text>;
  key?: string; // translation key in the entity registry
}

/** One row of a lock or keypad history, as the event entity records it. */
export interface DemoHistoryRow {
  time: string;
  type: string;
}

export const ENTITIES: Record<string, DemoEntity> = {};
const listeners = new Set<() => void>();

/** Called whenever demo entity states change (the panel then re-renders). */
export function onDemoChange(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

export function entity(id: string, device: string, name: Text, state: string, attributes: Record<string, any> = {},
  category: Category = null, labels?: Record<string, Text>): void {
  ENTITIES[id] = { device, name, category, state, attributes, labels };
}

/** The history event of a lock or keypad, found by its translation key like the real one. */
export function historyEvent(id: string, device: string, state: string, attributes: Record<string, any>, key: string): void {
  entity(id, device, ["History", "Historia"], state, attributes);
  ENTITIES[id].key = key;
}

export function setEntity(id: string, state: string, attributes: Record<string, any> = {}): void {
  const e = ENTITIES[id];
  if (!e) return;
  e.state = state;
  Object.assign(e.attributes, attributes);
  listeners.forEach((cb) => cb());
}

export const getEntity = (id: string): DemoEntity | undefined => ENTITIES[id];

/** What a family module may use of the store (the older modules get it handed in). */
export interface DemoApi {
  entity: typeof entity;
  setEntity: typeof setEntity;
  getEntity: typeof getEntity;
}

export const demoApi: DemoApi = { entity, setEntity, getEntity };

type Msg = Record<string, any>;

/** One device family of the demo: its devices, entities and simulated backend. */
export interface DemoFamily {
  devices: SwitchbotDevice[];
  /** Creates the family's entities and simulators. */
  setup?(api: DemoApi): void;
  /** A service call on an entity; true when the family handled it. */
  service?(domain: string, service: string, data: Msg): boolean;
  /** Websocket commands by full type; the handler simulates the device's delay itself. */
  ws?: Record<string, (msg: Msg) => unknown>;
  /** Subscriptions by full type; null when the entry is not the family's. */
  subscribe?: Record<string, (msg: Msg, cb: (m: any) => void) => (() => void) | null>;
  /** History rows of an event entity; undefined when it is not the family's. */
  history?(entityId: string): DemoHistoryRow[] | undefined;
  /** Label of an attribute value (light effects); undefined when not the family's. */
  attributeLabel?(entityId: string, attribute: string, value: string): Text | undefined;
}
