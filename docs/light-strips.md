# SwitchBot light strips: app protocol

Products: Light Strip (legacy, model `r`), Strip Light 3 (W1102001), Floor Lamp (W1102000), RGB Neon Rope Light / "Neon Lamp" (W1102002), RGBICWW Strip Light (W1102003), RGBICWW Floor Lamp (W1102004), RGBIC Neon Wire Rope Light (W1102005), RGBIC Neon Rope Light (W1102006), Permanent Outdoor Light (W1102007), RGBICWW Light Bars (W1163000). The Candle Warmer Lamp (W1123000) reuses the floor-lamp frames; it has its own note, [candle-warmer-lamp.md](candle-warmer-lamp.md).

Source: the SwitchBot app 10.12 and the cloud preset lists (fetched 2026-12-10); analysis of 2026-12-10. Nothing was tested on a device. **(?)** marks items that are not proven.

**Our code:**
- Library: `sbble/devices/lights/` (`light_base.py`, `strip_base.py`, `rgbic_base.py`, `presets.py`, one module per model).
- Integration: `light.py`, `catalog/lights.py` (settings entities).

## 1. Identity and transport

- The service data (`fd3d`) first byte without bit 7 is the model code. A non-zero value is a one-letter code: the Light Strip is `r` (0x72), or `R` (0x52) in pair mode. A zero value means the model is a 3-byte product number in service data `[4..6]` (big endian), with pair mode in service data `[3]` bit 0.
- The product number is the numeric part of the cloud type `W11xxxxx`.
- The legacy Light Strip is unencrypted. Every other model here always uses the encrypted session (the same key handshake as the keypads); service data bit 7 is not used for them.
- These are Wi-Fi + BLE devices. The app sends the same frames over BLE, LAN or the cloud. Schedules are cloud timers, not BLE.

| Model | Cloud type | Product no. | Hex | Advertisement layout | Encrypted |
|---|---|---|---|---|---|
| Light Strip | `WoStrip` | — (`r`/`R`) | `r`, `R` | legacy | no |
| Floor Lamp | `W1102000` | 1102000 | `10 D0 B0` | plain | yes |
| Strip Light 3 | `W1102001` | 1102001 | `10 D0 B1` | plain | yes |
| Neon Lamp (RGB Neon Rope Light) | `W1102002` | 1102002 | `10 D0 B2` | plain | yes |
| RGBICWW Strip Light | `W1102003` | 1102003 | `10 D0 B3` | RGBIC | yes |
| RGBICWW Floor Lamp | `W1102004` | 1102004 | `10 D0 B4` | RGBIC | yes |
| RGBIC Neon Wire Rope Light | `W1102005` | 1102005 | `10 D0 B5` | RGBIC | yes |
| RGBIC Neon Rope Light | `W1102006` | 1102006 | `10 D0 B6` | RGBIC | yes |
| Permanent Outdoor Light | `W1102007` | 1102007 | `10 D0 B7` | RGBIC | yes |
| RGBICWW Light Bars | `W1163000` | 1163000 | `11 BE F8` | RGBIC | yes |

What the app offers per model:

| Model | Tabs | Scenes `4907` | Effects `490D` | Music `4908` |
|---|---|---|---|---|
| Light Strip | colour, scene, music | 16 built-in + own | – | single/multi colour |
| Strip Light 3, Floor Lamp | colour, white, scene, music | cloud list + own | – | single/multi colour |
| Neon Lamp | colour, scene, music (no white) | cloud list + own | – | single/multi colour |
| RGBICWW Strip / Floor Lamp / Light Bars, Permanent Outdoor Light | colour (+segments), white, effect, music | – | cloud list + own | 6 styles |
| RGBIC Neon Rope, Neon Wire Rope | colour (+segments), effect, music (no white) | – | cloud list + own | 6 styles |

Feature gates: segment (step) control on the RGBIC models with BLE firmware ≥ 7; the LED (bead) count setting on the RGBICWW Strip Light and the Permanent Outdoor Light, firmware ≥ 7.

## 2. Advertisement

Manufacturer data (company 2409); indexes count from the first byte after the company id, so `[0..5]` are the MAC.

| Byte | Bits | Plain (Floor Lamp, Strip Light 3, Neon Lamp) | RGBIC | Legacy Light Strip |
|---|---|---|---|---|
| `[6]` | | sequence number **(?)**: the app does not read it for lights | same | same |
| `[7]` | 7 | on | on | on |
| `[7]` | 0-6 | brightness 0-100 | same | same |
| `[8]` | 7 | off timer running | same | same |
| `[8]` | 0-3 | mode (below) | mode | mode |
| `[9..14]` | | colour preview (only when ≥ 15 bytes) | — | colour preview |
| `[10..11]` | | — | colour temperature K, BE | — |
| `[16..17]` | | colour temperature K, BE | — | — |

