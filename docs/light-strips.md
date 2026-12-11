# SwitchBot light strips: app protocol

Products: Light Strip (legacy, model `r`), Strip Light 3 (W1102001), Floor Lamp (W1102000), RGB Neon Rope Light / "Neon Lamp" (W1102002), RGBICWW Strip Light, RGBICWW Floor Lamp, RGBICWW Light Bars (W1163000), Permanent Outdoor Light, RGBIC Neon Rope Light, RGBIC Neon Wire Rope Light (W1102003-W1102007). Candle Warmer Lamp (W1123000) reuses the floor-lamp frames but is a separate family (`impl/candlelamp` in the app); it is covered here only where it shares them.

Analysis of 2026-12-10. Source: the SwitchBot app 10.12 (native code, packages `striplight`, `floorlamp`, `candlelamp`; advertisement rules in `assets/jsCode/ble_parse_rule.json`). There is no RN plugin for these lights. Nothing was tested on a device. **(?)** marks items that are not proven.

Encryption: the legacy Light Strip is plain; every other model here is always encrypted.

**Our code:**
- Library: `sbble/devices/lights/` (`light_base.py`, `strip_base.py`, `rgbic_base.py`, one module per model).
- Integration: `light.py`.

## Status (2026-12-11)

Done after this analysis (none of it tested on a device; **(?)** items stay open):
- **Bugs 1-6 fixed.** Unknown modes map to UNKNOWN (no exception). Mode 1 (segments) is shown as colour (RGB), as in the app **(?)**. Scenes go out with the current brightness. The floor-lamp family accepts 01/06/0C/80-FE. RGBIC effects send their colours, then the speed once, with the cloud's values. The running scene/effect is read back after start-up, every 6 h and with the *Refresh settings* button. An unknown effect is `None`. CT is reported only with a white mode on CT models. Built-in scenes and effects are data in `sbble/devices/lights/presets.py` (app order, the cloud's colours and speeds). A test parses section 5 of this file against them.
- **Neon Lamp (W1102002)** added: Strip Light 3 protocol, RGB only. `CLOUD_MODELS` now has W1102002/5/6/7 and W1123000.
- **Advertisements:** colour temperature, timer flag and colour preview (the light's `color_preview` attribute) are parsed.
- **Status from replies:** a set command's reply is parsed as the status only for the sub-commands where that is confirmed (03, 14; encrypted family also 11, 12); otherwise the status is read as before.
- **Settings entities** (`catalog/lights.py`): power-on state, off timer (minutes, 0 cancels) with fade, timer running, music mode with sensitivity, scene speed (scene strips), effect speed and music style (RGBIC), LED count (RGBICWW Strip Light, Permanent Outdoor Light, firmware raw ≥ 7), *Refresh settings*. The Candle Warmer Lamp gets power-on state, timer and refresh only.
- **Panel:** a card with the device drawn in its colours, brightness and effect list; demo devices for every family.
- Not done: segment control, custom scenes/effects (app editors), schedules (cloud). The mismatches below are unchanged and need a device.
- Open (?) in the code: legacy timer is an end time and the others a duration; music off returns to the last colour; scene speed resends the running built-in scene; legacy scenes might take 4 colours per packet; the music sensitivity default (100).

## Summary: our code against the app

### Bugs
1. Unknown colour modes raise `ValueError` in `color_mode` (strip enum lacks 1 and 7, RGBIC enum lacks 8-15). Strip Light 3 / Floor Lamp report mode 1 after segment control. Fix: map unknown values to UNKNOWN.
2. Legacy strip scenes (`STRIP_EFFECTS`) hard-code brightness `0x3C` in the header: starting an effect sets 60 %. The app sends the current brightness.
3. `_accepted` takes only `0x01`; the floor-lamp family also answers `0x06`, `0x0C` and `0x80`-`0xFE` for success, so such replies look failed.
4. RGBIC effects: Christmas / Rainbow / Game send the speed frame between colour packets, Sunrise / Sunset send it twice; the app sends all colours, then the speed once. Romance, Starlight, Christmas, Game and Sunset use speed `0x63` (99); the cloud list says 100 (`0x64`). See section 5.
5. The current effect/scene is never read from the device; `get_effect()` only remembers what HA sent (lost on restart, wrong after a change in the app).
6. `color_temp` on the legacy strip returns bytes that mean nothing there.

### Mismatches (probably harmless, need a device)
- On/off: we send `570F490101/02`; the app sends `570101/02` (and toggle `570F490103`).
- Single colour: the app appends two bytes (saved-colour flag + index, `00FF` for a free colour).
- Candle firmware read: app `57000300`, ours `570003`.
- Every set command already returns the status; our extra `570003` + `570F4A01` read after each operation is a wasted round trip.
- Mode 1 (segmented) is shown by the app as colour; we map it to EFFECT **(?)**.
- Neon rope lights: the app reads colour temperature for them, but their pages have no white tab; we treat them as RGB only (matches the pages).

### Missing
- Model W1102002 (RGB Neon Rope Light / Neon Lamp); also missing from `CLOUD_MODELS` with W1102005/6/7 and W1123000.
- Advertisement values we drop: colour temperature (`mfr[16..17]` / `mfr[10..11]`), timer-running flag (`mfr[8]` bit 7), colour preview (`mfr[9..14]`).
- Power-loss behaviour, sleep timer with fade, music mode (sensitivity, RGBIC styles), effect/scene speed, custom scenes/effects, segment control (RGBIC, firmware ≥ 7), bead count (RGBICWW Strip, Outdoor Light), reading back the active effect.
- Effect names differ from the app for three entries: ours `energy` = app "Vitality", `heartbeat` = "Heartthrob", `movie` = "Film" (renaming would break automations that use the old names).
- Schedules are cloud timers: out of scope.


## 1. Advertisements and model identification
Source: SwitchBot Android app 10.12 (jadx, full `base.apk`), rule file `assets/jsCode/ble_parse_rule.json`
(app version 6.25.0 config). Covers the strip-type lights: Light Strip, Strip Light 3, Floor Lamp,
Neon Lamp, Candle Warmer Lamp, RGBICWW Strip Light / Floor Lamp / Light Bars, RGBIC Neon Rope /
Neon Wire Rope Light, Permanent Outdoor Light.

### How the app tells the model

- The app looks at the service data (`fd3d`) first byte without bit 7.
  - A non-zero value is an old one-letter code. The Light Strip is `r` (0x72), or `R` (0x52) in pair mode.
  - A zero value means the model is a 3-byte product number in service data `[4..6]` (big endian). For these, pair mode is service data `[3]` bit 0.
- The product number is the numeric part of the cloud type `W11xxxxx`. Both "normal" and "pair" numbers are the same for every light below (`nb` = `ab` in the rule file).
- Each type is mapped to a rule group in `ble_parse_rule.json`. Every rule in these groups reads the **manufacturer data** (company 2409, `s = 1`). Indexes count from the first byte after the company id, i.e. `[0..5]` are the MAC.
- The legacy Light Strip still uses a hand-written parser (`WoStripParser`), not the rule file.

| Model (app name) | Cloud type | Product no. | Hex (our code) | Rule group | Encrypted commands |
|---|---|---|---|---|---|
| Light Strip | `WoStrip` | — (`r`/`R`) | `r`, `R` | hand parser | no (plain `WoStripDevice` actions) |
| Floor Lamp | `W1102000` | 1102000 | `10 D0 B0` | `floorLamp` | yes |
| Strip Light 3 | `W1102001` | 1102001 | `10 D0 B1` | `floorLamp` | yes |
| **Neon Lamp** ("RGB Neon Rope Light", QC id `qcRGBNeonRopeLight`) | `W1102002` | 1102002 | `10 D0 B2` | `floorLamp` | yes |
| RGBICWW Strip Light | `W1102003` | 1102003 | `10 D0 B3` | `rgbic` | yes |
| RGBICWW Floor Lamp | `W1102004` | 1102004 | `10 D0 B4` | `rgbic` | yes |
| RGBIC Neon Wire Rope Light | `W1102005` | 1102005 | `10 D0 B5` | `rgbic` | yes |
| RGBIC Neon Rope Light | `W1102006` | 1102006 | `10 D0 B6` | `rgbic` | yes |
| Permanent Outdoor Light | `W1102007` | 1102007 | `10 D0 B7` | `rgbic` | yes |
| RGBICWW Light Bars | `W1163000` | 1163000 | `11 BE F8` | `rgbic` | yes |
| Candle Warmer Lamp | `W1123000` | 1123000 | `11 22 B8` | `candle` | yes |

The app also has a `FloorLampEnum` with all ten new lights. That enum drives the home card, icon and quick-control id. All ten use the same encrypted writer (`WoFloorLampSecurityWriter`), the key setup used by the Button/Keypad family. The app keeps no fixed per-model encryption list. The writer always encrypts. Service data bit 7 is not read for these models (the Bot/Fan/Remote parsers do read it).

Not strips, but in the same light family: `W1162000` = RGBICWW Ceiling Light ("ceilingLight2", rule group `ceilingLight2`). This is part of the ceiling-light work.

### Manufacturer data

#### `floorLamp` group (Floor Lamp, Strip Light 3, Neon Lamp)

| Byte | Bits | Meaning |
|---|---|---|
| `[0..5]` | | MAC |
| `[6]` | | not read by the app's rules; we use it as the sequence number **(?)** (the app gets a strip sequence only from cloud property 2207) |
| `[7]` | 7 | on |
| `[7]` | 0-6 | brightness 0-100 |
| `[8]` | 7 | delay (off-timer) running |
| `[8]` | 4-6 | unused by the app **(?)** |
| `[8]` | 0-3 | light mode (see below) |
| `[9..14]` | | colour list, only if the data is ≥ 15 bytes: 8 colours × 6 bits, 2 bits per R, G, B (`(n+1)·64−1` → 63/127/191/255); all-zero entries skipped |
| `[16..17]` | | colour temperature in K, big endian |

#### `rgbic` group (RGBICWW Strip / Floor Lamp / Light Bars, Neon Rope, Neon Wire Rope, Outdoor Light)

The layout is the same as `floorLamp` for `[7]` and `[8]`, with two differences:
- no colour list;
- colour temperature at **`[10..11]`**, big endian.

The neon rope lights get the colour temperature rule as well. The rule file does not separate them from the RGBICWW models.

#### `candle` group (Candle Warmer Lamp)

Only `[7]` (on, brightness) and `[8]` bit 7 (delay). There is no mode and no colour.

#### Light Strip (legacy, `WoStripParser`)

The layout is the same as `floorLamp` for `[7]` and `[8]` (on, brightness, delay, mode) and for the colour list in `[9..14]`. There is no colour temperature. Pair mode is service data `[0]` = `R`.

#### Light mode values (`[8]` bits 0-3)

The app labels them as follows (`LightStripTool.q`, home card):

| Value | Label | Set by |
|---|---|---|
| 1 | (shown as "colour") | segment/step control on Floor Lamp / Strip Light 3 (`FloorLampColorStepFragment` sets 1) |
| 2 | colour | single colour |
| 3 | scene | scenes |
| 4 | music | music mode (neon wire also sets 4) |
| 5 | (shown as "colour") | controller **(?)** |
| 6 | white | colour temperature |
| 7 | effect | RGBIC effects |
| other / 0 | colour | — |

### Our code compared with the app

The model ids match the app for every registered model: `@device` codes `00|01 10D0B0…B7`, `11BEF8`, `1122B8`, and `r`/`R`. In `identify()`, the `service[3:7]` match corresponds to the app's "service `[3]` bit 0 + `[4..6]`".

Mismatches and missing pieces:

1. **Neon Lamp `W1102002` (`10 D0 B2`) is not registered.**
   - It is a full member of the floor-lamp family: same rule group as Strip Light 3, encrypted writer, own `FloorLampEnum` entry, control page `NeonLampControlActivity`.
   - It would be a 3-line module on `StripLight3` (or a sibling class).
   - Its command set (RGB only or RGB+CW) needs parts A–C.
2. **Mode 1 and 7 crash the strip `color_mode`.**
   - `LightStripBase.color_mode` does `StripLightColorMode(value)`. That enum has no 1 and no 7, so the call raises `ValueError`.
   - Strip Light 3 / Floor Lamp (and the Candle via `LightStripBase`, though it overrides) can report mode 1 after segment control.
   - `RgbicLightBase` has 1 and 7, but values 8-15 would also crash in both.
   - Fix: map unknown values to UNKNOWN instead of calling the enum.
3. **Neon rope lights ignore the colour temperature.**
   - `RgbicNeonLightBase` uses plain `parse_strip` and is RGB-only.
   - The app's `rgbic` rule group reads the colour temperature at `[10..11]` for both neon models too.
   - Whether the neon lights really have white/CW needs the command side (parts A–C). Until then this is a question **(?)**.
4. **We never use the colour temperature from the advertisement.**
   - `parse_strip_cw(offset)` only checks the length and drops the value. `color_temp` comes from the state read only.
   - The app shows it straight from the advertisement: `[16..17]` for the floorLamp group, `[10..11]` for rgbic, big endian.
   - The offsets in our length checks (16 → needs 18 bytes, 10 → needs 12) match the app.
5. **The delay flag (`[8]` bit 7) is not parsed** for any strip or the candle. The app shows it as "timer running".
6. **The colour list (`[9..14]`) is not parsed** for the Light Strip, Strip Light 3, Floor Lamp or Neon Lamp. It is the app's preview of the current colours (2-bit per channel). It is optional; HA has no use for it beyond an attribute.
7. **The sequence byte `[6]`** is not read by the app's light rules. `refresh_on_sequence` relies on it changing.
   - This is plausible, because it is the common SwitchBot layout and other open-source implementations do the same.
   - It is not confirmed by the app for lights **(?)**.
8. **Short advertisements are dropped.** If a floorLamp-group advertisement is shorter than 18 bytes, `parse_strip_cw` returns `{}` and the whole advertisement is dropped. The app would still read on/brightness/mode (each rule fails alone). This is minor; real devices should always send the full length **(?)**.
9. **Encryption: no mismatch.**
   - Our `EncryptedDevice` set is Strip Light 3, Floor Lamp, Candle, RGBIC×4, Outdoor, Neon×2. It matches the app's `WoFloorLampSecurityWriter` users.
   - The Light Strip is unencrypted in both.
   - The app does not use service-data bit 7 for these lights. Our `password` flag from bit 7 is only advisory here.

## 2. Floor-lamp family: basic protocol
Source: SwitchBot Android 10.12, decompiled. Native code only:
- `device/impl/floorlamp` (use cases, parser, UI)
- `device/impl/candlelamp`
- `striplight/device/WoStripDevice` (feature gates)
- `protocol/CmdGenerator`
- advertisement rules in `assets/jsCode/ble_parse_rule.json`

Effects, scenes and music are covered in a separate note.

Not covered here: the classic Light Strip (`WoStrip`, unencrypted, `striplight` package). It uses the `570F49`/`570F4A` frames too, but has its own actions.

### Models

The app calls this whole group `floorLampTypes`. All of them are in `encryptDeviceTypes`: every frame goes through the encrypted session (`WoFloorLampBleSecurityWriter`, the same key/IV handshake as the other encrypted devices).

| Code | App type | Our model | Adv model bytes | Control page | Tabs | Parse rule |
|---|---|---|---|---|---|---|
| W1102000 | WoFloorLamp | Floor Lamp | 10 D0 B0 | FloorLampsControlActivity | colour, white, scene, music | floorLamp |
| W1102001 | WoStrip3 | Strip Light 3 | 10 D0 B1 | FloorLampsControlActivity | colour, white, scene, music | floorLamp |
| W1102002 | WoNeonLamp ("RGB Neon Rope Light", quick-control key `qcRGBNeonRopeLight`) | **missing** | 10 D0 B2 | NeonLampControlActivity | colour, scene, music (no white) | floorLamp |
| W1102003 | WoRGBICWWStripLight | RGBICWW Strip Light | 10 D0 B3 | RgbicwwControlActivity | colour (+segments), white, effect, music | rgbic |
| W1102004 | WoRGBICWWFloorLamp | RGBICWW Floor Lamp | 10 D0 B4 | RgbicwwControlActivity | same | rgbic |
| W1102005 | WoRGBICNeonWireRopeLight | RGBIC Neon Wire Rope Light | 10 D0 B5 | RwNeonWireRopeControlActivity | colour (+segments), effect, music (no white) | rgbic |
| W1102006 | WoRGBICNeonRopeLight | RGBIC Neon Rope Light | 10 D0 B6 | RwNeonWireRopeControlActivity **(?)** | same | rgbic |
| W1102007 | WoOutdoorLight | Permanent Outdoor Light | 10 D0 B7 | RgbicwwControlActivity | colour (+segments), white, effect, music | rgbic |
| W1123000 | WoCandleLamp | Candle Warmer Lamp | 11 22 B8 | CandleLampControlActivity (`impl/candlelamp`) | on/off, brightness, timer only | candle |
| W1163000 | WoRGBICWWLightBars | RGBICWW Light Bars | 11 BE F8 | RgbicwwControlActivity | colour (+segments), white, effect, music | rgbic |

The adv model bytes are just the number in the product code (W1102000 → 0x10D0B0). The `isRgbicType` list is W1102003–W1102007 and W1163000. WoFloorLamp, WoStrip3 and WoNeonLamp are "plain" RGB+WW (or RGB only).

Feature gates (`WoStripDevice`):
- **Step control** (per-segment colours): RGBIC types only, BLE firmware version ≥ 7.
- **Bead count setting**: RGBICWW Strip Light and Outdoor Light only, firmware ≥ 7, and only for a home manager.

Wi-Fi: these are Wi-Fi + BLE devices. The app picks a transport per command (BLE, LAN or IoT/cloud), and the frames are the same on all three. Schedules are **cloud timers** (`timerID`, `utcTime`, repeat days, actions), not BLE.

### Advertisement (manufacturer data, after the 6-byte MAC)

From `ble_parse_rule.json`:

| Byte | Bits | floorLamp rule | rgbic rule | candle rule |
|---|---|---|---|---|
| `mfr[6]` | | sequence (ours, by convention) | same | same |
| `mfr[7]` | 7 | on | on | on |
| `mfr[7]` | 0-6 | brightness % | brightness % | brightness % |
| `mfr[8]` | 7 | delay (timer) running | same | same |
| `mfr[8]` | 0-3 | mode (see below) | mode | — |
| `mfr[9..15]` | | 2-bit-per-channel colour preview list (`StripLightColorListParser`, needs ≥ 15 B) | — | — |
| `mfr[10..11]` | | — | colour temperature K, BE | — |
| `mfr[16..17]` | | colour temperature K, BE | — | — |

The colour preview packs each colour as 3 × 2 bits. Each 2-bit value v maps to the channel value 64·(v+1)−1. An all-zero triple is skipped. The app only uses it for the home-card gradient.

### Modes (status `[10]`, advertisement `mfr[8] & 0x0F`)

| Value | Meaning (app tab, `LightStripTool.q`) |
|---|---|
| 1 | segmented colour (step control). The app shows the colour tab for it. |
| 2 | single colour |
| 3 | scene |
| 4 | music |
| 6 | white (colour temperature) |
| 7 | RGBIC effect |
| other | shown as colour |

### Frames

All writes are `570F49…` and all reads `570F4A…`, except the generic ones.

A reply counts as OK when `[0]` is 0x01, 0x06 or 0x0C, or when bit 7 is set and the byte is not 0xFF (`DeviceEncryptManager.w`).

| Frame | Payload | Reply / notes |
|---|---|---|
| `570101` / `570102` | on / off (`CmdGenerator.a(action)`: `57 01 <action>` without a password) | Used by the card and by the Candle Warmer Lamp. The action is 1 = on, 2 = off. |
| `570F490103` | toggle | Reply is the status frame (below) |
| `570F490114 LL` | brightness 0-100 | Reply is the status frame |
| `570F490111 LL KKKK` | colour temperature: brightness, then Kelvin BE. The UI slider starts at 2700 K; the top end is not in code, probably 6500 **(?)**. | Reply is the status frame |
| `570F490112 LL RR GG BB PF II` | single colour: brightness, RGB, then `PF` = 1 if `II` is a saved-colour index, `II` = index (0xFF = custom colour, sent with `PF` 0) | Reply is the status frame |
| `570F4A01` | **colour status** | `[1]` bit 7 on; `[2]` brightness; `[3..5]` RGB; `[7..8]` colour temperature BE; `[9]` saved-colour index; `[10]` mode. Candle: only `[1]` and `[2]`, reply length ≥ 3; others ≥ 11 (≥ 12 in the RN sync path). |
| `570F4A0700` | basic status (Floor Lamp, Strip Light 3, Neon Lamp) | `[1]` = 1 on; `[2]` mode; `[3]` colour index; `[4]` brightness; `[5]` speed; `[6]` music sensitivity; `[8]` firmware version (≥ 9 B) |
| `570003` | firmware info, `[2]` = version | Candle sends `57000300` (4 bytes) instead |
| `570F4A02` | power-loss behaviour read | `[1]`: 0 = previous state, 1 = on, 2 = off |
| `570F4902 SS` | power-loss behaviour write | same values |
| `570F4A05` | timer (delay) read | `[6..9]` seconds BE, `[10]` = 1 → turn on at the end (else off), `[11]` fade flag **(?)**, `[12..13]` fade seconds BE (if length > 13). `[1..5]` unknown **(?)** |
| `570F4905 TTTTTTTT SS FF RRRR` | timer write: seconds BE (hour × 3600 + min × 60; 0 deletes), target 1 on / 0 off, fade flag 1 if rate > 0, fade seconds BE | Fade choices: 0, 5, 15, 30, 60, 300, 600, 900, 1800, 2700, 3600 s |
| `570F4A03` | bead (LED group) count read | `[1]` in 1-72 |
| `570F4903 NN` | bead count write, 1-72 | RGBICWW Strip Light and Outdoor Light only |
| `570F490C01` | enter step (segment) mode | |
| `570F490C03` | clear all segment colours (all black) | |
| `570F490C02 RR GG BB FL i…` | colour a list of segment indexes: `FL` = bit 7 last frame, bits 0-6 = number of indexes in this frame; at most 8 indexes per frame over BLE (one frame with `count|0x80` over IoT) | Neon Wire Rope: the index list is chunked by 8 |
| `570F490B FL (RR GG BB)×≤4` | write the whole segment list: `FL` = bit 7 last frame, bits 0-6 = start index; 4 colours per frame over BLE (40 per LAN packet) | |
| `570F4A0B SS NN` | read segment colours from start `SS`, `NN` ≤ 5 per request (BLE) | `[1+3i..3+3i]` RGB |
| `570F4A0B00 NN` | the same, all `NN` in one go (IoT) | |
| `57004D01` | Matter bound? | `[1]` = 1 bound |
| `570F04`, `570F0F <seq>`, `570F1302` | Wi-Fi status, Wi-Fi name (paged), IP | Not needed for BLE |

Default segment counts when the bead count is unknown (`StepCtrlCase.t`):

| Model | Segments |
|---|---|
| RGBICWW Floor Lamp | 21 |
| Light Bars | 12 |
| Neon Wire Rope | 36 |
| Neon Rope | 60 |
| Outdoor Light | 72 |
| RGBICWW Strip | 40 |

Every set command (toggle, level, colour temperature, colour) is answered with the full colour-status frame. The app parses that reply instead of reading the status again. The on/off `5701xx` reply is not parsed.

### Compared with our code (`sbble/devices/lights`)

#### Bugs / mismatches

1. **Reply acceptance:** `LightBase._accepted` accepts only `0x01`. The app also accepts `0x06`, `0x0C` and `0x80`–`0xFE`. Core `OK` has 01/06/0E. A 06 or 0C reply makes our `_read_all` return None (no update), and turn on/off reports failure.
2. **On/off frame:** we send `570F490101` / `570F490102`. The app sends `570101` / `570102`, and the toggle is `570F490103`. Our frames are probably valid (the sub-command 01/02/03 family), but the app never sends them for these models **(?)**.
3. **Single colour:** we send 9 bytes (`570F490112 LL RR GG BB`). The app always appends `PF II`, which is `00 FF` for a custom colour. The firmware may read 2 garbage bytes or reject the frame **(?)**. Safer to append `00FF`.
4. **Candle firmware read:** the app sends `57000300`, we send `570003`. Unknown whether the candle answers the 3-byte form **(?)**.
5. **Extra round-trip:** after each set command we read `570003` + `570F4A01` again. The set reply already is the status frame, so we could parse it, as the app does.
6. **Advertisement colour temperature not read:** `parse_strip_cw` only checks the length. The app takes it from `mfr[16..17]` (floorLamp rule) or `mfr[10..11]` (rgbic rule). `color_temp` stays at the 2700 default until a GATT read.
7. **Timer flag:** `mfr[8]` bit 7 is not parsed.
8. **`CLOUD_MODELS`** lacks W1102002, W1102005, W1102006, W1102007 and W1123000, so `Account.devices()` logs "Unknown cloud model" for Neon/Outdoor/Candle.
9. **Mode 1 (segmented):** we map it to EFFECT. The app treats it as colour **(?)**. Our Strip Light 3 / Floor Lamp enum also has 5 "controller", which the app never uses for these models.
10. **Missing model:** W1102002 "RGB Neon Rope Light" (floorLamp rule, RGB only, no white).

#### Correct already

- Brightness `570F490114`, colour temperature `570F490111 LL KKKK` and status `570F4A01` layout (`[1]` on, `[2]` brightness, `[3..5]` RGB, `[7..8]` CW, `[10]` mode) all match.
- Advertisement on/brightness/mode bytes match.
- All models are encrypted.
- Candle: brightness only.
- Neon RGBIC: no white (matches the app).
- RGBICWW: white + RGB.

#### Missing features (app has them)

- Power-loss behaviour (`570F4A02` / `570F4902`): select previous/on/off. The shared settings page shows it for the Candle too (see `docs/candle-warmer-lamp.md`).
- Timer: `570F4A05` / `570F4905` with fade.
- Toggle (`570F490103`).
- Bead count (`570F4A03` / `570F4903`, RGBICWW Strip and Outdoor, fw ≥ 7).
- Segment (step) control (`570F490C01/02/03`, `570F490B`, `570F4A0B`; RGBIC, fw ≥ 7).
- Saved-colour index (`[9]`).
- Speed and music sensitivity in basic status (`570F4A0700`).
- Schedules (cloud only, skip).
- Matter/Wi-Fi info (skip).

## 3. Legacy Light Strip
Source: SwitchBot Android app 10.12, native code. The panel is native and has no RN plugin. Classes:
`striplight/device/*Action`, `striplight/ui/LightStripShowActivity`, `StripSetDelayActivity`,
`StripPowerLossActivity`, `StripAddDynamicActivity`, `striplight/utils/LightStripTool`, the advert parser
`protocol/scan/delegate/WoStripParser`, and `protocol/CmdGenerator.a/c1`.

- Model byte `0x72` (`r`). Byte `0x52` (`R`) means the strip is in pairing mode (service data `[0] & 0x7F`).
- Unencrypted. The commands go over BLE or, through the cloud, over MQTT/Wi-Fi with the same bytes.
- In the app's device enum, the newer encrypted lights (Strip Light 3, Floor Lamp, Candle Lamp, the RGBICWW lights,
  the neon lights and the Outdoor Light) have their own `floorlamp` / `candlelamp` packages. Only this model uses
  `striplight`.

