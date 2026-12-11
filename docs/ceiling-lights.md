# SwitchBot ceiling lights: app protocol

Products: Ceiling Light (`WoCeiling`, model `q`/`Q`), Ceiling Light Pro (`WoCeilingPro`, model `n`/`N`), RGBICWW Ceiling Light (W1162000, app type `WoCeilingLight2`).

Analysis of 2026-12-11. Source: the SwitchBot app 10.12:
- Ceiling Light / Pro: native code (package `impl/ceilinglight`, scan parsers `WoCeilingLightParser` / `WoCeilingLightProParser`).
- RGBICWW Ceiling Light: native device class only (`impl/ceilinglight2`). The controls are a React Native page that is downloaded at run time and not in the APK. The BLE protocol is in the JS codec `assets/jsCode/woCeilingLight2.js` (property list `assets/jsCode/Configuration/CeilingLight2_Propertys.json`), and the advertisement rule is in `assets/jsCode/ble_parse_rule.json`, group `ceilingLight2`.

Nothing was tested on a device. **(?)** marks items that are not proven.

Encryption:
- Ceiling Light / Pro: plain, with no password and no encryption (`BcdSucceedIAction.h` → `DeviceController.O` with the plain frame).
- RGBICWW Ceiling Light: always encrypted (every `writeBle(..., encrypt = true)` in the codec).

**Our code:**
- Library: `sbble/devices/lights/ceiling_light_base.py` (`CeilingLightBase`, the scenes), `ceiling_light.py`, `ceiling_light_pro.py`, `rgbicww_ceiling_light.py` (encrypted, on `rgbic_base`).
- Integration: `catalog/lights.py` (`CEILING`, `RGBICWW_CEILING`), `light.py` (`SwitchbotLightEntity`; `SwitchbotCeilingMainLightEntity` and `SwitchbotCeilingRingEntity` for the RGBICWW Ceiling Light).

## Status (2026-12-11): what is done

Everything below was built from the app and tested on mocks only; **(?)** items still need a real light.

Ceiling Light / Pro:
- Bugs 1-6 are fixed. The advertisement gives on, the light type (`mfr[10]` bit 6), the full brightness byte and the colour temperature, so the night light and the colour temperature need no connection. A new sequence number no longer starts a read. Replies are accepted as 01 / 06 / 0C / 80-FE. Brightness and colour temperature send type `00`. The night frame always carries `14`, and leaving the night light goes back to the last daylight brightness and K. The `MUSIC` mode is removed, and unknown modes give no error.
- On / off now sends 6 bytes, `570F5401 {01|02} FF 01 FF FFFF`, like the app. Ours used to send 5 bytes, one colour-temperature byte short. The table below already showed the app's frame.
- After a command, nothing is read: the sent state is kept. The status is read only after a reply that is not accepted. The firmware (`5702`) is read with the settings (after startup, every 6 h, "Refresh settings").
- Added: the "Night light" switch, the six scenes as effects (`full_light`, `midnight`, `sleeping`, `reading`, `leisure`, `dining`; exact match, first wins, so Reading shows as Full light), and the key sound switch.
- Added, disabled by default **(?)**: the sleep timer (`570F540204 01 {end} {02}`, 0 cancels, the clock is set first with `57000503`) and the power-on state (`570F540302`). The app's 10.12 ceiling pages do not offer either.
- Not done: toggle (`03`), because nothing in the integration uses it. Out of scope: hub, auto modes, Wi-Fi.
- Still open **(?)**: whether type `00` from HA leaves the night light (it should, as in the app); what the advertisement reports as brightness in night mode; the status brightness mask (`& 0x7F` kept, Mismatches); `5702` as the firmware read.

