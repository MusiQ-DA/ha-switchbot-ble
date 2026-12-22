# SwitchBot ceiling lights: app protocol

Products: Ceiling Light (`WoCeiling`, model `q`/`Q`), Ceiling Light Pro (`WoCeilingPro`, model `n`/`N`), RGBICWW Ceiling Light (W1162000).

Source: the SwitchBot app 10.12; analysis of 2026-12-11. The RGBICWW Ceiling Light's controls are a page the app downloads at run time; its BLE frames come from the protocol definition the app ships for that page. Nothing was tested on a device. **(?)** marks items that are not proven.

Encryption: the Ceiling Light / Pro use plain frames, with no password; the RGBICWW Ceiling Light is always encrypted.

**Our code:**
- Library: `sbble/devices/lights/ceiling_light_base.py` (`CeilingLightBase`, the scenes), `ceiling_light.py`, `ceiling_light_pro.py`, `rgbicww_ceiling_light.py` (encrypted, on `rgbic_base`).
- Integration: `catalog/lights.py` (`CEILING`, `RGBICWW_CEILING`), `light.py` (one light; the RGBICWW Ceiling Light gets a main light and a colour ring).

## 1. Advertisements and model identification

### Ceiling Light / Ceiling Light Pro

| Model | Service data `[0] & 0x7F` | Pair mode |
|---|---|---|
| Ceiling Light | `q` (113) | `Q` (81) |
| Ceiling Light Pro | `n` (110) | `N` (78) |

Both read manufacturer data (company 2409) in the same way:

| Byte | Meaning |
|---|---|
| `[6]` | sequence number (our `refresh_on_sequence`) |
| `[7]` | brightness, full byte (0–100) |
| `[8..9]` | colour temperature, big endian (2700–6500) |
| `[10]` bit 7 | on |
| `[10]` bit 6 | light type: 0 = daylight, 1 = night light |
| `[10]` bit 0 | control channel of the last change (0 / 1 = app; 2 does not fit in one bit, so this is probably "app vs other") **(?)** |

### RGBICWW Ceiling Light

Product code `00 11 BB 10` / `01 11 BB 10` (1162000), as registered in our module.

| Byte | Bits | Meaning |
|---|---|---|
| `[7]` | 7 | colour ring on |
| `[7]` | 0–6 | colour ring brightness |
| `[8]` | 7 | timer set |
| `[8]` | 0–3 | colour ring mode (2 = colour, 7 = effect) |
| `[10..11]` | BE | white light colour temperature |
| `[13]` | 7 | white (main) light on |
| `[13]` | 0–6 | white (main) light brightness |

The strip layout, so `isOn`, `brightness` and `color_mode` are the colour ring's; the main light's come from `[13]`.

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
- Switch action (home card, widgets): `570F5401 {01|02} FF 01 FF FFFF`.
- Control page, any change: the full bean, for example `570F5401 01 00 01 {bri} {cw}`. The type is taken from the last status (bit 6), and the scenes and sliders set `00`.
- Night button: `570F5401 01 01 01 14 {cw}`.
- Bot / Button action: `570F5401 02 FF 02 FF FFFF` (off), `570F5401 03 FF 02 FF FFFF` (toggle); other actions are built from a stored string as on + type + brightness + colour temperature.
- Colour-temperature slider range: 2700 + position, max 6500 (position `(cw - 2700) / 3800`).

### Status: `570F5581`

| Byte | Meaning |
|---|---|
| `[0]` | result (01 / 06 / 0C / 80–FE = success) |
| `[1]` bit 7 | on |
| `[1]` bit 6 | type (0 daylight, 1 night) |
| `[1]` bit 0 | channel |
| `[2]` | brightness |
| `[3..4]` | colour temperature, big endian |

### Settings