The colour preview is up to 8 colours, each packed as 3 × 2 bits (R, G, B) in a continuous 48-bit stream starting at `[9]` bit 7. A channel value `c` decodes to `(c+1)·64−1`; an all-zero colour is skipped. The neon rope lights carry the colour temperature too, although they have no white tab.

### Modes

The same codes appear in the advertisement (`[8] & 0x0F`), the status reply `[10]` and the basic status `[2]`.

| Value | Meaning |
|---|---|
| 1 | segmented colour (step control); the app shows it as colour |
| 2 | single colour |
| 3 | scene |
| 4 | music |
| 6 | white (colour temperature) |
| 7 | RGBIC effect |
| other | shown as colour |

## 3. Commands

All writes are `570F49…`, all reads `570F4A…`, except the generic ones.

Reply acceptance: the legacy strip answers `01` on success. The encrypted models also answer `06`, `0C`, or any value with bit 7 set except `FF`.

### Control and status

| Frame | Payload | Reply / notes |
|---|---|---|
| `570101` / `570102` | on / off | what the app's home card sends; the reply is not parsed |
| `570F490101` / `570F490102` | on / off (sub-command form) | not sent by the app **(?)**; what we send |
| `570F490103` | toggle | status frame |
| `570F490114 LL` | brightness 0-100 | status frame (encrypted models; the legacy strip too) |
| `570F490111 LL KKKK` | colour temperature: brightness, Kelvin BE (slider from 2700 K; top probably 6500 **(?)**) | status frame |
| `570F490112 LL RR GG BB PF II` | single colour: brightness, RGB, `PF` = 1 if `II` is a saved-colour index, `II` = index (`FF` = custom colour, with `PF` 0) | status frame |
| `570F4A01` | status | `[1]` bit 7 on; `[2]` brightness; `[3..5]` RGB; `[7..8]` colour temperature BE; `[9]` saved-colour index; `[10]` mode |
| `570F4A0700` | basic status (Light Strip, Strip Light 3, Floor Lamp, Neon Lamp) | `[1]` = 1 on; `[2]` mode; `[3]` colour index; `[4]` brightness; `[5]` scene speed; `[6]` music sensitivity; `[8]` firmware (≥ 9 B) |
| `570003` | firmware, `[2]` = version × 10 | the Candle Warmer Lamp is read with `57000300` |

### Settings

| Frame | Payload | Notes |
|---|---|---|
| `570F4A02` / `570F4902 SS` | power-loss behaviour: 0 previous state, 1 on, 2 off | |
| `570F4A05` | timer read | `[6..9]` value BE, `[10]` = 1 turn on at the end (else off), `[12..13]` fade s BE (only when the reply is > 13 B); `[1..5]` unknown **(?)** |
| `570F4905 TTTTTTTT AA FF DDDD` | timer write: value, `AA` 1 on / 0 off, `FF` 1 when fading, fade s BE | value 0 cancels. The legacy strip takes the end time (Unix s), the encrypted models a duration in s **(?)**. Fades: 0, 5, 15, 30, 60, 300, 600, 900, 1800, 2700, 3600 s |
| `570F4A03` / `570F4903 NN` | LED (bead) count 1-72 | RGBICWW Strip Light and Permanent Outdoor Light, firmware ≥ 7 |

### Segments (RGBIC, firmware ≥ 7)

| Frame | Payload |
|---|---|
| `570F490C01` | enter step mode |
| `570F490C03` | clear all segment colours |
| `570F490C02 RR GG BB FL i…` | colour a list of segment indexes; `FL` bit 7 = last frame, bits 0-6 = number of indexes; at most 8 per frame over BLE |
| `570F490B FL (RR GG BB)×≤4` | write the whole segment list; `FL` bit 7 = last frame, bits 0-6 = start index |
| `570F4A0B SS NN` | read `NN` ≤ 5 segment colours from `SS`; RGB from `[1]` |

Default segment counts: RGBICWW Floor Lamp 21, Light Bars 12, Neon Wire Rope 36, Neon Rope 60, Outdoor Light 72, RGBICWW Strip 40.

### Scenes: `570F4907` (Light Strip, Strip Light 3, Floor Lamp, Neon Lamp)

| Frame | Layout |
|---|---|
| parameters (first) | `570F4907 02 00 {animation} {brightness} {speed}` |
| colours | `570F4907 01 00 {count} {offset}` + RGB × n |

- Animation: 0 single colour, 1 fade in, 2 fade out, 3 gradual, 4 breath, 5 flash.
- Brightness is the current brightness, 1–100.
- Speed 0–60, a period in seconds: higher is slower.
- The legacy Light Strip gets 4 colours per packet, Strip Light 3 / Floor Lamp 3.
- Read back: `570F4A0701 {offset}` → `[1]` single/multi, `[2]` total colours, `[3]` offset, `[4]` animation, RGB from `[5]` (4 or 5 per page). The device keeps no scene id; a built-in scene is recognised by animation and colours.

### Effects: `570F490D` (RGBIC models)

