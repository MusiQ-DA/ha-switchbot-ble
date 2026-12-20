/**
 * Demo keypads: Keypad, Keypad Vision (firmware 2.8) and Keypad Vision Pro
 * (firmware 3.2), their entities and a keypad simulator answering
 * keypad/subscribe and keypad/op like panel/keypads.py: credentials, NFC and
 * biometric enrolment, the recognition schedule and the history.
 */

import { WS } from "../api";
import type { Credential, HistoryRecord, KeypadPayload, SchedulePeriod } from "../types";
import { DAY, FEATURES, delay, demoDevice, entity, historyEvent, iso, now, setEntity, type DemoFamily } from "./demo-core";
import { demoKeypadUnlock, lockEvent } from "./demo-locks";

const DEVICES = [
  demoDevice({
    entry_id: "demo_keypad", device_id: "demo-keypad", name: "Keypad (demo)",
    address: "DE:MO:00:00:00:03", available: true, kind: "keypad", features: { ...FEATURES, keypad: true },
  }, "keypad", ["WoKeypad", "Keypad"]),
  demoDevice({
    entry_id: "demo_keypad_vision", device_id: "demo-keypad-vision", name: "Keypad Vision (demo)",
    address: "DE:MO:00:00:00:13", available: true, kind: "keypad", features: { ...FEATURES, keypad: true, recognition_schedule: true, biometrics: true },
  }, "keypad_vision", ["Keypad Vision", "Keypad Vision"]),
  demoDevice({
    entry_id: "demo_keypad_vision_pro", device_id: "demo-keypad-vision-pro", name: "Keypad Vision Pro (demo)",
    address: "DE:MO:00:00:00:14", available: true, kind: "keypad", features: { ...FEATURES, keypad: true, recognition_schedule: true, biometrics: true },
  }, "keypad_vision_pro", ["Keypad Vision Pro", "Keypad Vision Pro"]),
];