### Advertisement (manufacturer data, company id 2409)

| Byte | Bits | Meaning |
|---|---|---|
| `mfr[6]` | | Sequence number. The app does not use it; we do. |
| `mfr[7]` | 7 | On |
| `mfr[7]` | 0-6 | Brightness 0-100 |
| `mfr[8]` | 7 | A delay (sleep timer) is running |
| `mfr[8]` | 0-3 | Mode (see *Modes*) |
| `mfr[9..14]` | | Only when the payload is ≥ 15 B: a preview of the current colour list. It holds up to 8 colours, each packed as 3 × 2 bits (R, G, B) in a continuous 48-bit stream starting at `mfr[9]` bit 7. A channel value `c` decodes to `(c+1)*64-1`. A colour with all three channels 0 is "no colour". |

### Modes

The same codes appear in `mfr[8] & 0x0F`, in the state reply `[10]` and in basic status `[2]`.

| Code | App label | Legacy strip |
|---|---|---|
| 2 | Colour | yes |
| 3 | Scene (dynamic) | yes |
| 4 | Music | yes |
| 6 | White | not on this model |
| 7 | RGBIC effect | not on this model |
| other | shown as "Colour" | |

The app has no label for 5 ("controller" in other open-source implementations).

### Commands

All writes start with `570F49`, all reads with `570F4A`. A reply starts `01` when accepted.

