# SwitchBot Candle Warmer Lamp: app protocol

Product: Candle Warmer Lamp (W1123000, app type `WoCandleLamp`, product code `00 11 22 B8` / `01 11 22 B8`). It is a candle-warming lamp: a dimmable halogen-style light with no colour and no white tuning.

Analysis of 2026-12-11. Source: the SwitchBot app 10.12, native code:
- package `impl/candlelamp`: only `CandleLampControlActivity` and `CandleLampControlModel`;
- everything else comes from the Floor Lamp family: the use cases in `impl/floorlamp/usecase`, the parser `FloorLampBleCmdParser(Kt)`, the shared settings page `FloorLampSettingActivity`, and the encrypted writer `WoFloorLampSecurityWriter`;
- the advertisement rule is group `candle` in `assets/jsCode/ble_parse_rule.json`.

Most frames are the same as the Floor Lamp ones in `docs/light-strips.md` section 2. This note lists what the Candle uses and where it differs. Nothing was tested on a device. **(?)** marks items that are not proven.

Encryption: always (`WoFloorLampSecurityWriter`). Our `CandleWarmerLamp(LightStripBase, EncryptedDevice)` matches.

**Our code:** `sbble/devices/lights/candle_warmer_lamp.py` (on / off, brightness; the commands come from `LightStripBase`), and catalog `LIGHTS` entry `candle_warmer_lamp` (light entity only).

## Status (2026-12-11)

Done (none of it tested on a device; **(?)** items stay open):
- **Bugs 1-4 fixed.** The floor-lamp reply acceptance (01/06/0C/80-FE), `CLOUD_MODELS` W1123000 and the timer flag (`timer_running`, a diagnostic binary sensor, off by default) came with the light strips. The firmware is read with `57000300`, only on the Candle **(?)**: it is not known whether the 3-byte `570003` worked too.
- **Key check.** A new key (typed in or fetched from the account) is confirmed with the status read `570F4A01` and the Candle's reply acceptance, not with `5702`, which the app does not send to it **(?)**. Before, a Candle that refused `5702` or answered `06` could not be added. The strips still use `5702`.
- **No read after brightness.** The `570F490114` reply is parsed as the status (3 bytes are enough).
- **Settings entities:** power-on state after a power cut (select), off timer with fade (number + select), timer running, *Refresh settings*; read after start-up, every 6 h and with the button, never on advertisements.
- **Panel:** own drawing (warmer lamp over a jar candle), demo device *Candle Warmer Lamp (demo)* with brightness only, the power-on select and the timer flag.
- **Not changed, needs a device:** on / off are still `570F490101` / `02`; the app sends `570101` / `02` **(?)**. The fade byte layout of `570F4905` and the timer being a duration (not an end time) are the strips' open items.
- Not done: toggle (unused by the app), cloud schedules, Wi-Fi / Matter / NFC.

## Summary: our code against the app

### Bugs
1. **Reply acceptance.** `_accepted` takes only `0x01`. The app accepts `01`, `06`, `0C` and `0x80`–`0xFE`. This is the same fix as for the strips (`docs/light-strips.md`, Bugs 3).
2. **Firmware read.** We send `570003` (from `LightStripBase.basic_info_commands`). For the Candle the app sends `57000300` (`WoFloorLampFirmwareInfoCase`); every other light gets `CmdGenerator.d0()`. Whether the Candle answers the 3-byte form is unknown **(?)**. If it does not answer, `_read_all` returns None and the state read never works.
3. **Timer flag is not parsed.** The advertisement `mfr[8]` bit 7 (timer running) is the only value besides on / brightness, and we drop it.
4. **`CLOUD_MODELS` lacks W1123000**, so the cloud key import logs "Unknown cloud model" for the Candle. Without the key the encrypted lamp cannot be controlled. (Also in the strips summary.)

### Mismatches (probably harmless, need a device)
- On / off: we send `570F490101` / `570F490102`. The app sends `570101` / `570102` (`WoFloorLampSwitchCase` → `CmdGenerator.a(action)`), like the other floor-lamp lights.
- After every command we read `570003` + `570F4A01` again. The brightness reply is already the status (`WoFloorLampLevelCase` parses it), and the app does not read again.

### Correct already
- Brightness `570F490114 {0–100}`, as in the app (`WoFloorLampLevelCase`).
- Status `570F4A01`: for the Candle the app needs only 3 bytes and uses `[1]` bit 7 (on) and `[2]` (brightness) (`FloorLampBleCmdParserKt.d`). Ours reads the same two bytes.
- Advertisement: `mfr[7]` bit 7 on, bits 0–6 brightness; no mode.
- Colour mode BRIGHTNESS only, and no effects.

### Missing
- **Power-loss behaviour** (select: previous / on / off): read `570F4A02` → `[1]`, write `570F4902 {0|1|2}`. The shared settings page `FloorLampSettingActivity` shows the row (for home managers) with no exception for the Candle. This corrects the strips note, which guessed it was not on the Candle page.
- **Sleep timer with fade**: read `570F4A05`, write `570F4905 {seconds 4 B} {1 on|0 off} {fade>0} {fade s 2 B}`, the same page as the Floor Lamp (`/device/deviceFloorLampsSetDelay`). The Candle control page shows a countdown ring for it.
- Toggle (`570F490103`): `CandleLampControlModel` has a `WoFloorLampToggleCase` field but never calls it. It is not needed.
- Out of scope: cloud schedules (`FloorLampScheduleDetailActivity` has a Candle branch: brightness-only actions), Wi-Fi, Matter and NFC rows on the settings page.

## Frames used by the Candle

| Frame | Use case | Reply |
|---|---|---|
| `5701 01` / `5701 02` | `WoFloorLampSwitchCase` (on / off) | result only |
| `570F490114 {bri}` | `WoFloorLampLevelCase` | status frame (as `570F4A01`) |
| `570F4A01` | `WoFloorLampColorStatusCase` | `[1]` bit 7 on, `[2]` brightness; length ≥ 3 |
| `570F4A05` / `570F4905 …` | `WoFloorLampDelayCase` / set-delay page | see `docs/light-strips.md` section 2 |
| `570F4A02` / `570F4902 {v}` | power-loss page | `[1]` 0 previous, 1 on, 2 off |
| `57000300` | `WoFloorLampFirmwareInfoCase` | `[2]` firmware version **(?)** |

Advertisement (`candle` rule): `[7]` bit 7 on, `[7]` bits 0–6 brightness, `[8]` bit 7 timer running.
