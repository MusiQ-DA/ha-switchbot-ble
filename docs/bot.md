# SwitchBot Bot: app protocol

Product: Bot.

Source: the SwitchBot app and the device; written 2026-12-14 from what the code does. Tested with mocks.

**Our code:**
- Library: `sbble/devices/buttons/bot.py`.
- Integration: `catalog/devices.py` (one switch), `switch.py`.

## 1. Identity and advertisement

Service data code `H`. Service data:

| Byte | Bits | Meaning |
|---|---|---|
| `svc[1]` | 7 | switch mode (on / off) instead of press mode |
| `svc[1]` | 6 | off, in switch mode |
| `svc[2]` | 0–6 | battery % |

While connected the Bot keeps advertising the old state, so advertisements are ignored during a connection.

## 2. Transport

Plain connection. With a password set in the app, every command becomes `57 1x <CRC32 of the password, BE> <rest>` (the low nibble of byte 1 is kept).

## 3. Commands

| Frame | Meaning | Reply |
|---|---|---|
| `570100` | press | `01` or `05` = done |
| `570101` | on (switch mode) | same |
| `570102` | off (switch mode) | same |
| `5702` | basic info | `01 BB FF …`: `BB` battery, `FF` firmware ×10, byte 9 bit 4 switch mode; `07` / `00` = rejected |

## 4. What ha_switchbot_ble does

One switch: on and off send `570101` / `570102`. In switch mode the state comes from the advertisement. In press mode the state is assumed (the last command). The switch mode is an attribute. After a command the basic info is read again.

## 5. Not implemented

Hold time, reverse direction, the mode switch itself, timers.
