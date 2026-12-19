# SwitchBot Bot: app protocol

Product: Bot.

Source: the SwitchBot app and a Bot (WoHand), firmware v6.6, checked
2026-12-17. Protocol frame tests also use mocks.

**Our code:**
- Library: `sbble/devices/buttons/bot.py`.
- Integration: `catalog/devices.py`, `button.py`, `switch.py`.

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
| `570101` | on (also presses in Press Mode) | same |
| `570102` | off (also presses in Press Mode) | same |
| `57090200` | clear all timers before changing mode | `01` = done |
| `5702` | basic info | `01 BB FF …`: `BB` battery, `FF` firmware ×10, byte 3 strength, byte 9 bit 4 switch mode and bit 0 reverse direction, byte 10 hold seconds when present; `07` / `00` = rejected |

## 4. What ha_switchbot_ble does

Press Mode shows a momentary button that sends `570100`. Switch Mode shows
the existing switch, with on and off sending `570101` / `570102`. The switch
state comes from the advertisement. The inactive control is hidden.

## 5. Settings

The settings refresh reads basic info after startup, every six hours and on
request. Operating mode, motor strength, reverse direction and hold duration
are created when reported. Mode is a select and hold time is a number (0–60 s).
Motor strength is the raw byte value, a diagnostic sensor disabled by default. Its scale and meaning have not been
confirmed on hardware. Custom mode (byte 9 bits 4–5 = 2) is shown as Press;
selecting a mode exits custom mode. Short replies
without byte 10 do not report a hold duration.

## 6. Writes and hardware checks

The mode write uses `5703ssxx` with the freshly read raw strength in `ss`,
bit 4 for Switch Mode and bit 0 for reverse direction in `xx`. The direction
switch uses the same frame with the freshly read mode and strength. SwitchBot's
description specifies 100 for the first payload byte, while its example sends
99 and reports a raw strength of 99 afterwards. Preserving the reported byte
avoids overwriting it on other units. A raw strength other than 100 has been
tested with mocks only.
The mode setter first clears all timers with `57090200`, using the normal
password framing, because timers for one mode do not fit the other. If clearing
fails, the mode is left unchanged. The hold-time write is `570f08ss`, with seconds in hex. Writes
are exposed only when the setting is reported. Timer editing remains unimplemented.

Bot checks on 2026-12-17 confirmed app-to-HA mode, hold time (0, 3 and 5
seconds) and reverse direction readings. HA-to-device writes changed Press to
Switch and back, and hold time from 0 to 3 seconds and back. The SwitchBot app
confirmed the changes. The strength byte stayed at 100 in the readings taken. No independent strength control was tested.

In Press Mode the momentary button is shown. The existing switch remains
usable by cards and automations with an assumed state, and is hidden by the
integration. In Switch Mode the switch is shown and the button is hidden.
User-hidden entities stay hidden. The mode select follows the same reported
mode as the controls, defaulting to Press until the mode is known.

Protocol reference: https://github.com/OpenWonderLabs/SwitchBotAPI-BLE/blob/latest/devicetypes/bot.md

On 2026-12-19 a disposable app timer disappeared after a mode change from HA.
A temporary BLE probe confirmed the reverse bit changed and restored in
Switch Mode, with strength 100. The deployed HA reverse switch was then
tested end to end in Switch Mode. The arm physically reversed with direction
enabled and returned to its original direction with it disabled. Both off/on
cycles succeeded. A fresh settings read confirmed Switch Mode, reverse Off,
hold 0 s and raw strength 100. App changes also read back in HA.
Reverse writes in Press Mode and with other strength values are covered by mocks.
