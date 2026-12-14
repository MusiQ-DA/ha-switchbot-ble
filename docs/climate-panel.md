# SwitchBot Climate Panel: app protocol

Product: Climate Panel (temperature, humidity, motion, light and two buttons).

Source: the SwitchBot app and the device; written 2026-12-14 from what the code does. Tested with mocks.

**Our code:**
- Library: `sbble/devices/climate/climate_panel.py`.
- Integration: `catalog/climate.py` (advertisement-only sensors).

## 1. Identity

Product id `00 10 F3 D8` (`01 10 F3 D8` when encrypted) in the manufacturer data.

## 2. Advertisement

Manufacturer data (company 2409, after the 6-byte MAC), at least 16 bytes:

| Byte | Bits | Meaning |
|---|---|---|
| `mfr[6]` | | sequence number |
| `mfr[7]` | 7 | on |
| `mfr[7]` | 0–6 | battery % |
| `mfr[8]` | 0–3 | tenths of a degree |
| `mfr[9]` | 7 | sign (1 = positive) |
| `mfr[9]` | 0–6 | whole degrees Celsius |
| `mfr[10]` | 0–6 | humidity % |
| `mfr[13]` | | ON button key state |
| `mfr[14]` | | OFF button key state |
| `mfr[15]` | 7 | motion |
| `mfr[15]` | 1–2 | light level, `2` = bright |

A key state byte is bits 7–5 the press type (0 power-on, 1 single, 2 double, 3 long) and bits 4–0 a counter 1–30. The byte changes with every press; `0` is the power-on state.

## 3. Commands

None used.

## 4. What ha_switchbot_ble does

Temperature, humidity, battery, motion and light from advertisements.

## 5. Not implemented

Button events from the key states, and every setting.