| Frame | Meaning | Reply |
|---|---|---|
| `570F550301` | read key / prompt sound | `[1] == 1` → on |
| `570F540301 {01|02}` | key sound on / off | result |
| `570F550302` | read power-loss behaviour | `[1]`: 0 previous, 1 on, 2 off |
| `570F540302 {00|01|02}` | set power-loss behaviour | result. Not offered on the 10.12 ceiling settings page **(?)** |
| `570F550204` | read sleep timer | `[2..5]` epoch (4 B BE), `[6] == 1` → turn on at the end, else off |
| `570F540204 01 {epoch 4 B BE} {01 on|02 off}` | set sleep timer | result |
| `57000503 {tz + 12} {epoch 8 B BE}` | time sync, sent on connect | result |

The app's settings page has the key sound, Wi-Fi, device info, the log and feedback. The Pro also works as a hub, which is out of scope.

## 3. RGBICWW Ceiling Light (W1162000)

The light has two independent parts: a **white main light** (brightness + colour temperature) and an **RGBIC colour ring** (colour, brightness, effects). Every frame is encrypted. The app accepts a reply starting with `01`, `06` or `0E` (note `0E` here, not `0C`); its other light actions use the wider rule of the strips.

### Frames

| Parameters | Frame | Meaning |
|---|---|---|
| `0`: 1 on / 2 off | `5701{01|02}` | whole light on / off (the home card sends it for "power", and `isPower` = main **or** colour) |
| `0` white, `1` colour, `2` control flag (default 1) | `570F490101 {flag << 7 \| colour << 2 \| white}` | switch the parts separately: each 0 = keep, 1 = on, 2 = off. The quick dialog sends colour toggle `{0:0, 1:1\|2, 2:1}` and white toggle `{0:1\|2, 1:0, 2:1}`. The meaning of the flag bit is unknown **(?)** |
| `0` brightness | `570F490109 {bri}` | white brightness |
| `0` K | `570F490110 {K 2 B BE}` | white colour temperature |
| `0` brightness, `1` K | `570F490111 {bri} {K 2 B}` | white brightness + colour temperature |
| `0` brightness | `570F490114 {bri}` | colour-ring brightness |
| `0..2` R G B | `570F490116 {R}{G}{B} 00FF` | colour-ring colour |
| `0` brightness, `1..3` RGB | `570F490112 {bri}{R}{G}{B} 00FF` | colour-ring brightness + colour |
| `0` speed | `570F490D03 {speed}` | effect speed |
| `0` style id, `1` colour count, `2` `"r:g:b+r:g:b+…"` | `570F490D01 {id & 0xFF} {(id >> 8 & 0x0F) << 4 \| count} {packet index} {≤ 3 × RGB}` per packet, sent in order, and each reply must be a success | play / upload an effect (same packing as the RGBIC strips) |
| – | `570F4A01` | status (below) |
| – | `570F4A0D01 {start} 05`, repeated until all colours are read | read the effect's colours: `[1]` high nibble = colour count (0–10), low nibble = style; then RGB × up to 5 |
| – | `570F4A0D02` | read the effect: `[1..2]` style id BE, `[3]` speed, `[4]` colour count |
| `0` epoch s, `1` colour action, `2` colour fade s, `3` white action, `4` white fade s | `570F4905 {epoch 4 B} {colour action} {colour fade 2 B} {white action} {white fade 2 B}` | timer with fade, per part. Action: 0 not set, 1 turn on, 2 turn off. The app offers the fades 0, 5, 15, 30, 60, 300, 600, 900, 1800, 2700 and 3600 s, both for on and off. Cancel: epoch 0 with the same actions and fades |
| – | `570F4A05` | read the timer: epoch `[6..9]`, colour action `[10]`, colour fade `[11..12]`, white action `[13]`, white fade `[14..15]` (offsets as in the codec **(?)**) |
| read / write | read / write | `570F4A02` → `[1]`; `570F4902 {v}` | power-loss behaviour (same frames as the strips) |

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