RGBICWW Ceiling Light:
- Library: encrypted device on `rgbic_base`. The ring has colour (`…12 … 00FF`), brightness, the 26 RGBIC effects (same keys as the strips), effect speed and effect read-back. The white light has `09` / `10` / `11`. The parts switch on and off separately with `570F490101 {1 << 7 | ring << 2 | white}`, and the whole light with `5701`. State comes from `570F4A01` and from the advertisement (including the white K at `mfr[10..11]`).
- Integration: two lights under one device, "Main light" (`<device>-main_light`, colour temperature 2700-6500 K) and "Colour ring" (`<device>-ring`, RGB + effects). Also the power-on state, effect speed, timer flag (disabled) and "Refresh settings".
- Not done: the sleep timer with fade (`570F4905` / `570F4A05`). Its action codes come from the RN page, which is not in the APK. Services 844-846, 850, 853 and 854 are not supported, as intended.
- Still open **(?)**: the meaning of the flag bit in `570F490101` (always 1); accepting 0C and 80-FE besides the codec's 01 / 06 / 0E; whether brightness commands switch a part on; which parts `5701 01` switches on; the effect list for W1162000 (taken from the strips, not fetched for this type).

## Summary: our code against the app (analysis before the changes above)

### Bugs
1. **The advertisement colour mode is wrong.** `parse_ceiling` always returns `color_mode: 1`, and 1 is `CeilingLightColorMode.NIGHT`. The advertisement carries the real mode in `mfr[10]` bit 6 (0 = daylight, 1 = night light). The module docstring ("the advertisement always reports colour mode 1") is wrong.
2. **The advertisement colour temperature is dropped.** `mfr[8..9]` (big endian) is the colour temperature. We wait for a connection read instead.
3. **Reply acceptance.** `LightBase._accepted` takes only `0x01`. The app's ceiling actions (`BcdSucceedIAction` → `BleMsgParser.a` → `DeviceEncryptManager.w`) accept `0x01`, `0x06`, `0x0C` and `0x80`–`0xFE` (`DevicePackageManagerKt.b`, same rule as the strips).
4. **Brightness or colour temperature in night mode.** Ours sends light type `FF` ("previous") with an explicit brightness and colour temperature. The app never does this: it always sends an explicit type, either `00` daylight (sliders and scenes, which are only shown in daylight mode) or `01` night. With `FF` the light probably stays in night mode and ignores or keeps the new values **(?)**. HA brightness and colour-temperature changes should send type `00`, as the app does when a scene or slider is used.
5. **`CeilingLightColorMode.MUSIC = 4` does not exist.** The light type is one bit (sun / night). The enum value is dead, but harmless.
6. **Night-light brightness.** `set_night_light(True, brightness)` sends the given brightness. The app always sends `0x14` (20) for the night type (`CeilingCmdGenerator.d`), so the firmware probably ignores other values or caps them **(?)**. `set_night_light(False)` sends 100 %, while the app keeps the last daylight brightness and colour temperature.

### Mismatches (probably harmless, need a device)
- Status brightness: we take `data[2] & 0x7F`, the app takes the full byte. Values are 0–100, so this only matters if bit 7 is ever set **(?)**.
- Firmware: we read `5702` and take `version[2] / 10`. The ceiling actions in the app do not read firmware themselves; the generic firmware read is used **(?)**.
- After every command we send `570F5581` again. The app does not: it updates its state from the bean it sent and from advertisements.
- The app sends the full bean (status + type + channel + brightness + colour temperature) for every change. We send `FF` / `FFFF` placeholders for on / off, which the app also does on its switch action (`CeilingSwitchAction`), so that part matches.

