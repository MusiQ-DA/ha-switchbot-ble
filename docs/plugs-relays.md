# SwitchBot plugs and relays: app protocol

Products: Plug Mini (US), Plug Mini (JP), Plug Mini (EU), Plug Mini (IT), Outdoor Plug (EU), Relay Switch 1, Relay Switch 1PM, Relay Switch 2PM, Garage Door Opener.

Source: the SwitchBot app 10.12; analysis of 2026-12-22. Nothing in this analysis was tested on a device; our code has only been tested with mocks. It covers the app itself and the control and settings pages of the encrypted models, which the app downloads at run time. **(?)** marks items that are not proven.

**Our code:**
- Library: `sbble/devices/plugs/` (`plug_base.py`, `plug_mini_base.py` for the US / JP plugs, `relay_base.py` for the encrypted relays, one module per model).
- Integration: `catalog/devices.py` (switches, metering, settings), `catalog/covers.py` and `cover.py` (Garage Door Opener, roller shade on a Relay Switch 2PM), `panel/covers.py` (calibration).

There are two protocols: the plain one of the US / JP plugs (`570f50` / `570f51`, section 5) and the encrypted relay protocol (`570f70` / `570f71`) of all the others.

## 1. Identity

| Model | Product | Code | Encrypted | Supported by us |
|---|---|---|---|---|
| Plug Mini (US) | | `g` / `G` | no | yes |
| Plug Mini (JP) | | `j` / `J` | no | yes |
| Relay Switch 1 | W1083002 | `;` / `0x1B` | yes | yes |
| Relay Switch 1PM | W1083000 | `<` / `0x1C` | yes | yes |
| Relay Switch 2PM | W1083001 | `=` / `0x1D` | yes | yes |
| Garage Door Opener | W1083003 | `>` / `0x1E` | yes | yes |
| Plug Mini (EU) | W1104000 | `?` / `0x1F` | yes | yes |
| Plug Mini (IT) | W1197000 | product id `00 12 43 C8` | yes | yes |
| Outdoor Plug (EU) | W1186000 | product id `00 12 18 D0` | yes | yes |

The encrypted models use the lock handshake with a key id + key from the SwitchBot account (`core/crypto.py`). The product ids are the product numbers in hexadecimal; other models also use a variant with a leading `01` **(?)** for these two.

The app handles Plug Mini (IT) exactly like Plug Mini (EU). It reads the Outdoor Plug's advertisement with the 2PM layout, and its meter has two readings: consumption and generation.

## 2. Advertisement

Manufacturer data (company 2409, after the 6-byte MAC). `mfr[6]` is the sequence number.

### Relay Switch 1 / 1PM, Garage Door Opener, Plug Mini (EU / IT)

| Byte | Bits | Meaning | Read by us |
|---|---|---|---|
| `mfr[7]` | 7 | relay on | yes |
| `mfr[7]` | 5 | switch input; on the Garage Door Opener `1` = door closed, `0` = open | opener only |
| `mfr[7]` | 2 | overload | yes |
| `mfr[7]` | 1 | overtemperature | yes |
| `mfr[7]` | 0 | calibrated | no |
| `mfr[9]` | 0–3 | relay mode (section 4) | relays only |
| `mfr[10..11]` | | power, **0.1 W** units | yes |
| `mfr[15]` | | firmware update progress | no |

### Relay Switch 2PM, Outdoor Plug (EU)

| Byte | Bits | Meaning | Read by us |
|---|---|---|---|
| `mfr[7]` | 7 / 6 | channel 1 / 2 on | yes |
| `mfr[7]` | 3 / 2 | overload channel 2 / 1 | yes |
| `mfr[7]` | 1 | overtemperature | yes |
| `mfr[8]` | 6 | roller mode: calibrated | yes |
| `mfr[8]` | 4–5 | roller mode: `1` = jammed | yes |
| `mfr[8]` | 2–3 | roller mode: motion, 0 still, 1 opening, 2 closing | yes |
| `mfr[9]` | 0–3 / 4–7 | mode of channel 1 / 2; channel 1 = `4` means roller mode | yes |
| `mfr[14]` | 0–7 | roller position, 0 = open, 100 = closed | yes |

The app does not read power from this layout, and neither do we.