function setup() {
  entity("sensor.keypad_demo_battery", "demo-keypad", ["Battery", "Bateria"], "76", { device_class: "battery", unit_of_measurement: "%" });
  historyEvent("event.keypad_demo_keypad_history", "demo-keypad", now, { event_type: "unlocked", event_types: ["unlocked", "locked"] }, "keypad_history");
  entity("switch.keypad_demo_keypad_enabled", "demo-keypad", ["Keypad enabled", "Klawiatura włączona"], "on", {}, "config");
  entity("switch.keypad_demo_tamper_alarm_enabled", "demo-keypad", ["Tamper alarm", "Alarm sabotażu"], "on", {}, "config");
  entity("switch.keypad_demo_sound_enabled", "demo-keypad", ["Sound", "Dźwięk"], "on", {}, "config");
  entity("select.keypad_demo_backlight_mode", "demo-keypad", ["Backlight", "Podświetlenie"], "auto",
    { options: ["off", "auto", "on"] }, "config", { off: ["Off", "Wyłączone"], auto: ["Auto", "Automatyczne"], on: ["On", "Włączone"] });
  entity("select.keypad_demo_lock_button_mode", "demo-keypad", ["Lock button", "Przycisk zamykania"], "timed",
    { options: ["off", "always", "timed"] }, "config", { off: ["Off", "Wyłączony"], always: ["Always", "Zawsze"], timed: ["Timed", "Czasowo"] });
  entity("number.keypad_demo_lock_button_time", "demo-keypad", ["Lock button time", "Czas przycisku zamykania"], "30",
    { min: 1, max: 600, step: 1, mode: "box", unit_of_measurement: "s" }, "config");
  entity("button.keypad_demo_sync_time", "demo-keypad", ["Set clock", "Ustaw zegar"], now, {}, "config");
  const VISION_HISTORY_TYPES = ["unlocked", "unlock_failed", "verification_failed", "expired_credential", "locked",
    "lock_failed", "low_battery", "locked_out", "tamper", "doorbell", "doorbell_scene", "unknown"];
  const LEVELS: Record<string, [string, string]> = { mute: ["Mute", "Wyciszona"], low: ["Low", "Niska"], medium: ["Medium", "Średnia"], high: ["High", "Wysoka"] };
  entity("sensor.keypad_vision_demo_battery", "demo-keypad-vision", ["Battery", "Bateria"], "64", { device_class: "battery", unit_of_measurement: "%" });
  // the doorbell event sorts before the history event: the History tab must not pick it
  entity("event.keypad_vision_demo_doorbell", "demo-keypad-vision", ["Doorbell", "Dzwonek"], "unknown", { device_class: "doorbell", event_types: ["ring"] });
  historyEvent("event.keypad_vision_demo_keypad_history", "demo-keypad-vision", now, { event_type: "unlocked", event_types: VISION_HISTORY_TYPES }, "keypad_history");
  entity("binary_sensor.keypad_vision_demo_lockout", "demo-keypad-vision", ["Lockout", "Blokada"], "off", { device_class: "problem" });
  entity("binary_sensor.keypad_vision_demo_high_temperature", "demo-keypad-vision", ["High temperature", "Wysoka temperatura"], "off", { device_class: "heat" }, "diagnostic");
  entity("select.keypad_vision_demo_voice_volume", "demo-keypad-vision", ["Voice volume", "Głośność głosu"], "medium",
    { options: ["mute", "low", "medium", "high"] }, "config", LEVELS);
  entity("select.keypad_vision_demo_signal_tone_volume", "demo-keypad-vision", ["Signal tone volume", "Głośność sygnałów"], "low",
    { options: ["mute", "low", "medium", "high"] }, "config", LEVELS);
  entity("select.keypad_vision_demo_detection_sensitivity", "demo-keypad-vision", ["Recognition sensitivity", "Czułość rozpoznawania"], "medium",
    { options: ["low", "medium", "high"] }, "config", { low: LEVELS.low, medium: LEVELS.medium, high: LEVELS.high });
  entity("select.keypad_vision_demo_detection_trigger", "demo-keypad-vision", ["Recognition trigger", "Wyzwalanie rozpoznawania"], "auto",
    { options: ["auto", "manual", "schedule"] }, "config", { auto: ["Automatic", "Automatyczne"], manual: ["Manual", "Ręczne"], schedule: ["Custom", "Własne"] });
  entity("select.keypad_vision_demo_voice_language", "demo-keypad-vision", ["Voice language", "Język komunikatów"], "english",
    { options: ["english", "japanese", "german", "italian", "chinese"] }, "config",
    { english: ["English", "Angielski"], japanese: ["Japanese", "Japoński"], german: ["German", "Niemiecki"], italian: ["Italian", "Włoski"], chinese: ["Chinese", "Chiński"] });
  entity("switch.keypad_vision_demo_keypad_enabled", "demo-keypad-vision", ["Keypad enabled", "Klawiatura włączona"], "on", {}, "config");
  entity("switch.keypad_vision_demo_tamper_alarm_enabled", "demo-keypad-vision", ["Tamper alarm", "Alarm sabotażu"], "on", {}, "config");
  entity("switch.keypad_vision_demo_quick_unlock", "demo-keypad-vision", ["Quick unlock", "Szybkie odblokowanie"], "off", {}, "config");
  entity("sensor.keypad_vision_demo_face_module_version", "demo-keypad-vision", ["Face module version", "Wersja modułu rozpoznawania twarzy"], "120305", {}, "diagnostic");
  entity("button.keypad_vision_demo_sync_time", "demo-keypad-vision", ["Set clock", "Ustaw zegar"], now, {}, "config");
  // Keypad Vision Pro: palm vein reader and radar; the same settings as the Vision
  entity("sensor.keypad_vision_pro_demo_battery", "demo-keypad-vision-pro", ["Battery", "Bateria"], "88", { device_class: "battery", unit_of_measurement: "%" });
  historyEvent("event.keypad_vision_pro_demo_keypad_history", "demo-keypad-vision-pro", now, { event_type: "unlocked", event_types: VISION_HISTORY_TYPES }, "keypad_history");
  entity("binary_sensor.keypad_vision_pro_demo_lockout", "demo-keypad-vision-pro", ["Lockout", "Blokada"], "off", { device_class: "problem" });
  entity("binary_sensor.keypad_vision_pro_demo_high_temperature", "demo-keypad-vision-pro", ["High temperature", "Wysoka temperatura"], "off", { device_class: "heat" }, "diagnostic");
  entity("select.keypad_vision_pro_demo_voice_volume", "demo-keypad-vision-pro", ["Voice volume", "Głośność głosu"], "high",
    { options: ["mute", "low", "medium", "high"] }, "config", LEVELS);
  entity("select.keypad_vision_pro_demo_signal_tone_volume", "demo-keypad-vision-pro", ["Signal tone volume", "Głośność sygnałów"], "medium",
    { options: ["mute", "low", "medium", "high"] }, "config", LEVELS);
  entity("select.keypad_vision_pro_demo_detection_sensitivity", "demo-keypad-vision-pro", ["Recognition sensitivity", "Czułość rozpoznawania"], "high",
    { options: ["low", "medium", "high"] }, "config", { low: LEVELS.low, medium: LEVELS.medium, high: LEVELS.high });
  entity("select.keypad_vision_pro_demo_detection_trigger", "demo-keypad-vision-pro", ["Recognition trigger", "Wyzwalanie rozpoznawania"], "schedule",
    { options: ["auto", "manual", "schedule"] }, "config", { auto: ["Automatic", "Automatyczne"], manual: ["Manual", "Ręczne"], schedule: ["Custom", "Własne"] });
  entity("select.keypad_vision_pro_demo_deactivation_interval", "demo-keypad-vision-pro", ["Deactivation interval", "Czas wyłączenia"], "15",
    { options: ["0", "5", "15", "30", "60"] }, "config", { "0": ["0 s", "0 s"], "5": ["5 s", "5 s"], "15": ["15 s", "15 s"], "30": ["30 s", "30 s"], "60": ["60 s", "60 s"] });
  entity("select.keypad_vision_pro_demo_voice_language", "demo-keypad-vision-pro", ["Voice language", "Język komunikatów"], "german",
    { options: ["english", "japanese", "german", "italian", "chinese"] }, "config",
    { english: ["English", "Angielski"], japanese: ["Japanese", "Japoński"], german: ["German", "Niemiecki"], italian: ["Italian", "Włoski"], chinese: ["Chinese", "Chiński"] });
  entity("switch.keypad_vision_pro_demo_keypad_enabled", "demo-keypad-vision-pro", ["Keypad enabled", "Klawiatura włączona"], "on", {}, "config");
  entity("switch.keypad_vision_pro_demo_tamper_alarm_enabled", "demo-keypad-vision-pro", ["Tamper alarm", "Alarm sabotażu"], "on", {}, "config");
  entity("switch.keypad_vision_pro_demo_quick_unlock", "demo-keypad-vision-pro", ["Quick unlock", "Szybkie odblokowanie"], "on", {}, "config");
  entity("sensor.keypad_vision_pro_demo_face_module_version", "demo-keypad-vision-pro", ["Face module version", "Wersja modułu rozpoznawania twarzy"], "130102", {}, "diagnostic");
  entity("sensor.keypad_vision_pro_demo_radar_version", "demo-keypad-vision-pro", ["Radar module version", "Wersja modułu radaru"], "267", {}, "diagnostic");
  entity("button.keypad_vision_pro_demo_sync_time", "demo-keypad-vision-pro", ["Set clock", "Ustaw zegar"], now, {}, "config");
}

