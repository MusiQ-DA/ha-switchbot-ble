# SwitchBot Color Bulb: app protocol

Product: Color Bulb (`WoBulb`, model `u` / pair mode `U`).

Analysis of 2026-12-11. Source: the SwitchBot app 10.12, native code:
- package `impl/bulb` (`utlis/BulbCommandUtil`, `action/*`, `ui/*`);
- the status parser `BleMsgParser.i`;
- the scan parser `protocol/scan/delegate/WoBulbParser`;
- names from the app resources (`bulb_mode_list_string`).

There is no RN plugin and no JS codec for the bulb. Nothing was tested on a device. **(?)** marks items that are not proven.

Encryption: none. On / off goes through `CmdGenerator.a(action, password)`, the generic Bot-style frame that carries a password only if the device has one. Every other command is a plain `570F47…` write or `570F48…` read.

**Our code:**
- Library: `sbble/devices/lights/color_bulb.py` (`ColorBulb(LightBase)`).
- Integration: `catalog/devices.py` (`LIGHTS`: `bulb`, light entity only), `light.py`.

## Summary: our code against the app

### Bugs
1. **Unknown modes raise `ValueError`.** `BulbColorMode` has only 1 white, 2 colour and 3 dynamic. The bulb also reports 4 (dynamic loop playing), 5 (dynamic) and 6 (music) (`BulbCommonUtils.n`, `BulbControlActivity.V0`). Both the advertisement (`mfr[8] & 0x07`) and the status read can return them, and `color_mode` then raises.
2. **The status read takes the mode from the wrong byte.** We use `data[10] & 0x0F`. The app uses `[8]`; only when `[8]` is `FF` does it fall back to `[10]` (if the reply is longer than 10 bytes), or else to "white if the colour temperature > 0, otherwise colour".
3. **Reply acceptance.** `_accepted` takes only `0x01`. The app (`BcdSucceedIAction`) accepts `01`, `06`, `0C` and `0x80`–`0xFE`.
4. **The advertisement is rejected below 11 bytes.** The app needs only 9 bytes and reads `[9]` / `[10]` only when they are present.
5. **Brightness in dynamic mode.** In mode 3 the app takes the brightness from `mfr[9] & 0x7F`, not `mfr[7]`. We always read `mfr[7]`.
6. **The effects are presets, not effects.** `570F4701 0103 {id}` plays the dynamic preset with that id (`DynamicSendPresetAction`).
   - Id 0 is the bulb's fixed rainbow: 7 colours red → violet, mode "Fade in", speed 50. The app always shows its own copy (`BulbCommonUtils.q()`).
   - Ids 1, 2, … are the user's own presets, saved on the bulb from the app.
   - So `colorful` (id 0) is real, but `flickering` (id 1) and `breathing` (id 2) only play whatever the user saved in those slots, or fail if the slots are empty **(?)**. The names come from elsewhere: the app calls the transition modes Fade in / Fade out / Display / Breath / Flash, and these are per-preset settings, not preset ids.
7. **The current effect is never read from the bulb.** `get_effect()` only remembers what HA sent. The advertisement gives the mode (3 / 4 / 5); the status read gives the preset index in `[9]` (`FF` = none) for modes ≤ 3.

### Mismatches (probably harmless, need a device)
- On / off: we send `570F470101` / `570F470102`. The app sends `570101` / `570102`. In the app, `570F4701 01 …` is the "send preset" command (`01 01 {i}` white preset, `01 02 {i}` colour preset, `01 03 {i}` dynamic preset, `01 04` play the loop), so our frames are that command without an index. Users report that ours works, so do not change it blindly.
- Brightness only: we send `570F4701 14 {bri}`. The app has no such frame: its brightness slider re-sends the current white (`13 {bri}{K}`) or colour (`12 {bri}{RGB}`) frame. `14` is not in the 10.12 app **(?)**.
- Status brightness: we mask `& 0x7F`; the app takes the full byte and turns 0 into 1.
- After every command we read `570003` + `570F4801` again. The app reads the status only when the page opens, and otherwise relies on advertisements.

