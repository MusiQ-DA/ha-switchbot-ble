# SwitchBot Keypad / Keypad Touch: app protocol

Products: Keypad, Keypad Touch. Source: the SwitchBot app 10.10 and the devices. Status, settings and the clock were checked on a real Keypad Touch (2026-11-23); everything else, and the Keypad (buttons), only on mocks. Items marked **?** are unconfirmed.

**Our code:**
- Library: `sbble/devices/keypads/` (`keypad_base.py`, `keypad.py`, `keypad_touch.py`, `keypad_history.py`).
- Integration: `catalog/keypad.py` (settings, alarms, history event), the panel's passcode and NFC card view (`panel/keypad.py`).

## 1. Identity and advertisement

The model byte is service data byte 0 & 0x7F:

| Model | Normal | Pairing |
|---|---|---|
| Keypad | `k` | `K` |
| Keypad Touch | `y` | `Y` |

`y` is the Keypad Touch, not the original Keypad.

| Field | Location |
|---|---|
| battery | `svc[2] & 0x7F` |
| charging | `mfr[7] & 0x80` |
| lockout after failed attempts | `mfr[8] & 0x01` |
| tamper alarm | `mfr[8] & 0x02` |
| duress alarm | `mfr[8] & 0x04` |
| duress by passcode / NFC / fingerprint | `mfr[9]` bits 0 / 1 / 2 (only valid while the duress bit is set) |
| passcode / NFC / fingerprint locked out | `mfr[9]` bits 4 / 5 / 6 (only valid while the lockout bit is set) |
| charge type | `(mfr[12] >> 4) & 7` |
| event counter **?** | `mfr[6]`; the app does not read it, we use it to trigger a history read |

## 2. Transport

- The app connects to the keypad directly. It does not go through the lock.
- Encryption is the same as for locks: AES-CTR with the keypad's own key, fetched from the SwitchBot account like a lock's key.
- Passcodes get no extra encryption.

## 3. Commands (plaintext)

### Settings and alarms

| Command | Meaning |
|---|---|
| `5702` | basic info: `[1]` battery, `[2]` firmware ×10, `[3]` hardware, `[4]` fingerprint, `[5]` lock button 1/2/3, `[6..7]` its time, `[8]` 2 = disabled, `[9]` 2 = tamper alarm on, `[10]` backlight 1/2/3, `[11]` level, `[12]` 2 = sound on, `[13]` penalty, `[14]` charge |
| `57000501 00000000 TTTTTTTT` | set the UTC time (Unix seconds) |
| `57000502 HH MM` | set the time zone: HH = offset hours + 12 |
| `570f520101 M [SSSS]` | lock button: 1 off, 2 always on, 3 timed (followed by seconds, u16) |
| `570f520102 1/2` | keypad enabled / disabled |
| `570f520103 1/2/3` | tamper alarm off / on / clear the active alarm |
| `570f520104 MODE LEVEL SOUND` | backlight 1 off / 2 auto / 3 on, then level, then sound 1 off / 2 on |
| `570f520105 1/2/4` | lift the lockout for passcodes / NFC / fingerprints (bits, as the app sends them) |
| `570f52010601` | cancel the duress alarm |

### Passcodes

| Command | Meaning |
|---|---|
| `570f520202 (n<<4\|i) …` | add a passcode. Payload `FF\|idx, type, len, digits` in 11-byte packets; the reply carries the index in `[2]` |
| `570f520203 idx START END` | set validity (u32 BE, UTC seconds). The app sends it after every non-periodic add |
| `570f520201 (n<<4\|i) …` | periodic passcode: `00, 04, len, digits, start, end, weekmask, hour, minute, duration u16`. Weekmask bit 0 = Monday … bit 6 = Sunday |
| `570f520205 idx` | delete a passcode |
| `570f530201 idx 00` | does the passcode exist (`reply[3] != 0`) |
| `570f530100` | counts: passcodes, cards, fingerprints, duress passcodes, duress fingerprints |

Passcode types: 0 permanent, 1 time-limited, 2 one-time, 3 emergency, 4 periodic.
The app uses an end time of 2100-01-01 (`F4865700`) for "no end". **?** What the app sends as the validity of a permanent code; we send now … 2100.

### NFC cards

| Command | Meaning |
|---|---|
| `570f520301 TYPE 02 01` | start enrollment. Type 0 permanent, 1 time-limited, 2 emergency. `reply[1]` = index |
| `570f530106` | enrollment status in `[2]`: 0 waiting, 1 success, 2 failed, 3 already exists, 4 no card, 5 unsupported card. The app polls once per second for up to 60 s |
| `570f520303 idx START END` | validity (time-limited cards only) |
| `570f520307 idx` | confirm the card |
| `570f520304 idx` | delete a card |
| `570f530301 idx` | does the card exist (`reply[0] == 2` means no) |

### History