| Frame | Purpose | Notes |
|---|---|---|
| `5701 01` / `5701 02` | On / off | This is what the home card and multi-control send (`StripSwitchAction`). It is the generic Bot-style press frame. With a device password it becomes `5711 PPPPPPPP 01/02`. |
| `570F4901 03` | Toggle | Sent by the control page power button (`StripSetOnOffAction`). The reply carries the state (see *State reply*). |
| `570F4901 14 LL` | Brightness 0-100 | `StripLevelAction`. The reply carries the state. |
| `570F4901 12 LL RR GG BB FF II` | Single colour | `SetStripSingleColorLevel`. `II` is the index of the selected preset colour, `0xFF` if none. `FF` = 0 if `II` is `0xFF`, otherwise 1. After it the app sets mode 2. |
| `570F4907 02 00 MM LL SS` | Scene header | `MM` = dynamic mode 1-5, `LL` = current brightness, `SS` = speed in seconds (UI slider 0-60, default 1). |
| `570F4907 01 00 NN OO` + RGB… | Scene colours | `NN` = total number of colours, `OO` = index of the first colour in this packet. The app sends 4 colours (12 B) per packet, so `OO` = 0, 4, 8, … The header goes first, then the colour packets. Afterwards the app sets mode 3. |
| `570F4908 01 SM NN OO` + RGB… | Music colours | Same packet layout as the scene colours. `SM` = single / multi colour (`musicSingleOrMore`). |
| `570F4908 02 SM 04 LL 04 SS 00` | Music mode on | `LL` = brightness, `SS` = sensitivity (slider; range **(?)**). The two `04` bytes are constants **(?)**. Afterwards the app sets mode 4. |
| `570F4905 TTTTTTTT AA FF DDDD` | Delay (sleep timer) | `TTTTTTTT` = end time, Unix seconds, BE (the low 4 bytes of an 8-byte long). `AA` 1 = turn on, 0 = turn off. `FF` = 1 if fading. `DDDD` = fade length in seconds, BE: 0 (instant), 5, 15, 30, 60, 300, 600, 900, 1800, 2700, 3600. Cancel = `TTTTTTTT` 0. |
| `570F4902 PP` | Power-loss behaviour | `PP` 0 = restore last state, 1 = on, 2 = off. |
| `570F4901 41 01 00…00` (14 B), `570F4901 42 01 00 00` | Sensor-trigger templates | Used only when binding the strip to a motion / contact sensor's local action (device type 114). Not needed for HA. |