### Plug Mini (US / JP), ≥ 12 bytes

| Byte | Bits | Meaning | Read by us |
|---|---|---|---|
| `mfr[7]` | 7 | on | yes |
| `mfr[8]` | 0 | a delay is running | no |
| `mfr[8]` | 2–7 | all zero = the plug needs its clock set | no |
| `mfr[9]` | | network state; we show it, negated, as the Wi-Fi RSSI **(?)** | yes |
| `mfr[10]` | 7 | overload; the power is then not valid | yes |
| `mfr[10..11]` | 0–14 | power, 0.1 W units | yes |

## 3. Relay protocol: state and metering

Accepted reply status: `01`, `06`, `0E`.

### `570f7181`: state

| Byte | Bits | Meaning |
|---|---|---|
| `[1]` | | sequence number |
| `[2]` | 7 / 6 | relay 1 / 2 on |
| `[2]` | 5 / 4 | switch input 1 / 2 (Garage Door Opener: bit 5 = closed) |
| `[2]` | 3 / 2 | overload channel 2 / 1 |
| `[2]` | 1 | overtemperature |
| `[2]` | 0 | calibrated |
| `[3]` | 6 | roller calibrated |
| `[3]` | 2 | overload protection enabled |
| `[4]` | 5–7 | number of schedules |
| `[4]` | 4 | delay of channel 1 running |
| `[4]` | 2–3 / 0–1 | delay action of channel 2 / 1 |
| `[8]` | 0–3 / 4–7 | mode of channel 1 / 2 |
| `[9]` | 1–7 | roller position 0–100 |
| `[10]` | 0–1 | roller motion: 0 still, 1 opening, 2 closing |
| `[14]` | 0 | delay of channel 2 running |

Our code also reads `[16]` as firmware × 10; the app does not use it **(?)**. The app reads the firmware with `57000300`, reply byte `[2]`.

### `570f7106 {what} {now u32} {start of day u32}`: metering

`what`: `00` channel 1, `01` channel 2, `FF` the whole roller motor (2PM in roller mode). On the Outdoor Plug: `00` consumption, `01` generation.

| Byte (`00` / `01`, ≥ 15) | Byte (`FF`, ≥ 17) | Meaning |
|---|---|---|
| `[1..3]` | `[1..4]` | energy today, W·min (÷ 60000 → kWh) |
| `[4..6]` | `[5..8]` | energy yesterday, W·min |
| `[7..8]` | `[9..10]` | time on today, min |
| `[9..10]` | `[11..12]` | voltage, 0.1 V |
| `[11..12]` | `[13..14]` | current, mA |
| `[13..14]` | `[15..16]` | power, 0.1 W |

"Start of day" is the user's **local** midnight, as a UTC time stamp.

## 4. Relay protocol: commands

| Set | Read | Meaning |
|---|---|---|
| `570f7001 {op} {src}` | | switch. `op` = relay 1 + relay 2 × 4, each 0 off, 1 on, 2 toggle, 3 keep |
| `570f7002 01\|02` | `570f7102` → `[1]` 1 on / 0 off | Plug Mini (EU) indicator light on / off |
| `570f7004 {ch1} {ch2}` | in `570f7181` | relay mode, `FF` = keep |
| `570f7005 {ch} {on} {seconds u24} {op}` | `570f7105 {ch}` → `[1]` on, `[2..4]` seconds left, `[5]` op | delayed action; `op` as above, the other channel = 3 |
| `570f700a 00 {invert} {end}` | `570f710a` → `[1]` invert, `[2]` end | roller direction: swap the wall buttons, end 0 = open / 1 = closed; `FF` = keep |
| `570f700c {ch} {type} {seconds u32}` | `570f710c {ch}` → `[1]` type, `[2..5]` seconds, `[6..9]` seconds left | momentary mode: type 0 = door access (switches back by itself after the time), 1 = general, without a time |
| `570f700d …` | `570f710d00` | roller control and calibration (below) |
| `570f700e {time u16} {power u16} {stall u16}` | `570f710e`, same layout from `[1]` | roller calibration limits: time limit, power; obstacle detection: bit 15 enabled, bit 14 action (0 stop, 1 reverse), bits 0–13 power threshold (31–2400 W, default 1000) |
| `570f7010 {ch1} {ch2}` | `570f7110` → `[1]`, `[2]` | state after a power cut: **0 on, 1 off, 2 last state, 3 follow the wall switch** (relays only); `FF` = keep |
| `570f7011 {op} {src}` | | garage door: 1 open, 2 close, 3 toggle |
| `570f7012 00\|01` | `570f7112` → `[1]` | whether the external button may reset the device |
| `570f7013 00\|01` | `570f7113` → `[1]` | roller wall switch: 0 toggle switch, 1 momentary |
| `5709 {n<<4\|5} {on<<7} {days} {hh} {mm} {op}` | `5708 {n<<4\|5}`, same layout from `[1]` | schedule `n`; `days` bit 7 = once, else bits 6–0 = Monday–Sunday; UTC; `57090200` deletes all |

