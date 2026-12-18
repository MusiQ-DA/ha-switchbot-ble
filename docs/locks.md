# SwitchBot locks: app protocol

Products: Lock (first generation), Lock Lite, Lock Pro, Lock Pro (Wi-Fi), Lock Ultra, Lock Ultra Max, Lock Vision, Lock Vision Pro.

Source: the SwitchBot app 10.10 and the devices. Tested on a real Lock Ultra (2026-11-23: status, settings, history, lock / unlock); the half-lock buttons on another user's Lock Ultra (2026-12-01). The other models only on mocks. **(?)** marks items that are not proven.

**Our code:**
- Library: `sbble/devices/locks/` (`lock_base.py`: advertisements, status, lock / unlock, calibration frames; `lock_extended.py`: settings, timers, history of Lock Pro and the Lock 2 family; `lock2.py`: Lock Ultra / Ultra Max; one module per model; `lock_history.py` with `core/history.py`).
- Integration: `catalog/locks.py`, `lock.py`, the panel's calibration wizard (`panel/locks.py`, `frontend-src/src/components/lock/`).

## 1. Identity and transport

Every frame is encrypted with the lock's key (key id + key from the SwitchBot account, `core/crypto.py`). Frames below are plaintext, before encryption.

| Model | Service data code | Status info byte | Advertisement layout | Status layout |
|---|---|---|---|---|
| Lock | `o` / `O` | `01` | first generation (+ door) | first generation |
| Lock Lite | `-` / `0x0D` | `01` | first generation | first generation, no door |
| Lock Pro | `$` / `0x04` | `04` | later | later + packs |
| Lock Pro (Wi-Fi) | product `10 FF 90` | `0A` | later | later |
| Lock Ultra | product `10 A5 B8` | `07` | later + battery status | Lock 2 |
| Lock Ultra Max | product `11 9F B8` | `07` | later + battery status | Lock 2 |
| Lock Vision | product `11 69 08` | `02` | first generation | first generation, no door |
| Lock Vision Pro | product `11 69 09` | `02` | later + battery status **(?)** | first generation **(?)** |

A product number is in service data `[4..6]` behind a `00` / `01` byte.

## 2. Advertisement

Manufacturer data (company 2409, after the 6-byte MAC).

First generation (Lock, Lock Lite, Lock Vision; ≥ 9 bytes): `[6]` sequence; `[7]` bit 7 calibrated, bits 6–4 lock status; `[8]` bit 4 left-unlocked alarm; `[9]` bit 0 night latch (when present). Battery from service data `[2] & 0x7F`. The Lock adds the door state.

Later layout (Lock Pro and newer; ≥ 12 bytes):

| Byte | Bits | Meaning |
|---|---|---|
| `[6]` | | sequence number (a change triggers a status read) |
| `[7]` | 7 | calibrated |
| `[7]` | 6–3 | lock status |
| `[7]` | 2–0 | source of the last action |
| `[8]` | 4 | door open |
| `[8]` | 3 | auto-lock paused |
| `[9]` | 7 | charging |
| `[9]` | 6–0 | battery % |
| `[11]` | 7 / 6 / 5 / 4 / 3 | door left open, left unlocked, low temperature, power alarm, magnet position alarm |
| `[11]` | 2–0 | battery status (Lock 2 family) |

Lock status values: 0 locked, 1 unlocked, 2 locking, 3 unlocking, 4 jammed while locking, 5 jammed while unlocking, 6 latch locked, 7 partially (half) locked.

## 3. Status and commands

| Frame | Meaning |
|---|---|
| `570f4f81 {info}` | status read; the reply has the notification layout |
| `570e01001e000081 {info}` | status notifications on (encrypted notifications start with `0f`) |
| `570e00` | notifications off (after a calibration) |
| `570f4e0101 10 {action}` | lock / unlock, first-generation layout: high nibble = control source (1 = app), low nibble = device (0) |
| `570f4e0101 00 01 {action}` | lock / unlock, later models: device (0), control source (1 = app) |

Action byte: `00` lock, `80` unlock (EU locks with a latch also release it), `A0` unlock and keep the latch, `08` half lock (Lock Ultra). Replies `01` / `06` are success. The control source is what the lock writes into its history; with source 0 a Lock Ultra logged a lock without a source and did not log the unlock at all (2026-12-17).

