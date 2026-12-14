# SwitchBot hubs: app protocol

Products:
- Hub 2 (`WoHub2`, model `v` / pair mode `V`);
- Hub 3 (manufacturer-data model id 1096000);
- Hub Mini Matter (`WoLinkMatter`, model `%` / pair mode `0x05`);
- Hub Mini (`WoLinkMini`, model `m` / pair mode `M`), the original Hub (`l` / `L`) and Hub Plus (`p` / `P`): pair-mode flag only, see section 5;
- AI Hub and the coming Hub 4 (model id 1213000): section 5.

Analysis of 2026-12-13. Source: the SwitchBot app 10.12, both its native code and the device panels it downloads (Hub 2, Hub 3, Hub Mini Matter). Nothing was tested on a device; the owner has no hub. **(?)** marks items that are not proven.

Out of scope and only named here: Wi-Fi set-up and scanning, firmware updates (including the automatic-update window), Matter pairing and status, factory reset, cloud-only features (scenes on the touch buttons, IR remotes sent through the cloud, Hub 3 alarm clocks, Hub 3 lock binding, Hub 4 AI voice).

**How the app picks the path.** Every hub setting below is sent over Bluetooth when the phone sees the hub's advertisements and the hub is not reachable over the cloud; otherwise the same frame goes through the cloud. So all of these frames work over BLE.

**Encryption.**
- Hub 2 and Hub Mini Matter: encrypted when service data `[1]` bit 5 is set (newer firmware; the app also assumes it from Bluetooth firmware version 50 up). Plain otherwise.
- Hub 3: plain.
- Hub 4: always encrypted.

**Reply check.** The first reply byte is the result: `01`, `06` and `0E` are success (`0C` too for the Wi-Fi read).

**Our code:**
- Library: `sbble/devices/hubs/` (`hub_base.py`, `hub2.py`, `hub3.py`, `hub_mini_matter.py`): advertisements only, no commands.
- Integration: `catalog/climate.py` (`hub2` connectable, `hub3` and `hubmini_matter` passive); entities come from the common sensors (temperature, humidity, light level, illuminance, motion).

## Summary: our code against the app

### Bugs
1. **The sensor-cable flag is ignored (Hub 2, Hub Mini Matter).** Their temperature / humidity sensor sits in the USB cable. Manufacturer data `[12]` bit 5 set means the sensor is not connected; the app then shows `--`. We publish whatever bytes 13-15 hold (and drop them only when all three are zero).
2. **Hub 3 sensor-error flag is ignored.** Same bit (`[12]` bit 5) on Hub 3 means a sensor error; the app hides the readings. We publish them.
3. **Hub 3 light level mask.** The app takes `[12] & 0x1F` and caps it at 10. We take `[12] & 0x0F`, so 16-21 become 0-5 instead of 10.
4. **Hub 3 motion.** We read motion from `[16]` bit 7. The app reads nothing past byte 15 on Hub 3 and has no motion value in the advertisement. **(?)** Keep it only if a real Hub 3 confirms it.

### Mismatches (probably harmless)
- Light level to lux uses our own table; the app shows only the level (1-21 on Hub 2, 1-10 on Hub 3).
- The all-zero placeholder check also drops a real 0.0 °C / 0 % reading.
- `hub2` is declared connectable, but nothing is ever sent to it.

### Missing (all possible over BLE)
- Advertisement: temperature unit shown on the hub, temperature and humidity alert state (Hub 2, Hub Mini Matter, Hub 3), encryption flag.
- Hub 2: display and light settings, touch-button backlight control, panel brightness, rounded values, what the screen shows (own reading / clock), temperature unit, sensor calibration, do-not-disturb, clock sync, alert thresholds with sound / light, silencing an active alert, sending IR buttons stored on the hub (section 4).
- Hub Mini Matter: status light, temperature unit, calibration, alerts, do-not-disturb, clock sync.
- Hub 3: screen and button brightness, auto brightness, key sound, standby screen, wake on approach and its sensitivity, auto dim, dim in the dark, 12-hour clock and time style, language, temperature and humidity units, calibration, alerts, do-not-disturb.

