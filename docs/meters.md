# SwitchBot meters and thermo-hygrometers: app protocol

Products: Meter, Meter Plus, Indoor/Outdoor Thermo-Hygrometer, Meter Pro, Meter Pro CO2, Weather Station.

Source: the SwitchBot app 10.12; analysis of 2026-12-22. Nothing in this analysis was tested on a device; which parts of our code were tried on real hardware is listed in the README. **(?)** marks items that are not proven.

**Our code:**
- Library: `sbble/devices/sensors/` (`thermo_hygrometer_base.py`, `meter_pro_base.py`, one module per model, `weather_station.py`).
- Integration: `catalog/climate.py` (sensors; clock sync and settings for the Meter Pro (CO2)), the panel's correction and on-device calibration (`panel/sensors.py`).

There are two command sets: `570f3x` for the Meter, Meter Plus and Indoor/Outdoor (section 3) and `570f68` (write) / `570f69` (read) for the Meter Pro (CO2) (section 4). The Weather Station uses `570f94` / `570f95` and shares `570f69` for the history (section 5).

## 1. Identity

| Model | Service data code | Encrypted | Accepts connections |
|---|---|---|---|
| Meter | `T` / `t` | no | yes |
| Meter Plus | `i` / `I` | no | yes |
| Indoor/Outdoor Thermo-Hygrometer | `w` / `W` | from firmware 11, or when `svc[1]` bit 5 is set | yes |
| Meter Pro | `4` / `0x14` | no | yes |
| Meter Pro CO2 | `5` / `0x15` | no | yes |
| Weather Station | product `10 53 B0` | yes | yes |

The encrypted devices need the key id and key from the SwitchBot account. Our Indoor/Outdoor class encrypts when the advertisement sets the bit; it does not look at the firmware number.

## 2. Advertisement

The temperature / humidity bytes are the same everywhere ("climate bytes"): `[0]` bits 0–3 tenths of a degree; `[1]` bit 7 sign (1 = positive), bits 0–6 whole degrees Celsius; `[2]` bits 0–6 humidity %, bit 7 display in Fahrenheit (not read by the app for the Indoor/Outdoor). An all-zero reading is a placeholder and is skipped by us.

The two-bit alarm fields are `0` = no alarm, `1` = below the low limit, `2` = above the high limit, `3` = between the limits (when the alarm is set to that).

### Meter, Meter Plus (service data)

| Byte | Bits | Meaning | Read by us |
|---|---|---|---|
| `svc[1]` | 6–7 | comfort state (Meter Plus) | no |
| `svc[2]` | 0–6 | battery % | yes |
| `svc[3]` | 7 / 6 | temperature alarm high / low | yes |
| `svc[3]` | 5 / 4 | humidity alarm high / low | yes |
| `svc[3..5]` | | climate bytes | yes |

The app reads these two models from the service data only. We prefer the same three bytes at `mfr[8..10]` when manufacturer data is present.

### Indoor/Outdoor Thermo-Hygrometer (manufacturer data, company 2409, after the 6-byte MAC)

| Byte | Bits | Meaning | Read by us |
|---|---|---|---|
| `svc[1]` | 5 | encrypted | yes |
| `svc[2]` | 0–6 | battery % | yes |
| `mfr[7]` | 6–7 / 4–5 | dew point alarm / VPD alarm | no |
| `mfr[7]` | 2–3 | comfort state | no |
| `mfr[7]` | 0–1 | battery state, `0` = low | yes |
| `mfr[8]` | 6–7 / 4–5 | temperature alarm / humidity alarm | yes |
| `mfr[8..10]` | | climate bytes | yes |
| `mfr[11]` | 0–1 | absolute humidity alarm (only when the data is longer than 11 bytes) | no |

### Meter Pro, Meter Pro CO2, Weather Station (manufacturer data)

| Byte | Bits | Meaning | Read by us |
|---|---|---|---|
| `mfr[6]` | | sequence number | no |
| `mfr[7]` | 0–6 | battery % | yes; on the Meter Pro (CO2) only without service data, else `svc[2]` |
| `mfr[7]` | 7 | charging (Weather Station) **(?)**, not read by the app | no |
| `mfr[8]` | 6–7 / 4–5 | temperature alarm / humidity alarm | yes |
| `mfr[8..10]` | | climate bytes | yes |
| `mfr[11]` | 6–7 / 4–5 / 2–3 | dew point / VPD / absolute humidity alarm | no |
| `mfr[11]` | 0–1 | comfort state | no |
| `mfr[12]` | 5 | clock sync state (Meter Pro (CO2)); `1` = needs a sync **(?)** | no |
| `mfr[13..14]` | | CO2 ppm, BE (Meter Pro CO2; we ignore values above 9999) | yes |
| `mfr[15]` | 7 / 5–6 | CO2 alarm / CO2 level (Meter Pro CO2) | yes |

