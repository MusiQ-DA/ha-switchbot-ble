# SwitchBot Keypad Vision: protocol notes

Product: Keypad Vision and Keypad Vision Pro. Physical testing was performed on a standard Keypad Vision, firmware V28.48, on 11 December 2026. The Vision Pro protocol remains reference-only.

**Our code:**

- Library: `sbble/devices/keypads/keypad_vision_base.py`
- Integration: `catalog/keypad.py`

## 1. Identity

Both devices use encrypted BLE commands. The Vision Pro shares the standard Vision advertisement and settings read protocol in the available references, but it has not been physically validated here.

Sources include the SwitchBot BLE device documentation, PySwitchbot's Vision implementation and tests, and Aggro600's MIT-licensed Keypad Vision protocol research. The latter's license attribution is retained in the repository.

## 2. Commands

### Settings refresh

The settings read uses six fixed groups. Reads use the default retries from `Device.request()`. Setting writes are sent once. A failed reply raises `OperationError`; values not returned by a successful read remain unchanged in the device data.

| Frame | Used for |
|---|---|
| `570F5301 04` | Backlight mode, brightness and key tone |
| `570F5301 08` | Recognition sensitivity |
| `570F5301 0A` | Recognition trigger |
| `570F5301 0B` | Deactivation interval |
| `570F5301 0C` | Voice and signal tone volume |
| `570F5301 0D` | Voice language |

A supported write first reads the relevant fields, sends one write frame with retries disabled, then reads back and compares the values. The standard Vision supports the volume and recognition writes below. A schedule-active recognition trigger blocks recognition writes. Vision Pro write entities are not registered.

### Volume

| Frame | Used for |
|---|---|
| `570F5201 0C <level> 02` | Voice volume |
| `570F5201 0C <level> 01` | Signal tone volume |

Level bytes are 1 mute, 2 low, 3 medium and 4 high.

### Recognition

| Register | Setting | Values |
|---|---|---|
| `08` | Sensitivity | 1 low, 2 medium, 3 high |
| `0A` | Trigger | 1 auto, 2 manual, 3 schedule |
| `0B` | Deactivation interval | 0, 5, 15, 30 or 60 seconds |

The trigger select deliberately displays Schedule when the device reports it. Choosing Schedule is rejected. Custom schedules remain managed in the SwitchBot app.

### Basic information and passcodes

`5702` reads basic information. The existing passcode command uses
`570F5202 02` with payload `FF 00 <length> <digits>`, split into packets by
the shared keypad helper. Passcode writes are outside this settings change.

## 3. Read reply layouts

For the `5702` reply, `reply[1] & 0x7F` is battery percentage,
`reply[2] / 10` is firmware, and `reply[14]` carries the charging bits
(mask `0x06` for Vision and `0x0E` for Vision Pro). Earlier code
interpreted bytes 9 and 11 as tamper-alarm enablement and backlight level.
Those meanings are unconfirmed in this reply and upstream no longer decodes them.

All replies begin with status byte `01`. The following field bytes are used:

| Read group | Fields |
|---|---|
| Backlight | `reply[1]`: mode (1 off, 2 auto, 3 on); `reply[2]`: brightness; `reply[3]`: key tone (1 off, 2 on) |
| Sensitivity | `reply[1]`: low, medium or high |
| Trigger | `reply[1]`: auto, manual or schedule |
| Interval | `reply[1]`: zero or a supported interval |
| Volume | `reply[1]`: voice; `reply[2]`: signal tone; each uses 1 mute through 4 high |
| Language | `reply[1]`: observed values 1 English and 4 German |

Replies shorter than the documented group length or with a non-success status are rejected. Unknown field values remain unknown; the integration does not clamp or infer them.

## 4. Advertisement

| Field | Location |
|---|---|
| Sequence number | `mfr[6]` |
| Battery and charging | `mfr[7]`: low seven bits battery; bit 7 charging |
| Lockout, tamper, duress and temperature flags | `mfr[8]`: bit 0 lockout, bit 1 tamper, bit 2 duress, bit 6 high temperature, bit 7 low temperature |
| Doorbell and counter | `mfr[12]`: bit 3 doorbell; low three bits counter |
| Motion | `mfr[13]`: bits 0–1 PIR level on Vision or radar level on Pro; Pro bits 2–3 are radar distance |

## 5. What ha_switchbot_ble does

| Feature | Source | Home Assistant entity or behaviour | Notes |
|---|---|---|---|
| Settings read | Six BLE read groups | Read-only values and supported settings | Standard Vision refreshes after startup and every six hours when an enabled control and a BLE path are available |
| Volume | Read, one write, readback | Voice volume and signal tone volume selects | Physically exercised on standard Vision |
| Recognition | Read, one write, readback | Sensitivity, trigger and interval selects | Writes blocked while the trigger reports schedule |
| Vision Pro settings | Shared read protocol | Read-only diagnostic values and refresh button | The standard button reads Pro settings on demand. Pro has no write controls. |

Backlight, brightness and key tone are kept disabled by default because they are not confirmed as user-facing settings on the standard Vision. Voice language is read-only.

## 6. Notes

On standard Vision V28.48, the owner confirmed the six app-visible settings through official app changes, completed four volume write-and-restore transactions, and completed six recognition write-and-restore transactions. Supported recognition values were read-validated, including the zero-second interval. Normal face, fingerprint and passcode access was checked after the trials; original settings were restored.

The Vision Pro has not been physically tested. Its read protocol is supported by references and offline tests only. Physical reliability over time and every possible write value remain outside the evidence gathered so far.

No credentials, access history, alarms, lock operation or custom schedules are changed by these settings methods.

## 7. Dangerous commands

No pairing, credential, alarm, reset, firmware or OTA command is implemented by this settings feature.

## 8. Open questions

- Validate the shared reads on physical Vision Pro hardware before enabling any Pro write.
- Confirm any additional voice-language codes on a real device before decoding them.
- Continue long-term reliability observation for repeated settings reads and writes.

## Attribution

Protocol reference from Aggro600/SwitchBot-Keypad-Manager. The following
upstream MIT notice is retained:

MIT License

Copyright (c) 2026 Aggro600

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
