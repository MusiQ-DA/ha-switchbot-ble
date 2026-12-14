# SwitchBot Color Bulb: app protocol

Product: Color Bulb (`WoBulb`, model `u` / pair mode `U`).

Source: the SwitchBot app 10.12; analysis of 2026-12-11. Nothing was tested on a device. **(?)** marks items that are not proven.

Encryption: none. On / off is the generic `5701` press frame, which carries a password only if the device has one. Every other command is a plain `570F47…` write or `570F48…` read.

**Our code:**
- Library: `sbble/devices/lights/color_bulb.py` (`ColorBulb(LightSettings, LightBase)`; power loss and the sleep timer are the strips' `LightSettings` in `light_base.py`).
- Integration: `catalog/lights.py` (`BULB`), `light.py` (translation key `bulb`).

## 1. Advertisement

Service data `[0] & 0x7F`: `u` (117); pair mode `U` (85).

Manufacturer data (company 2409):

| Byte | Bits | Meaning |
|---|---|---|
| `[6]` | | sequence number |
| `[7]` | 7 | on |
| `[7]` | 0–6 | brightness |
| `[8]` | 7 | sleep timer set |
| `[8]` | 0–2 | mode (1 white, 2 colour, 3 dynamic, 4 loop playing, 5 dynamic, 6 music) |
| `[9]` | 7 | Wi-Fi connected (only if length > 9) |
| `[9]` | 0–6 | brightness in mode 3, which replaces `[7]` (only if length > 9) |
| `[10]` | 2–7 | in mode 4: index of the playing preset |

Ours reads all of it; it needs at least 9 bytes.

## 2. Commands

Writes `570F47…`, reads `570F48…`. Every reply's first byte is the result (success = 01 / 06 / 0C / 80–FE).

### Control

| Frame | Meaning |
|---|---|
| `5701 01` / `5701 02` | on / off |
| `570F4701 12 {bri} {R}{G}{B}` | colour + brightness; brightness 0 is sent as 1 |
| `570F4701 13 {bri} {K 2 B BE}` | white + brightness, 2700–6500 K |
| `570F4701 22 {bri} {RGB}` / `23 {bri} {K}` | preview a colour or white while editing a dynamic preset ("no save") |
| `570F4701 0101 {i}` / `0102 {i}` | apply saved white / colour preset `i` |
| `570F4701 0103 {id}` | play dynamic preset `id` |
| `570F4701 0104` | play the dynamic loop |
| `570F4701 41 01 {fade s 2 B} {type} …` | schedule action with fade (0 = none): type 0 off, 7 white `{bri}{K}`, 8 colour `{bri}{RGB}` |
| `570F4702 {0|1|2}` | power-loss behaviour: previous / on / off |
| `570F4705 {epoch 4 B} {01 on|00 off} {fade>0} {fade s 2 B}` | sleep timer; epoch 0 deletes it. Fade choices: 5 s, 15 s, 30 s, 1, 5, 10, 15, 30, 45, 60 min |
| `57000502 {tz + 12}` | time zone for the usage counters |

### Reads

| Frame | Reply |
|---|---|
| `570F4801` status (≥ 10 bytes) | `[1]` bit 7 on; `[2]` brightness (0 → 1); `[3..5]` RGB; `[6..7]` K BE; `[8]` mode (`FF` → `[10]` if present, else K > 0 ? white : colour); `[9]` preset index in modes ≤ 3 (`FF` = none) |
| `570F4802` | `[1]` power-loss behaviour |
| `570F4805` | `[6..9]` timer epoch, `[10] == 1` turn on (else off), `[12..13]` fade s (if length > 13) |
| `570F480601` usage | `[1..2]` lit minutes today, `[3..4]` Wh today, `[5..6]` / `[7..8]` the same for 7 days, `[9..10]` / `[11..12]` the same for the month (all 2 B BE; the app shows min / 60 h and Wh / 1000 kWh) |
| `570003` | firmware (our current read; the app's firmware page is the shared strip one) **(?)** |

## 3. Presets stored on the bulb

The app keeps white, colour and dynamic presets on the bulb itself and syncs them with the cloud.

| Frame | Meaning | Reply |
|---|---|---|
| `570F480400` | preset counts | `[3]` white, `[4]` colour, `[5]` dynamic |
| `570F48040100` | white presets | `[1]` count, then `{bri}{K 2 B}` per preset |
| `570F480402 {offset}` | colour presets, paged | `[1]` count, then `{bri}{R}{G}{B}` per preset |
| `570F48040301 {index}` | dynamic preset header | `[2]` id, `[3]` speed (rate), `[4]` number of modes, `[5..]` modes + 1 (0 fade in, 1 fade out, 2 display, 3 breath, 4 flash) |
| `570F48040302 {index} {page}` | dynamic preset colours | white `{bri} 00 00 00 {K}` or colour `{bri}{RGB}` entries |
| `570F480404` | loop list | `[1]` count, `[2..]` preset ids |
| `570F4704 01 {slot<<4 \| slot+1} {bri} {K}` | add white preset | result |
| `570F4704 02 {slot<<4 \| slot+1} {bri} {RGB}` | add colour preset | result |
| `570F4704 0301 {id} {n} {rate} {modes+1…}` + `570F4704 0302 …` packets | add dynamic preset | result |
| `570F4704 0303 {id}` / `0601 {i}` / `0602 {i}` | delete a dynamic / white / colour preset | result |
| `570F4704 04 {n} {ids…}` | set the loop | result |

## 4. What ha_switchbot_ble does

- Modes 1 colour temperature, 2 RGB, 3–6 effect (music too: its colour follows the sound); any other value is unknown. The status takes the mode from `[8]` (with the `FF` fall-back) and the preset index from `[9]`. The advertisement gives the mode-3 brightness from `[9]`, the timer flag from `[8]` bit 7 and the mode-4 index from `[10]`. Replies are accepted as 01 / 06 / 0C / 80–FE.
- After a command nothing is read: the sent state is kept. The status is read after a reply that is not accepted, and on a new advertisement sequence except within 10 s of our own command. The firmware (`570003`) is read with the settings (start-up, every 6 h, *Refresh settings*).
- Effects come from the bulb with the settings (`570F480400` `[5]`, one header `570F48040301 {index}` per preset, the loop `570F480404`). Keys: `colorful` (0, the built-in rainbow), `flickering` (1) and `breathing` (2) kept for automations, `preset_N` for the others, `loop` when a loop is saved; `preset_0/1/2` are aliases. Each preset's modes are in the `preset_modes` attribute and in the panel. Playing: `570F4701 0103 {index}` (the list position as the id), `570F4701 0104`.
- Settings: power-loss behaviour, the sleep timer with fade (end time in Unix s), *Refresh settings*, and the usage counters (`570F480601` after the time zone `57000502`): lit time and energy for the last day (enabled), 7 days and month (disabled), without a state class because they are rolling windows.

Open **(?)**: on / off `570F470101/02` (the app sends `570101/02`); brightness-only `570F4701 14` (the app re-sends the colour or white frame); whether ids 1 and 2 are user presets; id == list index after a preset is deleted; mode 5; preset colours (not read); the preset limit; whether the usage day starts at local midnight.

## 5. Not implemented

Transitions through the schedule frame `570F4701 41 01 …` **(?)**, saved white / colour presets, editing presets (stays in the app), music mode (the phone streams levels `570F4708 00 {a}{b}`), groups, cloud schedules, Wi-Fi.
