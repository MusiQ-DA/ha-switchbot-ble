# SwitchBot robot vacuums: app protocol

Products: K10+, K10+ Pro, K10+ Pro Combo, K11+, K20, S10, S20.

Source: the SwitchBot app and the devices; written 2026-12-14 from what the code does. Tested with mocks.

**Our code:**
- Library: `sbble/devices/vacuums/` (`vacuum_base.py`, one module per model).
- Integration: `catalog/devices.py`, `vacuum.py` (the work status mapping).

## 1. Identity

| Model | Identity | Protocol |
|---|---|---|
| K10+ | service data `}` / `]` | 1 |
| K10+ Pro | service data `(` / `0x08` | 1 |
| K10+ Pro Combo | service data `3` / `0x13` | 2 |
| K11+ | product `00 10 FB A8` / `01 10 FB A8` | 2 |
| K20 | service data `.` / `0x0F` | 2 |
| S10 | service data `z` / `Z` | 2 |
| S20 | product `00 10 E0 50` / `01 10 E0 50` | 2 |

## 2. Advertisement

Manufacturer data (company 2409, after the 6-byte MAC):

| Protocol | Sequence | Battery | Work status |
|---|---|---|---|
| 1 | `mfr[6]` | `mfr[8] & 0x7F` | `mfr[7]` bit 4 |
| 2 | `mfr[6]` | `mfr[12]` | `mfr[13] & 0x3F` |

A new sequence number triggers a read.

## 3. Commands

| Action | Protocol 1 | Protocol 2 |
|---|---|---|
| start / resume cleaning | `570F5A00FFFF7001` | `5A400101010126` |
| return to the dock | `570F5A00FFFF7002` | `5A400101010225` |
| basic info | `5702` → byte 2 firmware | same |

Protocol 2 frames do not start with `57`.

## 4. What ha_switchbot_ble does

One vacuum entity: start, return home, and the activity mapped from the work status (protocol 2 has 34 codes: cleaning, paused, returning, docked, error, idle). Battery from the advertisement.

## 5. Not implemented

Pause, locate, fan speed, rooms and maps, the dock's actions.
