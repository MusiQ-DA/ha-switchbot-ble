<p align="center">
  <img alt="SwitchBot BLE+" src="custom_components/ha_switchbot_ble/brand/logo.png" width="480">
</p>

<p align="center">
  <b>SwitchBot devices in Home Assistant, locally over Bluetooth, with the settings and wizards of the SwitchBot app.</b>
</p>

---

**SwitchBot BLE (extended)** (domain `ha_switchbot_ble`) is a standalone Bluetooth integration for SwitchBot devices. It supports 68 models: sensors, locks and keypads, curtains and shades, plugs and relays, lights, air purifiers, fans, humidifiers, radiator thermostats, hubs and remotes.

Compared with the built-in SwitchBot integration it adds:

- **device settings** from the SwitchBot app as Home Assistant entities (sounds, LEDs, auto-lock, motion modes, child lock, timers…),
- a **SwitchBot panel** in the sidebar: overview, settings, sensor calibration, history, PIN codes and NFC cards,
- **calibration wizards** for locks, curtains, roller shades and Blind Tilt, step by step as in the app,
- its **own BLE library** (`sbble`), written from scratch from the SwitchBot app's protocol (app versions 10.10 to 10.12), with no external Python requirements.

Everything runs locally. The SwitchBot cloud is used only on demand: once when an encrypted device is added, to fetch its key (which can also be entered by hand), and, if you ask for it, to import a keypad's credential list from the app.

> This integration is not affiliated with SwitchBot (Wonderlabs, Inc.). Product names belong to their owners.

## Requirements

- Home Assistant **2026.11** or newer.
- Bluetooth in Home Assistant: a local adapter or a Bluetooth proxy (ESPHome, Shelly). Sensors also work through passive proxies. Locks, keypads, curtains and other controlled devices need a proxy that can connect (*active*).

## Installation

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=KifKick&repository=ha-switchbot-ble&category=integration)

Or by hand: *Settings → Marketplace* → ⋮ menu → *Add from link* → `https://github.com/KifKick/ha-switchbot-ble`, category *Integration*. Adding a custom repository needs a GitHub account linked in the Marketplace. Install **SwitchBot BLE (extended)** and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

After installing and restarting, add the integration:

[![Open your Home Assistant instance and start setting up SwitchBot BLE (extended).](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ha_switchbot_ble)

Or by hand: *Settings → Devices & services → Add integration → SwitchBot BLE (extended)*.

## Adding devices

Devices in Bluetooth range show up as *Discovered*. Each device is its own config entry.

The setup wizard offers:

| Option | When |
|---|---|
| **Sign in with SwitchBot (OAuth, recommended)** | You sign in on SwitchBot's page and come back to Home Assistant through [My Home Assistant](https://my.home-assistant.io/). Accounts created with Google or Apple work too. It uses the public OAuth client SwitchBot registered for Home Assistant; a “SwitchBot” entry appears under *Application credentials*. |
| **Sign in with e-mail and password** | A SwitchBot account with a password. |
| **Continue without signing in** | Pick the device from the discovered ones. |
| **Take over from the built-in SwitchBot integration** | Moves a device set up in the built-in integration (see below). |

The account is used only to fetch the keys of encrypted devices and, on request, to import a keypad's credential names (*Reconfigure* on the keypad's entry; see below) and to read which keypads are paired with a lock (*Reconfigure* on the lock's entry; its history then names the passcode or card used). Encrypted devices (locks, keypads, air purifiers, Curtain Track 4…) need an encryption key: the integration fetches it from the account or takes it typed in (key and key ID). **Neither the token nor the password is stored**; only the device key is kept in Home Assistant.

### Moving from the built-in integration

**Take over from the built-in SwitchBot integration** moves the device together with its entities: `entity_id`s, history, statistics and automations stay as they are, and the built-in entry is removed. The built-in integration will keep offering these devices as discovered; click *Ignore* on them once.

### Options

*Settings → Devices & services → SwitchBot BLE (extended) → Configure*:

- **Retry count** for Bluetooth commands,
- **Curtain motion mode** (curtains),
- **Force Nightlatch operation mode** (locks).

## Supported devices

| Family | Models | Added over the built-in integration |
|---|---|---|
| Thermo-hygrometers | Meter, Meter Plus, Meter Pro, Meter Pro CO2, Indoor/Outdoor Thermo-Hygrometer, Weather Station | reading correction in the panel: a calibration stored in the sensor (all but the Weather Station; only the Indoor/Outdoor Thermo-Hygrometer was tested on hardware) or an offset in Home Assistant; temperature and humidity alarm states; Meter Pro (CO2): display settings, update intervals and alarm volume (disabled by default); Meter Pro CO2: CO2 alarm and level limits; Indoor/Outdoor: low battery, encryption key of newer firmware (optional, only for the calibration). Alarm states, the Meter Pro settings and the key are not yet tested on hardware (beta, [details](docs/meters.md)) |
| Sensors | Contact Sensor, Motion Sensor, Presence Sensor, Water Leak Detector | LED, detection range, Presence Sensor unoccupied timer (its key is asked for when it is added), leak alarm settings (mode, volume, duration, interval), mute |
| Locks | Lock, Lock Lite, Lock Pro, Lock Pro (Wi-Fi), Lock Ultra, Lock Ultra Max, Lock Vision, Lock Vision Pro | extended state (batteries, angle, alarms, night mode), settings (LED, sound, auto-lock, button, motor speed, volume, language…), operation history as an event entity, calibration wizard in the panel |
| Keypads | Keypad, Keypad Touch, Keypad Vision, Keypad Vision Pro | alarms and lockouts, history with code names, PIN codes and NFC cards in the panel; Keypad / Touch: settings; Touch: fingerprints enrolled from the panel (not yet tested on hardware); Vision / Vision Pro: fingerprints, faces and palm veins (Pro) enrolled from the panel, recognition schedule, lock button, keypad and tamper switches, quick unlock, voice language, volume and recognition settings; Vision family not yet tested on hardware beyond the volume and recognition settings, Vision Pro not at all ([details](docs/keypad-vision.md)) |
| Curtains and shades | Curtain, Curtain 3 (U-rail, I-rail, rod), Curtain Track 4, Roller Shade, Blind Tilt | movement as in the app, motion modes (Standard, QuietDrift, Silent), live direction, Touch & Go, charging and solar panel, alarms, mounting type, roll direction, slat layout; calibration and travel-adjustment wizards in the panel |
| Switches and plugs | Bot, Plug Mini (EU, IT, US, JP), Outdoor Plug (EU), Relay Switch 1, Relay Switch 1PM, Relay Switch 2PM, Garage Door Opener | Bot: operating mode, hold duration, reverse-direction switch and read-only raw strength (diagnostic, disabled by default); plugs: metering, indicator light, power-on state (EU, IT, Outdoor), energy generated (Outdoor); Relay Switch: relay mode, auto-off time, power-on state per channel, metering (1PM, 2PM); Relay Switch 2PM driving a roller shade: a cover with position, obstacle detection and calibration in the panel; Garage Door Opener: button press length |
| Lights | Color Bulb, Light Strip, Strip Light 3, Ceiling Light, Ceiling Light Pro, RGBICWW Ceiling Light, Floor Lamp, RGB Neon Rope Light (Neon Lamp), Candle Warmer Lamp, RGBICWW Strip Light, RGBICWW Floor Lamp, RGBICWW Light Bars, Permanent Outdoor Light, RGBIC Neon Rope Light, RGBIC Neon Wire Rope Light | light strips: scenes and effects with the app's names, colours and order, the running effect read back from the device, colour temperature and colour preview from advertisements, power-on state, off timer with fade, music mode (sensitivity; RGBIC: style), scene and effect speed, LED count (RGBICWW Strip Light, Permanent Outdoor Light); the device drawn in its colours in the panel; Candle Warmer Lamp: on / off, brightness, power-on state, off timer with fade, timer flag; Ceiling Light (Pro): state from advertisements (night light, colour temperature), night light switch, the built-in scenes as effects, key sound, sleep timer and power-on state (disabled, not in the app); RGBICWW Ceiling Light: main (white) light and colour ring as two lights, RGBIC effects, effect speed, power-on state, off timer with fade (not yet tested on hardware); Color Bulb: colour, colour temperature, the dynamic presets stored on the bulb as effects (rainbow, user presets, loop) with the running one read from the bulb, power-on state, off timer with fade, timer flag, usage counters (lit time and energy for the last day, 7 days, month) |
| Climate | Smart Radiator Thermostat, Climate Panel | thermostat: mode temperatures, calibration, quick heating, open-window detection, valve, faults; Climate Panel: temperature and humidity alarm states, single / double / long press of the buttons; with the encryption key (optional) detection distance, key sound, backlight, alarm volume (disabled by default) and calibration stored in the panel (beta, [details](docs/climate-panel.md)) |
| Air | Air Purifier (US, JP), Air Purifier Table (US, JP), Circulator Fan, Circulator Fan Pro, Standing Fan, Humidifier, Evaporative Humidifier | beep, sleep timer, child lock, display, fault sensors, night mode, US purifier schedule creation, editing and deletion…; Humidifier: measured humidity and temperature, empty tank, light, sound, auto mode target, off timer (from the SwitchBot app, not yet tested on hardware: beta, [details](docs/humidifier.md)); Evaporative Humidifier: over-humidify protection, sounds, do-not-disturb, time since filter cleaning, and (beta) automatic filter drying, indicator light, filter reset ([details](docs/evaporative-humidifier.md)) |
| Hubs and remotes | Hub 2, Hub 3, Hub Mini (Matter), Remote, Universal Remote | hubs: readings hidden while the sensor cable is missing (sensor error on Hub 3) and a problem sensor for it, temperature and humidity alert states, units, do-not-disturb, calibration stored in the hub (panel); Hub 2 / Hub Mini Matter: status light, active alert with mute, alert limits (read only), clock sync; Hub 2: display lights, auto and panel brightness, alert tone, screen source, rounded values; Hub 3: language, screen and button brightness, key sound, standby screen, wake on approach and sensitivity, auto dim, 12-hour clock. Hub 2: sends the keys of IR remotes the app stored on the hub (remote entity; the remote list comes from the SwitchBot account). Hub settings come from the SwitchBot app and are not yet tested on a hub (beta); newer Hub 2 / Hub Mini Matter firmware needs the encryption key ([details](docs/hubs.md)); Remote, Universal Remote: battery only, from advertisements (no connection) |

**Not supported: robot vacuums** (K10+, K10+ Pro, K10+ Pro Combo, K11+, K20, S10, S20 and newer). The SwitchBot app controls them only over Wi-Fi and the SwitchBot cloud; over Bluetooth they can at most be started and sent home, so this integration dropped them (see [docs/vacuums.md](docs/vacuums.md)). Use the SwitchBot Cloud integration. A vacuum added with an earlier version shows a repair: delete it.

Settings are in the *Configuration* entity category, technical state in *Diagnostic*. Device settings are read after start-up and every 6 hours; changes are written to the device right away.

Protocol notes per device (frames, bytes, calibration steps) are in [docs/](docs/).

## SwitchBot panel

A **SwitchBot** item in the sidebar, visible to administrators. Pick a device, then a tab:

| Tab | For | What it does |
|---|---|---|
| **Overview** | all devices | controls, state and diagnostics |
| **Settings** | all devices | the configuration entities in one place; changes are written to the device |
| **Calibration** | thermo-hygrometers | a calibration stored in the sensor or, when it cannot be connected to, an offset in Home Assistant |
| **Calibration** | locks, curtains, shades, Blind Tilt | a wizard with pictures of the given model, with the same steps and checks as the app |
| **Passcodes** / **NFC cards** | keypads | codes and cards are stored in the keypad; Home Assistant keeps only their names; choose once whether you manage them in Home Assistant or in the SwitchBot app, *Check keypad* lists slots added in the app, and *Reconfigure* on the keypad's entry imports their names, types and validity from the app (never the codes) |
| **History** | locks, keypads | who opened or locked, with what and when |

The **Demo** switch shows simulated devices of every kind, wizards included. Nothing is sent to real devices then, so a wizard can be walked through safely before a real calibration.

Screenshots from the demo mode (English UI).

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/devices.png" alt="Device list"><br><sub>Device list</sub></td>
    <td width="50%"><img src="docs/screenshots/lock-calibration.png" alt="Lock calibration wizard"><br><sub>Lock calibration wizard</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/curtain-calibration.png" alt="Curtain 3 calibration wizard"><br><sub>Curtain 3 calibration wizard</sub></td>
    <td width="50%"><img src="docs/screenshots/keypad-passcodes.png" alt="Keypad passcodes"><br><sub>Keypad passcodes</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/lock-settings.png" alt="Lock settings"><br><sub>Lock settings</sub></td>
    <td width="50%"><img src="docs/screenshots/sensor-correction.png" alt="Sensor calibration"><br><sub>Sensor calibration</sub></td>
  </tr>
</table>

## Actions

| Action | Description |
|---|---|
| `ha_switchbot_ble.add_password` | Adds a PIN code to a Keypad Vision / Keypad Vision Pro (fields: `device_id`, `password`). |

## Troubleshooting

- **The device is not discovered**: check in *Settings → Devices & services → Bluetooth* that an adapter or proxy sees it. Controlled devices need an adapter or proxy that can connect.
- **Commands sometimes fail**: raise *Retry count* in the options or move a proxy closer to the device.
- **Logs**: *Enable debug logging* on the integration page, or in `configuration.yaml`:

  ```yaml
  logger:
    logs:
      custom_components.ha_switchbot_ble: debug
  ```

- **Diagnostics**: *Download diagnostics* on the device page. Encryption keys are redacted.

Bugs and ideas: [Issues](https://github.com/KifKick/ha-switchbot-ble/issues). Code layout and tests: [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE).