### Missing
- **Effect list from the bulb**: number of presets (`570F480400` → `[5]`), then each dynamic preset (`570F48040301 {index}`). See section 3.
- **Loop playing** (`570F4701 0104`, mode 4) and the loop list (`570F480404`, set `570F4704 04 {n} {ids…}`).
- **Saved white / colour presets** (`570F4701 0101 {i}` / `0102 {i}`). These could be HA effects too, but their names live in the cloud, so they are low value.
- **Power-loss behaviour**: read `570F4802` → `[1]`, write `570F4702 {0 previous / 1 on / 2 off}`. Shown in the bulb settings (`/device/deviceStripPowerLoss`).
- **Usage statistics**: read `570F480601`, which gives lit minutes and Wh for the last day, 7 days and month. Before reading, the app sets the time zone with `57000502 {UTC offset in hours + 12}`. These could be HA sensors (hours, kWh).
- **Sleep timer with fade**: read `570F4805`, write `570F4705 …` (section 2).
- **Transitions**: the cloud-schedule action frame `570F4701 41 01 {fade s, 2 B} {07 white {bri}{K} | 08 colour {bri}{RGB} | 00 off}` (`BulbCommandUtil.e`) supports a fade. It might serve HA `transition`, but in the app it is only used inside schedules **(?)**.
- Out of scope: music mode (the phone's microphone does the analysis and streams levels `570F4708 00 {a}{b}`), bulb groups (cloud / MQTT), cloud schedules, Wi-Fi.

## 1. Advertisement (`WoBulbParser`)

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
| `[10]` | 2–7 | in mode 4: index of the playing preset (`WO_BULB_INDEX`) |

Ours: `isOn` and brightness from `[7]`, mode from `[8] & 0x07`; we require ≥ 11 bytes.

## 2. Commands

Writes `570F47…`, reads `570F48…`. Every reply's first byte is the result (success = 01 / 06 / 0C / 80–FE).

### Control

| Frame | App source | Meaning |
|---|---|---|
| `5701 01` / `5701 02` | `BulbSwitchAction` → `CmdGenerator.a` | on / off |
| `570F4701 12 {bri} {R}{G}{B}` | `ColorChangeAction` (`L`) | colour + brightness; brightness 0 is sent as 1 |
| `570F4701 13 {bri} {K 2 B BE}` | `WhiteChangeAction` (`Q`) | white + brightness, 2700–6500 K |
| `570F4701 22 {bri} {RGB}` / `23 {bri} {K}` | `DynamicSendColorNoSaveAction` (`I`, `N`) | preview a colour or white while editing a dynamic preset ("no save") |
| `570F4701 0101 {i}` / `0102 {i}` | `WhiteSendPresetAction` / `ColorSendPresetAction` | apply saved white / colour preset `i` |
| `570F4701 0103 {id}` | `DynamicSendPresetAction` (`E(id, false)`) | play dynamic preset `id` |
| `570F4701 0104` | `E(_, true)` | play the dynamic loop |
| `570F4701 41 01 {fade s 2 B} {type} …` | `BulbCommandUtil.e` | schedule action with fade (0 = none): type 0 off, 7 white `{bri}{K}`, 8 colour `{bri}{RGB}` |
| `570F4702 {0|1|2}` | `StripPowerLossActivity` (`o`) | power-loss behaviour: previous / on / off |
| `570F4705 {epoch 4 B} {01 on|00 off} {fade>0} {fade s 2 B}` | `BulbDelayActivity` (`M`) | sleep timer; epoch 0 deletes it. Fade choices: 5 s, 15 s, 30 s, 1, 5, 10, 15, 30, 45, 60 min |
| `57000502 {tz + 12}` | `BulbUsageActivity` (`Y`) | time zone for the usage counters |

### Reads

| Frame | Reply |
|---|---|
| `570F4801` status (`BleMsgParser.i`, needs ≥ 10 bytes) | `[1]` bit 7 on; `[2]` brightness (0 → 1); `[3..5]` RGB; `[6..7]` K BE; `[8]` mode (`FF` → `[10]` if present, else K > 0 ? white : colour); `[9]` preset index in modes ≤ 3 (`FF` = none) |
| `570F4802` | `[1]` power-loss behaviour |
| `570F4805` (`BulbBleMsgParser`) | `[6..9]` timer epoch, `[10] == 1` turn on (else off), `[12..13]` fade s (if length > 13) |
| `570F480601` usage | `[1..2]` lit minutes today, `[3..4]` Wh today, `[5..6]` / `[7..8]` the same for 7 days, `[9..10]` / `[11..12]` the same for the month (all 2 B BE; the app shows min / 60 h and Wh / 1000 kWh) |
| `570003` | firmware (our current read; the app's firmware page is the shared strip one) **(?)** |

## 3. Presets stored on the bulb

The app keeps white, colour and dynamic presets on the bulb itself and syncs them with the cloud (`getFavoriteBulbWhite` / `getFavoriteColor`).

| Frame | Meaning | Reply |
|---|---|---|
| `570F480400` | preset counts (`BleMsgParser.h`) | `[3]` white, `[4]` colour, `[5]` dynamic |
| `570F48040100` | white presets (`BleMsgParser.E`) | `[1]` count, then `{bri}{K 2 B}` per preset |
| `570F480402 {offset}` | colour presets (`BleMsgParser.j`), paged | `[1]` count, then `{bri}{R}{G}{B}` per preset |
| `570F48040301 {index}` | dynamic preset header | `[2]` id, `[3]` speed (rate), `[4]` number of modes, `[5..]` modes + 1 (0 fade in, 1 fade out, 2 display, 3 breath, 4 flash) |
| `570F48040302 {index} {page}` | dynamic preset colours | white `{bri} 00 00 00 {K}` or colour `{bri}{RGB}` entries (offsets in `getDynamicPreset`) |
| `570F480404` | loop list | `[1]` count, `[2..]` preset ids |
| `570F4704 01 {slot<<4 \| slot+1} {bri} {K}` | add white preset | result |
| `570F4704 02 {slot<<4 \| slot+1} {bri} {RGB}` | add colour preset | result |
| `570F4704 0301 {id} {n} {rate} {modes+1…}` + `570F4704 0302 …` packets | add dynamic preset (`BulbCommandUtil.U`) | result |
| `570F4704 0303 {id}` / `0601 {i}` / `0602 {i}` | delete a dynamic / white / colour preset | result |
| `570F4704 04 {n} {ids…}` | set the loop | result |

For HA, only the reads matter: build the effect list from the dynamic presets (id 0 = the built-in rainbow, others = "Preset N" or the modes, e.g. "Preset 2 (Breath)"), and leave editing to the app.