The Weather Station has four more fields the app stores without naming them: `mfr[12]` bit 6, `mfr[13]` bit 6, `mfr[14]` bits 0–4, `mfr[15]` bits 0–4 **(?)**.

The comfort state is one of dry, comfortable and wet; which value is which is open **(?)**.

## 3. Commands: Meter, Meter Plus, Indoor/Outdoor

Every reply starts with `01` on success.

| Frame | Meaning | Used by us |
|---|---|---|
| `570f31` | read the current values → `01` + climate bytes | no |
| `570f37` | read the on-device calibration → `01 TT HH DD` | library, panel |
| `570f36 TT HH DD` | write it. `TT` bit 7 = positive, bits 0–6 whole °C; `HH` bit 7 = positive, bits 0–6 whole %; `DD` bits 0–3 tenths of a degree | library, panel |
| `570f35` | Meter, Meter Plus: read the temperature / humidity alarm → `01` + limits | no |
| `570f34` + limits | write it | no |
| `570f35 01` | read the comfort range → `01` + limits | no |
| `570f34` + limits, `[0]` bit 7 set | write the comfort range; `[0]` bit 3 = own range instead of the default one | no |
| `570f3a` | history: list of sections → `01 NN` + section numbers (`NN` bits 0–3 = count) | no |
| `570f3b SS` | history: section `SS` | no |
| `570f3c` … | history: samples | no |
| `570f3d` | **erases the history** | no |
| `57000503 ZZ {u64 seconds}` | set the clock, `ZZ` = UTC offset hours + 12. The app sends it before it reads the history | no |

The sensor applies the on-device calibration itself, so the display, the app and the advertisements all show corrected values. The app limits a correction by the resulting reading, not by its size.

**Limits (6 bytes):**

| Byte | Meaning |
|---|---|
| `[0]` | bits 0 / 1 temperature low / high alarm on, bit 2 alarm on between the limits; bits 4 / 5 / 6 the same for humidity |
| `[1]` | high temperature: bit 7 positive, bits 0–6 whole °C |
| `[2]` | high humidity % |
| `[3]` | tenths: bits 4–7 of the high, bits 0–3 of the low temperature |
| `[4]` | low temperature, as `[1]` |
| `[5]` | low humidity % |

**Indoor/Outdoor alarms** have their own frames: `570f45` reads and `570f44` writes all alarms (temperature, humidity, dew point, VPD, absolute humidity), `570f41` / `570f40` only dew point and VPD. The first six bytes are the limits above; then dew point high `[6]`, tenths `[7]`, low `[8]`; VPD hundredths high `[9]`, low `[10]`, whole kPa `[11]`; on / off bits `[12]`; absolute humidity high `[13]` whole, `[14]` hundredths, low `[15]`, `[16]` (g/m³). In the read reply these follow the status byte, then `[18]` and `[19]` give the active alarms. One of the app's two readers takes the low VPD from bits 4–7 of `[11]` and the high one from bits 0–3; every writer and the reader of the Meter Pro do the opposite, so bits 4–7 are most likely the high one **(?)**.

The Indoor/Outdoor also has `570f7201`–`04` / `570f7301`–`04`: thresholds and report rules for scenes, set by the cloud.

**History:** a section is `01` start (u32) end (u32) length interval; length and interval are u16 each, on the Indoor/Outdoor length is u32. Samples are read with `570f3c SS {offset} {count}`; the offset is u16, on the Indoor/Outdoor u32. The reply is `01` followed by 5 bytes per two samples: temperature 1, humidity 1, tenths (bits 4–7 of the first, 0–3 of the second), temperature 2, humidity 2. Humidity 0 = no sample. The Indoor/Outdoor stores a sample every 60 s.

## 4. Commands: Meter Pro, Meter Pro CO2

`570f68` writes, `570f69` reads. Frames without a payload in the table are known by purpose only.