Schedules (`StripScheduleActivity`) and Wi-Fi setup send no BLE strip frames. The schedules are cloud schedules.

### Reads

| Frame | Reply |
|---|---|
| `570F4A01` | State reply: `[1]` bit 7 on, `[2]` brightness, `[3..5]` RGB of the single colour, `[9]` preset colour index (`0xFF` none), `[10]` mode. `[6..8]` unused by the app **(?)**. |
| `570F4A07 00` | Basic status: `[1]` == 1 on, `[2]` mode, `[3]` colour index, `[4]` brightness, `[5]` scene speed (s), `[6]` music sensitivity, `[8]` firmware version (when ≥ 9 B). |
| `570F4A02` | Power-loss: `[1]` = `PP` as above. |
| `570F4A05` | Delay: `[6..9]` end time (Unix s, BE; at or before now = none), `[10]` 1 on / 0 off, `[12..13]` fade s (only when > 13 B). `[1..5]` **(?)**. The app's own parse drops the high fade byte, a bug in the app. |
| `570F4A07 01 OO` | Scene colours, paged: `[1]` single/multi, `[2]` total count `N`, `[3]` offset of this page, `[4]` dynamic mode, `[5..]` up to 5 RGB triples. The app repeats with `OO` += 5 until it has `N` colours. |
| `570F4A08 01 OO` | Music colours, same layout |

