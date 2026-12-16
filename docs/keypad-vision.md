# SwitchBot Keypad Vision / Keypad Vision Pro: app protocol

Products: Keypad Vision (face + fingerprint + passcode + NFC) and Keypad Vision Pro (adds palm vein and a radar). Source: the SwitchBot app 10.12 (2026-12-14), plus the hardware tests of the settings read/write on a standard Keypad Vision, firmware V28.48 (2026-12-11). Nothing else in this note has been tried on a real device; the Vision Pro has never been tested. **(?)** marks unconfirmed items.

The Vision family speaks the Keypad / Keypad Touch protocol (`docs/keypad.md`): the same encryption, basic info, history, passcode and NFC frames. This note lists only what is different or extra, and refers to `docs/keypad.md` for the rest.

**Our code:**
- Library: `sbble/devices/keypads/` (`keypad_vision_base.py`, `keypad_vision.py`, `keypad_vision_pro.py`; shared with the Keypad: `keypad_base.py`, `keypad_history.py`).
- Library: `KeypadVisionBase` extends `KeypadBase` (`keypad_base.py`): basic info, clock, alarms, credential counts, passcodes, NFC cards and the history are the Keypad's; the Vision base adds the advertisement extras and registers 08..0D.
- Integration: `catalog/keypad.py` (the shared keypad entities and history event, Vision settings), the panel's keypad view (`panel/keypad.py`).

## Summary: our code against the app

**Bugs** (all fixed, see section 5)
1. **Voice language codes.** The app uses 1 English, 2 Japanese, 4 German, 6 Italian. On a standard Vision with hardware revision 25 (`5702` reply[3]) the table is 1 Chinese, 2 English, 4 German, 6 Italian. We decode only 1 English / 4 German and offer a `french` option that does not exist.
2. **Volume on older firmware.** A standard Vision below firmware 18 has one volume only: read `570F5301 0C` → reply[1], write `570F5201 0C <level>` without a channel byte. We require a 3-byte reply, so on such a device the volume read fails and with it the whole settings refresh (one failing group aborts `read_vision_settings`).
3. **Fingerprint lockout target** (`keypad_base.py`, shared): the app lifts a fingerprint lockout with `570F5201 05 04`, not `03` (the values are bits: 1 passcode, 2 NFC, 4 fingerprint). Not used by any entity today; it would bite as soon as Vision gets the lockout buttons.

**Mismatches**
- **Battery.** The app reads the battery from service data `svc[2] & 0x7F` (as for every keypad); we used `mfr[7] & 0x7F`. Now `svc[2]` as in the app. **(?)** whether both carry the same value.
- **Advertisement fields the app does not read:** `mfr[6]` (sequence), `mfr[8]` bit 7 (low temperature), `mfr[12]` bit 3 and bits 0–2 (doorbell and its counter), `mfr[13]` (PIR / radar level and distance). They come from third-party research (see Attribution) and are unconfirmed by the app. **(?)**
- **Radar on the standard Vision.** The app treats a Keypad Vision with hardware revision 26 or 27 as a "Vision with radar" (one screen also lists 20 **(?)**). We always decode `mfr[13]` bits 0–1 as a PIR level on the standard Vision.
- **Charging.** The app takes "charging" from `5702` reply[14] `(b & 0x06) >> 1` on every model; the 3-bit value `(b & 0x0E) >> 1` is a charge *type*. We used mask `0x0E` as "charging" on the Vision Pro; now `0x06` on both.
- **Basic info.** `5702` has the full Keypad layout on the Vision too (`docs/keypad.md`): [3] hardware revision, [5..7] lock button, [8] keypad disabled, [9] tamper alarm on, [10..12] backlight / level / key sound, [13] penalty, [15] "radar/PIR triggers too often" flag. The old note called [9] and [11] unconfirmed.
- **Recognition trigger "schedule" (3).** It exists in the app ("Custom") on a standard Vision from firmware 15 and on every Vision Pro. Selecting it there also writes a schedule (section 2.3). Done: the panel edits the schedule, the trigger select accepts "Custom" once an enabled period exists.