Status reply (`d` = the payload after the status byte):
- First generation: `d[0]` bit 7 calibrated, bits 6–4 status, bit 2 door open (Lock); `d[1]` bit 5 door left open, bit 4 left unlocked; `d[2]` × 2 knob angle; `d[10]` & 3 latch type (0 not reported, 1 normal, 2 latch), bit 7 motor self-adjusting after a jam.
- Later (Lock Pro, Lock 2): `d[0]` bit 7 calibrated, bits 6–3 status; `d[1]` bit 4 door open, bits 7–6 door status source; `d[2]` bit 7 charging; `d[3]` bit 3 rotation direction; `d[4]` bits 5–0 lock type (0 standard, 1 European euro-cylinder lock, 2 North American deadbolt), bits 7–6 latch state of an EU lock (0 not detected, 1 one-piece lock, 2 night latch); `d[5]` bit 7 door left open, bit 6 left unlocked, bit 3 magnet alarm; `d[6]` × 2 knob angle.
- Lock Pro adds: `d[1]` bits 1–0 power supply mode; `d[5]` bits 5 / 4 / 2 / 1 low temperature, power, left pack, right pack alarm.
- Lock 2 adds: `d[1]` bit 1 on the backup battery; `d[3]` bit 2 night mode active, bit 1 power alarm, bit 0 half lock enabled; `d[5]` bit 5 half-lock calibration done, bit 4 auto calibration done, bits 2–0 battery status.

## 4. Settings (Lock Pro, Lock 2 family)

Read with `570f4f {sub}`, written with `570f4e {sub} …` in the same layout. Lock 2 writes of `0401` end with the motor speed byte (`FF` = keep).

| Sub | Read reply | Write |
|---|---|---|
| `0401` | `[1]` bit 7 LED, bit 6 sound, bit 3 knob button, bit 2 double press, bits 1–0 button action (lock / unlock / toggle); Lock 2: `[3]` bits 1–0 motor speed (fast / normal / quiet), `[5]` bit 6 half lock enabled | `0401 {mask} {bits}` (+ speed byte) |
| `0402` / `0403` | auto-lock / forced auto-lock: `[1]` bit 7 on, bits 5–0 seconds, `[2]` minutes | `{sub}00 {on<<7 \| s} {min}` |
| `0404` | `[1]` bit 7 auto-lock paused | `040400 {80\|00}` |
| `0501` / `0502` | door-left-open / left-unlocked alarm, layout as `0402` | as `0402` |
| `0409` | Lock Pro: left / right pack (bit 7 inserted, bits 6–0 %); Lock 2: `[1]` bit 7 on backup battery, `[2]` backup battery % | — |
| `040f` | Lock 2: drive force (4 bytes: `028A000A` gentle, `03520032` standard from firmware 3.1, `FFFFFFFF` strong, or standard before 3.1) | — |
| `0413` | Lock 2: quick unlock (full unlock / unlatch only) | `0413 {mode}` |
| `0412` | Lock 2: EU button single / double action and relock delay (5–60 s) | `04120011 {single} {double} {delay}` |
| `040c` | Lock 2: half lock on / off | `040c00 {00\|01}` |
| `0700` | Lock 2: night mode: flags, start and end time, auto-lock delay | `0700` + the 7-byte block, read first and written back |
| `041401` / `041402` / `041502` | Lock Ultra Max: beep and voice volume (0–4), voice language (german / english / french / italian), weather announcement (always / scheduled / off) | same sub-command |

## 5. History

Read with a cursor, newest record first: `57001401 {Unix s, 4 B BE}` sets the cursor, `57001405` reads the next older record; a reply whose bytes after the status are all zero ends the log. Record: `[1..4]` Unix seconds, `[5]` sequence within the second (higher = earlier), `[6]` type (1 lock, 2 unlock, 4 alarm, 5 work mode), `[7]` control source (alarm flags for type 4), `[8]` result flags, `[9]` key id of the paired accessory, `[10]` keypad credential type, `[11]` credential slot.

The records carry the lock's own clock. The app sets it (`57000501 {UTC s, 8 B BE}`) whenever it opens the lock, and the integration does the same on every new connection. A Lock Ultra whose clock had not been set for weeks answered the cursor "now" with an empty log; after setting the clock its new records were read again (2026-12-17). The cursor is "now", as the app sends it.

A keypad record (source 15) names the keypad only by `[9]`, the key id the account issued when the keypad was paired with the lock. The account says which keypad that is: `POST homepage/v1/lock/pairedDevices/detail` `{groupID: the home the lock is in, deviceID: lock MAC upper-case without colons}` → a list of `{encryptKeyID: key id in hex, deviceID: keypad MAC, deviceType, deviceNameHistory, keyNameHistory}` (a Lock Ultra with one Keypad Touch, 2026-12-17: one entry, `keyNameHistory` empty). An empty `groupID` is answered with HTTP 500, so the homes come first from `POST groupshare/api/v2/group` `{}`, which answers `resultCode` / `data` instead of `statusCode` / `body`; each entry has a `groupID`. The integration reads the list when a lock is added through the account and with *Reconfigure* on the lock's entry, keeps `{key id: keypad address}` in the entry data and names the credential from that keypad's names in HA (slot `[11]`); without the list it uses the keypad when HA has exactly one. The list does not follow changes by itself: after a keypad is paired with the lock, or moved to another lock, the lock logs a key id the list lacks, and HA raises a repair asking to reconfigure the lock. (?) That `[9]` equals `encryptKeyID` is from the app; not yet seen on a lock record.