/* ---------------- simulated keypad */

const NO_END = "2100-01-01T00:00:00+00:00";
type KeypadCb = (msg: { keypads: KeypadPayload[]; full?: boolean }) => void;

const kp = {
  data: {
    entry_id: "demo_keypad", name: "Keypad (demo)", model: "WoKeypad", type: "keypad", available: true,
    credentials_manager: "ha" as "ha" | "app" | null,
    passcode_types: ["permanent", "time_limited", "one_time", "emergency", "periodic"],
    state: {
      battery: 76, firmware: 1.2, lockout: false, passcode_locked_out: false, nfc_locked_out: false,
      tamper_alarm: false, duress_alarm: false, keypad_enabled: true, tamper_alarm_enabled: true,
      sound_enabled: true, backlight_mode: "auto", backlight_level: 1, lock_button_mode: "timed",
      lock_button_time: 30, passcodes_count: 2, nfc_cards_count: 1,
    },
    passcodes: {
      3: { name: "Family", type: "permanent", start: iso(Date.now() - 90 * DAY), end: NO_END },
      5: { name: "Cleaner", type: "periodic", weekdays: [1, 4], begin_minute: 540, end_minute: 720 },
    } as Record<string, Credential>,
    cards: { 1: { name: "Key fob", type: "permanent", start: iso(Date.now() - 30 * DAY), end: NO_END } } as Record<string, Credential>,
  } as KeypadPayload,
  log: [
    { time: iso(Date.now() - 2 * 3600e3), type: "unlocked", source: "passcode", credential_id: 3, credential_name: "Family" },
    { time: iso(Date.now() - 5 * 3600e3), type: "verification_failed", source: "passcode", credential_id: null, unknown_credential: true },
    { time: iso(Date.now() - 9 * 3600e3), type: "unlocked", source: "nfc", credential_id: 1, credential_name: "Key fob" },
    { time: iso(Date.now() - 20 * 3600e3), type: "locked", source: "lock_button" },
  ] as HistoryRecord[],
  historyId: "event.keypad_demo_keypad_history",
  /** entity id prefix of the demo device ("select.<prefix>_detection_trigger") */
  prefix: "keypad_demo",
  subs: new Set<KeypadCb>(),
  nextIndex: 6,
  nfc: null as null | { polls: number; tapped?: boolean },
  bio: null as null | { kind: string; polls: number },
  push() {
    for (const cb of this.subs) cb({ keypads: [structuredClone(this.data)] });
  },
  record(type: string, source: string, extra: Partial<HistoryRecord> = {}) {
    const row = { time: iso(Date.now()), type, source, ...extra };
    this.log.unshift(row);
    setEntity(this.historyId, row.time, { event_type: type, ...row });
  },
  credential(d: Record<string, any>): Credential {
    return {
      name: d.name || "",
      type: d.type,
      start: d.start ? iso(new Date(d.start).getTime()) : iso(Date.now()),
      end: d.end ? iso(new Date(d.end).getTime()) : NO_END,
    };
  },
  op(op: string, d: Record<string, any>): unknown {
    const s = this.data.state;
    switch (op) {
      case "refresh":
        return { passcodes: s.passcodes_count, nfc_cards: s.nfc_cards_count };
      case "action":
        if (d.action === "cancel_passcode_lockout") s.passcode_locked_out = false;
        if (d.action === "cancel_nfc_lockout") s.nfc_locked_out = false;
        if (d.action === "clear_tamper_alarm") s.tamper_alarm = false;
        if (d.action === "cancel_duress_alarm") s.duress_alarm = false;
        s.lockout = !!(s.passcode_locked_out || s.nfc_locked_out);
        return null;
      case "add_passcode": {
        if (!/^\d{6,12}$/.test(String(d.code))) throw new Error("ValueError: passcode must be 6-12 digits");
        if (["time_limited", "one_time"].includes(d.type) && !d.end) throw new Error("ValueError: this passcode type needs an end time");
        if (d.type === "periodic" && !(d.weekdays || []).length) throw new Error("ValueError: select at least one weekday");
        const index = this.nextIndex++;
        this.data.passcodes[index] = {
          ...this.credential(d),
          ...(d.type === "periodic" ? { weekdays: d.weekdays, begin_minute: d.begin_minute, end_minute: d.end_minute } : {}),
        };
        s.passcodes_count = (s.passcodes_count ?? 0) + 1;
        return { index };
      }
      case "delete_passcode":
        delete this.data.passcodes[d.index];
        s.passcodes_count = Math.max(0, (s.passcodes_count ?? 1) - 1);
        return null;
      case "set_manager":
        this.data.credentials_manager = d.manager;
        return null;
      case "rename": {
        const list = this.data[d.kind as "passcodes" | "cards"];
        (list[d.index] ??= { name: "", type: "unknown" }).name = d.name;
        return null;
      }
      case "nfc_start":
        this.nfc = { polls: 0 };
        return { index: Math.max(1, ...Object.keys(this.data.cards).map(Number)) + 1 };
      case "nfc_status":
        // the card "arrives" after ~3 s, or right after the demo button is used
        if (this.nfc) this.nfc.polls++;
        return { status: !this.nfc ? "idle" : this.nfc.tapped || this.nfc.polls >= 4 ? "success" : "idle" };
      case "nfc_finish":
        this.data.cards[d.index] = this.credential(d);
        s.nfc_cards_count = (s.nfc_cards_count ?? 0) + 1;
        this.nfc = null;
        return { index: d.index };
      case "bio_start": {
        const items = this.data.biometrics![d.kind].items;
        this.bio = { kind: d.kind, polls: 0 };
        return { index: Math.max(-1, ...Object.keys(items).map(Number)) + 1 };
      }
      case "bio_status": {
        // the demo user presents the finger / face: a few polls, then success
        const b = this.bio!;
        b.polls++;
        if (b.kind === "fingerprint") return { status: b.polls > 4 ? "success" : "idle", step: Math.min(b.polls, 4), step_error: b.polls === 2 };
        const hints = b.kind === "palm_vein" ? [null, "palm_back", "dry_palm", null] : [null, "closer", "turn_left", null];
        return { status: b.polls > 3 ? "success" : "idle", hint: hints[b.polls] ?? null };
      }
      case "bio_finish":
        this.data.biometrics![d.kind].items[d.index] = this.credential(d);
        this.bio = null;
        return { index: d.index };
      case "bio_cancel":
        this.bio = null;
        return null;
      case "bio_delete":
        delete this.data.biometrics![d.kind].items[d.index];
        return null;
      case "passcode_scan":
      case "nfc_scan": {
        // the demo keypad also holds a passcode #4 added in the SwitchBot app
        const list = this.data[op === "nfc_scan" ? "cards" : "passcodes"];
        if (op === "passcode_scan") list[4] ??= { name: "", type: "unknown" };
        return { found: Object.keys(list).map(Number), count: Object.keys(list).length };
      }
      case "schedule_read":
        // what the demo keypad holds: weekday mornings and a disabled weekend period
        this.data.schedule ??= [
          { enabled: true, days: [0, 1, 2, 3, 4], start: 6 * 60 + 30, end: 9 * 60 },
          { enabled: false, days: [5, 6], start: 22 * 60, end: 2 * 60 },
        ];
        return null;
      case "schedule_write": {
        const periods = d.periods as SchedulePeriod[];
        if (s.detection_trigger === "schedule" && !d.use && !periods.some((p) => p.enabled))
          throw new Error("demo: the custom trigger needs an enabled period");
        this.data.schedule = structuredClone(periods);
        if (d.use) {
          if (!periods.some((p) => p.enabled)) throw new Error("demo: add an enabled schedule period first");
          s.detection_trigger = "schedule";
          setEntity(`select.${this.prefix}_detection_trigger`, "schedule");
        }
        return null;
      }
      case "nfc_delete":
        delete this.data.cards[d.index];
        s.nfc_cards_count = Math.max(0, (s.nfc_cards_count ?? 1) - 1);
        return null;
      default:
        throw new Error(`demo: unknown op ${op}`);
    }
  },
};

