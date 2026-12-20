# SwitchBot robot vacuums: not supported

Products: K10+, K10+ Pro, K10+ Pro Combo, K11+, K11+ Pro, K20, K20+ Pro, S10, S20, S20 Pro,
S30 Mini.

**Robot vacuums are not supported by ha_switchbot_ble.** They work only over Wi-Fi and the
SwitchBot cloud; Bluetooth is used for setup, not for control. Support (start, return to the dock,
work status from the advertisement) was removed in December 2026. Use the SwitchBot Cloud
integration. A vacuum added with an earlier version fails to set up and shows a repair; delete it.

This note keeps what the analysis of 2026-12-18 found, so the decision can be checked later.
Sources: the SwitchBot app 10.12 (its native code and the vacuums' downloadable device panels).
Nothing was tested on a device. **(?)** marks items that are not proven.

## Why not

**The app does not control the vacuums over Bluetooth.** Start, pause, stop, return to the dock,
cleaning modes, rooms, maps, schedules and the dock's actions all go through the SwitchBot cloud
(the K10+ family through the robot maker's own cloud). The status arrives over the cloud as well.
The device panels' "remote control" (joystick) mode talks to the robot over the local network
(HTTP), with an address and token handed out by the cloud. Over BLE the app only:
- reads the advertisement (pairing mode, battery; section 2);
- sets up Wi-Fi when a vacuum is added (section 3.3);
- updates the K10+ family's firmware (robot and dock separately);
- stores a ready-made start or stop frame in another SwitchBot device (a Remote button, a Motion
  Sensor action), which then sends it to the vacuum by itself (sections 3.1, 3.2).

So over BLE a vacuum can at best be started and stopped / sent home. Our former implementation
did exactly that, with a protocol-2 last byte (`…26` / `…25`) that matches neither of the app's
two forms (XOR or a fixed `0x67`, section 3.2) and was never confirmed on a device.

## 1. Identity

| Model | Identity | Protocol |
|---|---|---|
| K10+ | service data `}` / `]` | 1 |
| K10+ Pro | service data `(` / `0x08` | 1 |
| K10+ Pro Combo | service data `3` / `0x13` | 2 (K20 family) |
| K11+ | product `00 10 FB A8` / `01 10 FB A8` | 2 (K20 family) |
| K20 (app: K20+ Pro) | service data `.` / `0x0F` (app: `0x0E`) | 2 (K20 family) |
| S10 | service data `z` / `Z` | 2 (S family) |
| S20 | product `00 10 E0 50` / `01 10 E0 50` | 2 (S family) |

The K10+ / K10+ Pro dock (base station) has its own BLE address; the app talks to it only for
firmware updates.

## 2. Advertisement

**What the app reads** (service data):

| Byte | Meaning | Models |
|---|---|---|
| `[0]` & 0x7F | model byte (pairing mode when it equals the pairing value) | all |
| `[2]` & 0x7F | battery % | S10, K10+ Pro Combo, K20+ Pro |

For K10+ and K10+ Pro the app reads nothing from the advertisement.

**What our former code read** (manufacturer data, company 2409, after the 6-byte MAC; no source in the app
**(?)**):

| Protocol | Sequence | Battery | Work status | Other |
|---|---|---|---|---|
| 1 | `mfr[6]` | `mfr[8] & 0x7F` | `mfr[7]` bit 4 | `mfr[7]` bit 7 dustbin bound, bit 6 dustbin connected, bit 5 network connected |
| 2 | `mfr[6]` | `mfr[12]` | `mfr[13] & 0x3F` | `mfr[8..10]` SoC firmware, `mfr[11]` bits 0-3 last setup step, bit 4 cloud connected |

## 3. Commands

The app never sends these from the phone; it stores them in a Remote button or a Motion Sensor
action, and that device sends them to the vacuum. The vacuum's reply is therefore unknown
**(?)**, and so is whether the vacuum accepts them from a phone or Home Assistant without the
pairing that the Remote does first **(?)**.

### 3.1 Protocol 1 (K10+, K10+ Pro)

`570F5A00FFFF70 {a}`, sent to the **robot's** address:

| `a` | App label |
|---|---|
| `01` | start cleaning |
| `02` | return to charge |

### 3.2 Protocol 2 (all others)

Not a `57` frame:

```
5A {op} 01 01 {len} {payload…} {check}
```

| `op` | Payload | Meaning in the app |
|---|---|---|
| `40` | 1 byte: `01` start, `02` end | start cleaning (whole home) / end cleaning; the Remote labels `02` "return to charge" |
| `40` | scene id bytes (the hex after the last `-` of the scene id) | K20+ Pro mobile platform: run a scene |
| `44` | `[5]`: `01` start, `02` end (frame ≥ 8 bytes) | same as `40`, longer form **(?)** |
| `45` | ≥ 12 bytes; `[5]` bit 0: 0 whole home, 1 selected rooms | start with parameters (mode, rooms) **(?)**; layout unknown |

`{check}` is either the XOR of all bytes before it or a fixed `0x67`, and the app contradicts
itself:

| Family | Phone → robot (Wi-Fi setup, device panel) | Frames stored in a Remote / Motion Sensor |
|---|---|---|
| S (S10, S20, S20 Pro, S30 Mini) | XOR | fixed `0x67` |
| K20 (K10+ Pro Combo, K11+, K11+ Pro, K20, K20+ Pro) | fixed `0x67` | XOR |

The robot most likely accepts either **(?)**. Frame bytes 2-3 are "packet count" and
"packet number": long payloads are split into several frames (14 bytes each, 11 when encrypted).

Full frames:

| Action | XOR form | `0x67` form | Former code |
|---|---|---|---|
| start | `5A40010101011A` | `5A400101010167` | `5A400101010126` |
| end / dock | `5A400101010219` | `5A400101010267` | `5A400101010225` |

### 3.3 Wi-Fi setup (protocol 2)

The same frame layout, sent by the device panels while adding a robot.

| `op` | Meaning |
|---|---|
| `01` | read the device UUID (reply `[5]` length, then the UUID) |
| `03` | set the cloud URL |
| `04` | set the cloud token |
| `05` | set the Wi-Fi name |
| `06` | set the Wi-Fi password |
| `07` | Wi-Fi connection status (reply `[6]` step, `[7]` step status) |
| `08` | start a Wi-Fi scan |
| `09` | number of networks found (reply `[6]`) |
| `0A` | network name by index |
| `0B` | set the time (UTC) |
| `0C` | "is Wi-Fi configured" |

A reply that starts with `01` is success. The panels can also wrap the frames in the usual
SwitchBot encryption (`570F2103` handshake with the account key), but only during setup **(?)**.

### 3.4 Basic info

`5702` → byte 2 firmware. The app never sends it to a vacuum (its firmware screens use the
cloud and, for the K10+ family, the update protocol) **(?)**.