## 1. Advertisement

Manufacturer data (company 2409). Hub 2 and Hub Mini Matter share one layout; Hub 3 uses the same bytes.

| Byte | Bits | Meaning |
|---|---|---|
| `[6]` | | sequence number (Hub 3; the app ignores it on Hub 2) |
| `[12]` | 5 | Hub 2 / Mini Matter: 1 = sensor cable not connected; Hub 3: 1 = sensor error |
| `[12]` | 0–4 | light level (Hub 3: capped at 10) |
| `[13]` | 6–7 | temperature alert: 0 none, 1 below low, 2 above high, 3 the third state **(?)** (inside / outside the range) |
| `[13]` | 4–5 | humidity alert, same values |
| `[13]` | 0–3 | temperature tenths |
| `[14]` | 7 | 1 = temperature ≥ 0 |
| `[14]` | 0–6 | temperature whole degrees |
| `[15]` | 7 | unit shown on the hub: 0 °C, 1 °F |
| `[15]` | 0–6 | humidity % |

Service data (Hub 2, Hub Mini Matter): `[0] & 0x7F` = model / pair-mode code, `[1]` bit 5 = encrypted.

Hub 3 has no motion bit in the app's parser (see Bug 4).

## 2. Hub 2 commands

Reads `570F57…`, writes `570F56…`.

### Reads

| Frame | Reply |
|---|---|
| `570F5781` status | `[1]` bit 5 alert active, bit 4 sensor missing, bits 0–3 temperature tenths; `[2]` bit 7 sign (1 = positive), bits 0–6 whole degrees; `[3]` bit 7 °F, bits 0–6 humidity; `[4]` light level; `[5]` touch buttons also switch the backlight (1 on, 2 off) |
| `570F5701` lights and tone (6 bytes) | `[1]` status light: 1 always on, 2 lights only when controlled, other = off; `[2]` temperature / humidity display light, `[3]` touch-button light, `[4]` auto brightness, `[5]` alert tone: 1 on, else off |
| `570F5702` alert settings (9 bytes) | layout in "Alert settings" below |
| `570F5703` unit | `[1] & 0x03`: 1 °C, 2 °F |
| `570F5704` calibration | `[1]` bit 7 = positive, bits 0–6 whole degrees; `[3] & 0x0F` tenths; `[2]` bit 7 = positive, bits 0–6 humidity % |
| `570F5706` panel brightness | `[1]` value; the app reads it only when auto brightness is off |
| `570F5709` screen source | `01 00 00` own reading; `01 00 01 {12h} {style}` clock; otherwise `01 {device type} {MAC 6 B}`: another meter's reading |
| `570F570B06` do-not-disturb | `[1]` > 0 on, `[2] & 0x1F` start hour, `[3] & 0x3F` start minute, `[4] & 0x1F` end hour, `[5] & 0x3F` end minute |
| `570F570C` rounded values | `[1]` == 1 on |
| `5702` | `[1]` battery, `[2]` Bluetooth firmware |

### Writes

| Frame | Meaning |
|---|---|
| `570F5602 01 {1|2|3}` | status light: 1 always on, 2 only when controlled, 3 off |
| `570F5602 02 {1|2}` | temperature / humidity display light on / off |
| `570F5602 03 {1|2}` | touch-button light on / off |
| `570F5602 04 {1|2}` | auto brightness on / off |
| `570F5602 05 {1|2}` | alert tone on / off |
| `570F5602 06 {1|2}` | touch buttons also switch the backlight on / off |
| `570F5603 {7 B}` | alert settings |
| `570F5604 {1|2}` | unit °C / °F |
| `570F5605 {t} {h} {tenths}` | calibration: `t` = bit 7 if ≥ 0, plus whole degrees; `h` = bit 7 if ≥ 0, plus the absolute humidity offset; `tenths` = temperature tenths. Range **(?)** |
| `570F5607` | silence the active alert |
| `570F5609 {v}` | panel brightness (slider in the app, range **(?)**) |
| `570F560C 00 00` / `570F560C 00 01 {12h} {style}` / `570F560C {type} {MAC 6 B}` | screen source: own reading / clock / another meter |
| `570F560E {0|1}` | rounded values off / on (needs Bluetooth firmware ≥ 10, Wi-Fi firmware ≥ 9) |
| `570F560F04 {en} {sh} {sm} {eh} {em}` | do-not-disturb |
| `570F560F00 {Unix s 4 B}` then `570F560F01 {sign} {offset s 3 B}` | clock sync: UTC, then the time zone; `sign` 00 for east of UTC, 80 for UTC and west; offset = absolute seconds |