| Frame | Meaning | Used by us |
|---|---|---|
| `570f6901` | current values and clock → `01 ?? DD TT HH YYYY MM DD hh mm ss` (climate bytes at `[2..4]`) | clock only |
| `570f6903` / `570f6803 TT HH DD` | on-device calibration, bytes as `570f37` / `570f36` | library, panel |
| `570f45` / `570f44` + 17 bytes | all climate alarms, below | no |
| `570f69020100`, `570f69020101` **(?)** / `570f680201` + limits | temperature / humidity alarm; comfort range, below | no |
| `570f690202` / `570f680202` | dew point, VPD and absolute humidity alarms; the app uses `570f45` / `570f44` here | no |
| `570f69020301` / `570f68020301 {state} {u16 high} {u16 low}` | CO2 alarm, ppm. `state` `0` off, `3` outside the limits, `4` between them; reply `01` + the same bytes. Range in the app 400–9999 | no |
| `570f69020302` / `570f68020302 {u16} {u16}` | CO2 levels: up to the first value good, up to the second moderate, above it poor. Default 1000 and 1400; the app allows 400–2000 in steps of 100 | yes |
| `570f690204` / `570f680204 {volume} {mode}` | alarm signal, below | volume |
| `570f680205` / `570f680206` | silence the active alarm / clear the alarm state | no |
| `570f6904` / `570f6804` | update threshold and time | no |
| `57000503 ZZ {u64 seconds} MM` | set the clock: `ZZ` = UTC offset hours + 12, `MM` = offset minutes | yes |
| `570f680504 01 {start MM DD hh mm} {end MM DD hh mm} {u16 offset}` | daylight saving; `00` + zeros = off | no |
| `570f680505 FF` | 12 h (`80`) / 24 h (`00`) display | yes |
| `570f690506` / `570f680506 SS OOOOOO` | display time offset: `SS` `80` = minus, seconds | yes |
| `570f690701` / `570f680701 01`…`09` | display settings, below | `05`–`08` |
| `570f690703` | `[1]` not 0 = the sensor cable is connected | no |
| `570f690704` | top button of the Meter Pro CO2 → `01 {unit} {source}`, below | yes |
| `570f690a` / `570f68070a` | history interval | no |
| `570f690b02` | `[1]` not 0 = on mains power (Meter Pro CO2) | no |
| `570f690b03`, `570f690b04` → `01 {u16 s}` / `570f68070b01 {u16 s}`, `570f68070b06 {u16 s}` | CO2 update interval on mains and on battery (firmware ≥ 16; older ones have only `570f690b01` and the mains interval). On battery 300, 600 or 1800 s; on mains seconds or minutes, 1 minute by default | yes, firmware ≥ 16 |
| `570f68070b02`–`05` | manual calibration (`02`), automatic calibration (`03`), measure now (`04`), report threshold (`05`) | no |
| `570f690801` / `02 SS` / `03 SS {u32 offset} {count}` | history as in section 3, with u32 length; the CO2 model adds two u16 CO2 values, 9 bytes per two samples | no |
| `570f690804` | **erases the history** | no |

**Climate alarms** (`570f45` / `570f44`, 17 bytes): the layout of the Indoor/Outdoor in section 3. The on / off bits `[12]` are: absolute humidity `01` outside the limits, `02` between them; dew point `0C` outside, `10` between; VPD `60` outside, `80` between. The app always switches the low and the high alarm on together (`[0]` `03` for the temperature, `30` for the humidity) and offers -20–80 °C, 1–99 %, dew point -60–60 °C, 0–99.99 g/m³ and 0–10 kPa.

**Comfort range** (6 bytes, also the Climate Panel): the limits of section 3 with `[0]` = `80` for the recommended range and `88` for an own one. Recommended is 18–28 °C and 30–70 %. In the reply `[1]` = 0 means recommended, anything else own.

**Alarm signal** (also the Weather Station and the Climate Panel): `volume` 2 low, 3 medium, 4 high; `mode` 0 off, 1 without sound **(?)**, 2 with sound. The app sends volume `FF` when it switches the signal off.

**Display settings** (`570f690701` reads them all, at least 15 bytes):

| Reply | Write `570f680701…` | Meaning |
|---|---|---|
| `[1]` bits 4–7 / 0–3 | `03 {middle} {bottom}` **(?)** | icon of the middle / bottom value: 1 indoor, 2 outdoor |
| `[2]` bits 4–7, `[3..8]` | `01 {icon} {type} {MAC}` | source of the middle value: 0 none, 1 Meter, 2 Meter Plus, 3 Indoor/Outdoor, 4 Hub 2, 5 the device itself (MAC `00…`), 6 weather from the internet |
| `[2]` bits 0–3, `[9..14]` | `02 {icon} {type} {MAC}` | the same for the bottom value |
| `[15..16]` | `05 {u16 s}` | update interval of the temperature and humidity: 300, 600 (default) or 1800 s; the app states 180, 365 and 500 days of battery life |
| `[17]` bits 0–1 | `07 {0\|1}` | date as MM/DD (0) or DD/MM (1), firmware ≥ 15 |
| `[18]` bits 0–1 | `06 {0\|1}` | top button: 0 changes the unit and refreshes, 1 only refreshes |
| `[19]` bits 0–1 | `08 {0\|1}` | battery icon, firmware ≥ 16; the app hides the switch when the CO2 model is on mains |