The toggle and brightness replies use the state-reply layout (`[1]` bit 7, `[2]`, `[10]`), so the app does not re-read after them.

### Dynamic scene modes (`MM`)

| `MM` | App label |
|---|---|
| 1 | Fade in (gradual) |
| 2 | Fade out |
| 3 | Display (jump) |
| 4 | Breath |
| 5 | Flash |

Limits: at most 50 favourite colours and 100 scenes. Both are stored in the app or cloud, not on the strip.

### Compared with our implementation (`strip_base.py`, `light_base.py`, `light_strip.py`)

Mismatches:

1. **On / off frame.** We send `570F490101` / `570F490102`. The app never sends these. It uses `570101` / `570102`
   (on/off) or `570F490103` (toggle). Users report that ours works, so the firmware probably accepts
   them **(?)**. Safer: use `570101`/`570102`, as the app does.
2. **Colour frame.** We send `570F490112 LL RR GG BB` (9 B). The app appends `FF II`, and for a free colour that is
   `00 FF`. Probably harmless **(?)**. Adding `00FF` would match the app.
3. **Effects force brightness 60 %.** Every `STRIP_EFFECTS` header has `LL` = `0x3C`. The app sends the current
   brightness. Starting an effect therefore changes the brightness.
4. **Effect colour packets** carry 3 colours with offsets 0/3/6. The app sends 4 per packet with offsets 0/4/8.
   Both carry explicit offsets, so ours should still work **(?)**.
5. **Effect state is not read back.** We remember the last effect we sent. The app reads mode `[10]` and, for
   scenes, the colour list (`570F4A07 01`). An effect started in the app or by a schedule shows in HA as no effect
   or a stale effect.
6. **Extra reads.** After every operation we read `570003` and then `570F4A01` (see `_operate`). The reply to
   toggle / brightness already holds the state. The extra round trip is harmless but slower.
7. **`cw` from `data[7:9]`** of the `570F4A01` reply means nothing on this model (no white channel). It is not
   exposed, because `color_modes` = RGB only, but `color_temp` returns junk.
