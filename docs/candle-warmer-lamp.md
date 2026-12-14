# SwitchBot Candle Warmer Lamp: app protocol

Product: Candle Warmer Lamp (W1123000, product code `11 22 B8`). A dimmable lamp that warms a jar candle; no colour and no white tuning.

Source: the SwitchBot app 10.12; analysis of 2026-12-11. The lamp reuses the Floor Lamp frames ([light-strips.md](light-strips.md)); this note lists what it uses and where it differs. Nothing was tested on a device. **(?)** marks items that are not proven.

**Our code:**
- Library: `sbble/devices/lights/candle_warmer_lamp.py` (on / off and brightness from the strip base, power loss and the timer from `LightSettings`).
- Integration: `catalog/lights.py` (`candle_warmer_lamp`: the light, power-on state, off timer with fade, timer running, *Refresh settings*).

## 1. Identity and transport

- Service data: product number `11 22 B8` in `[4..6]` (first byte 0), pair mode `[3]` bit 0.
- Always encrypted, with the same key handshake as the other floor-lamp lights.

## 2. Advertisement

Manufacturer data (company 2409, after the 6-byte MAC): `[7]` bit 7 on, bits 0–6 brightness; `[8]` bit 7 off timer running. No mode and no colour.

## 3. Commands

| Frame | Meaning | Reply |
|---|---|---|
| `570101` / `570102` | on / off as the app sends them | result only |
| `570F490114 {0–100}` | brightness | status frame |
| `570F4A01` | status | `[1]` bit 7 on, `[2]` brightness; 3 bytes are enough |
| `570F4A02` / `570F4902 {0\|1\|2}` | power-loss behaviour | `[1]` 0 previous, 1 on, 2 off |
| `570F4A05` / `570F4905 …` | off timer with fade | layout in [light-strips.md](light-strips.md) section 3 (a duration, not an end time **(?)**) |
| `57000300` | firmware (4 bytes; the other lights get `570003`) | `[2]` version × 10 **(?)** |

Replies are accepted as `01`, `06`, `0C` or any value with bit 7 set except `FF`. The app also has a toggle (`570F490103`) but never sends it for this lamp.

## 4. What ha_switchbot_ble does

- On / off with `570F490101` / `570F490102` **(?)** (the app sends `570101` / `570102`); brightness with `570F490114`, whose reply is parsed as the status.
- A new key (typed in or fetched from the account) is confirmed with the status read `570F4A01` instead of `5702`, which the app does not send to this lamp **(?)**.
- Firmware with `57000300`.
- Settings (power-on state, off timer with fade, timer running) are read after start-up, every 6 h and with *Refresh settings*, never on advertisements.
- The panel draws a warmer lamp over a jar candle.

## 5. Not implemented

Cloud schedules (brightness-only actions), Wi-Fi, Matter and NFC settings.
