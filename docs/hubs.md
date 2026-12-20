# SwitchBot hubs: app protocol

Products:
- Hub 2 (`WoHub2`, model `v` / pair mode `V`);
- Hub 3 (manufacturer-data model id 1096000);
- Hub Mini Matter (`WoLinkMatter`, model `%` / pair mode `0x05`);
- Hub Mini (`WoLinkMini`, model `m` / pair mode `M`), the original Hub (`l` / `L`) and Hub Plus (`p` / `P`): pair-mode flag only, see section 5;
- AI Hub and the coming Hub 4 (model id 1213000): section 5.

Analysis of 2026-12-13, implementation 2026-12-20. Source: the SwitchBot app 10.12, both its native code and the device panels it downloads (Hub 2, Hub 3, Hub Mini Matter). Nothing was tested on a device; the owner has no hub. **(?)** marks items that are not proven.

Out of scope and only named here: Wi-Fi set-up and scanning, firmware updates (including the automatic-update window), Matter pairing and status, factory reset, cloud-only features (scenes on the touch buttons, IR remotes sent through the cloud, Hub 3 alarm clocks, Hub 3 lock binding, Hub 4 AI voice).

**How the app picks the path.** Every hub setting below is sent over Bluetooth when the phone sees the hub's advertisements and the hub is not reachable over the cloud; otherwise the same frame goes through the cloud. So all of these frames work over BLE.

**Encryption.**
- Hub 2 and Hub Mini Matter: encrypted when service data `[1]` bit 5 is set (newer firmware; the app also assumes it from Bluetooth firmware version 50 up). Plain otherwise.
- Hub 3: plain.
- Hub 4: always encrypted.

**Reply check.** The first reply byte is the result: `01`, `06` and `0E` are success (`0C` too for the Wi-Fi read).

**Our code:**
- Library: `sbble/devices/hubs/` (`hub_base.py`: advertisement, `HubCommands` shared by all three, `SensorHub` for Hub 2 / Hub Mini Matter; `hub2.py`, `hub3.py`, `hub_mini_matter.py`).
- Integration: `catalog/climate.py` (`hub2` connectable, `hub3` and `hubmini_matter` passive and connectable); settings read after start-up and every 6 h; calibration in the panel.

## Summary: our code against the app

Status of 2026-12-20: everything below was built from the app and tested only with mocks and the panel demo; no hub was available. The settings are beta.

### Fixed
1. **Sensor-cable flag (Hub 2, Hub Mini Matter)** and **sensor-error flag (Hub 3)**, `[12]` bit 5: temperature and humidity are unknown while it is set, and a diagnostic problem sensor shows it. With the flag, a real 0.0 °C / 0 % reading is no longer dropped.
2. **Hub 3 light level**: `[12] & 0x1F`, capped at 10, as in the app.

### Kept on purpose
- **Hub 3 motion** (`[16]` bit 7): the app reads nothing past byte 15 **(?)**. It has been in the integration since its first release; it stays until a real Hub 3 confirms or refutes it.
- Light level to lux uses our own table; the app shows only the level.

