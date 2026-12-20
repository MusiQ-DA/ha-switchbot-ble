# SwitchBot Remote and Universal Remote: app protocol

Products:
- **Remote**, the small two-button remote (`WoButton`, model `b` / pair mode `B`);
- **Universal Remote**, the remote with a screen (model `'` / pair mode `0x07`).

Analysis of 2026-12-13. Sources: the SwitchBot app 10.12 (its native code for the Remote, its
downloadable device panel for the Universal Remote). Nothing was tested
on a device; the maintainer owns neither remote. **(?)** marks items that are not proven.

**Our code:**
- Library: `sbble/devices/buttons/remote.py` (`Remote`),
  `sbble/devices/buttons/universal_remote.py` (`UniversalRemote`).
- Integration: `catalog/sensors.py`: both are passive (advertisements only: battery, RSSI);
  we never connect to either.
- Panel: `frontend-src/src/components/remote/` (a drawing of each remote and the battery),
  demo devices "Remote (demo)" and "Universal Remote (demo)".

## Status (2026-12-20)

Done:
- Universal Remote bugs 1-4: battery from service data `[2]` & 0x7F, no "charging", no
  manufacturer data, no connection and no `5702` (passive, like the Remote). An entry added
  before keeps its battery entity (same unique id); its "charging" entity is no longer
  provided and can be deleted.
- Tests for both remotes' advertisements (normal, pair mode, encryption flag).

Not done, on purpose:
- **Remote connected mode** (items 5-8): left out until someone with a remote can test it.
  The frames fit our existing encrypted transport (the Keypad scheme), but in this integration
  encryption is a property of the model, not of one device: a key would be required for every
  Remote, existing entries without one would stop loading, and adding a remote would need a
  connection to check the key, while it is unknown whether a sleeping remote accepts one
  **(?)**. Making the key optional per device is a change to the shared setup and config flow,
  worth doing only with a remote to test on. "Find remote" (`570103`) and the LED / beep write
  (`5703`) wait for the same.
- **Button events** (item 9): need a capture first, see section 8.
- **Universal Remote** beyond the battery: out of scope.


## Summary: our code against the app

### Bugs
1. **Universal Remote, battery from the wrong bytes.** We read the battery from manufacturer
   data `[7]` bits 0-6 and "charging" from bit 7. The app reads the battery from **service data
   `[2]` & 0x7F**, as for most SwitchBot devices, and reads no manufacturer data at all, so our
   battery and charging values are very likely wrong **(?)**.
2. **Universal Remote, charging from the wrong byte of `5702`.** We read `reply[12]`. The app
   takes the battery status from `reply[11]` (1 = charging; it shows "full" when charging and the
   battery is ≥ 100). `reply[12]` is a "data must be cleared" flag.
3. **Universal Remote, `5702` sent in plain text.** From firmware 42 on (and whenever service
   data `[1]` bit 5 is set) the remote expects every command encrypted with its own key from the
   SwitchBot account: the Keypad scheme (key id + 16-byte key, `570F2103 {key id}` handshake,
   AES-CTR). Our class is a plain `Device`, so on current units the poll is refused or answered
   with an error **(?)**.
4. **Universal Remote, needless connection.** Our poll (at startup, then every 24 h) connects
   to a battery-powered remote only to read a battery level that the advertisement already
   carries, and wakes it for nothing.

### Mismatches
5. **Remote, encryption flag ignored.** The advertisement says whether the remote is encrypted:
   service data `[0]` bit 7 or `[1]` bit 5. The app also treats firmware ≥ 44 as encrypted. We
   read only the battery, so this matters only once we connect.

### Missing (Remote)
6. Firmware version and the LED / beep settings (`5702`).
7. "Find remote": it blinks and beeps (`570103`).
8. What each of the two buttons is bound to, read-only (`5705`).
9. **Button presses.** The app has no parser for a press. A button sends its stored command
   straight to the bound device (Bot, Curtain, Lock, light, …) over BLE. For a button bound to a
   *scene* the remote has to reach a SwitchBot hub, so it must emit something a hub can hear; its
   format is unknown and needs a capture **(?)**. Until then HA cannot get event entities for
   the Remote.