8. **Mode enum.** `StripLightColorMode(x)` raises `ValueError` for codes 1, 7, 8 and 9 (0 maps to 10). The app shows
   unknown codes as "Colour". This is only a crash risk if the firmware ever reports them.
9. **Firmware.** We take it from `570003` `[2]`/10. The app takes the version from basic status `570F4A0700` `[8]`
   **(?)**. Both are probably the same value.

Features in the app that we lack:

- Delay / sleep timer with fade (`570F4905`, read `570F4A05`, advert `mfr[8]` bit 7).
- Power-loss behaviour select (`570F4902`, read `570F4A02`).
- Music mode: on/off, sensitivity, single/multi colours (`570F4908 01/02`).
- Custom dynamic scenes: 5 modes, speed 0-60 s, up to N colours. Our effects are 16 fixed colour lists with fixed
  speed and brightness.
- Scene speed and music sensitivity readout (`570F4A0700` `[5]`, `[6]`).
- Colour-list preview from the advertisement (`mfr[9..14]`) and the delay flag (`mfr[8]` bit 7). Neither is parsed.
- Toggle (`570F490103`). HA does not need it.

## 4. Scenes, effects and music
Source: SwitchBot Android app 10.12 (full jadx decompile, native Kotlin; no RN plugin is involved for these screens).
Packages: `device/impl/striplight` (first Light Strip), `device/impl/floorlamp` (Strip Light 3, Floor Lamp, RGB Neon Lamp)
and `device/impl/floorlamp/rgbicww` (RGBICWW Strip / Floor Lamp / Light Bars, Permanent Outdoor Light, RGBIC Neon Rope / Neon Wire Rope).
Values marked **(?)** are inferred, not proven.

### Which screen each model uses

| Model | Control screen | Scenes `4907` | Effects `490D` | Music `4908` |
|---|---|---|---|---|
| Light Strip (first) | `LightStripShowActivity` | built-in list of 16 + own | – | single/multi colour, fixed style |
| Strip Light 3, Floor Lamp | `FloorLampsControlActivity` | list from the cloud page cache + own | – | single/multi colour, fixed style |
| RGB Neon Lamp (`WoNeonLamp`, not in our catalog) | `NeonLampControlActivity` | yes | – | yes |
| RGBICWW Strip / Floor Lamp / Light Bars, Permanent Outdoor Light | `RgbicwwControlActivity` | – (tab is "Effect") | cloud list + own | 6 styles |
| RGBIC Neon Rope, Neon Wire Rope | `RwNeonWireRopeControlActivity` | – | cloud list + own | 6 styles |
| Candle Warmer Lamp | own `candlelamp` screen | – | – | – |

The screen-to-device mapping follows the route names and the device types each screen checks **(?)**: the dispatcher builds the route string at runtime.

### Colour modes (state byte "mode")

Same numbering for every strip family (from `LightStripTool`):

| Value | Meaning |
|---|---|
| 1 | segmented colour (RGBIC) |
| 2 | single colour |
| 3 | scene |
| 4 | music |
| 6 | white / colour temperature |
| 7 | effect (RGBIC) |

This matches our `StripLightColorMode` / `RGBICStripLightColorMode`.

### Scenes – `570F4907` (Light Strip, Strip Light 3, Floor Lamp, Neon Lamp)

Two-step write. The parameters always go first:

| Frame | Layout |
|---|---|
| parameters | `570F4907 02 00 {anim} {brightness} {rate}` |
| colours | `570F4907 01 00 {count} {offset}` + RGB × n |

- `anim` is the animation of the scene: 0 single colour, 1 fade in, 2 fade out, 3 gradual ("display"), 4 breath, 5 flash (from the scene icons).
- `brightness` is the **current** brightness, 1–100. The app never sends a fixed value.
- `rate` is the speed slider, 0–60. The app labels it in seconds, so it is a period: a higher value is slower.
- `count` is the total number of colours. The app stores up to 200 per scene, but the byte limits it to 255.
- `offset` is the index of the first colour in this packet.
- Packet size over BLE:
  - Light Strip (first): **4 colours** per packet, packets = `count/4 + 1`. When `count` is a multiple of 4 the app sends one extra packet with no colours.
  - Strip Light 3 / Floor Lamp: **3 colours** per packet.
  - LAN/MQTT: all colours in one frame.
- A reply counts as accepted if it starts with 01, 06 or 0C (`FloorLampBleCmdParser`).

#### Built-in scenes (Light Strip)

The list is hard-coded in the app (`LightStripDataUtils.b()`). It is the default until the user saves their own list.

| # | Name | anim | rate | colours |
|---|---|---|---|---|
| 0 | Christmas | 3 | 1 | 6 |
| 1 | Halloween | 5 | 4 | 3 |
| 2 | Sunset | 3 | 60 | 9 |
| 3 | Vitality | 5 | 2 | 6 |
| 4 | Flash | 5 | 2 | 6 |
| 5 | Strobe | 4 | 2 | 3 |
| 6 | Fade | 4 | 4 | 5 |
| 7 | Smooth | 3 | 2 | 7 |
| 8 | Forest | 3 | 6 | 4 |
| 9 | Ocean | 3 | 6 | 7 |
| 10 | Autumn | 4 | 5 | 7 |
| 11 | Cool | 4 | 4 | 6 |
| 12 | Flow | 3 | 2 | 6 |
| 13 | Relax | 3 | 3 | 4 |
| 14 | Modern | 4 | 3 | 6 |
| 15 | Rose | 4 | 4 | 5 |

- Strip Light 3 / Floor Lamp load the scene list from the per-device cloud page cache (`FloorLampApiCache`) instead. Whether the cloud default equals the 16 above is **(?)**.
- A separate list of 10 colour **themes** (Basic, Colorful, Vitality, Ocean, Forest, Flame, Sweet, Angry, Mysterious, Youthful; `LightStripDataUtils.a()`) feeds the colour picker and music colours. Themes are not scenes.

#### Reading the scene back

| Read | Reply |
|---|---|
| `570F4A07 00` (Strip Light 3, Floor Lamp, Neon Lamp) | `[1]` 1 = on, `[2]` mode, `[3]` colour index, `[4]` brightness, `[5]` rate, `[6]` music sensitivity |
| `570F4A07 01 {offset}` | `[1]` single/multi flag, `[2]` total colours, `[3]` offset, `[4]` anim, then RGB from `[5]`: up to 4 colours (Strip Light 3) or 5 (Light Strip) |

- The music colours are read the same way with `570F4A08 01 {offset}`.
- The decompiled branch that picks 07 or 08 is inverted, so which byte goes with scene and which with music is taken from the matching write frames **(?)**.
- The device keeps no scene id. Only anim, rate and colours can be read back. A built-in scene can be recognised by comparing those three.

### Effects – `570F490D` (RGBIC family)

| Frame | Layout |
|---|---|
| colours | `570F490D 01 {id_lo} {(id_hi & 0x0F) << 4 \| (count & 0x0F)} {offset}` + RGB, **3 colours** per packet |
| speed | `570F490D 03 {speed}` |