### Alert settings (`570F5702` reply bytes 1–7 = `570F5603` payload)

| Byte | Meaning |
|---|---|
| `[0]` | bits 0–2 temperature alert: 0 off, `03` or `04` on (one of them alerts outside the range, the other inside it **(?)**: the app's two code paths disagree on which); bits 4–6 humidity alert: 0 off, `30` or `40` on, same question |
| `[1]` | high temperature: bit 7 = positive, bits 0–6 whole degrees |
| `[2]` | high humidity % |
| `[3]` | bits 4–7 high-temperature tenths, bits 0–3 low-temperature tenths |
| `[4]` | low temperature: bit 7 = positive, bits 0–6 whole degrees |
| `[5]` | low humidity % |
| `[6]` | sound and light, bits 0–1: 0 off, then "flash only" and "flash and sound" **(?)** (which value is which) |

## 3. Hub Mini Matter and Hub 3

### Hub Mini Matter

Same frames as Hub 2 for: status `570F5781`, unit `570F5703` / `570F5604`, status light `570F5701` / `570F5602 01 {1|2|3}` (the only light it has), alert settings `570F5702` / `570F5603`, silence `570F5607`, calibration `570F5704` / `570F5605`, do-not-disturb, clock sync. No panel brightness, screen source or rounded values.

### Hub 3

Plain frames. Settings read `570F7301`, writes `570F7202…`:

| Reply byte of `570F7301` (≥ 12 B) | Write | Meaning |
|---|---|---|
| `[1]` | `570F720201 {id}` | language: 0 Chinese, 1 English, 2 Japanese, 4 German, 5 French, 6 Italian, 7 Spanish, 8 Dutch, 11 traditional Chinese |
| `[2]` == 1 | `570F720202 {00|01} FF FF` | auto brightness |
| `[3]` | `570F720202 FF {v} FF` | screen brightness 1–100 % |
| `[4]` | `570F720202 FF FF {v}` | button brightness 1–100 % |
| `[5]` == 1 | `570F720203 {00|01}` | key sound |
| `[6]` bit 7 | `570F720204 {bit 7 on + type} FF` | standby screen on; type in bits 0–1: 1 home, 2 clock (3 is a Hub 4 face) |
| `[7]` | `570F720204 FF {s}` | standby after 30 / 60 / 90 / 120 s |
| `[8]` == 1 | `570F720205 {00|01} FF` | wake when someone approaches |
| `[9] & 0x0F` | `570F720205 FF {0x80 + level}` | detection sensitivity (levels **(?)**) |
| `[10]` | `570F720206 {s} FF` | auto dim after 15 / 30 / 60 / 120 s, 0 = never |
| `[11]` == 1 | `570F720206 FF {00|01}` | dim the screen in the dark |

Also on Hub 3:
- 12-hour clock and time style: read `570F570B08` (`[1]` == `80` 12-hour, `[2]` style), write `570F560F06 {80|00} {style}`; the app picks the style from the language.
- Units: read `570F5703`, `[1] & 0x03` 1 °C / 2 °F, bit 2 humidity in g/m³ instead of %. Write `570F5604 {temp unit + 1 + (humidity unit << 2)}`: both units in one byte.
- Calibration and do-not-disturb: the Hub 2 frames.
- Alert settings are written with `570F7203` + 8 bytes (Hub 2 layout; `[6]` = sound level, bit 7 sound on; `[7]` lock alarm). The app reads them only through the cloud **(?)**.
- Button programming (what each Hub 3 button or the dial does: IR devices, Bluetooth devices, scenes) is written over BLE as long frames `570F6206…` / `570F6204…` with a CRC. Not worth repeating in HA: it stays in the app. Button presses and motion are not reported over BLE.

## 4. Hub 2: IR buttons stored on the hub

A Hub 2 can keep IR remotes in its own flash, so that the app can send their buttons over Bluetooth while the hub is offline. The download into the flash itself goes through the cloud while the hub is online; BLE only shows the progress.

| Frame | Meaning | Reply |
|---|---|---|
| `570F57 0801 01` | number of stored remotes | `[1]` count |
| `570F57 0801 02 {index}` | stored remote by index | `[1..11]` remote id, `[12]` bit 0 ready, `[15..18]` data length |
| `570F57 0801 03 {id 11 B}` | stored remote by id | `[1]` bit 0 ready, `[4..7]` length (0 = not stored) |
| `570F57 0802 {n}` | download progress | `[1]` % (255 = none) |
| `570F57 0803` | free space | `[1..2]` × 4096 bytes |
| `570F56 0A01 {id 11 B}` | delete one stored remote | |
| `570F56 0A02` | delete all | |
| `570F56 0B {id 11 B} {start 3 B} {length 2 B}` | send one IR button | |

- Remote id: the cloud id with the dashes removed, read as two-digit **decimal** numbers, one per byte (and written back the same way).
- `start` and `length` per button come from the remote's key map in the cloud record of the remote, not from the hub. So HA can send stored buttons only with the SwitchBot account (the cloud read of the remote list), and only for remotes the app has already stored on the hub.
- Raw IR codes are never sent over BLE: without the stored copy the app uses the cloud.

## 5. Other hubs

- **Hub Mini, original Hub, Hub Plus:** the advertisement has only the pair-mode flag, no data. The Hub Mini accepts the do-not-disturb and clock-sync frames over BLE (`570F570B06`, `570F560F04`, `570F560F00/01`); its light and IR go through the cloud. Not worth a model in HA.
- **AI Hub:** over BLE only Wi-Fi status, IP, network name and the update window: nothing for HA.
- **Hub 4 (model id 1213000, not on sale yet):** the Hub 3 advertisement and settings, always encrypted, plus microphone `570F720208 {00 on|01 off}` and voice volume `570F720209 {1|2|3} A6B2C1`; the settings reply then has `[12]` volume and `[13]` == 0 voice on.

## 6. What ha_switchbot_ble does (2026-12-13)

| Feature | Source | Entity | Notes |
|---|---|---|---|
| Temperature, humidity | advertisement `[13..15]` | sensors | sensor flag not checked (Bugs 1, 2) |
| Light level, illuminance | advertisement `[12]` | sensors | Hub 3 mask (Bug 3); lux from our own table |
| Motion (Hub 3) | advertisement `[16]` bit 7 | binary sensor | not in the app (Bug 4) |
| Everything in sections 2–4 | | | not implemented |

## 7. Dangerous commands (never send)

Wi-Fi set-up `570F01…` / `570F02…` / `570F03` / `570F0C…` / `570F10…`, firmware update `570F0A…`, automatic-update window `570021…`, factory reset `57000D04`, Matter pairing `57004D20…`, deleting stored remotes `570F560A…` (only on an explicit user action), Hub 3 button programming `570F62…`.

## 8. Open questions

- Which of `03` / `04` (temperature) and `30` / `40` (humidity) alerts outside the range, and what alert state 3 in the advertisement means.
- Sound / light values 1 and 2 in the alert settings.
- Calibration and panel brightness ranges; Hub 3 sensitivity levels.
- Whether the account key endpoint returns a key for an encrypted Hub 2 / Hub Mini Matter.
- Whether a Hub 3 answers the alert read `570F7303` over BLE.
- Hub 3 motion in `[16]` (Bug 4).