### Recommendation
- **Remote:** stays passive by default. An optional connected mode (with the account key when
  encrypted) could add firmware, LED and beep state (read-only until a write is confirmed on a
  real remote), "find" and the binding overview. Event entities only after a capture shows a
  press in the advertisement.
- **Universal Remote:** make it **passive only**: no connection, no `5702`; battery from
  service data `[2]` and RSSI. Drop "charging" unless it turns up in the advertisement. IR / HID
  remotes, scenes and screen pages are out of scope.

## 1. Identity

| | Remote | Universal Remote |
| --- | --- | --- |
| Advertisement code | `0x62` (`b`), pair mode `0x42` (`B`) | `0x27` (`'`), pair mode `0x07` |
| Encryption | Keypad scheme with its own account key, when service data `[0]` bit 7 or `[1]` bit 5 is set, or firmware ≥ 44 | same scheme, from firmware 42 or when service data `[1]` bit 5 is set |
| Talks to | its bound devices directly, over BLE | its bound devices directly (BLE, IR through a hub, HID) |

## 2. Commands

Frames before encryption. Replies start with a status byte (`01` ok; the Universal Remote panel
also accepts `06`).

### Remote

| Command | Used for | Meaning |
| --- | --- | --- |
| `5702` | basic info | reply in section 3 |
| `570002` | hardware version | `reply[2]` |
| `5703 {flags}` | LED / beep | bit 0 beep on, bit 1 LED on; always both bits, so read first |
| `570103` | find | the remote blinks and beeps |
| `5700030100` | firmware build time | year `[2..3]`, month `[4]`, day `[5]`, hour `[6]`, minute `[7]`, second `[8]` **(?)** year byte order |
| `5705 {button} {packet}` | read a binding | button 0 or 1, packet 0, 1, …; section 3 |
| `5706 02 {method} {button} {count<<4 \| part} {target address 6} {chunk}` | write a binding | app only, section 6 |
| `570F2201 00000000 {unix s, u32} 00×8` | set the clock | sent when the remote is added |

### Universal Remote

| Command | Used for | Meaning |
| --- | --- | --- |
| `5702` | basic info | reply in section 3 |
| `570002` | hardware version | `reply[2]` |
| `5703 {10 bytes}` | settings | key sounds, light sensing, lift to wake, screen brightness, key backlight, auto-dim, unit (`FF` on Japanese models), language, clear data, scroll ring: the `5702` order without the battery status; `FF` keeps a value |
| `570103` | find | the buttons flash and it beeps three times |

Everything else (IR / HID remotes, scenes, screen pages, keys of other devices) is out of scope
here.

## 3. Read reply layouts

### Remote `5702`

| Byte | Value | Meaning |
| --- | --- | --- |
| 1 | 0-100 | battery % |
| 2 | raw | firmware; the app needs ≥ 44 for lock targets, ≥ 45 for scenes, ≥ 46 for encrypted targets |
| 4 | bit 0 | beep on |
| 4 | bit 1 | LED on |

### Remote `5705` (binding of one button)

| Byte | Meaning |
| --- | --- |
| 2 | method (0, 1 or 2) |
| 4 | bits 4-7: number of packets |
| 5-10 | target address |
| 11 | target device type (bit 7 masked off) |
| 12… | the command the button sends (from 13 for method 2, where 12 is the key id) |

Further packets (`5705 {button} 1`, `… 2`) append their bytes from `[11]`. A scene binding is
target `000000000000`, device type `0x62` and no command; the scene itself lives in the cloud.
Examples of stored commands: `570101` (Bot press), `570F4E0101 …` (lock), `570F4701 …` (light).

### Universal Remote `5702`