/** Keypad Vision on firmware 2.8: no periodic passcodes before firmware 2.9. */
const kpv: typeof kp = {
  ...kp,
  data: {
    entry_id: "demo_keypad_vision", name: "Keypad Vision (demo)", model: "Keypad Vision", type: "keypad_vision",
    available: true, passcode_types: ["permanent", "time_limited", "one_time", "emergency"],
    credentials_manager: null,  // not chosen yet: the tabs ask first
    schedule_supported: true, schedule: null,
    biometrics: {
      fingerprint: {
        types: ["permanent", "time_limited", "emergency"],
        items: { 1: { name: "Anna, right thumb", type: "permanent", start: iso(Date.now() - 30 * DAY), end: NO_END } } as Record<string, Credential>,
      },
      face: {
        types: ["permanent", "time_limited"],
        items: { 0: { name: "Marta", type: "time_limited", start: iso(Date.now() - DAY), end: iso(Date.now() + 20 * DAY) } } as Record<string, Credential>,
      },
    },
    state: {
      battery: 64, battery_charging: true, firmware: 2.8, lockout: false, passcode_locked_out: false,
      nfc_locked_out: false, fingerprint_locked_out: false, tamper_alarm: false, duress_alarm: false,
      keypad_enabled: true, tamper_alarm_enabled: true, lock_button_mode: "always", lock_button_time: 0,
      passcodes_count: 1, nfc_cards_count: 1, supports_fingerprint: true, high_temperature: false,
      frequent_wakeups: true, detection_trigger: "auto",
    },
    passcodes: { 1: { name: "Guests", type: "time_limited", start: iso(Date.now() - 2 * DAY), end: iso(Date.now() + 5 * DAY) } } as Record<string, Credential>,
    cards: { 2: { name: "Badge", type: "permanent", start: iso(Date.now() - 60 * DAY), end: NO_END } } as Record<string, Credential>,
  } as KeypadPayload,
  log: [
    { time: iso(Date.now() - 1 * 3600e3), type: "unlocked", source: "face", credential_id: 1 },
    { time: iso(Date.now() - 3 * 3600e3), type: "doorbell", source: "doorbell" },
    { time: iso(Date.now() - 4 * 3600e3), type: "verification_failed", source: "fingerprint", credential_id: null, unknown_credential: true },
    { time: iso(Date.now() - 6 * 3600e3), type: "unlocked", source: "fingerprint", credential_id: 3 },
    { time: iso(Date.now() - 8 * 3600e3), type: "unlocked", source: "nfc", credential_id: 2, credential_name: "Badge" },
    { time: iso(Date.now() - 12 * 3600e3), type: "expired_credential", source: "passcode", credential_id: 4 },
    { time: iso(Date.now() - 22 * 3600e3), type: "locked", source: "lock_button" },
  ] as HistoryRecord[],
  historyId: "event.keypad_vision_demo_keypad_history",
  prefix: "keypad_vision_demo",
  nextIndex: 5,
  nfc: null,
};
/** Keypad Vision Pro on firmware 3.2: periodic codes, palm veins, the schedule in use. */
const kpvp: typeof kp = {
  ...kp,
  data: {
    entry_id: "demo_keypad_vision_pro", name: "Keypad Vision Pro (demo)", model: "Keypad Vision Pro", type: "keypad_vision_pro",
    available: true, passcode_types: ["permanent", "time_limited", "one_time", "emergency", "periodic"],
    credentials_manager: "ha",
    schedule_supported: true,
    schedule: [
      { enabled: true, days: [0, 1, 2, 3, 4, 5, 6], start: 7 * 60, end: 23 * 60 },
    ],
    biometrics: {
      fingerprint: {
        types: ["permanent", "time_limited", "emergency"],
        items: { 0: { name: "Tomek, index", type: "permanent", start: iso(Date.now() - 90 * DAY), end: NO_END } } as Record<string, Credential>,
      },
      face: {
        types: ["permanent", "time_limited"],
        items: {} as Record<string, Credential>,
      },
      palm_vein: {
        types: ["permanent", "time_limited"],
        items: {
          0: { name: "Tomek", type: "permanent", start: iso(Date.now() - 90 * DAY), end: NO_END },
          1: { name: "Ola", type: "permanent", start: iso(Date.now() - 40 * DAY), end: NO_END },
        } as Record<string, Credential>,
      },
    },
    state: {
      battery: 88, battery_charging: false, firmware: 3.2, lockout: false, passcode_locked_out: false,
      nfc_locked_out: false, fingerprint_locked_out: false, tamper_alarm: false, duress_alarm: false,
      keypad_enabled: true, tamper_alarm_enabled: true, lock_button_mode: "timed", lock_button_time: 30,
      passcodes_count: 2, nfc_cards_count: 0, supports_fingerprint: true, high_temperature: false,
      frequent_wakeups: false, detection_trigger: "schedule",
    },
    passcodes: {
      1: { name: "Cleaner", type: "periodic", start: iso(Date.now() - 10 * DAY), end: NO_END, weekdays: [1, 3], begin_minute: 9 * 60, end_minute: 13 * 60 },
      2: { name: "Family", type: "permanent", start: iso(Date.now() - 90 * DAY), end: NO_END },
    } as Record<string, Credential>,
    cards: {} as Record<string, Credential>,
  } as KeypadPayload,
  log: [
    { time: iso(Date.now() - 0.5 * 3600e3), type: "unlocked", source: "palm_vein", credential_id: 1 },
    { time: iso(Date.now() - 2 * 3600e3), type: "unlocked", source: "palm_vein", credential_id: 0 },
    { time: iso(Date.now() - 5 * 3600e3), type: "verification_failed", source: "palm_vein", credential_id: null, unknown_credential: true },
    { time: iso(Date.now() - 7 * 3600e3), type: "unlocked", source: "passcode", credential_id: 1 },
    { time: iso(Date.now() - 9 * 3600e3), type: "unlocked", source: "fingerprint", credential_id: 0 },
    { time: iso(Date.now() - 20 * 3600e3), type: "locked", source: "lock_button" },
  ] as HistoryRecord[],
  historyId: "event.keypad_vision_pro_demo_keypad_history",
  prefix: "keypad_vision_pro_demo",
  nextIndex: 3,
  nfc: null,
  bio: null,
};
const KEYPADS: Record<string, typeof kp> = { demo_keypad: kp, demo_keypad_vision: kpv, demo_keypad_vision_pro: kpvp };