`57001401 TTTTTTTT` sets the cursor. After that, `57001403` returns one record per call, newest first.

| Byte | Meaning |
|---|---|
| `[3..6]` | time |
| `[7]` | sequence number |
| `[8]` | src |
| `[9]` | act |
| `[10]` | value |

The end of the log is a reply of all zeros, or `FF FF FF`.

| src | Source | act | value |
|---|---|---|---|
| 1 / 2 / 3 / 6 / 8 | passcode / card / fingerprint / face / palm | 0 opened, 1 failed, 2 wrong credential, 3 expired | credential number; 255 = unknown, 10 = test code |
| 4 | lock button | 0 locked, 1 failed | |
| 5 | alarm | 0 low battery, 1 lockout (value: 1 passcode, 2 card, 3 fingerprint), 2 removed from the mount | |
| 7 | doorbell | 0 rang, 1 scene | |

## 4. What ha_switchbot_ble does

- Settings of section 3 (lock button, keypad enabled, tamper alarm, backlight and level, key sound) as one entity each, read with `5702` after start-up, every 6 h and with *Refresh settings*; the clock (UTC, then the time zone) is set with the first read after start-up, and the UTC time again on every new connection (the history cursor is "now").
- Advertisement values (battery, charging, lockout, tamper and duress alarms) as binary sensors; buttons to lift a lockout and cancel the duress alarm.
- The history as an event entity; a new event counter starts a history read.
- Passcodes (all types) and NFC cards are added, given a validity and deleted from the panel.
- Keypad Touch: fingerprints in the panel tab *Biometrics* (enrollment wizard, permanent / time-limited / duress, delete; no *Check keypad*, see `docs/keypad-vision.md` section 2.4). The frames are the Vision's (`docs/keypad-vision.md`, section 2.4): the app's fingerprint use cases (`KeypadAddFingerCase`, `KeypadConfirmFingerCase`, `KeypadSetFingerTimeCase`, `KeypadDeleteFingerCase`, `KeypadCheckExistFingerCase`) are shared by every keypad and send the same bytes for every model and firmware. Not yet tested on a Keypad Touch **(?)**.
- Where credentials are managed is chosen once per keypad (store section `panel`, `credentials_manager`): until *Home Assistant* is chosen, the *Passcodes*, *NFC cards* and *Biometrics* tabs show only the explanation (the keypad keeps slot numbers, the app its own list in the cloud, neither sees the other's changes) and the panel refuses every credential operation. A keypad with names stored before 1.1.3 counts as managed in Home Assistant.
- When a keypad is added with a sign-in (OAuth or e-mail and password, for the key), the same list is fetched right away, kept in the entry data until the entry first starts, then merged into the store and removed from the entry. If the fetch fails, the keypad is added without it. Names imported this way don't count as choosing Home Assistant: the panel still asks where the credentials are managed.
- *Reconfigure* on a keypad's entry imports the app's credential list from the account (OAuth or e-mail and password, used for this import only): `POST wonder/deviceInfo/v1/keypad/listKey` `{deviceID: MAC upper-case without colons, keyCategory: password | nfc | fingerprint | face | vein}` → `passwordList` / `nfcList` / `fingerprintList` / `faceList` / `veinList`, each entry `id` (= slot), `name`, `keyType` (`permanent`, `timeLimit`, `disposable`, `urgent`, `cycle`), `startTime` / `endTime` / `createTime` (seconds or milliseconds), `repeatWeekdays` (bit 0 = Monday) with `cycleBeginMinute` / `cycleEndMinute`, `enhancedId` (a fingerprint's second sample, its own slot), `nfcCardType`, `creator`, and `value`, the passcode itself, which the client drops before anything else sees it. Names given in HA win, a slot HA added itself keeps its type and validity, slots missing from the app's list are left alone.
- *Check keypad* (passcodes, cards) reads the counts (`570f530100`), then checks slots from 0 with `570f530201 idx 00` / `570f530301 idx` until the count is reached (without a count: slots 0–99). When every checked slot answers "in use" nothing is changed and the panel warns. Slots the keypad holds are listed (unnamed when added in the app), names of slots it no longer holds are dropped. A slot not listed yet can be named only after the same check says the keypad holds it.

## 5. Not implemented

**Pairing with a lock.** The app does this with a link key from the cloud. On the keypad it sends `570603`, `570F2003`, `570F2004`×2 and `570601`. On the lock it sends `570F2002` / `2003` / `2004`. Leave this to the app.

**Reading the passcode list from the device.** The app reads the list only from the cloud. The firmware has `570F5302 00/02..06` for this, but their layout is unknown.

**Names, types and validity.** The keypad stores only numbers; a slot found by *Check keypad* has an unknown type and validity. Home Assistant keeps the names locally (`.storage/ha_switchbot_ble.entries`, sections `passcodes` and `cards`) and never stores the codes themselves.