**Missing** (history, credentials, settings, schedule and biometrics are done: section 5)
- Doorbell button binding: never sent (section 7).
- Daylight saving time rule: not implemented (time base and offset unit unknown).
- A second sample for an existing fingerprint; the face / palm test mode.

## 1. Identity

| Model | Service data | Product id `svc[4..6]` | Pairing |
|---|---|---|---|
| Keypad Vision | `svc[0] & 0x7F == 0` | `11 03 78` (1115000) | `svc[3] & 1` |
| Keypad Vision Pro | `svc[0] & 0x7F == 0` | `11 51 98` (1135000) | `svc[3] & 1` |

Variants the app tells apart (from `5702`: [2] firmware, [3] hardware revision):

| Condition | Effect in the app |
|---|---|
| Vision, hardware 25 | voice language table starts with Chinese |
| Vision, hardware 26 / 27 | "Vision with radar": radar module, radar firmware, no charge-limit notice |
| Vision firmware ≥ 13, Pro | doorbell button settings |
| Vision firmware ≥ 15, Pro | recognition schedule ("Custom" trigger) |
| Vision firmware ≥ 18, Pro | separate voice and signal-tone volume |
| Vision firmware ≥ 24, Pro firmware ≥ 11 | recognition falls back to manual at ≤ 20 % battery (app notice) |
| Vision firmware ≥ 29 (≥ 30 radar Vision), Pro firmware ≥ 30 | periodic passcodes |
| Vision firmware ≥ 30, Pro | new daylight saving command (`570F520A`) |
| Pro firmware ≥ 11 | radar |

Encryption and key: as for the Keypad. The app sends every frame encrypted with the device's own key, fetched from the account like a lock's key, and talks to the keypad directly. When the keypad is not in Bluetooth range the app reads the history from the cloud (uploaded by a hub) instead.

## 2. Commands (plaintext, before encryption)

Every frame of `docs/keypad.md` section 3 applies (time, settings `570F5201 01..06`, passcodes, NFC cards, history). Additions and differences:

### 2.1 History

Identical to the Keypad: `57001401 TTTTTTTT` sets the cursor (Unix seconds), then each `57001403` returns one record, newest first. The app opens the log page with the cursor at "now" and reads up to 20 records; "load more" sets the cursor to the oldest record's time and reads 20 more. It reads the history only on that page; nothing in the advertisement triggers a read. A reply that is all zeros after the status byte, or `FF FF FF` in [8..10], ends the read.

| Byte | Meaning |
|---|---|
| [3..6] | time, Unix seconds BE |
| [7] | record number |
| [8] | source |
| [9] | action |
| [10] | value |

| Source | Meaning | Actions | Value |
|---|---|---|---|
| 1 / 2 / 3 / 6 / 8 | passcode / NFC card / fingerprint / face / palm vein | 0 unlocked, 1 unlock failed, 2 verification failed (unknown credential), 3 expired credential | credential slot; 255 unknown; 10 test passcode |
| 4 | lock button | 0 locked, 1 lock failed | |
| 5 | alarm | 0 low battery, 1 locked out (value 1 passcode, 2 NFC, 3 fingerprint), 2 tamper | |
| 7 | doorbell button | 0 rang, 1 ran a scene | |

The app names a credential by looking up (category, slot, time) in the cloud key list; the keypad stores no names.

### 2.2 Settings (`570F5201 <reg> …` write, `570F5301 <reg>` read, reply[0] = 1 on success)

