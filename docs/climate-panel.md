# SwitchBot Climate Panel: app protocol

Product: Home Climate Panel (temperature, humidity, motion, light and two buttons).

Source: the SwitchBot app 10.12; analysis of 2026-12-22. Nothing was tested on a device; our code was tested with mocks. The panel's own pages are downloaded by the app at run time and were not part of this analysis, so the meaning of several setting values is open. **(?)** marks items that are not proven.

**Our code:**
- Library: `sbble/devices/climate/climate_panel.py`.
- Integration: `catalog/climate.py` (advertisement-only sensors), `catalog/common.py` (button events).

## 1. Identity

Product id `00 10 F3 D8` (`01 10 F3 D8` when encrypted). All commands go over an encrypted connection with the key id and key from the SwitchBot account.

## 2. Advertisement

Manufacturer data (company 2409, after the 6-byte MAC), at least 16 bytes:

| Byte | Bits | Meaning | Read by us |
|---|---|---|---|
| `mfr[6]` | | sequence number | yes |
| `mfr[7]` | 7 | on | yes |
| `mfr[7]` | 0–6 | battery % | yes |
| `mfr[8]` | 6–7 / 4–5 | temperature alarm / humidity alarm, `0` = none | yes |
| `mfr[8]` | 0–3 | tenths of a degree | yes |
| `mfr[9]` | 7 | sign (1 = positive) | yes |
| `mfr[9]` | 0–6 | whole degrees Celsius | yes |
| `mfr[10]` | 0–6 | humidity % | yes |
| `mfr[11]` | 2–3 | absolute humidity alarm | no |
| `mfr[11]` | 0–1 | comfort state (values open **(?)**, see `docs/meters.md`) | no |
| `mfr[13]` | | ON button key state | yes |
| `mfr[14]` | | OFF button key state | yes |
| `mfr[15]` | 7 | motion | yes |
| `mfr[15]` | 1–2 | light level, `2` = bright | yes |
| `mfr[15]` bit 0, `mfr[16..17]` | | 17-bit time since the last motion, seconds **(?)** | no |

A key state byte is bits 7–5 the press type (0 power-on, 1 single, 2 double, 3 long) and bits 4–0 a counter 1–30. The byte changes with every press; `0` is the power-on state.

## 3. Commands

`570f74` writes, `570f75` reads. Every reply starts with `01` on success.

| Frame | Meaning |
|---|---|
| `5702` / `5703 {motion} {mode} {beep} {key sound} {unit} {backlight}` | basic settings, one byte each; the values and the layout of the read reply are open |
| `570f7501` | current values → `01 {battery} {[2]} {[3]} {[4]}`: `[2]` bits 0–3 tenths, bits 4–5 comfort; `[3]` bit 7 positive, bits 0–6 whole °C; `[4]` bits 0–6 humidity |
| `570f7503` / `570f7402 TT HH DD` | on-device calibration; the bytes are probably those of the meters **(?)** |
| `570f75020101` / `570f740101` + limits | comfort range, layout probably as in `docs/meters.md` **(?)** |
| `570f45 {part}` / `570f44 {part info} …` | all alarm limits, in two parts; part info = count in bits 4–7, index in bits 0–3; the first part of a write carries 13 bytes |
| `570f750204` / `570f740104 {volume} {mode}` | alarm volume and light / sound mode |
| `570f750205` / `570f740105` | active alarm signal: read / silence |
| `570f740106` | clear the alarm state |
| `570f7504` / `570f7403` | update threshold and time |
| `570f7506` | history interval |
| `570f750501` / `02 SS` / `03 SS {u32 offset} {count}` | history, as on the Meter Pro (`docs/meters.md`) |
| `570f750504` | **erases the history** |
| `57000501 {u64 seconds}`, `570f740f00`–`02` | clock, time zone, daylight saving (as on the Meter Pro) |
| `57004f…` / `57004e…` | do-not-disturb periods (layout in `docs/meters.md`) |
| `570f7508`, `570f7507`, `570f751001` / `02` | read: air conditioner, assigned hub, assigned radiator thermostats |

The buttons act on other devices through stored actions: `570500 {button} {part}` / `570600 {button} {part info} …` hold the action, `570501` / `570601` the paired device (its MAC, type and key id), in parts of 12 bytes. The key of an encrypted target is stored with `570f2003`, `570f2004` (two halves) and removed with `570f2002`.

## 4. What ha_switchbot_ble does

Temperature, humidity, their alarm states, battery, motion, light and the two buttons from advertisements. Each button is an event entity (`press`); its `press_type` attribute says single, double or long. No connection is used and no key is asked for.

## 5. Not implemented

- Absolute humidity alarm and comfort state from the advertisement.
- Every setting; writing needs the key and the open values.

## 6. Dangerous commands (never send)

`570f740600`–`02` (erase and write stored files), `570f750504` (erases the history), `570f200x` and `570601` (pairing and keys of the devices the buttons control).

## 7. Open questions

Values of the `5703` bytes and the `5702` reply; alarm sound modes; comfort state values.