`src` is the source written into the device's history: 1 app, 5 NFC. In the 2PM example `op` `0D` / `0C` switches channel 1 on / off and `07` / `03` channel 2.

**Relay modes:** 0 toggle switch (on / off follow the wall switch), 1 edge switch (every change of the wall switch toggles), 2 detached (the wall switch does not move the relay), 3 momentary, 4 AC roller shade (Relay Switch 2PM).

**Momentary mode in the app:** "general" writes type 1; "auto off" writes type 0 with 1–60 s.

**Garage Door Opener:** the length of the button press is `570f700c 00 00 {seconds u32}`, 1, 2 (default) or 3 s. The opening / closing time (10–120 s, default 15) is kept in the account; the app only uses it as a time-out for "the door did not open / close".

### Settings the app offers

| Model | Settings over Bluetooth |
|---|---|
| Relay Switch 1, 1PM, 2PM | relay mode; from firmware 12 state after a power cut |
| Relay Switch 2PM in roller mode | calibration, obstacle detection; from firmware 22 manual calibration and wall switch type |
| Garage Door Opener | button press length |
| Plug Mini (EU / IT), Outdoor Plug (EU) | indicator light, state after a power cut (0–2) |
| Relays and Garage Door Opener, firmware 22 or newer | restart, factory reset |

State after a power cut depends on the relay mode: 3 only in toggle mode; momentary "auto off" allows only 1 (off).

Commands that exist but whose values the app's own code does not show: overload `570f7008` / `7108`, roller button mode `7009` / `7109`, overtemperature protection `700b` / `710b`, external switch state of the opener `7111`.

### Roller mode of the Relay Switch 2PM

| Frame | Meaning |
|---|---|
| `570f700d00` | stop |
| `570f700d01` / `02` / `03` | calibration: start / finish / leave |
| `570f700d04 {position} {src}` | move to 0 (open) – 100 (closed) |
| `570f700d05` / `06` | move up / down without a calibration |
| `570f700d08`, `10`–`14` | manual calibration (firmware 22 or newer), below |

#### Calibration

Automatic: `01`, then `570f710d00` every second until the result is no longer 0. The time limit is the first value of `570f700e` (default 60 s per run; the app gives up after three times that plus 10 s). When it is done, the user says whether the shade now stands fully open or fully closed; that is written as `end` with `570f700a`. After a time-out the app lets the user raise the limit.

Manual (firmware 22 or newer): `08` enter; `05` / `06` test the direction, a wrong one is corrected by flipping `end` with `570f700a` and reading it back; drive to fully open; `10` set fully open; `11` start closing, timed; stop with `00` at fully closed; `12` set fully closed; `13` start opening, timed; `14` confirm fully open. Finally `invert` swaps the buttons of the wall switch. A stop on the way or a wrong end means starting over with `08`.

`03` leaves either one without saving. With `end` = 1, `05` moves the shade down and `06` up.

`570f710d00` reply:

| Byte | Bits | Meaning |
|---|---|---|
| `[1]` | 7 | calibrated |
| `[1]` | 5–6 | motion: 0 still, 1 opening, 2 closing |
| `[1]` | 3–4 | calibration: 0 running, 1 done, 2 timed out, 3 failed |
| `[2]` | | position 0–100 |
| `[5]` | | calibrated by: 0 not, 1 automatic, 2 manual |
| `[6..7]` / `[8..9]` | | time to close / open fully, 0.1 s |
| `[10]` | | step of the manual calibration **(?)** |