| Byte | Meaning |
| --- | --- |
| 1 | battery % |
| 2 | firmware |
| 3 | key sounds (1 = on) |
| 4 | automatic light sensing |
| 5 | lift to wake |
| 6 | screen brightness |
| 7 | key backlight |
| 8 | auto-dim time, s |
| 9 | bit 0 temperature unit (0 = °C), bit 7 Japanese model |
| 10 | language |
| 11 | battery status, 1 = charging |
| 12 | data must be cleared |
| 13 | scroll ring |

## 4. Advertisement

| Field | Remote | Universal Remote |
| --- | --- | --- |
| model / pair mode | `svc[0] & 0x7F` | `svc[0] & 0x7F` |
| encrypted | `svc[0]` bit 7 or `svc[1]` bit 5 | `svc[1]` bit 5 |
| battery % | `svc[2] & 0x7F` | `svc[2] & 0x7F` |

The app reads no manufacturer data for either remote.

## 5. What ha_switchbot_ble does

| Feature | Source | Entity | Notes |
| --- | --- | --- | --- |
| Remote battery | `svc[2]` | sensor | matches the app |
| Remote RSSI | advertisement | sensor (disabled) | |
| Universal Remote battery | `svc[2]` | sensor | matches the app (fixed 2026-12-20) |
| Universal Remote RSSI | advertisement | sensor (disabled) | |
| Universal Remote charging | — | — | not in the advertisement as far as known; dropped |
| Connection to either remote | — | — | none: both are passive |

Left out on purpose: writing bindings (needs copying lock / device keys onto the remote and
registering it with the account), the Universal Remote's remotes, scenes and screen.

## 6. Notes

- A Remote button holds one action: target address, target device type and the exact BLE
  command the remote sends to that device. With method 2 the target's key is stored on the
  remote under a key id (`570F2004 {key id} {part} …`), and the device type has bit 7 set.
- Writing a binding splits the payload into chunks of 5 bytes (encrypted) or 8 bytes (plain);
  `count<<4 | part` numbers them.
- Lock history can name a Remote as the source of a lock operation.
- Whether a sleeping remote accepts a connection without a button press first is not known
  **(?)**.

## 7. Dangerous commands (never send)

- `5704`: enter firmware update.
- `5706 …`: overwrite a button binding.
- `570F2002` / `2003` / `2004`: delete or store target-device keys on the remote.
- Universal Remote: `5703` with the clear-data byte (9th after `5703`) = 1; any `570F62 …` write (remotes,
  scene list, device order).

## 8. Open questions

- What a Remote press looks like on the air, if anything (a capture while pressing a
  scene-bound button, and a button bound to a Bot). How to record it:
  1. Have the remote seen by Home Assistant (added to this integration, or just discovered).
     Pair it in the SwitchBot app and bind button 1 to a scene and button 2 to a Bot.
  2. In Home Assistant open the Bluetooth integration's advertisement monitor
     (*Settings → Devices & services → Bluetooth*), filter by the remote's address and keep
     the page open.
     Better still, download the Bluetooth integration's diagnostics before and after.
  3. Leave the remote idle for a minute, then press button 1 once, wait 10 s, press it again,
     then do the same with button 2. Write down the time of each press.
  4. Save every advertisement of the remote between the first and the last press: time,
     service data (`fd3d`), manufacturer data (company id and bytes), RSSI and which adapter
     or proxy heard it. Keep idle advertisements from before the first press for comparison.
  5. Before sharing, replace the remote's address with `AA:BB:CC:DD:EE:FF` everywhere,
     including inside the manufacturer data (its first 6 bytes are usually the address),
     and the bound Bot's address with `11:22:33:44:55:66`.
  Event entities are added only after such a capture shows a press.
- Whether a sleeping Remote accepts a connection without a button press first.
- Whether the Universal Remote's charging state is in the advertisement.
- Which firmware the remotes in the field run, and whether old plain-text units still exist.