## 6. Calibration

Each step is one `570f4e …` frame; the panel's wizard drives them (`calibration_command`). On the Lock 2 family the EU latch question is the steps `has_latch` / `no_latch` (`570f4e0407ffff 01` / `00`).

### Lock (first generation) and Lock Lite

All frames are plaintext, before encryption; each is written and its reply awaited. `dev`
is the device byte: `00` for a single lock and `03` for a Dual Lock group.

#### Frames

| frame | meaning |
|---|---|
| `570f4e0301 dev c0` | enter calibration mode ("start"; `570f4e030100c0` for a single lock) |
| `570f4e0304 dev c0 00` | record the lock position + door closed |
| `570f4e0304 dev c0 c0` | record the unlock position + door open, in one frame (the later locks use separate frames: `…80 80` unlock position, `…40 40` door open) |
| `570f4e0304 00 40 40` (device byte always 00) | record the door open (magnet), lock locked |
| `570f4e0408 02` | lock type = latch (Night Latch); `…01` would be "normal" |
| `570f4e0303 dev 80` | test unlock |
| `570f4e0303 dev 00` | test lock |
| `570f4e0302 dev` | complete the calibration |
| `570f4e0306 dev` | leave: restore the previous calibration |
| `570e01001e000081 01` / `…81 02` | status notifications on (single lock / group) |
| `570e00` | notifications off |
| `570f4f81 01` / `…81 02` | status read; the reply has the same layout as a notification |

`570f4e0304 dev c0 (0x80 if unlocked | 0x40 if door open)`: byte 6 (`c0`) looks like a mask of
which half of byte 7 is valid: `80` = lock position and `40` = door state. Compare the later
locks' "lock position only" `…80 00` and "door closed only" `…40 00` (?).

Notifications on: these screens send `00 1e` (30) in bytes 3–4, while the app's other
lock code sends `00 20` (32). This looks like a duration in seconds (?). Our library sends `1e`.
A failed frame is retried only when notifications are turned **off**.

The "normal" lock type (`570f4e040801`) is never sent by these wizards. Not used by them
either: normal lock / unlock (`570f4e0101 10|13 00|80|a0`), "move until jammed", and the
later locks' separate lock-position, door-closed and unlock-position frames.

#### Status fields the wizards use

App byte `[i]` counts the status byte as index 0. Our parsers get the data without that byte,
as `d`, so app byte `[i]` = our `d[i-1]`. The notification has the same layout as the status
read reply.

| app byte | field | values | our key (`status_classic` = Lock, `status_lite` = Lite) |
|---|---|---|---|
| `[1]` bit 7 | calibrated | | `calibration` ✓ both |
| `[1]` bits 6–4 | lock status | 0 locked, 1 unlocked, 2 locking, 3 unlocking, 4 jammed while locking, 5 jammed while unlocking, 6 latch locked, 7 partially locked | `status` ✓ both (`LockStatus` 4/5 = `LOCKING_STOP`/`UNLOCKING_STOP`) |
| `[1]` bits 3–2 | door status (2 bits) | not used by the wizards; the app's status parser reads bit 3 as "door state source" (?) | Lock: only bit 2 → `door_open`; Lite: none |
| `[1]` bit 1 | direction | logged only | none |
| `[2]` bit 7 | group (Dual Lock) | | none |
| `[3]` × 2 | knob angle (degrees, 2° steps) | | `knob_angle` = `d[2] * 2` |
| `[11]` & 0x03 (only if the frame has ≥ 12 bytes, not a group) | lock type | 0 = unknown / not reported (older firmware or a short frame), 1 = normal, 2 = latch (Night Latch) | `latch_type` = `d[10] & 3` |
| `[11]` bit 7 | motor self-adjusting after a jam (Lite: "Emergency Power initiated") | | `self_adjusting` = `d[10] & 0x80` |
| battery | not in the notification for a single lock (the app shows a stored value) | | `battery` from the advertisement |

Group layout: `[4]` master battery/charge, `[5]` slave online/calibrated/status, `[7]`×2 slave
angle, `[8]` slave battery/charge; the lock type is always 0.

#### Which wizard, and when