| Frame | Layout |
|---|---|
| colours | `570F490D 01 {id & 0xFF} {(id >> 8) << 4 \| count} {offset}` + RGB, 3 colours per packet |
| speed (after the colours, once) | `570F490D 03 {speed}` (0–255; the app shows `round(speed / 2.55)` %) |
| read parameters | `570F4A0D02` → `[1..2]` effect id BE, `[3]` speed, `[4]` colour count |
| read colours | `570F4A0D01 {offset} {n ≤ 5}` → RGB from `[2]` |

The effect id has 12 bits, so at most 15 colours per effect. Animations of user-made effects: 50 Flow, 52 Bounce, 53 Breath, 55 Overlay, 57 Stack, 61 Wave, 62 Flash, 63 Comet.

### Music: `570F4908`

| Family | Mode frame |
|---|---|
| Light Strip, Strip Light 3, Floor Lamp, Neon Lamp | `570F4908 02 {multi} 04 {brightness} 04 {sensitivity} 00` |
| RGBIC | `570F4908 02 {multi} {style} {brightness} 00 {sensitivity} {style == 0 ? 00 : 02}` |
| colours | `570F4908 01 {multi} {count} {offset}` + RGB |

- `multi`: 0 = one colour, `FF` = several. Sensitivity 0–100 %, default 100.
- RGBIC styles: 0 Beat, 1 Audio Wave, 2 Bloom, 3 Collision, 4 Flow, 5 Energy. RGBIC read: `570F4A0800` → `[1]` style.
- The device reacts to its own microphone; the app sends no audio. The meaning of the last byte of the RGBIC frame and of the two `04` bytes is unknown **(?)**.

## 4. Built-in presets

The RGBIC effect list and the scene list of Strip Light 3 / Floor Lamp / Neon Lamp come from the cloud, per device (fetched from the cloud preset endpoint on 2026-12-10; the server returns the same default lists for any device). The legacy Light Strip has the same 16 scenes built into the app. `sbble/devices/lights/presets.py` holds them in the app's order; a test (`tests/sbble/test_vectors.py`) checks it against the two tables below.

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

## 5. What ha_switchbot_ble does

- Identification by the codes in section 1; the legacy strip unencrypted, the others encrypted.
- Advertisements: on, brightness, mode, colour temperature, timer flag and the colour preview (the light's `color_preview` attribute).
- On/off with `570F490101` / `570F490102`; brightness, colour temperature and colour with the frames above (the colour without `PF II` **(?)**). For the sub-commands that answer with the status (`03`, `14`; encrypted models also `11`, `12`) the reply is parsed as the status; otherwise the status is read.
- Unknown mode values show as an unknown colour mode; mode 1 is shown as colour **(?)**.
- Scenes and effects from `presets.py`: scenes go out with the current brightness, effects send their colours, then the speed once. The running scene or effect is read back after start-up, every 6 h and with *Refresh settings*; one that is not built in shows as no effect.
- Settings entities (`catalog/lights.py`): power-on state, off timer (minutes, 0 cancels) with fade, timer running, music mode with sensitivity, scene speed (scene models), effect speed and music style (RGBIC), LED count (RGBICWW Strip Light, Permanent Outdoor Light, firmware ≥ 7), *Refresh settings*.
- The panel shows a card with the light drawn in its colours, brightness and effect list.
- Own effects (every RGBIC model, `panel/lights.py`): the light keeps no effect list, so an own effect is only an animation (one of the eight above), 1–15 colours in the order sent and a speed. Home Assistant keeps them per light (store section `effects`, keys `custom_<n>` that stay when an effect is renamed) and adds them to the light's effect list under their name, after the built-in ones; a name may not be a built-in effect's key. They start with the same frames and the same speed rule as the built-in effects: the RGBICWW Ceiling Light keeps its current effect speed when known, the other models send the stored speed. The running effect is matched by id and colours against both lists. The panel's *Effects* tab edits them, starts them, *Try* sends an unsaved effect at its own speed, and *Copy the running effect* reads `570F4A0D02` / `570F4A0D01` into a new one.
- Importing own effects from the app (on demand, reconfigure of the light's entry, or while the light is added with a sign-in): the account's effect list for the light gives name, effect id (`mode`), colours (`color`, `0xRRGGBB`), `type` and `index`, built-in effects first. Entries that match a built-in effect by id and colours are skipped; an effect with the same name as a stored one updates it. The list does not show a speed field in what we know of it, so 50 % is used unless one is present **(?)**. Whether the list needs the light's group id is not known; it is sent when the account's device list names one **(?)**.

Our effect keys keep three older names: `energy` = app "Vitality", `heartbeat` = "Heartthrob", `movie` = "Film".

## 6. Not implemented

- Segment control, custom scenes and music colours (the app's editors).
- Saved-colour index, Matter / Wi-Fi status, schedules (cloud).

Open **(?)**: whether the sub-command on/off frames are accepted everywhere; the timer value as end time vs. duration; the colour frame without `PF II`; the music sensitivity default.