For the colour ring these are the RGBIC strip frames (`570F4901…`, `570F490D…`, `570F4A01`). The differences are the white-light bytes (`[6..8]`), the separate on/off per part (`570F490101 {mask}`) and the white commands `09`, `10` and `11`. The app also has Wi-Fi, OTA and Matter frames for this light; they are not used here.

### Effects

The style ids and colours come from the cloud preset list, as for the RGBIC strips; the app has no list of its own. The packing is the same as the RGBIC strips (`570F490D01` + speed `570F490D03`), so the 26 effects in [light-strips.md](light-strips.md) section 4 are the likely list **(?)**; the list was not fetched for this type. The app's own-effect page offers the same eight animations as for the strips (50, 52, 53, 55, 57, 61, 62, 63).

## 4. What ha_switchbot_ble does

Ceiling Light / Pro:
- The advertisement gives on, the light type (`[10]` bit 6), the full brightness byte and the colour temperature, so the night light and the colour temperature need no connection. A new sequence number does not start a read. Replies are accepted as 01 / 06 / 0C / 80–FE.
- On / off sends `570F5401 {01|02} FF 01 FF FFFF`, like the app. Brightness and colour temperature send type `00`. The night frame always carries `14`, and leaving the night light returns to the last daylight brightness and K.
- After a command nothing is read: the sent state is kept. The status is read only after a reply that is not accepted. The firmware (`5702`) is read with the settings (after start-up, every 6 h, *Refresh settings*).
- Entities: the light, a *Night light* switch, the six scenes as effects (`full_light`, `midnight`, `sleeping`, `reading`, `leisure`, `dining`; exact match, first wins, so Reading shows as Full light), the key sound switch. Disabled by default **(?)**: the sleep timer (`570F540204 01 {end} {02}`, 0 cancels, the clock set first with `57000503`) and the power-on state (`570F540302`); the app's 10.12 pages offer neither.

RGBICWW Ceiling Light:
- Encrypted device on the RGBIC strip base. The ring has colour (`…12 … 00FF`), brightness, the 26 RGBIC effects (same keys as the strips), effect speed and effect read-back. The white light uses `09` / `10` / `11`. The parts switch separately with `570F490101 {1 << 7 | ring << 2 | white}`, the whole light with `5701`. State comes from `570F4A01` and the advertisement.
- A new key is confirmed with the status read `570F4A01`, as on the Candle Warmer Lamp: the light accepts the key ID from the account but answers `5702` with `05` (firmware V0.8, 2026-12-14).
- An effect is started at the light's effect speed (the setting, read with `570F4A0D02`) instead of the preset's own speed (100 or 250), which undid the setting with every effect. Before the settings are read, the preset's speed is sent (firmware V0.8, 2026-12-14).
- The white brightness `09` alone switches an off white light on, at its last colour temperature (firmware V0.8, 2026-12-14).
- Two lights under one device, *Main light* (`<device>-main_light`, 2700–6500 K) and *Colour ring* (`<device>-ring`, RGB + effects), plus the power-on state, effect speed, off timer with fade, timer flag (disabled) and *Refresh settings*.
- The off timer writes `570F4905` with action 2 and the same fade for both parts. A timer set in the app that only turns a part on is shown as no off timer. Not tried on a light (beta).

Open **(?)**: whether type `00` leaves the night light; what the advertisement reports as brightness in night mode; the status brightness mask (`& 0x7F`); `5702` as the firmware read; the flag bit in `570F490101` (always 1); accepting 0C and 80–FE on the RGBICWW light; whether the ring brightness command switches the ring on; which parts `5701 01` switches on; the effect list for W1162000.

## 5. Not implemented

- Ceiling Light / Pro: toggle (`03`), the hub function, auto modes (cloud schedules), Wi-Fi setup.
- RGBICWW Ceiling Light: a timer that turns a part on, or only one part off; Wi-Fi, OTA and Matter.
