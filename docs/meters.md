# SwitchBot meters and thermo-hygrometers: app protocol

Products: Meter, Meter Plus, Indoor/Outdoor Thermo-Hygrometer, Meter Pro, Meter Pro CO2, Weather Station.

Source: the SwitchBot app and the devices; written 2026-12-14 from what the code does. Which parts were tried on real hardware is listed in the README; the Meter Pro (CO2) clock and display frames and the Weather Station have only been tested with mocks.

**Our code:**
- Library: `sbble/devices/sensors/` (`thermo_hygrometer_base.py`, `meter_pro_base.py`, one module per model, `weather_station.py`).
- Integration: `catalog/climate.py` (sensors; clock sync and display settings for the Meter Pro (CO2)), the panel's correction and on-device calibration (`panel/sensors.py`).

## 1. Identity

| Model | Service data code | Accepts connections |
|---|---|---|
| Meter | `T` / `t` | yes |
| Meter Plus | `i` / `I` | yes |
| Indoor/Outdoor Thermo-Hygrometer | `w` / `W` | yes |
| Meter Pro | `4` / `0x14` | yes |
| Meter Pro CO2 | `5` / `0x15` | yes |
| Weather Station | product `10 53 B0` | no |

Commands go over a plain (unencrypted) connection.

## 2. Advertisement

Manufacturer data (company 2409, after the 6-byte MAC):

| Byte | Bits | Meaning |
|---|---|---|
| `mfr[8]` | 0–3 | tenths of a degree |
| `mfr[9]` | 7 | sign (1 = positive) |
| `mfr[9]` | 0–6 | whole degrees Celsius |
| `mfr[10]` | 7 | display in Fahrenheit |
| `mfr[10]` | 0–6 | humidity % |
| `mfr[13..14]` | | CO2 ppm, BE (Meter Pro CO2; values above 9999 are ignored) |

Older firmware without manufacturer data puts the same three bytes at `svc[3..5]`. The battery is `svc[2] & 0x7F`. An all-zero reading is a placeholder and is skipped.

Weather Station: `mfr[6]` sequence, `mfr[7]` bit 7 charging, bits 0–6 battery, `mfr[8..10]` the temperature / humidity bytes above (older firmware: service data as above).

## 3. Commands

| Frame | Model | Meaning |
|---|---|---|
| `570f37` | Meter, Meter Plus, Indoor/Outdoor | read the on-device calibration → `01 TT HH DD` |
| `570f36 TT HH DD` | same | write it. `TT` bit 7 = positive, bits 0–6 whole °C; `HH` bit 7 = positive, bits 0–6 whole %; `DD` bits 0–3 tenths of a degree |
| `570f690506` | Meter Pro (CO2) | read the display time offset → `01 SS OOOOOO` (`SS` `80` = minus, seconds) |
| `570f680506 SS OOOOOO` | same | write it (up to ±2^24 − 1 s) |
| `570f6901` | same | read the clock → `01 TTTTTTTT FF YYYY MM DD hh mm ss` (`FF` bit 7 = 12 h display) |
| `57000503 ZZ {u64 seconds} MM` | same | set the clock: `ZZ` = UTC offset hours + 12, `MM` = offset minutes |
| `570f680505 FF` | same | 12 h (`80`) / 24 h (`00`) display |

Every reply starts with `01` on success. The sensor applies the on-device calibration itself, so the display, the app and the advertisements all show corrected values.

## 4. What ha_switchbot_ble does

- Temperature, humidity, battery and (Meter Pro CO2) CO2 from advertisements.
- The panel offers a correction kept in Home Assistant (an offset on the entity). The library also reads and writes the on-device calibration (`570f37` / `570f36`); the panel offers it only for a config entry that connects, and the catalog currently sets all three models up as advertisement-only.
- Meter Pro / Meter Pro CO2: a button to sync the clock; the Meter Pro CO2 also gets the display time offset and the 12 h / 24 h format.
- Weather Station: advertisements only.

## 5. Not implemented

Alarms, history logs, the display units setting.