On the Meter Pro CO2 with firmware ≥ 17 the button frame is `06 {unit} {source}`: `unit` 0 = the button changes the unit, 1 = it does not; `source` 1 = it changes the data source, 0 = it does not; `FF` keeps a value. The data of another source comes through a hub.

The clock reply `570f6901` also has the 12 h flag (`[5]` bit 7) and the weather icon (`[5]` bits 0–2: 1 sunny, 2 partly cloudy, 3 cloudy, 4 / 5 light / heavy rain, 6 / 7 light / heavy snow).

## 5. Commands: Weather Station

Encrypted connection. History as the Meter Pro (`570f6908…`).

| Frame | Meaning |
|---|---|
| `570f9506` / `570f9406 {n}` | update interval of the temperature and humidity: 5, 10 (default) or 30 minutes |
| `570f9507` / `570f9407 {1|2|3}` | weather update every 1 / 2 / 3 h |
| `570f9502` / `570f9402` | key sound, payload open |
| `570f9505` / `570f9405` | unit, payload open |
| `570f9503` | temperature and humidity: climate bytes at `[2..4]` |
| `570f6903` / `570f6803 TT HH DD` | on-device calibration, bytes as the other meters |
| `570f69020100` / `570f680201` + limits | temperature / humidity alarm (section 3, 6 bytes) |
| `570f690202` / `570f680202` + 12 bytes | dew point, VPD and absolute humidity alarms, below |
| `570f690204` / `570f680204 {volume} {mode}` | alarm signal, as the Meter Pro |
| `57004f…` / `57004e…` | do-not-disturb periods, below |

The 12 bytes of the second alarm frame: `[0]` bits 0–2 dew point, bits 4–6 VPD (low, high, between); dew point high `[1]`, tenths `[2]`, low `[3]`; VPD hundredths high `[4]`, low `[5]`, whole kPa `[6]` (bits 4–7 high); `[7]` bits 0–2 absolute humidity; its high limit `[8]` whole, `[9]` hundredths, low `[10]`, `[11]`. The reply has them after the status byte.

The 12 h / 24 h clock, the date format, the units of the weather data, the place and the pages on the screen are set through the cloud; the app has no Bluetooth frame for them.

**Do-not-disturb** (also the Climate Panel and the Air Purifier): `57004e01 {count}`, then per period `57004e {index << 4 | 2} {01 on, 00 off} {days} {hour} {minute} {u16 duration in minutes}`; `days` bit 7 = once, bits 0–6 = weekdays. `57004f01` reads the count, `57004f {index << 4 | 2}` one period; in that reply bit 7 of `[1]` = on.

## 6. What ha_switchbot_ble does

- Temperature, humidity, battery, the temperature and humidity alarm states and (Meter Pro CO2) CO2, CO2 alarm and the raw CO2 level (disabled by default) from advertisements; Indoor/Outdoor: low battery.
- The panel writes the on-device calibration on every meter except the Weather Station. It offers an offset kept in Home Assistant instead when no Bluetooth adapter or proxy in range can connect, when the key is missing, and for a value that already has such an offset (until it is reset). Only the Indoor/Outdoor frames were tried on real sensors.
- Indoor/Outdoor with encryption: the set-up asks for the key but can go on without it; the readings do not need it, only the calibration does.
- Meter Pro / Meter Pro CO2: a button to sync the clock, and settings: display time offset, 12 h / 24 h format, date format, update interval, whether the top button changes the unit, battery icon, alarm volume. The Meter Pro CO2 also has the limits of the CO2 levels, the CO2 update interval on battery and on mains, and whether the button changes the data source.
- These settings are off by default and beta: they come from the app, no unit was tried. Reading them costs battery, so they are read every 6 h only when one of their entities is enabled. A setting the firmware refuses, or is too old for (the firmware is byte `[2]` of the `5702` reply **(?)**), gets no entity.
- Left out: the sources and icons of the two values (they need another sensor's address), the alarm limits and the comfort range (Home Assistant can watch the readings), daylight saving.
- Weather Station: advertisements only.

**Differences from the app:**
- Indoor/Outdoor: the app also treats firmware 11 and newer as encrypted when the bit is not set.
- The dew point, VPD and absolute humidity alarms and the comfort state are not shown.

## 7. Dangerous commands (never send)

`570f3d`, `570f690804` (erase the history), `570f68070b02` (CO2 calibration: a wrong value stays in the sensor).

## 8. Open questions

- Values of the comfort state; whether the CO2 level in the advertisement follows the levels set with `570f68020302`.
- Payloads of the Weather Station's key sound and unit frames.
- What alarm signal mode 1 does exactly.