- The effect id has 12 bits, so at most 15 colours per effect.
- `speed` is 0–255. The app shows it as `round(speed / 2.55)` %.
- The effect frames carry no brightness.
- Read the parameters with `570F4A0D 02`: `[1..2]` effect id (big endian), `[3]` speed, `[4]` colour count.
- Read the colours with `570F4A0D 01 {offset} {n ≤ 5}`: RGB triples from `[2]`.

#### Where the effect list comes from

- The app has **no hard-coded effect list**. `RgbicwwEffectFragment` fetches it per device from the cloud: `POST /wonder/devicestatus/v1/userExternal` with `action: "getColorfulEffect"`, saved back with `updateColorfulEffect`. The list is then cached in shared preferences.
- Ids, colours and speed of the "Recommended" effects are therefore only in that cloud reply, and they could not be checked offline.
- User-made ("Custom") effects choose an animation from a fixed enum (`WoStripDevice.RgbicEffectEnum`):

| id | Name |
|---|---|
| 50 (0x32) | Flow |
| 52 (0x34) | Bounce |
| 53 (0x35) | Breath |
| 55 (0x37) | Overlay |
| 57 (0x39) | Stack |
| 61 (0x3D) | Wave |
| 62 (0x3E) | Flash |
| 63 (0x3F) | Comet |

### Music – `570F4908`

| Family | Mode frame |
|---|---|
| Light Strip, Strip Light 3, Floor Lamp | `570F4908 02 {multi} 04 {brightness} 04 {sensitivity} 00` |
| RGBIC | `570F4908 02 {multi} {style} {brightness} 00 {sensitivity} {style == 0 ? 00 : 02}` |
| colours (all) | `570F4908 01 {multi} {count} {offset}` + RGB. Light Strip packs 4 colours per packet, Strip Light 3 and RGBIC pack 3 |

- `multi`: 0 = single colour, 255 (0xFF) = several colours.
- `sensitivity` is 0–100 %, default 100.
- RGBIC styles (`RgbicMusicEnum`): 0 Beat, 1 Audio Wave, 2 Bloom, 3 Collision, 4 Flow, 5 Energy.
- The meaning of the last byte of the RGBIC frame is unknown **(?)**.
- RGBIC read: `570F4A08 00` returns `[1]` = music style. `570F4A08 01 {offset}` returns `[1]` multi, `[2]` total, `[3]` offset, `[4]` style, then up to 4 RGB from `[5]`.
- The music mode needs the phone microphone. On the device it is only a reaction to sound picked up by its own mic **(?)**: the app sends no audio stream.

### Comparison with our library

- **`STRIP_EFFECTS`** (`strip_base.py`):
  - All 16 entries match the app's built-in scenes byte for byte: anim, rate, colours, count/offset and 3-colour packets. The only difference is the brightness byte.
  - Our parameter frame hard-codes brightness **0x3C (60 %)**, so `set_effect` always forces 60 % brightness. The app sends the current brightness. Fix: substitute the current brightness (or the brightness from the call) into byte 7 of the `0702` frame.
  - Name difference: app "Flash" = our `flashing`.
  - Packets: ours use 3 colours per packet, like Strip Light 3. The first Light Strip app uses 4 per packet. Because the offset is explicit, 3 per packet probably works on the first strip too **(?)**. Not verified on a device.
- **`RGBIC_EFFECTS`** (`rgbic_base.py`):
  - Frame format is correct: 490D01 colours in 3-colour packets, then 490D03 speed. Ids fit 12 bits and counts are ≤ 15.
  - Names, ids and colours **cannot be verified** from the APK, because the list lives in the cloud. These are probably copies of the cloud "Recommended" list.
  - Christmas, Rainbow and Game send the speed between colour packets, and Sunrise and Sunset send the speed twice. The app sends all colours first, then the speed once.
  - Ours never send the `0x32–0x3F` custom animations on their own. They only appear as ids (Romance 0x35 = Breath anim, Lightning 0x34 = Bounce, and so on).
- **Model → list**:
  - Light Strip, Strip Light 3 and Floor Lamp get `STRIP_EFFECTS`. That is correct for Light Strip. For Strip Light 3 and Floor Lamp the app's list comes from the cloud (default probably the same **(?)**).
  - Candle Warmer Lamp has no effects, which is correct.
  - RGBICWW Strip, Floor Lamp, Light Bars, Outdoor Light and the RGBIC neon ropes get `RGBIC_EFFECTS`. That is correct: in the app they have no 4907 scenes, only 490D effects.
- **Reading the current effect**:
  - `get_effect()` only returns the last effect HA itself set. It is lost on restart and wrong after a change in the app.
  - For RGBIC, `570F4A0D02` gives the running effect id. Map it back to a name: exact for any entry in our table.
  - For the 4907 family the device has no id. Read anim, rate and colours with `570F4A0701 …` and match them against `STRIP_EFFECTS`. When the mode byte is not 3 (scene) or 7 (effect), the effect should be None.
- **Missing in our library**: effect/scene speed as a separate control (`490D03`, or the 0702 rate), music mode (all families: on/off, single/multi colour, sensitivity, RGBIC style), custom effects (animation + colours) and music colours.

## 5. Cloud preset lists (downloaded 2026-12-10)

The RGBIC effect list and the scene list of Strip Light 3 / Floor Lamp are not in the APK; the app asks the cloud for them per device. Fetched with `switchbot-tools/fetch_light_presets.py` (account without any light). The server returns the same default lists for an empty `deviceMac` and for the MAC of an unrelated device, so these are the defaults every new light gets. Raw replies: `switchbot-re-notes/light-presets-2026-12-10/`.

| Request (`POST wonderlabs.<region>.api.switchbot.net/wonder/devicestatus/v1/userExternal`) | Reply |
|---|---|
| `{"action": "getColorfulEffect", "deviceMac": …}` | `body.result`: 26 RGBIC effects |
| `{"action": "get", "sceneType": "scene", "deviceMac": …}` | `result` (top level, no `body`): 16 scenes |

Entry fields: `name`, `index` (list order), `mode`, `color` (list of `0xRRGGBB` integers), `rate`, `type` (0 = built-in), scenes also `sceneType` 1.

Frames the app builds from an entry:

- Effect: `mode` is the 12-bit effect id. Colour packets `570F490D01 {id & 0xFF} {(id >> 8) << 4 | count} {offset}` + 3 RGB each, then `570F490D03 {rate}` once (`rate` sent as is, 0-255).
- Scene: `mode` is the animation (`570F4907 02 00 {mode} {brightness} {rate}`), then colour packets `570F4907 01 00 {count} {offset}` + RGB.

Comparison with our tables:

- **Scenes:** all 16 match `STRIP_EFFECTS` byte for byte (only brightness differs, see bug 2). The cloud default for Strip Light 3 / Floor Lamp is the same list as the legacy Light Strip's built-in one, so giving them `STRIP_EFFECTS` is right.
- **RGBIC effects:** all 26 ids and colours match `RGBIC_EFFECTS`. Differences are only the speed frame (order, duplicates, 99 vs 100) listed in bug 4, and three names.