- **Lock**: a calibration screen followed by a test screen. Entry points:
  - after installation, "Calibrate" in the install guide (with the magnet guide first), or the
    video / step guide (without it);
  - Settings → Recalibrate, and the "lock jammed" help page;
  - Settings → Night Latch. This switch exists only for the Lock (not the Lite), not in a
    Japanese locale, and not for a Dual Lock ("Dual Lock does not support setting night
    latch."). It needs firmware 6.4 (BLE version 64); older firmware gets an upgrade prompt.
    Turning the switch on asks whether to recalibrate now; OK opens the wizard in "Night
    Latch" mode. Turning it off asks the same and opens the wizard in "no latch" mode. The
    setting itself is stored in the cloud, and the test screen saves it.
- **Lock Lite**: its own wizard (from the install guide, Settings → Recalibrate, or the jam
  help), then a success screen. The Lock wizard also has Lite texts, but only a doorbell
  helper sends a Lite there, so that path is treated as legacy and not described (?).
- Firmware 6.4 (BLE version 64) also gates Next in the Lock wizard (see below).

#### Lock (gen 1): calibration screen

On connect: wait 300 ms, send **start**. If the reply is not OK, send it once more; if that
fails too, show "Failed to connect to your device" and go on. Then notifications on
(`570e01001e00008101`). Title: "Calibrate Lock".

The magnet guide (installation only) is shown first; otherwise the wizard starts at the
locked step. Next is enabled or disabled per step:

| step | what the user sees | Next sends | gating / waits |
|---|---|---|---|
| magnet guide (installation only) | how to stick the magnet to the door frame (less than 30 mm from the lock, press it for over 60 s); button "Calibrate" | nothing | always enabled |
| locked | "Close your door and lock your device manually. Then tap Next."; link "Reinstall SwitchBot Lock" | remember the current angle, then **lock position + door closed** (`570f4e030400c000`), 500 ms | always enabled (no angle check) |
| unlocked, normal | "Now turn your device thumbturn until your door is fully unlocked, then release the thumbturn slowly." | remember the angle, then **unlock position + door open** (`570f4e030400c0c0`), 500 ms | enabled by the next notification whose angle differs from the remembered one, and, from firmware 6.4 (not when adding a Dual Lock slave), a reported lock type ≠ 0. Latch detection runs here (below) |
| unlocked, Night Latch mode | turn the thumbturn until the door is unlatched, then within 3 s release it where the latch just extends (animated picture) | as normal, but **no frame** (the lock type frame was sent instead) | Next forced active once the latch is detected |
| ready to test | "Open your door and lock your SwitchBot Lock. Hold the door tightly against the door frame and then tap Next."; link to a video guide | loading, notifications **off**, 500 ms, **door open** (`570f4e0304004040`, device byte always 00), then the test screen (with the Night Latch choice) | enabled again when the angle differs from the remembered one (+ the lock type rule) |

**Latch detection** (Lock only, on the unlocked step, once per visit):

- Night Latch mode:
  - lock type 2: the lock has a latch; send **lock type = latch** (`570f4e040802`) and enable Next.
  - lock type 1: the first time, show a spinner. A later type-1 notification more than
    **3 s** after that shows "Didn't detect the latch, please recalibrate." (Cancel /
    Recalibrate). Recalibrate turns notifications off and reopens the wizard in the same
    mode (no restore frame is sent (?)).
  - lock type 0: nothing, so the spinner never starts (?).
- Any other entry (not the Night Latch switch), not a Japanese locale, lock type 2: a dialog
  that cannot be dismissed asks "Can you open your unlocked door from the outside without a
  key?" with "No, I need a key" and "Yes, I don't need a key".
  - "No": the lock has a latch; send **lock type = latch** (`570f4e040802`), then press Next.
    This advances only if Next is already active (angle changed and lock type ≠ 0, which
    holds because it is 2) (?).
  - "Yes": no latch; press Next. No frame is sent, so the lock keeps type 2 in its own
    state (?).
- Night Latch switched off: no detection and no latch. The "normal" type frame is not sent
  either (?).

Other controls: "Reinstall SwitchBot Lock" opens the install guide and sends **no frame** (the
lock stays in calibration mode (?)). Back (no confirmation for the Lock): "Connecting to your
device...", **restore** (`570f4e030600`), notifications off (`570e00`), wait 1 s, close.

#### Lock (gen 1): test screen

On connect: wait **1.5 s**, then notifications on (`570e01001e00008101`). No start frame: the
lock is still in calibration mode from the previous screen. At start: "Leave a gap, tap Test
Unlocking and SwitchBot Lock will unlock." (Night Latch: the door stays ajar and the lock
stays unlatched for 3 seconds), button "Test Unlocking", link "Recalibrate".