/* ---------------- demo bar buttons */

export type DemoEvent = "code" | "card" | "wrong" | "tamper";

export const DEMO_EVENTS: Record<DemoEvent, () => void> = {
  code: () => {
    const [idx, item] = Object.entries(kp.data.passcodes)[0] || [];
    kp.record("unlocked", "passcode", { credential_id: idx ? Number(idx) : null, credential_name: item?.name });
    demoKeypadUnlock();
    lockEvent("unlocked", { source: "keypad", credential: "passcode", credential_id: idx ? Number(idx) : undefined });
    kp.push();
  },
  card: () => {
    if (kp.nfc) {
      kp.nfc.tapped = true;
      return;
    }
    const [idx, item] = Object.entries(kp.data.cards)[0] || [];
    kp.record("unlocked", "nfc", { credential_id: idx ? Number(idx) : null, credential_name: item?.name });
    kp.push();
  },
  wrong: () => {
    for (let i = 0; i < 3; i++) kp.record("verification_failed", "passcode", { credential_id: null, unknown_credential: true });
    kp.record("locked_out", "alarm");
    Object.assign(kp.data.state, { lockout: true, passcode_locked_out: true });
    kp.push();
  },
  tamper: () => {
    kp.record("tamper", "alarm");
    kp.data.state.tamper_alarm = true;
    kp.push();
  },
};

export const keypadsFamily: DemoFamily = {
  devices: DEVICES,
  setup,
  ws: {
    [`${WS}/keypad/op`]: async (msg) => {
      await delay(msg.op === "nfc_status" || msg.op === "rename" ? 50 : 450);
      const sim = KEYPADS[msg.entry_id] ?? kp;
      const result = sim.op(msg.op, msg.data || {});
      setTimeout(() => sim.push(), 0);
      return { result, keypad: structuredClone(sim.data) };
    },
  },
  subscribe: {
    [`${WS}/keypad/subscribe`]: (_msg, cb) => {
      kp.subs.add(cb);
      setTimeout(() => cb({ keypads: Object.values(KEYPADS).map((k) => structuredClone(k.data)), full: true }), 10);
      return () => {
        kp.subs.delete(cb);
      };
    },
  },
  history: (entityId) => Object.values(KEYPADS).find((k) => k.historyId === entityId)?.log,
};
