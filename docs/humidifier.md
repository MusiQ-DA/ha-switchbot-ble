# SwitchBot Humidifier: app protocol

Product: Humidifier (the first, ultrasonic one). The Evaporative Humidifier has its own protocol, see `docs/evaporative-humidifier.md`.

Source: the SwitchBot app 10.12; analysis of 2026-12-22. Nothing was tested on a device; our code was tested with mocks. **(?)** marks items that are not proven.

**Our code:**
- Library: `sbble/devices/air/humidifier.py`.
- Integration: `catalog/appliances.py`, `humidifier.py`.

## 1. Identity

Service data code `e` / `E` (pairing mode). Plain connection.

## 2. Advertisement

| Byte | Bits | Meaning | Read by us |
|---|---|---|---|
| `svc[1]` | 7 | on | yes |
| `svc[2]` | 7 | clock needs a sync | no |
| `svc[3]` | 0 | water tank empty | yes |
| `svc[4]` | | level (section 3) | yes |

## 3. Level

The level is the atomization efficiency, not a humidity.

| Value | Meaning |
|---|---|
| 0–100 | own level in %; the app shows up to 34 as low, 35–67 as medium, above as high |
| `101` / `102` / `103` | low / medium / high button; the app counts them as 34 / 67 / 100 % |
| bit 7 set (`128` + level) | auto; the target is the high humidity limit, 40–100 % in the app; a delayed switch to auto uses 55 % |

## 4. Commands

`570f43` writes, `570f44` reads. A reply is `01` + the function byte + the values.

| Function | Write | Values |
|---|---|---|
| `01` power | `570f4301 01` on, `570f4301 02` off | |
| `02` level | `570f4302 01 {level} {high humidity} {low humidity} {high temperature} {low temperature}` | |
| `03` delayed action | `570f4303 01 {u32 UTC seconds} {action}`; time 0 without an action = cancel. Read: `570f4403` | action = `01 02` (off) or `02 01` + the 5 bytes of the level function |
| `04` light | `570f4304 01 {brightness %}` | the app sends 0 or 100 |
| `05` sound | `570f4305 01 {64|00}` | |
| `06` child lock | `570f4306` | the app only reads it |
| `07` temperature and humidity | read only | |
| `08` fault | read only | |
| `81` everything | `570f4381 01 {on} {level} {high humidity} {low humidity} {high temperature} {low temperature}` | the app's switch and level buttons use this one |

The app fills the four limits of the `81` write with the ones it has read (bits 0–6).

**Status `570f4481 01`** → at least 16 bytes:

| Byte | Bits | Meaning |
|---|---|---|
| `[3]` | 0 / 1 / 2 / 3 | on / child lock / sound / delayed action set |
| `[4]` | 0–3 | number of schedules |
| `[5]` | | level |
| `[6]` | 0–6 | light brightness % |
| `[7]` / `[8]` | 0–6 | high (auto target) / low humidity limit |
| `[9]` / `[10]` | 0–6 | high / low temperature limit |
| `[11]` | 0–6 | measured humidity % |
| `[12]` / `[13]` | 0–3 / 2–7 | temperature: ten bits, tenths of a degree, minus 20 **(?)** |
| `[13]` | 0 | fault; probably no water, as `svc[3]` **(?)** |
| `[14]` / `[15]` | | Wi-Fi / cloud state |

**Clock:** `57000503 ZZ {u64 UTC seconds} MM`: `ZZ` = UTC offset hours + 12, `MM` = offset minutes. The app sets it before a delayed action. Unlike our Meter Pro frame, the seconds stay UTC without the offset minutes.

**Schedules:** `570902 {count}`, then for each `5709 {index << 4 | 5} {80 on, 00 off} {days} {hour} {minute} {action}`; `days` bits 0–6 = weekdays, bit 7 = once; the action is the one of function `03`. Read one with `5708 {index << 4 | 5}`.

## 5. What ha_switchbot_ble does

- From the advertisement: on / off, normal / auto mode, the level (shown as the target humidity of the humidifier entity) and the empty tank.
- Reads the status 60 s after start-up and every 5 minutes: measured humidity (also on the humidifier entity) and temperature (disabled by default, the formula is open), light, sound, child lock (read only), auto target, off timer.
- Writes power, mode, level and the auto target (40–100 %) with `570f4381`, repeating the limits from the last status as the app does; until the first status they are `FF`.
- Light, sound, and an off timer up to 23:59: a delayed action after setting the clock, 0 cancels it. Setting it replaces a delayed action of another kind.

**Differences from the app:**
- The target humidity of the humidifier entity in normal mode is the mist level; the real target of the auto mode is a number entity of its own.
- We count the low / medium / high buttons as 33 / 66 / 100 %, the app as 34 / 67 / 100 %.

## 6. Not implemented

Schedules, a delayed change of level, the fault byte, the Wi-Fi and cloud state.

## 7. Open questions

The temperature formula of the status reply, the fault byte, whether the device ignores a limit of `FF`, and whether every firmware answers the status read.
