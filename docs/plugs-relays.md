# SwitchBot plugs and relays: app protocol

Products: Plug Mini (US), Plug Mini (JP), Plug Mini (EU), Relay Switch 1, Relay Switch 1PM, Relay Switch 2PM, Garage Door Opener.

Source: the integration's code, which follows the SwitchBot app; written 2026-12-14 from what the code does. Tested only on mocks. **(?)** marks items that are not proven.

**Our code:**
- Library: `sbble/devices/plugs/` (`plug_base.py`, `plug_mini_base.py` for the US / JP plugs, `relay_base.py` for the encrypted relays, one module per model).
- Integration: `catalog/devices.py` (switch, power sensors, Plug Mini (EU) settings), `cover.py` (Garage Door Opener).

## 1. Identity and transport

| Model | Service data code | Encrypted |
|---|---|---|
| Plug Mini (US) | `g` / `G` | no |
| Plug Mini (JP) | `j` / `J` | no |
| Plug Mini (EU) | `?` / `0x1F` | yes |
| Relay Switch 1 | `;` / `0x1B` | yes |
| Relay Switch 1PM | `<` / `0x1C` | yes |
| Relay Switch 2PM | `=` / `0x1D` | yes |
| Garage Door Opener | `>` / `0x1E` | yes |

The encrypted models use the lock handshake with a key id + key from the SwitchBot account (`core/crypto.py`). Plug Mini (EU) speaks the relay protocol.

## 2. Advertisement

Manufacturer data (company 2409, after the 6-byte MAC).

Plug Mini (US / JP), ≥ 12 bytes:

| Byte | Meaning |
|---|---|
| `mfr[7]` | `0x80` = on |
| `mfr[9]` | Wi-Fi RSSI, negated |
| `mfr[10..11]` | power in 0.1 W, 15 bits |

Relays, Plug Mini (EU), Garage Door Opener:

| Byte | Bits | Meaning |
|---|---|---|
| `mfr[6]` | | sequence number, changes with every switch |
| `mfr[7]` | 7 | channel 1 on |
| `mfr[7]` | 6 | channel 2 on (Relay Switch 2PM) |
| `mfr[7]` | 5 | garage door closed (Garage Door Opener) |
| `mfr[10..11]` | | channel 1 power, W (metering models) |
| `mfr[12..13]` | | channel 2 power, W (Relay Switch 2PM) |

## 3. Commands

| Frame | Model | Meaning |
|---|---|---|
| `570f50010180` / `570f50010100` | Plug Mini (US / JP) | on / off; `reply[1]` is `0x80` on success |
| `570f70010100` / `570f70010000` | relays, Plug Mini (EU) | channel 1 on / off |
| `570f70010d00` / `570f70010c00` | Relay Switch 2PM | channel 1 on / off |
| `570f70010700` / `570f70010300` | Relay Switch 2PM | channel 2 on / off |
| `570f70110129` / `570f70110229` | Garage Door Opener | open / close pulse |
| `570f70110329` | Garage Door Opener | toggle pulse; not idempotent: a repeated toggle reverses the door |
| `570f7002 01\|02` | Plug Mini (EU) | LED on / off |
| `570f7010 {state} ff` | Plug Mini (EU) | power-on state after an outage: 0 off, 1 on, 2 last state **(?)** |

## 4. Read reply layouts

| Frame | Reply |
|---|---|
| `570f7181` (≥ 17 bytes) | `[1]` sequence number, `[2]` bit 7 channel 1 on, bit 6 channel 2 on, bit 5 garage door closed, `[16]` firmware × 10 |
| `570f7106 {channel 00\|01} {now u32} {start of day u32}` (≥ 15 bytes) | `[1..3]` energy today (÷ 60000 → kWh), `[9..10]` voltage (÷ 10 → V), `[11..12]` current (÷ 1000 → A), `[13..14]` power (÷ 10 → W) |
| `570f7102` | Plug Mini (EU): `[1]` LED on |
| `570f7110` | Plug Mini (EU): `[1]` channel 1 power-on state |

A one-byte reply `07` or `00` means the read was refused.

## 5. What ha_switchbot_ble does

- Plug Mini (US / JP): switch, power and Wi-Fi RSSI from the advertisement; nothing is read over the connection.
- Relays, Plug Mini (EU), Garage Door Opener: a new sequence number starts a read of `570f7181` plus the channel reads, so the advertisement power is not used. A switched-off channel shows 0 W / 0 A / 0 V (the meter keeps its last values).
- Relay Switch 2PM: one switch and one set of sensors per channel.
- Plug Mini (EU): LED switch and power-on state select, read with the settings.
- Garage Door Opener: a cover (open, close) with the door state from the contact.
- While connected, the advertisements of these models are ignored: some firmware keeps advertising the old state.