| Reg | Setting | Write payload | Read reply | Notes |
|---|---|---|---|---|
| `01` | lock button | `M [SSSS]` (1 off, 2 always, 3 timed + seconds) | [1] mode | as Keypad; shown for Vision |
| `02` | keypad enabled | 1 enabled / 2 disabled | [1] | as Keypad |
| `03` | tamper alarm | 1 off / 2 on / 3 clear active alarm | [1] | as Keypad |
| `04` | backlight, level, key sound | `MODE LEVEL SOUND` | [1..3] | **hidden** in the app for Vision / Pro **(?)** |
| `05` | lift lockout | 1 passcode / 2 NFC / 4 fingerprint | | |
| `06` | cancel duress alarm | `01` | | |
| `07` | quick unlock | 1 on / 0 off; from Vision fw 26 / Pro fw 15: 0 never, 1 always, 2 auto | [1] | only while bound to a lock; the three types confirmed in the app on a Vision with fw 28 (2026-12-14) |
| `08` | recognition sensitivity | 1 low / 2 medium / 3 high | [1] | the Pro uses the same registers for palm vein recognition **(?)** whether they also cover its face reader |
| `09` | doorbell button binding | see below | | Vision fw ≥ 13, Pro |
| `0A` | recognition trigger | 1 auto / 2 manual / 3 custom (schedule) | [1] | 3 only fw ≥ 15 / Pro |
| `0B` | deactivation interval | seconds: 0, 5, 15, 30, 60 | [1] | |
| `0C` | volume (fw ≥ 18, Pro) | `LEVEL CH` (CH 2 voice, 1 signal tone) | [1] voice, [2] signal tone | level 1 mute … 4 high |
| `0C` | volume (fw < 18) | `LEVEL` | [1] | single volume |
| `0D` | voice language | code | [1] | 1 English (Chinese on hw 25), 2 Japanese (English on hw 25), 4 German, 6 Italian |

Doorbell button (`09`): `570F5201 09 02 FUNC TYPE` binds the button to a function (1 device, 2 scene) and a device type, `570F5201 09 01 01 IDX` clears one bound device, `570F5201 09 01 00 00` clears all. The bound device or scene is kept in the cloud **(?)**; leave this to the app.

### 2.3 Recognition schedule ("Custom" trigger)

Generic schedule frames (shared with other devices). Times are **UTC** on the device; the app converts from local time and shifts the weekdays when the UTC hour crosses midnight.

| Frame | Meaning |
|---|---|
| `57004F01` | number of periods → reply[1] |
| `57004F (n<<4 \| 2)` | read period n: [1] bit 7 enabled **(?)**, [2] bit 7 one-time, bits 6..0 Monday..Sunday, [3] hour, [4] minute, [5..6] duration in minutes BE |
| `57004E01 N` | set the number of periods (0 deletes all) |
| `57004E (n<<4 \| 2) EN DAYS HH MM DDDD` | write period n: EN 1/0, DAYS as above (`0x80` = once), UTC start, duration |

Enabled is written as 0/1 but read from bit 7 **(?)**. Weekday bit 6 is Monday, bit 0 Sunday; period n is read and written with index byte `n<<4 | 2`, n from 0. The app refuses "Custom" without at least one enabled period, writes the periods first and then `570F5201 0A 03`. It remembers the last non-custom choice in the cloud. For both Vision models it converts local times with the phone's standard-time offset (its January 1st offset), not the current one; a new period defaults to 08:00–22:00.

### 2.4 Credentials

Passcodes and NFC cards: `docs/keypad.md`. Extras:

| Frame | Meaning |
|---|---|
| `570F520308 TYPE 02` | start NFC enrollment, overwriting an existing card ("force") |
| `570F530302 IDX` / `570F520302 …` | read / copy NFC card data (copy a card from another device) |
| `570F520401 TYPE 02 E` | start fingerprint enrollment; TYPE 0 permanent, 1 time-limited, 2 duress; E 1 adds a second sample to an existing fingerprint (the app keeps the link in the cloud), else 0; reply[1] = slot |
| `570F520402 IDX START END` | fingerprint validity (u32 BE UTC seconds) |
| `570F520403 IDX` / `…05 IDX` / `…06` | delete / confirm / leave enrollment |
| `570F530401 IDX` | fingerprint slot: `01 IDX IDX TYPE` (TYPE 0 permanent, 1 time-limited), followed by START END for a time-limited one; on a Vision fw 28 the same reply comes for an empty slot, see below |
| `570F520501 TYPE 02` | start **face** enrollment; TYPE 0 permanent, 1 time-limited; reply[1] = slot |
| `570F520502 IDX START END` | face validity |
| `570F520503 IDX` / `…05 IDX` / `…06` | delete / confirm (reply[2] == 2: confirmation timed out; the same for fingerprints and palms) / leave enrollment (reply ignored) |
| `570F520507 1/2` | enter / leave face test mode |
| `570F530501 IDX` | face slot: `01 IDX 00` on a Vision fw 28 for every slot, used or empty |
| `570F5206 01..07`, `570F530601 IDX` | the same for **palm vein** (Pro) |
| `570F530106` | enrollment status, polled once per second |