### Added
- Advertisement: temperature and humidity alert states, the unit shown on the hub, the encryption flag.
- Hub 2 and Hub Mini Matter: the settings of section 2 / 3 (section 6 lists them), with encryption on newer firmware.
- Hub 3: the settings of section 3 except the alerts.
- Hub 2: the IR remotes the app stored on the hub (section 4), sent over Bluetooth with `remote.send_command`. The remote list and key maps come from the SwitchBot account (when the hub's key is fetched, or with Reconfigure).

### Not done
- Alert settings are read only (which value alerts inside / outside the range, and the sound / light values, are open: section 8).
- Hub 3 alerts (`570F7203`): the app reads them only through the cloud **(?)**.
- Screen source "another meter" on Hub 2 (needs the other meter's MAC): shown, chosen in the app.
- Copying remotes onto the hub, and deleting them: left to the app.
- Out of scope: Wi-Fi, firmware updates and the update window, Matter, reset, cloud-only features, Hub 3 button and dial programming, the other hubs (section 5).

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
| `[9] & 0x0F` | `570F720205 FF {0x80 + level}` | detection sensitivity: 1 low, 2 medium, 3 high (the app's slider, 2 by default) |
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
| `570F57 0801 02 {index}` | stored remote by index | `[1..11]` remote id, `[12]` bit 0 incomplete copy, `[15..18]` data length |
| `570F57 0801 03 {id 11 B}` | stored remote by id | `[1]` bit 0 incomplete copy (the app deletes it and copies it again), `[4..7]` length (0 = not stored) |
| `570F57 0802 {n}` | download progress | `[1]` % (255 = none) |
| `570F57 0803` | free space | `[1..2]` × 4096 bytes |
| `570F56 0A01 {id 11 B}` | delete one stored remote | |
| `570F56 0A02` | delete all | |
| `570F56 0B {id 11 B} {start 3 B} {length 2 B}` | send one IR button | |

- Remote id: the cloud id (`01-202612201234-56789012`, made-up example) with the dashes removed, read as two-digit **decimal** numbers, one per byte (and written back the same way).
- `start` and `length` per button come from the remote's key map in the cloud record of the remote (`key:start:length;…`), not from the hub. So HA can send stored buttons only with the SwitchBot account (the cloud read of the remote list), and only for remotes the app has already stored on the hub.
- Raw IR codes are never sent over BLE: without the stored copy the app uses the cloud.
- Cloud remote list: `GET wonder/remote/v2/getremote` (no body) answers every remote of the account: `remoteID`, `remoteName`, `type`, `parentHubMac`, `offLineCommandEnable` (stored on the hub for offline use), `keyMap`. The app offers storing only for remotes with a key map, whose type is not 9 or 15–27 **(?)** (which devices these types are is not known).

## 5. Other hubs

- **Hub Mini, original Hub, Hub Plus:** the advertisement has only the pair-mode flag, no data. The Hub Mini accepts the do-not-disturb and clock-sync frames over BLE (`570F570B06`, `570F560F04`, `570F560F00/01`); its light and IR go through the cloud. Not worth a model in HA.
- **AI Hub:** over BLE only Wi-Fi status, IP, network name and the update window: nothing for HA.
- **Hub 4 (model id 1213000, not on sale yet):** the Hub 3 advertisement and settings, always encrypted, plus microphone `570F720208 {00 on|01 off}` and voice volume `570F720209 {1|2|3} A6B2C1`; the settings reply then has `[12]` volume and `[13]` == 0 voice on.

## 6. What ha_switchbot_ble does

All settings are read after start-up and every 6 h (and with the refresh button). Writes are beta: built from the app, not tested on a hub.

| Feature | Source | Entity | Notes |
|---|---|---|---|
| Temperature, humidity | advertisement `[13..15]` | sensors | unknown while `[12]` bit 5 is set; 0.0 °C / 0 % kept (the flag, not the all-zero check, marks a missing sensor) |
| Sensor cable missing (Hub 2, Hub Mini Matter) / sensor error (Hub 3) | advertisement `[12]` bit 5 | problem binary sensor `climate_sensor_fault` (diagnostic) | tells why the readings are unknown |
| Temperature and humidity alert state | advertisement `[13]` bits 6–7 / 4–5 | enum sensors `temperature_alert`, `humidity_alert` | state 3 shown as `other` **(?)** |
| Light level, illuminance | advertisement `[12]` bits 0–4 | sensors | Hub 3 capped at 10 as in the app; lux from our own table |
| Motion (Hub 3) | advertisement `[16]` bit 7 | binary sensor | not read by the app **(?)**: kept until a real Hub 3 confirms or refutes it |
| Unit shown on the hub, encryption flag | advertisement `[15]` bit 7, service data `[1]` bit 5 | data only (`temperature_unit`, `encrypted`) | |
| Status light (Hub 2, Hub Mini Matter) | `570F5701` / `570F5602 01` | select `status_light` | beta: write not tested on a hub |
| Reading backlight, touch-button light, auto brightness, alert tone, touch buttons switch the backlight (Hub 2) | `570F5701`, `570F5781` / `570F5602 02..06` | switches | beta; the alert tone reuses `alarm_sound` |
| Panel brightness (Hub 2) | `570F5706` / `570F5609` | number 1–100 % | read and available only while auto brightness is off; range from the app's slider |
| Screen source (Hub 2) | `570F5709` / `570F560C` | select `screen_source` | own reading / clock (12 h flag and style kept from the read); another meter shown, but chosen only in the app (needs its MAC) |
| Rounded values (Hub 2) | `570F570C` / `570F560E` | switch | only created when the firmware answers the read |
| Temperature unit | `570F5703` + advertisement / `570F5604` | select `temperature_unit` | beta |
| Calibration | `570F5704` / `570F5605` | panel, "Sensor correction" → stored in the device | the meters' bytes and range (±20 °C, ±50 %) **(?)**: the app uses the same calibration page as for the meters |
| Do-not-disturb | `570F570B06` / `570F560F04` | switch `dnd_enabled`, times `dnd_start` / `dnd_end` | the hub's local time (the app sends the times as shown and then the time zone) |
| Clock | `570F560F00` + `570F560F01` | button `sync_datetime` | the app sends the offset in whole hours, we send the exact seconds **(?)** |
| Alert active, silence | `570F5781` `[1]` bit 5 / `570F5607` | binary sensor `alarm_active`, button `mute_alarm` | |
| Alert settings | `570F5702` | read only: enabled, limits, `alarm_signal` (raw, disabled) | writing waits for the open questions (section 8) |
| Encryption | service data `[1]` bit 5 | | encrypted with the account key only when the hub flags it; the set-up asks for a key only then. Entries without a key keep working while the hub does not encrypt; a hub that starts encrypting (firmware update) is deleted and added again with its key. Whether the account returns a hub key is not confirmed **(?)** |
| Hub 3 settings | `570F7301` / `570F7202…` (`FF` for the fields left alone) | selects `language`, `standby_view`, `standby_time`, `detection_sensitivity`, `auto_dim`; switches `auto_brightness`, `beep_enabled` (key sound), `standby_screen`, `approach_wake`, `dim_in_dark`; numbers `screen_brightness`, `button_brightness` (1–100 %) | beta. Sensitivity levels 1 low, 2 medium, 3 high: the app's slider. Changing the language restarts the hub |
| Hub 3 12-hour clock | `570F570B08` / `570F560F06` | select `time_format` | the time style is kept from the read |
| Hub 3 units | `570F5703` / `570F5604` | selects `temperature_unit`, `humidity_unit` (% / g/m³) | written together in one byte |
| Hub 3 calibration, do-not-disturb | as Hub 2 | panel, `dnd_*` | no clock sync: not in the app's Hub 3 page |
| Hub 3 alerts | `570F7203` | | left out: the app reads them only through the cloud **(?)** |
| IR remotes stored on Hub 2 (section 4) | account remote list; `570F57 080103` / `570F56 0B` | remote `stored_remotes`: `remote.send_command` with `device` = remote name (or id), `command` = key names; attribute `remotes` lists them | beta, not tested on a hub. Read from the account when the hub's key is fetched, or with Reconfigure (also for hubs without encryption). Each send asks the hub first whether it holds the remote complete; a missing or incomplete one is an error, never deleted. Key names are the key map's as the account gives them **(?)**: for the app's ready-made remotes they may be codes, not labels |

## 7. Dangerous commands (never send)

Wi-Fi set-up `570F01…` / `570F02…` / `570F03` / `570F0C…` / `570F10…`, firmware update `570F0A…`, automatic-update window `570021…`, factory reset `57000D04`, Matter pairing `57004D20…`, deleting stored remotes `570F560A…` (only on an explicit user action), Hub 3 button programming `570F62…`.

## 8. Open questions

- Which of `03` / `04` (temperature) and `30` / `40` (humidity) alerts outside the range, and what alert state 3 in the advertisement means.
- Sound / light values 1 and 2 in the alert settings.
- Calibration range (the meters' ±20 °C / ±50 % assumed); panel brightness 1–100 taken from the app's slider. Hub 3 sensitivity: 1–3 (low, medium, high) from the app's slider, not confirmed on a hub.
- Whether the account key endpoint returns a key for an encrypted Hub 2 / Hub Mini Matter.
- Whether a Hub 3 answers the alert read `570F7303` over BLE.
- Hub 3 motion in `[16]` (Bug 4).
- Stored remotes: whether the key map's key names are readable for the app's ready-made remotes (or codes, with the labels elsewhere in the record), and which remote types 9 and 15–27 are.