| stage | button | sends | goes on when |
|---|---|---|---|
| 1 | "Test Unlocking" | button disabled, **test unlock** (`570f4e03030080`) | an `unlocked` notification after the tap: "Close your door and tap Test Locking.", button "Test Locking" (enabled), stage 2 |
| 2 | "Test Locking" | button disabled, **test lock** (`570f4e03030000`) | the 3rd `locked` notification after the tap: stage 3, then the completion |
| 3 | "Done" / "Next" / "Test Keypad Touch" | no BLE frame; saves "calibrated" and the Night Latch setting to the cloud, then goes on (keypad test, keypad selection, or back to the lock) | |

Completion: notifications off (`570e00`, retried once), then **complete** (`570f4e030200`).
"Your SwitchBot Lock device was successfully calibrated!" (after a self-adjusting jam: a
warning that the batteries may be too weak). "Recalibrate" is hidden.

There is no timeout on either test: the button stays disabled until the state arrives or a
jam shows. Notifications within **400 ms** of a test command are ignored.

Jam: a notification with lock status 4 or 5 (and not 2 / 3) resets the `locked` count and
shows the jam dialog, unless the recalibrate dialog is up. The dialog ("Jammed") lists three
checks: the door is not fully closed or something blocks the deadbolt; the lock was not
installed as the guide says (reinstall and recalibrate); contact customer support. Buttons
"Recalibrate", "Reinstall", "contact our customer support":
- Recalibrate (same as the "Recalibrate" link): notifications off, then the wizard again
  (not in Night Latch mode, so latch detection asks again). No restore frame is sent (?).
  The Lite first asks "You will lose the data of the calibrated part. Recalibrate your
  device?" (Recalibrate / Cancel).
- Reinstall: notifications off, then the install guide.

Status byte `[11]` bit 7 (self-adjusting) shows a blocking overlay "Jammed,
self-adjusting..." (Lite: "Emergency Power initiated"); while it shows, the buttons are
ignored.

Back: "Connecting to your device...", **restore** (`570f4e030600`), wait 1 s, close. There is
no confirmation and no notifications off (?). Backing out after the calibration has completed
therefore sends the restore frame too (?).

#### Lock Lite

On connect: as the Lock: 300 ms, **start** (`570f4e030100c0`, retried once), notifications on
(`570e01001e00008101`). Title "Calibrate Lock Lite". The Lite has no door sensor, and none of
its steps records a door state.

| step | text | buttons | what a button sends |
|---|---|---|---|
| 0 | "Rotate the thumbturn until the deadbolt fully extends." / open the door to check the lock | Next (active); "Reinstall Lock Lite" | Next: remember the angle, **lock position + door closed** (`570f4e030400c000`), 500 ms; step 1 at once, without waiting for the reply. Reinstall: notifications off, **complete** (`570f4e030200`), then the install guide |
| 1 | "Rotate the thumbturn until the deadbolt disengages." | "Test Locking" (inactive); "Recalibrate" | the inactive button shows "Please unlock your device and tap Test Locking.". Step 2 as soon as a notification reports an angle different from the remembered one (any change, no ≥ 10° rule, no lock type rule) |
| 2 | same text | "Test Locking" (active) | "Locking...": remember the angle, **unlock position + door open** (`570f4e030400c0c0`), 500 ms; then (even if it failed) **test lock** (`570f4e03030000`). On the 3rd `locked` notification: step 3 |
| 3 | "Check if the deadbolt fully extends." / then tap Test Unlocking | "Test Unlocking" | "Unlocking...", **test unlock** (`570f4e03030080`). On the first `unlocked` notification: step 4 |
| 4 | "1. Keep your device unlocked and close your door." / "2. Tap Next." | Next | "Locking...", **test lock** (`570f4e03030000`). On the 3rd `locked`: completion |

Completion: notifications off (`570e00`), **complete** (`570f4e030200`), "calibrated" saved,
then "Calibrated successfully" with "Finish". The app then checks keypad binding in the cloud
(no BLE) and offers the keypad test, the Dual Lock slave, keypad selection, or the lock page.