### Default RGBIC effects (26)

RGBICWW Strip Light, RGBICWW Floor Lamp, RGBICWW Light Bars, Permanent Outdoor Light, RGBIC Neon Rope, RGBIC Neon Wire Rope. `id` = cloud `mode` (12-bit effect id, ids 50-63 are also the custom-effect animations), speed = cloud `rate` (byte of `570F490D03`, app shows `round(rate / 2.55)` %). Colours in packet order.

| # | Name (app) | Our key | id | Speed | Colours (RGB) |
|---|---|---|---|---|---|
| 0 | Romance | `romance` | 53 (`0x035`) Breath | 100 | `FF10EE` |
| 1 | Vitality | `energy` | 0 (`0x000`) | 250 | `ED070F` `34FF14` `FFE114` |
| 2 | Heartthrob | `heartbeat` | 2 (`0x002`) | 250 | `FFDEAD` `FE90FD` `FF9E3D` `FCBAFD` |
| 3 | Party | `party` | 3 (`0x003`) | 250 | `FF8A47` `FF524D` `FF4DEE` `4DFF8C` |
| 4 | Dynamic | `dynamic` | 4 (`0x004`) | 250 | `4DFFFB` `4DFF4F` `FFBF4D` |
| 5 | Mystery | `mystery` | 5 (`0x005`) | 250 | `F660F6` `F6D460` `C6F660` |
| 6 | Lightning | `lightning` | 52 (`0x034`) Bounce | 250 | `FFD700` |
| 7 | Rock | `rock` | 9 (`0x009`) | 250 | `B0F660` `6864FC` `FFBC3D` |
| 8 | Starlight | `starlight` | 10 (`0x00A`) | 100 | `FF8C00` |
| 9 | Valentine's Day | `valentine_day` | 12 (`0x00C`) | 250 | `FDE0FF` `FFCC8A` `D7FF8A` |
| 10 | Dream | `dream` | 14 (`0x00E`) | 250 | `A3E5FF` `73F019` `FFA8E5` |
| 11 | Alarm | `alarm` | 62 (`0x03E`) Flash | 250 | `FF0000` |
| 12 | Fireworks | `fireworks` | 17 (`0x011`) | 250 | `FFAA33` `FFE233` `FF5CDF` |
| 13 | Waves | `waves` | 61 (`0x03D`) Wave | 250 | `1E90FF` |
| 14 | Christmas | `christmas` | 56 (`0x038`) | 100 | `DC143C` `228B22` `DAA520` `32CD32` |
| 15 | Rainbow | `rainbow` | 22 (`0x016`) | 250 | `FF0000` `FF7F00` `FFFF00` `00FF00` `0000FF` `9400D3` |
| 16 | Game | `game` | 26 (`0x01A`) | 100 | `D05CFF` `668FFF` `FFEFD5` `FFC55C` |
| 17 | Halloween | `halloween` | 50 (`0x032`) Flow | 100 | `FF8C00` `9370DB` `32CD32` |
| 18 | Meditation | `meditation` | 53 (`0x035`) Breath | 100 | `1E90FF` `9370DB` |
| 19 | Starlit Sky | `starlit_sky` | 13 (`0x00D`) | 100 | `99C8FF` |
| 20 | Sleep | `sleep` | 55 (`0x037`) Overlay | 100 | `FF8C00` `2E4E3E` `3E3E5E` |
| 21 | Film | `movie` | 54 (`0x036`) | 100 | `191970` `4B0082` |
| 22 | Sunrise | `sunrise` | 63 (`0x03F`) Comet | 250 | `FFD700` `FF4500` |
| 23 | Sunset | `sunset` | 57 (`0x039`) Stack | 100 | `FF4500` `FFA500` `483D8B` |
| 24 | New Year | `new_year` | 63 (`0x03F`) Comet | 100 | `FF0000` `FFD700` `228B22` |
| 25 | Cherry Blossom | `cherry_blossom` | 64 (`0x040`) | 100 | `FFB3C1` `FF69B4` |

### Default strip scenes (16)

Light Strip (built into the app as well), Strip Light 3, Floor Lamp. Animation = cloud `mode` (byte 3 of the `570F4907 02 00 …` header), speed = cloud `rate` (0-60, a period in seconds: higher is slower). All entries have `type` 0 and `sceneType` 1.

| # | Name (app) | Our key | Animation | Speed | Colours (RGB) |
|---|---|---|---|---|---|
| 0 | Christmas | `christmas` | 3 gradual | 1 | `009902` `006D0E` `FF0021` `009902` `006D0E` `FF0021` |
| 1 | Halloween | `halloween` | 5 flash | 4 | `FF6A00` `9E00ED` `00EA0F` |
| 2 | Sunset | `sunset` | 3 gradual | 60 | `FF9000` `ED8C04` `DD5800` `FF2E00` `8E0B00` `4F0500` `3F0010` `270056` `140033` |
| 3 | Vitality | `vitality` | 5 flash | 2 | `C5003F` `D9530A` `EC9800` `FFDF00` `008955` `00468B` |
| 4 | Flash | `flashing` | 5 flash | 2 | `0000FF` `00FF00` `FF0000` `FFFF00` `00FFFF` `A020F0` |
| 5 | Strobe | `strobe` | 4 breath | 2 | `FF00E1` `9D70FF` `FF0515` |
| 6 | Fade | `fade` | 4 breath | 4 | `FF5481` `FF00E1` `9D70FF` `FF0515` `FF7FEB` |
| 7 | Smooth | `smooth` | 3 gradual | 2 | `0036FC` `00F6FF` `00ED13` `F6FF00` `FF8300` `FF0800` `FF00E1` |
| 8 | Forest | `forest` | 3 gradual | 6 | `006400` `228B22` `3CB371` `90EE90` |
| 9 | Ocean | `ocean` | 3 gradual | 6 | `4400FF` `0061FF` `007BFF` `009DFF` `00B2FF` `00CBFF` `00E9FF` |
| 10 | Autumn | `autumn` | 4 breath | 5 | `D10035` `922D13` `A16501` `AB9100` `DD8C00` `F4AA29` `E8D000` |
| 11 | Cool | `cool` | 4 breath | 4 | `001A63` `006C9A` `00468B` `009DA5` `0089BE` `4378B6` |
| 12 | Flow | `flow` | 3 gradual | 2 | `FF00D8` `E100FF` `AA00FF` `7F00FF` `5000FF` `1900FF` |
| 13 | Relax | `relax` | 3 gradual | 3 | `FF8C00` `FF7200` `FF1D00` `FF5500` |
| 14 | Modern | `modern` | 4 breath | 3 | `89231A` `5F8969` `829E5A` `BCB05E` `EDBE5A` `FF9D60` |
| 15 | Rose | `rose` | 4 breath | 4 | `FF1969` `BC215F` `7C0225` `600C2B` `35040C` |