### Missing
- **The night light is not available in HA.** `set_night_light` exists in the library, but no entity uses it, and `is_night_light_on()` is not shown anywhere. The night light is the app's second main button.
- **Key / prompt sound** (`sbVoiceTouch` in the settings): read `570F550301`, write `570F540301 {01 on / 02 off}`.
- **Toggle**: status `03` (`570F5401 03 FF 02 FF FFFF`, used by the Bot/Button "toggle ceiling light" action with the channel set to remote).
- **Built-in scenes** (shown on the control page, sent as daylight + brightness + colour temperature): Full light 100 % 6200 K, Midnight 1 % 2700 K, Sleeping 20 % 2700 K, Reading 100 % 6200 K, Leisure 50 % 2700 K, Dining 70 % 3000 K (English names from the app's strings). They could be HA effects.
- Sleep timer: read `570F550204`, write `570F540204 01 {epoch 4 B} {01 on / 02 off}`.
- Power-loss behaviour: `570F550302` / `570F540302 {0 previous / 1 on / 2 off}`. The frames exist (`StripPowerLossActivity` handles `ceilingTypes` = Ceiling + Pro), but the ceiling settings page in 10.12 does not open that screen, so it may be unsupported in the firmware **(?)**.
- Time sync (`TimeStoneAction`): `57000503 {UTC offset in hours + 12} {epoch seconds, 8 B BE}`. The app sends it on connect; the light needs it for its own timers **(?)**.
- Out of scope: the "auto modes" (wake, sleep, guard, morning, day, night: cloud schedules via `/wonder/devicestatus/v1/userExternal`); the Ceiling Light Pro as a BLE hub (`CeilingHubActivity`); Wi-Fi setup (`/device/deviceStripWifi`).
- **RGBICWW Ceiling Light: nothing beyond advertisements.** There is no catalog entry, no commands and no state read. Section 3 has the complete protocol.

## 1. Advertisements and model identification

### Ceiling Light / Ceiling Light Pro (native parsers)

| Model | Service data `[0] & 0x7F` | Pair mode | App parser |
|---|---|---|---|
| Ceiling Light | `q` (113) | `Q` (81) | `WoCeilingLightParser` (extends the Pro parser) |
| Ceiling Light Pro | `n` (110) | `N` (78) | `WoCeilingLightProParser` |

Both read manufacturer data (company 2409) in the same way:

| Byte | Meaning |
|---|---|
| `[6]` | sequence number (our `refresh_on_sequence`) |
| `[7]` | brightness, full byte (0–100) |
| `[8..9]` | colour temperature, big endian (2700–6500) |
| `[10]` bit 7 | on |
| `[10]` bit 6 | light type: 0 = daylight, 1 = night light |
| `[10]` bit 0 | control channel of the last change (0 / 1 = app; 2 does not fit in one bit, so this is probably "app vs other") **(?)** |

Ours: `isOn` from `[10]` bit 7, brightness from `[7] & 0x7F`, a fixed `color_mode: 1`, and nothing from `[8..9]`.

### RGBICWW Ceiling Light (rule group `ceilingLight2`)

Product code `00 11 BB 10` / `01 11 BB 10` (1162000), as registered in our module.

| Byte | Bits | Property | Meaning |
|---|---|---|---|
| `[7]` | 7 | 10301 | colour ring on |
| `[7]` | 0–6 | 10304 | colour ring brightness |
| `[8]` | 7 | 10309 | timer set |
| `[8]` | 0–3 | 10305 | colour ring mode (2 = colour, 7 = effect) |
| `[10..11]` | BE | 10303 | white light colour temperature |
| `[13]` | 7 | 10300 | white (main) light on |
| `[13]` | 0–6 | 10302 | white (main) light brightness |

Ours (`parse_rgbicww_ceiling`) uses the strip layout. This means `isOn`, `brightness` and `color_mode` are the **colour ring's**, and `main_isOn` / `main_brightness` come from `[13]`, which is correct. The colour temperature at `[10..11]` is only length-checked, not read.

## 2. Ceiling Light / Ceiling Light Pro: commands

All frames are plain (no password). Writes start with `570F54`, reads with `570F55`.

### Light control: `570F5401 {status} {type} {channel} {brightness} {colour temperature 2 B BE}`

| Field | Values |
|---|---|
| status | `01` on, `02` off, `03` toggle |
| type | `00` daylight, `01` night light, `FF` previous (keep) |
| channel | `00` default, `01` app, `02` remote (Bot/Button actions) |
| brightness | 1–100; `FF` = keep. For type `01` the app always sends `14` (20). |
| colour temperature | 2700–6500; `FFFF` = keep |

What the app sends:
- Switch action (home card, widgets): `570F5401 {01|02} FF 01 FF FFFF`. Ours sends the same.
- Control page, any change: the full bean, for example `570F5401 01 00 01 {bri} {cw}`. The type is taken from the last status (bit 6), and the scenes and sliders set `00`.
- Night button: `570F5401 01 01 01 14 {cw}`.
- Bot / Button action: `570F5401 02 FF 02 FF FFFF` (off), `570F5401 03 FF 02 FF FFFF` (toggle); other actions are built from a stored string as on + type + brightness + colour temperature (`CeilingCommonUtils`, line 311).
- Colour-temperature slider range: 2700 + position, max 6500 (`CeilingSeekBarUtils`, `CeilingCommonUtils.o`: `(cw - 2700) / 3800`).

### Status: `570F5581`

The reply is parsed by `CeilingLightMsgParser`:

| Byte | Meaning |
|---|---|
| `[0]` | result (01 / 06 / 0C / 80–FE = success) |
| `[1]` bit 7 | on |
| `[1]` bit 6 | type (0 daylight, 1 night) |
| `[1]` bit 0 | channel |
| `[2]` | brightness |
| `[3..4]` | colour temperature, big endian |

Ours parses the same bits; see Mismatches for the brightness mask.

### Settings

| Frame | Meaning | Reply |
|---|---|---|
| `570F550301` | read key / prompt sound | `[1] == 1` → on |
| `570F540301 {01|02}` | key sound on / off | result |
| `570F550302` | read power-loss behaviour | `[1]`: 0 previous, 1 on, 2 off |
| `570F540302 {00|01|02}` | set power-loss behaviour | result. Not offered on the 10.12 ceiling settings page **(?)** |
| `570F550204` | read sleep timer | `[2..5]` epoch (4 B BE), `[6] == 1` → turn on at the end, else off |
| `570F540204 01 {epoch 4 B BE} {01 on|02 off}` | set sleep timer | result |
| `57000503 {tz + 12} {epoch 8 B BE}` | time sync (`TimeStoneAction`, `FanDelayUtil.e`) | result |

The settings page (`CeilingLightSettingActivity`) has: the key sound, Wi-Fi, device info, the log and feedback. The Pro also has the hub page (`CeilingHubActivity`), which is out of scope.

## 3. RGBICWW Ceiling Light (W1162000): JS codec

The light has two independent parts: a **white main light** (brightness + colour temperature) and an **RGBIC colour ring** (colour, brightness, effects). Every frame is encrypted. A reply counts as accepted if it starts with `01`, `06` or `0E` (`isBleDataSuccess` in `woDevice_property.js`; note `0E` here, not `0C`). The native actions use the wider rule from section 1.

LAN is used for everything except OTA (850), Matter (853 / 854) and the multi-packet effect frames (10310 / 10312). That is not relevant to us.

### Services → frames

| Service | Parameters | Frame | Meaning |
|---|---|---|---|
| 10300 | `0`: 1 on / 2 off | `5701{01|02}` | whole light on / off (the home card sends it for "power", and `isPower` = main **or** colour) |
| 10301 | `0` white, `1` colour, `2` control flag (default 1) | `570F490101 {flag << 7 \| colour << 2 \| white}` | switch the parts separately: each 0 = keep, 1 = on, 2 = off. The quick dialog sends colour toggle `{0:0, 1:1\|2, 2:1}` and white toggle `{0:1\|2, 1:0, 2:1}`. The meaning of the flag bit is unknown **(?)** |
| 10302 | `0` brightness | `570F490109 {bri}` | white brightness |
| 10303 | `0` K | `570F490110 {K 2 B BE}` | white colour temperature |
| 10304 | `0` brightness, `1` K | `570F490111 {bri} {K 2 B}` | white brightness + colour temperature |
| 10306 | `0` brightness | `570F490114 {bri}` | colour-ring brightness |
| 10307 | `0..2` R G B | `570F490116 {R}{G}{B} 00FF` | colour-ring colour |
| 10308 | `0` brightness, `1..3` RGB | `570F490112 {bri}{R}{G}{B} 00FF` | colour-ring brightness + colour |
| 10309 | `0` speed | `570F490D03 {speed}` | effect speed |
| 10310 | `0` style id, `1` colour count, `2` `"r:g:b+r:g:b+…"` | `570F490D01 {id & 0xFF} {(id >> 8 & 0x0F) << 4 \| count} {packet index} {≤ 3 × RGB}` per packet, sent in order, and each reply must be a success | play / upload an effect (same packing as the RGBIC strips) |
| 10311 | – | `570F4A01` | status (below) |
| 10312 | – | `570F4A0D01 {start} 05`, repeated until all colours are read | read the effect's colours: `[1]` high nibble = colour count (0–10), low nibble = style; then RGB × up to 5 |
| 10313 | – | `570F4A0D02` | read the effect: `[1..2]` style id BE, `[3]` speed, `[4]` colour count |
| 10320 | `0` epoch s, `1` colour action, `2` colour fade s, `3` white action, `4` white fade s | `570F4905 {epoch 4 B} {colour action} {colour fade 2 B} {white action} {white fade 2 B}` | sleep timer with fade, per part |
| 10321 | – | `570F4A05` | read the timer: epoch `[6..9]`, colour action `[10]`, colour fade `[11..12]`, white action `[13]`, white fade `[14..15]` (offsets as in the codec **(?)**) |
| property 10320 (power-loss) | read / write | `570F4A02` → `[1]`; `570F4902 {v}` | power-loss behaviour, BLE only (same frames as the strips) |
| 844 / 845 / 846 | – | `570F04`, `570F1302`, `570F0F{pkt}` | Wi-Fi state, IP address, Wi-Fi info: not needed |
| 850 / 853 / 854 | – | `570F0A…`, `57004D01`, `57004D20…` | OTA and Matter: **never send** |

### Status reply `570F4A01` (≥ 11 bytes)

| Byte | Meaning |
|---|---|
| `[1]` bit 7 | colour ring on |
| `[2]` | colour-ring brightness |
| `[3..5]` | colour-ring RGB |
| `[6]` bit 7 | white light on |
| `[6]` bits 0–6 | white brightness |
| `[7..8]` | white colour temperature, BE |
| `[10]` bits 0–3 | colour-ring mode: 2 colour, 7 effect |

The frames match our `rgbic_base` for the colour ring (`570F4901…`, `570F490D…`, `570F4A01` with the same first bytes). The differences are the white-light bytes (`[6..8]`), the separate on/off per part (`570F490101 {mask}`) and the white commands `09`, `10` and `11`.

### Effects

The style ids and colours come from the cloud preset list, as for the RGBIC strips: the RN page asks the cloud, and the APK has no list. The packing is the same as the RGBIC strips (`570F490D01` + speed `570F490D03`), so `docs/light-strips.md` section 5 (26 effects) is the likely list **(?)**. To confirm, run `switchbot-tools/fetch_light_presets.py` with type W1162000 (it has no entry for it yet).

## 4. Proposed HA shape

- **Ceiling Light / Pro**: one light (colour temperature 2700–6500 K). Add:
  - a "Night light" switch, or the effect `night`;
  - the built-in scenes as effects (with app names: Full light, Midnight, Sleeping, Reading, Leisure, Dining);
  - a "Key sound" switch (setting, read with the settings refresh);
  - optionally a power-loss select, marked **(?)**, because the app does not offer it.
- **RGBICWW Ceiling Light**: two lights under one device:
  - "Main light": colour temperature + brightness. Its on / off uses `570F490101` with only the white bits.
  - "Colour ring": RGB + brightness + effects (RGBIC list). Its on / off uses only the colour bits.
  - A power-loss select.
  - Advertisements give both parts' on / off and brightness, the white colour temperature and the ring mode; the status read gives the rest.