Jam (steps 2–4 only): lock status (or the slave's) 4 / 5 and neither is 2 / 3 → the `locked`
count resets and the jam dialog shows (same texts as above), once until the next test frame.
Dialog buttons:
- Recalibrate: notifications off, **complete** (`570f4e030200`), then the wizard again.
- Reinstall: the same exit, then the install guide.

"Recalibrate" (steps 1–4) asks "You will lose the data of the calibrated part. Recalibrate your
device?" (Retry / Cancel). Retry exits as above.

Back (always, any step): "Calibration not finished. You will lose the data of calibrated part
after returning. Return?" (OK / Cancel). OK: "Connecting to your device...", **restore**
(`570f4e030600`), notifications off (`570e00`), 1 s, close.

Note that the Lite's recalibrate and reinstall exits send **complete**, not restore. The
partial calibration is therefore committed before the restart, while only Back restores the
previous one (?).

#### Dual Lock (skipped)

For a group the device byte is `03` in start, lock position, unlock position, test, complete
and restore; the door-open frame keeps `00`. Notifications on end in `02`, and the status read
is `570f4f8102`. The notification uses the group layout: the lock type is always 0, the slave
status / angle are in `[5]` / `[7]`, and the batteries in `[4]` / `[8]`. Every gate waits for
both lock bodies: Next needs both angles changed, test success needs both bodies in the same
state, and a jam on either body counts. Groups have their own pictures and texts. Latch is not
offered for a group. One of the app's code paths sends the device byte `00` for a group too,
which looks like a bug in the app.

#### Open questions

- What byte 6 of `570f4e0304` means (`c0` / `80` / `40`), and whether `c0 c0` (unlock + door
  open) equals the later locks' unlock-position frame followed by door-open for this
  firmware (?).
- Why the Lock's unlock step sends the door-open bit, and the ready-to-test step then sends
  door-open again with the door really open (?).
- Lock type 0 / 1 / 2: is 1 "normal deadbolt" and is 0 "not yet measured"? Which firmware
  (BLE version ≥ 64 = 6.4?) reports it (?).
- Door status bits 3–2: values, and whether bit 3 really is the "source" (?).
- Is the notification laid out exactly as the status read reply (app index 1 = our `d[0]`)?
  Assumed from the status reply and our working Lock Pro parsing (?).
- Notification duration byte `1e` vs `20` (?).
- Night Latch off: how the lock leaves latch mode without the "normal" type frame (?).
- Test screens have no timeouts. Should our wizard add one, as the Lock 2 wizard has
  (60 s) (?).
- The Lite exits with complete on recalibrate / reinstall, and the Lock with notifications off
  only. Both are probably harmless, because the new wizard sends start again (?).
- What counts as an OK reply for the start retry. We assume status `01` (?).

#### What ha_switchbot_ble does

- **Library.** `Lock` and `LockLite` are `CalibratedLock`s (`lock_base.py`, shared with
  `ExtendedLock`). Their `calibration_steps` = `CLASSIC_CALIBRATION`: `start`,
  `set_lock_position_door_closed` (`030400c000`), `set_unlock_position_door_open`
  (`030400c0c0`), `set_door_open` (`0304004040`), `set_latch_type` (`040802`), `test_unlock`,
  `test_lock`, `complete`, `recover`. The status of both gets `classic_extras`: `knob_angle` =
  `d[2] * 2`, and on frames of 11+ bytes `latch_type` = `d[10] & 3` and `self_adjusting` =
  `d[10] & 0x80`. Lock Vision / Vision Pro keep their parsers unchanged (their layout is not
  verified).
- **Panel backend** (`panel/locks.py`). Lock and Lock Lite are calibratable locks. New action
  `notify_off` (`570e00`). The status has `latch_type` and `self_adjusting`. Automatic
  calibration is offered only to Lock Ultra / Ultra Max.
- **Wizard** (`calibration-flows.ts`). The `lock1` flow (Lock) is l1 → l2 → (latch1) → l3 → l4 → l5:
  - l1 sends lock position + door closed and is always enabled.
  - l2 is enabled after any knob move, and also needs `latch_type != 0` when the lock reports
    it. Next sends `030400c0c0`. If the lock reports `latch_type == 2`, it first asks the app's
    question "Can you open your unlocked door from the outside without a key?". "No, I need a
    key" sends lock type = latch and skips the unlock frame; "Yes" sends the unlock frame as usual.
  - l3: the door is held against the frame and the lock is locked by hand. Next sends
    notifications off, then door open, then notifications on.
  - l4 test unlock, l5 test lock.
  - The end sends notifications off and complete.
- **Wizard, `lite` flow** (Lock Lite): t1 sends lock position + door closed. t2 is enabled after
  any knob move, and Test Locking sends `030400c0c0` and then test lock. Then t3 test unlock,
  then t4 close the door, which sends test lock. The end sends notifications off and complete.
  "Calibrate again" in the jam dialog sends notifications off and complete first, as the app
  does.
- **Design decisions:**
  - The Night Latch setting is not stored. The wizard asks when the lock reports a latch,
    so the app's Night Latch switch and its "Didn't detect the latch" path are not modelled.
  - The tests time out after 60 s, like the other wizards; the app waits forever.
- **Not done:** Dual Lock; the magnet guide; the "Reinstall" link; the keypad steps after the
  success screen.
- **Untested on hardware:** not tried on a real Lock or Lock Lite. Checked against the app's behaviour and
  in demo mode only.

### Lock Pro

Lock Pro has a single wizard, and the door sensor is part of it. It has no automatic calibration and no half-lock. Frames are plaintext, before encryption.

1. Start calibration mode (`570f4e030100c0`), then turn status notifications on. The app retries the start every 3 s.
2. Locked position: close the door and turn the knob to the locked position. Send "record the lock position and the closed door" (`570f4e030400c000`). This records the lock position and the closed-door sensor state in one step.
3. On an EU lock (`lock_type` = Europe) whose Night Latch setting was not passed in, ask "Night Latch Lock" (a key is needed to open the unlocked door from outside) or "One-Piece Lock" (no latch, or one the outside handle opens). The question comes after the locked position, not before.
4. Unlocked position: keep the door closed and turn the knob to the unlocked position. Next is enabled after ≥ 10° from the lock angle and, for a night latch, once the lock reports the night latch (`latch_state` 2; the user unlocks fully and releases the knob where the latch extends). Send "record the unlock position" (`570f4e0304008080`). For a night latch, send "record the night latch position" (`570f4e040b`) instead.
5. Open door position: "1. Open and hold your door to leave approx. 10 cm. 2. Manually lock your device. 3. Tap Next." Next is enabled after the knob turned ≥ 10° from the unlock angle. If the magnet alarm (`magnetic_position_alarm`) is set: "Didn't detect the magnet … keep the deadbolt against the door frame", Try Again or Skip (Skip still sends the open-door frame). Send "record the open door" (`570f4e0304004040`).
6. Test unlocking: door ajar, lock locked; the user taps "Test Unlocking": send the test unlock (`570f4e03030080`) and wait for the unlocked state (60 s, then a toast and the step stays).
7. Test locking: close the door, lock unlocked; the user taps "Test Locking": send the test lock (`570f4e03030000`) and wait for the locked state (60 s).
8. Complete the calibration (`570f4e030200`). If it fails, or if the user leaves the wizard, send "restore the previous calibration" (`570f4e030600`); leaving also turns notifications off and reads the status.

A motor jam shows the jam dialog (Recalibrate / Reinstall); no step is repeated where the motor stopped. The Lock Pro status has no battery status, and the app has no low-battery guard for Lock Pro calibration.

The app never sends the calibration type command to a Lock Pro. It drives to the blocked position only for emergency unlocking, not during calibration.

The frames behind these steps are shared with the other locks (`CALIBRATION` in `sbble/devices/locks/lock_base.py`). The Lock 2 family has its own wizard (below).

### Lock 2 family (Lock Ultra, Ultra Max)

#### Steps → BLE command

| step | BLE (plain, before encryption) |
|---|---|
| start calibration mode | `570f4e0301 00 c0` |
| record the lock position | `570f4e0304 00 80 00` |
| record the lock position + door closed | `570f4e0304 00 c0 00` |
| record the unlock position | `570f4e0304 00 80 80` |
| record the night latch position (EU latch locks) | `570f4e040b` (as on the Lock Pro) |
| record the door open | `570f4e0304 00 40 40` |
| record the door closed | `570f4e0304 00 40 00` |
| test unlock | `570f4e0303 00 80` |
| test lock | `570f4e0303 00 00` |
| complete the calibration | `570f4e0302 00` |
| restore the previous calibration (cancel) | `570f4e0306 00` |
| auto calibration: record unlocked | `570f4e030700 01` |
| auto calibration: record locked | `570f4e030700 02` |
| auto calibration: the lock has a latch (`01`) or not (`00`) | `570f4e0407ffff 00/01` |
| half lock: record the position and test | `570f4e040c0101` |
| half lock: start (Ultra 2 only) | `570f4e040c02` |
| half lock: complete (Ultra 2 only) | `570f4e040c03` |
| status notifications on | `570e01…` |
| status read | `570f4f8107` |

Every flow: on entry start + notifications on; on cancel / back restore, then a status read;
when complete fails → restore. The status the wizard waits on comes from the 0x8107
notifications: the lock state (incl. jammed while locking / unlocking → "blocked" dialog), the
knob angle, and the auto calibration done flag (event byte bit 0x10). Idle timeout 15 s,
otherwise 30–60 s.

#### A. Auto calibration (the default)

0. Latch question (EU lock type, Night Latch setting not passed in): "Night Latch Lock"
   (a key is needed to open the unlocked door from outside) vs "One-Piece Lock" (no latch,
   or a latch the outside handle opens) → `Q`. The setting is passed in only when the
   wizard is opened from the Night Latch switch; from "Recalibrate" the app always asks.
1. Unlocked — "1. Open and hold your door. 2. Make sure your device is unlocked"
   (the motor then drives to locked by itself, so the door must be open); night latch tip
   "① the latch stays extended ② the deadbolt disengages". No latch gate here. Next:
   EU: "the lock has a latch" (`Q`); then "auto: record unlocked" (the motor drives to locked).
   Wait for the auto calibration done flag only (30 s, then a toast and the step stays) → step 2.
2. Check locked — "Check if the deadbolt fully extends", buttons Correct / No. Correct:
   "auto: record locked" (the motor drives back to unlocked).
   Wait for the auto calibration done flag → step 3.
3. Check unlocked — "Check if the deadbolt disengages", Correct: complete → test completed.
   No on step 2 / 3 goes to the guided step for that position (each needs a ticked checkbox):
   - guided locked: the user turns to locked, Next: record the lock position → guided unlocked
   - guided unlocked: the user turns to unlocked, button "Test Locking": record the unlock
     position (EU latch: the night latch position), then test lock; on locked (60 s) → test unlocking
   - test unlocking: button "Test Unlocking": test unlock; on unlocked (60 s) → complete
4. Test completed — if the magnet is not calibrated (status `magnetic_position_alarm`):
   "Calibrate Magnet" → door-sensor flow (D), or Skip; then the final lock.
5. Final lock — "Keep your device unlocked and close your door", Next: move to lock, wait for
   locked (20 s) → done.

#### B. Manual calibration

0. Latch question (EU) → 1. Locked: the user turns to locked, Next: record the lock position.
2. Unlocked: Next enabled only when the knob angle moved ≥ 10° from the recorded
   lock position and, for a night latch, the lock reports the night latch
   (status `latch_state` = 2; otherwise "Didn't detect the latch…"). Night latch text:
   keep the door closed, unlock fully, release the knob where the latch extends. Next:
   record the unlock position (or the night latch position), then test lock; on locked → test unlocking.
3. Test unlocking: Next sends test unlock; on unlocked → complete → test completed.
4. Test completed → door-sensor flow or the final lock (as A).

"The lock has a latch" is sent only by the auto calibration; the manual calibration and
Lock Pro use the night latch position frame alone.

#### C. Half-lock (Lock Ultra EU)

Offered only for the EU lock type (Partially-Lock settings). No start frame;
notifications on; Ultra 2 only: half lock start, once on entry.
Half-lock position: "1. Open your door. 2. Rotate the thumbturn to the partially-locked
position. 3. Next"; Next enabled after ≥ 10° from the angle at entry. Next: half lock record
and test, wait for the half-lock test flag (status `half_lock_calibration_done`;
60 s) → confirm "Check if the deadbolt is half engaged": Correct → Ultra 2: half lock complete,
then the settings page turns Partially-Lock on; No → back to the half-lock position (no new
half lock start). Ultra 2: half lock complete also on every way out of the page.

#### D. Door sensor / magnet

Start → open door: "Keep your device unlocked. Open and hold your door to leave
approx. 10 cm … (battery cover closed)", Next: record the door open → close door: "Keep your
device unlocked and close your door … the device locks after magnet calibration". Next: if
the magnet alarm is set → "Didn't detect the magnet", Try Again → open door (nothing sent);
else record the door closed, test lock, wait until the motor stops in any state or 20 s →
complete (on error restore) → completed.

#### Common

- Exit (back, cancel): restore, notifications off (`570e00`), 1 s later a status read.
- Start: retried every 3 s.
- Motor blocked during a step: jam dialog with Recalibrate / Reinstall, never "retry the step".
- Low battery (Lock 2 family only): no lock or door calibration when the battery status is
  main low (1) or no main battery (2), or the battery is ≤ 10 % with any status but main
  battery OK (0). Battery status: 0 main OK, 1 main low, 2 no main battery, 3 main and backup
  low, 4 no backup battery.

## 7. What ha_switchbot_ble does

- Lock / unlock (and unlock without unlatching) through the lock entity; notifications are turned on first, battery and firmware are read afterwards. The status is read on a new advertisement sequence.
- Lock Ultra: *Half lock* / *Full lock* buttons, added only when the half-lock calibration is done; half lock is refused from locked and jammed-while-unlocking, as in the app.
- Settings of section 4 as switches, selects and numbers, read after start-up, every 6 h and with *Refresh settings*.
- History as an event entity (the panel shows it per lock); keypad credentials named from the paired keypad (section 5).
- Calibration wizards for Lock, Lock Lite, Lock Pro and the Lock 2 family in the panel.

## 8. Not implemented

Settings of Lock Pro (Wi-Fi), Lock Vision and Lock Vision Pro (lock / unlock and status only); the Lock Ultra Max `5702` reply layout; fingerprint, face and palm enrolment; Wi-Fi settings.