Enrollment status (`570F530106`): [1] passcode, [2] NFC, [3] low nibble fingerprint status (0 in progress, 1 success, 2 failed, 3 already enrolled, 4 timeout), high nibble presses done (four presses; 4 = done); [4] quality of each press, two bits per press (press 0 = bits 0–1 … press 3 = bits 6–7; 3 = not read well, the user lifts and presses again); [5] face / palm status (as the fingerprint's, no "already enrolled" for palms); [6] hint while in progress; [7] test mode result (0 in progress, 1 success, 2 failed, 10 app timeout).

Face hints: 1 no face, 6 / 17 come closer, 7 move away, 10 face covered, 18 / 19 clean the camera, 20 / 21 / 22 / 23 turn right / left / down / up. Palm hints: 41, 44, 45, 48, 49 palm facing the sensor (normal), 42, 43, 47, 53, 54, 60 dry and clean palm, 46 / 52 do not cover the palm, 50 avoid bright light, 51 more light, 56 palm slightly back, 57 slightly closer, 58 a real palm, 61–68 face the sensor or move back.

Flow in the app: start → poll once a second (fingerprint 60 s, face / palm 30 s) → on success the validity (time-limited only) → the cloud entry → confirm. On an error the app leaves enrollment (`…06`); it never deletes the slot over Bluetooth after a failed confirm. Face / palm test mode (`…07 01`, poll [7] up to 8 s, `…07 02`) is an optional check after enrollment. The app asks for a permanent passcode before any biometric **(?)** whether the keypad requires it. App limits: under 100 fingerprints (90 normal, 10 duress), faces and palms each.


Faces, fingerprints and palms are enrolled on the device: the user stands at the keypad while the app polls. The credential list (slots, names, types, validity) lives only in the cloud. The app checks one slot (`570F53xx01 IDX`) only on a credential's detail screen and takes reply[0] == 1 as "exists".

On a Keypad Vision (fw 28, hw 22, tester's log 2026-12-16) that check answers reply[0] = 1 for **every** slot: fingerprint slots that unlock the door (seen in the history) and empty ones give the same `01 IDX IDX 00`; only a time-limited fingerprint adds its validity (a slot whose validity ended at 12:29 logged "expired credential" at 12:30). Faces always answered `01 IDX 00`. So the keypad cannot say which slots are in use, and the integration does not scan biometric slots: the list comes from enrollments in HA or from the import of the app's list (reconfigure).

`570F530100` (not sent by the app to the Vision models) is answered by a Vision: `01 01 01 06 00 00` = 1 passcode, 1 card, 6 fingerprints, no duress; no face count.

### 2.5 Other

| Frame | Meaning |
|---|---|
| `57000501 00000000 TTTTTTTT` | set UTC time (as Keypad) |
| `57000502 HH MM` | time zone (as Keypad) |
| `570F5209 …` / `570F520A …` | daylight saving rule: `01 M D H MIN M D H MIN OFFSET(u16)` (start, end, offset), all zeros = none. `0A` on Vision fw ≥ 30 and Pro, `09` otherwise. Time base and offset unit **(?)** |
| `570F530703` | face module version (reply[1..]) |
| `570F530901` | face module version on a radar Vision (hw 26/27) |
| `570F530803` | radar module version, reply[1..2] BE |

## 3. Read reply layouts

`5702` basic info (same as Keypad): [1] & 0x7F battery, [2] firmware, [3] hardware revision, [4] fingerprint reader, [5] lock button mode, [6..7] its time, [8] 2 = keypad disabled, [9] 2 = tamper alarm on, [10] backlight 1/2/3, [11] level, [12] 2 = key sound on, [13] penalty state, [14] bits 1–2 charge mode (≠ 0 charging), bits 1–3 charge type, [15] > 0: recognition triggers too often (app shows a tip).

Settings replies: section 2.2. All replies start with status `01`; `06` is also a success for some writes.

## 4. Advertisement

| Field | Location | App |
|---|---|---|
| battery | `svc[2] & 0x7F` | yes |
| pairing | `svc[3] & 1` | yes |
| sequence | `mfr[6]` | no **(?)** |
| charging | `mfr[7]` bit 7 | yes |
| battery (copy) | `mfr[7] & 0x7F` | no **(?)** |
| lockout / tamper / duress | `mfr[8]` bits 0 / 1 / 2 | yes |
| high temperature (recognition paused) | `mfr[8]` bit 6 | yes (Vision and Pro) |
| low temperature | `mfr[8]` bit 7 | no **(?)** |
| duress by passcode / NFC / fingerprint | `mfr[9]` bits 0 / 1 / 2 (while duress) | yes |
| passcode / NFC / fingerprint locked out | `mfr[9]` bits 4 / 5 / 6 (while lockout) | yes |
| doorbell, counter | `mfr[12]` bit 3, bits 0–2 | no **(?)** |
| charge type | `(mfr[12] >> 4) & 7` | yes |
| PIR level (Vision) / radar level + distance (Pro) | `mfr[13]` bits 0–1 / 2–3 | no **(?)** |

## 5. What ha_switchbot_ble does

| Feature | Source | Entity | Notes |
|---|---|---|---|
| Keypad protocol | `docs/keypad.md` | shared keypad entities | the classes inherit `KeypadBase`; the panel lists both models as keypads |
| History | `57001401` / `57001403` | `keypad_history` event (same as Keypad) | read when `mfr[6]`, lockout, tamper or duress change **(?)**; face, palm vein, doorbell sources |
| Passcodes, NFC cards | `docs/keypad.md` | panel tabs | periodic codes only from firmware 29 (radar Vision and Pro: 30); `add_password` adds through the same frames |
| Clock | `57000501` / `57000502` | *Set clock* button, first settings read | as Keypad **(?)** on Vision |
| Alarms | `570F5201 05/06/03` | lockout / duress / tamper buttons, panel actions | fingerprint lockout `05 04` from the panel |
| Settings read | `5702`, `570F5301` 07, 08, 0A, 0B, 0C, 0D, module versions | switches / selects / diagnostics | after start-up, every 6 h and with the refresh button; a register that fails keeps its value, the others are read; a refused 07 (no lock bound) or module version read is not an error |
| Lock button, keypad enabled, tamper alarm | `570F5201 01/02/03`, values from `5702` | `lock_button_mode` / `lock_button_time`, `keypad_enabled`, `tamper_alarm_enabled` | as Keypad **(?)** on Vision |
| Quick unlock | `570F5201 07 00/01(/02)` + read-back | `quick_unlock` switch, or the `quick_unlock_type` select (never / always / auto) from Vision fw 26 / Pro fw 15 | only when `570F5301 07` answers (keypad bound to a lock) **(?)** |
| Volume | `570F5201 0C` + read-back | voice / signal-tone selects | fw ≥ 18 per channel; fw < 18 one level (`voice_volume`); tested on Vision V28.48 |
| Recognition | `570F5201 08/0A/0B` + read-back | sensitivity / trigger / interval selects | "Custom" (schedule) only with an enabled period on the keypad (read first if unknown), Vision fw ≥ 15 and Pro |
| Recognition schedule | `57004F` / `57004E` (section 2.3) | panel tab *Schedule* | read when the tab opens; saved as the count, then each period; converted with the standard-time offset of HA's time zone (January 1st), as the app does: no daylight saving shift **(?)**; up to 16 periods (the index is one nibble) **(?)**; the last enabled period cannot be removed while the trigger is "Custom" |
| Voice language | `570F5201 0D` + read-back | select | codes 1/2/4/6; hardware 25: 1 Chinese, 2 English (app: `KeypadFaceVoiceLanguageActivity`, list Chinese / English / German / Italian, no Japanese); the select offers only the unit's own four, so Chinese appears only on hardware 25 (a tester's hw 22 showed "unknown option" for it while all five were offered) **(?)** write |
| Vision Pro settings | same frames | the same selects and switches as the Vision | never tested **(?)**; the 1.1.2 read-only sensors are replaced by selects with the same unique id suffix |
| Biometrics | `570F5204` / `05` / `06` (section 2.4) | panel tab *Biometrics* | fingerprints and faces on both models, palm veins on the Pro; types permanent / time-limited, duress for fingerprints; enrollment wizard with the press count or the keypad's hints; names in HA (store sections `fingerprints`, `faces`, `palm_veins`); no *Check keypad*: the slot check answers "in use" for every slot (section 2.4); credentials added in the app come in with the import from the app (reconfigure) |
| Diagnostics | `5702` [3], [15]; `570F530703` / `570F530901` / `570F530803` | `hardware_revision`, `face_module_version`, `radar_version` (disabled by default), `frequent_wakeups` | radar read on Pro fw ≥ 11 and radar Vision (hw 26/27) **(?)** version encodings |
| Advertisement | section 4 | battery, charging, alarms, motion, doorbell | battery from `svc[2]` as in the app |

Register 04 (backlight, key sound) is hidden in the app for both models and neither read nor shown. Not implemented: daylight saving rule (owner decision 2026-12-14: time base and offset unit unknown); a second sample for an existing fingerprint; the face / palm test mode. Never sent: section 7.

## 6. Notes

On standard Vision V28.48 the contributor confirmed the six app-visible settings through changes in the official app, completed four volume write-and-restore and six recognition write-and-restore transactions, and checked face, fingerprint and passcode access afterwards. One Low→Mute volume write was not applied the first time and worked on retry (one-off). A history read on the same keypad matched the app's Activity list, including face and fingerprint unlocks, a failed fingerprint verification and keypad locking (GitHub issue #10).

Backlight, brightness and key tone (register `04`) are hidden in the app for both Vision models; the read-only entities of 1.1.2 for them are gone.

## 7. Dangerous commands (never send)

- `57000D04` factory reset; `5704` enter firmware update.
- Face and radar module updates: `570F5207 02 …`, `570F5208 02 …`, `570F5307 01/02`, `570F5308 01`.
- Lock pairing and unpairing: `570603`, `570601 …`, `570F2002/2003/2004 …` (needs the cloud link key; can leave the lock without its keypad).
- Doorbell binding (`570F5201 09 …`) and cloud-only registration of a lost keypad.

## 8. Open questions

- Does `mfr[6]` change on every history record (it is our only history trigger on the Keypad too)?
- Is `mfr[7] & 0x7F` the same battery as `svc[2] & 0x7F`?
- Radar Vision (hw 26/27): is `mfr[13]` a radar level there? Is hardware 20 a radar Vision?
- `570F530100` on Vision / Pro: are faces and palms counted, at which bytes?
- Schedule read: enabled at [1] bit 7 or [1] == 1?
- Daylight saving: local or UTC times, offset in minutes or seconds?
- Vision Pro: everything.

### What a Vision owner could verify on hardware

1. With the history read: does `mfr[6]` change after a face unlock, a fingerprint unlock, a wrong fingerprint, an NFC unlock, a keypad lock and a doorbell press? Do the records keep the source codes of section 2.1 (NFC = 2)?
2. `5702` reply: hardware revision [3], [9] and [11..13], [15]; does `svc[2]` equal `mfr[7] & 0x7F`?
3. `570F530100` reply with a known number of passcodes, cards, fingerprints and faces.
4. `570F5301 01`, `02`, `03` replies (lock button, keypad enabled, tamper alarm) against the app.
5. Voice language read after switching the app to each language.
6. With "Custom" recognition in the app: `570F5301 0A` = 3? `57004F01` and `57004F02` replies against the periods shown in the app (and the time zone).

## Attribution

Protocol reference for the settings frames from Aggro600/SwitchBot-Keypad-Manager. The following
upstream MIT notice is retained:

MIT License

Copyright (c) 2026 Aggro600

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