## 5. Plug Mini (US / JP) protocol

| Frame | Meaning |
|---|---|
| `570f500101 80\|00` | on / off; `reply[1]` is `80` when on |
| `570f5002 01\|02`, `570f5102` | indicator light on / off, read |
| `570f5005 {time u32} 01 01 {on<<7}`, `570f5105` | delayed action at a UTC time |
| `570f5106 {now u32} {start of day u32}` | metering, same reply as the relay protocol's 15-byte layout: energy today and yesterday, time on, voltage, current, power |
| `570f5181` | state: `[1]` bit 7 on, `[4..7]` delay end, `[8..11]` delay set at, `[12]` bit 7 delay action, `[13..14]` power (bit 15 = overload) |
| `570f5082 …`, `570f5004 …`, `570f5104 …` | schedules |

Also listed, values not known: state after a power cut `570f5003` / `5103`, overload settings `570f5008` / `5108`.

## 6. What ha_switchbot_ble does

- **Switching** as the app does: `0D` / `0C` with source `01`; the opener is sent source `01` too. The other relay of a 2PM keeps its state.
- **Metering:** Relay Switch 1PM and Plug Mini (EU / IT / US / JP) show the live power of the advertisement. Energy, voltage and current are read when the sequence number changes and every 5 minutes; Relay Switch 2PM and Outdoor Plug (EU), whose advertisements carry no power, are read every 2 minutes. Energy counts from local midnight (the time zone of the Home Assistant process). A switched-off channel shows 0 W / 0 A / 0 V, because the meter keeps its last values. Energy yesterday and time on today are disabled by default.
- **Plug Mini (US / JP):** the plug is disconnected after every meter read. Its advertisements are ignored while connected, because some firmware keeps advertising the old state.
- **Outdoor Plug (EU):** consumption as the usual sensors, plus power and energy generated.
- **Alarms:** overload (all) and overheating (relay protocol) as binary sensors.
- **Settings**, read after startup and every 6 h; one the firmware refuses does not appear, so no firmware version is checked:
  - plugs: indicator light, state after a power cut (0–2; not on US / JP);
  - Relay Switch 1, 1PM, 2PM (per channel): relay mode, auto-off time in momentary mode (0 = general), state after a power cut, limited to what the relay mode allows;
  - Garage Door Opener: button press length.
- **Relay Switch 2PM in roller mode** is one cover instead of two switches: position, stop, motion, jam, the motor's metering, obstacle detection, wall switch type, and both calibrations in the panel. Without a calibration it only opens, closes and stops. When the mode changes, the integration reloads the device.
- **Garage Door Opener:** a cover; unknown until the door contact was reported.

### Not supported

| Feature | Why |
|---|---|
| Choosing or leaving roller mode | the relays drive a motor then; do it in the SwitchBot app |
| State after a power cut in roller mode | it would start the motor |
| Delays, schedules | Home Assistant automations replace them |

## 7. Notes

Up to version 1.1.5:

1. **Plug Mini (EU): the state after a power cut was inverted.** The select showed and wrote *on* for off and the other way round. The device keeps the value it was given, so check the setting after the update.
2. Power, voltage, current and energy were only read when the sequence number changed or once a day.
3. Energy today was reset at UTC midnight.
4. A Relay Switch 2PM in roller mode was offered as two switches.

## 8. Dangerous commands

- `570f7016 00|01`: restart / **factory reset**.
- `570f7007`, `570f5007`: meter calibration.
- `570f0a…`: firmware update. `570f5083`: Wi-Fi reset.
- `570f700d01`, `08`, `10`–`14`: roller calibration, the motor runs. Only sent by the wizard.
- `570f7012 01`: lets 20 quick toggles of the wall switch **factory reset** the device.
- `570f7004` with mode 4, or leaving mode 4: the relays are the two directions of a motor in roller mode.

## 9. Open questions

- Does the sequence number change with the power?
- What the settings of overload and overtemperature protection contain; the app has no page for them.
- Is `mfr[9]` of the US / JP plugs an RSSI or a state?
- Outdoor Plug (EU): which relay bits, modes and meter readings it really has.
- Does the 2PM advertise power in `mfr[10..13]`?
- Is `[16]` of `570f7181` the firmware version?
