# Contributing

## Code layout

```
custom_components/ha_switchbot_ble/
  catalog/        one ModelSpec per model: device class, entities, settings read
  entity.py       description-driven entities
  <platform>.py   the platform's generic entity class (+ main device entities)
  panel/          websocket API of the panel
  storage.py      data kept in Home Assistant (offsets, code names)
  migration.py    taking devices over from the built-in integration
  sbble/          BLE library: core/ (connection, encryption, advertisements, account),
                  devices/<family>/ (one module per device)
frontend-src/     panel sources (TypeScript + Lit); the built file goes to frontend/
brand-src/        logo, icon and sidebar icon as SVG (the PNGs are in brand/)
docs/             per-device protocol notes
tests/            library, integration and panel tests; snapshots/ holds the entity snapshot and its generator
```

A new model is one `ModelSpec` in `catalog/` and one class in `sbble/devices/<family>/`. Platforms and the panel's maps are derived from the catalog.

`sbble` has no Home Assistant imports. Shared code goes into family base modules (`*_base.py`); each concrete device sets `model` and `parse` and registers its advertisement codes with `@device(name, *codes)`.

If you work with an AI coding agent, point it at [`AGENTS.md`](AGENTS.md) as well: it lists the rules reviews keep coming back to.

## How it fits together

1. **Advertisement → `device.data`.** The coordinator (`coordinator.py`) hands each advertisement to the library device. `sbble/core/advertisement.py` finds the model by its code, the device's `parse(service, mfr)` turns the bytes into a dict, and `Device.merge()` merges it into `device.data`. A `None` never replaces a known value. `device.data` is the single source of every entity value.
2. **Reads and writes over a connection.** Device methods send frames with `request()` (raw reply; `retry=0` for frames that must not be sent twice), `command()` (raises `OperationError` unless the status byte is OK) or `commands()`. Encryption (`EncryptedDevice`), the connection, locking and retries are handled underneath; device code never touches `Connection`. After a successful write, a method `merge()`s the new value, which notifies the entities.
3. **Settings refresh.** `ModelSpec.refresh` is called after Home Assistant has started (after `refresh_delay` seconds) and every 6 h, as `refresh(device, first)`. It reads the settings and `merge()`s them. The refresh button calls the same kind of function.
4. **Catalog → entities.** `catalog/<family>.py` lists one `ModelSpec` per model with its entity descriptions. `entity.py` creates the entities for each platform; the platform modules (`sensor.py`, `select.py`…) only name their generic class. `catalog/common.py` holds entities every model gets when its data has the key (battery, RSSI, temperature…); a model's own entry with the same key replaces the common one.
5. **Panel.** The panel lists devices and shows their entities generically: the settings tab is built from the configuration entities, so a new setting needs no panel code. `panel/` (websocket API) and `frontend-src/` only change for real wizards or editors (calibration, passcodes, sensor correction).

### Adding a model

1. `sbble/devices/<family>/<device>.py`: a class with `model`, `parse` and `@device("Name", *codes)`. Put what it shares with its siblings into the family's `*_base.py`. Add the `Model` member in `sbble/core/const.py`.
2. `catalog/<family>.py`: a `ModelSpec(type, model, entities, refresh=...)`. `type` is the config entry's `sensor_type` and never changes once released.
3. Texts in `translations/en.json`, the README row, `docs/<device>.md`.
4. Tests (see below), then regenerate the entity snapshot.

### Adding a setting

The pattern, from `KeypadBase` and `catalog/keypad.py`:

```python
# sbble: read it with the other settings, write it with command(), then merge()
"backlight_mode": BACKLIGHT_MODES.get(reply[10], "auto"),   # in parse_basic_info()

async def set_keypad_enabled(self, enabled: bool) -> None:
    await self.command(f"{SETTING}02{1 if enabled else 2:02x}", "enabling the keypad")
    self.merge({"keypad_enabled": enabled})

# catalog: one entity per setting; it shows the current value and writes it
setting_switch("keypad_enabled", lambda d, v: d.set_keypad_enabled(v)),
setting_select("backlight_mode", BACKLIGHT_MODES.values(),
               lambda d, v: d.set_backlight_and_sound(mode=v)),
```

- One entity per setting: a writable setting is a select, switch or number showing the current value, never a read-only sensor plus a separate control.
- The data key is the entity key (`data_key=` only when they must differ) and the translation key. Reuse the keys other models already use for the same thing (`backlight_mode`, `sound_enabled`, `voice_language`…).
- `setting_*` entities are created once the device reports the key (`add="dynamic"`), so a setting a firmware lacks never shows up.
- A setting not yet confirmed on a real device: `entity_registry_enabled_default=False`. A write not confirmed on the model: leave the write out and show the value read-only.
- Errors: raise `OperationError`; pass `key=` with an `exceptions` translation key for errors the user can act on. Entities turn it into a `HomeAssistantError`.

### Catalog helpers (`catalog/base.py`)

| Helper | Creates |
|---|---|
| `sensor(key, tk=, cat=, on=)` | sensor; `tk=""` translation key = key, `tk=None` none (device-class name) |
| `diag`, `enum`, `duration`, `battery` | diagnostic sensor, enum sensor (`options`), duration sensor, battery % |
| `binary`, `problem`, `charging` | binary sensors (diagnostic by default) |
| `setting_switch`, `setting_select`, `setting_number` | configuration entities with a `set_fn(device, value)`, added when the key is reported |
| `refresh_button("-refresh_settings", read)` | the standard settings refresh button |
| `dynamic(...)`, `always(...)` | the same descriptions, added when the key gets a value / unconditionally |
| `ModelSpec`, `models(...)` | one model; several models sharing fields |

Description fields (`entity.py`, `SbDescription`): `data_key` (default `key`), `uid` (unique_id suffix, default `-{key}`; never change a released one), `add` (`"data"`: key present at setup, `"dynamic"`, `"always"`, or a callable), `value_fn(device, raw)`, `set_fn(device, value)`, `cls` for a special entity class (`PolledSelect`, `RestoredSelect`…). `on=False` / `entity_registry_enabled_default=False` disables by default.

### Code style

Ruff (`pyproject.toml`) covers formatting and imports. Beyond it:

- Python 3.14: `from __future__ import annotations`, `type` aliases, `@override`, `X | None`.
- Short docstrings that say what a function is for, not how. Comments only for the why: a protocol quirk, a firmware bug, an app behaviour. An observation from a real device gets its date, e.g. `# Seen on a real unit (2026-11-23): it answers 05 ...` in `keypad_touch.py`.
- Delete code that is no longer used; no compatibility shims or dead branches "just in case". Behaviour a user relies on is not dead code: ask first.
- Prefer fewer lines that follow the existing structure over extra layers of safety.

## Tests and lint

Python 3.14. `requirements_test.txt` pins Home Assistant 2026.11.0, the packages of the core integrations this one depends on, `pytest` and `ruff`:

```sh
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
ruff check .
pytest
```

`tests/sbble/` tests the library without Home Assistant (the conftest stubs the integration package), so `pytest tests/sbble` also runs in a venv with only `bleak`, `bleak-retry-connector`, `cryptography`, `aiohttp` and `pytest`.

`tests/sbble/test_vectors.py` checks bytes from real devices and from the app. `tests/sbble/recorded/` pins parser results and command frames for generated inputs to `recorded/data/` (see `recorded/record.py`). Re-record with `SBBLE_RECORD=1` only after confirming an intended change.

Where a test goes (no new test file per feature):

| What | File |
|---|---|
| parser, replies, command frames of a family | `tests/sbble/recorded/test_<family>.py`: mock `device.request` with an `AsyncMock`, pass results to `check()`, frames via `sent()` (`recorded/common.py`); generated inputs from a seeded `random` |
| bytes captured from a real device or the app | `tests/sbble/test_vectors.py`, with the expected values |
| connection, encryption, retries | `tests/sbble/test_transport.py` |
| catalog, entities, panel websocket, storage | `tests/test_integration.py` |
| account sign-in (OAuth, e-mail and password), key download | `tests/test_oauth.py` |
| panel UI | the Playwright run, `tests/panel/run_panel.py` (demo devices in `frontend-src/src/demo/`) |

`test_entity_snapshot` compares the entities of every model (unique_id, names, categories, units) with `tests/snapshots/ha_switchbot_ble.json`. After an intended change regenerate it with `python3 tests/snapshots/entity_snapshot.py custom_components.ha_switchbot_ble tests/snapshots/keys.json > tests/snapshots/ha_switchbot_ble.json`.

## Protocol notes (`docs/`)

One file per device or family, `docs/<device>.md`, in English. It records what the app and the device do, and what this integration does with it, for whoever touches the code next. Most notes follow this outline (see `docs/motion-sensor.md`, `docs/presence-sensor.md`):

```markdown
# SwitchBot <Device>: app protocol

Product: one line. Source: app version and/or the devices; date. What was tested
on a real device (model, firmware) and what only on mocks. **(?)** marks
unconfirmed items.

**Our code:**
- Library: `sbble/devices/<family>/<device>.py`
- Integration: `catalog/<family>.py` (what it adds)

## 1. Identity            model ids, advertisement code, encryption
## 2. Commands            table: command | used for | meaning; layouts of multi-byte payloads
## 3. Read reply layouts  table per reply: byte | value | meaning
## 4. Advertisement       table: field | location (`svc[2] & 0x7F`, `mfr[8]` bit 1)
## 5. What ha_switchbot_ble does   table: feature | source | entity | notes (incl. what is left out and why)
## 6. Notes
## 7. Dangerous commands (never send)   OTA, factory reset, cloud binding…
## 8. Open questions
```

Write frames in backticks as hex (`570F5201 08 02`), byte positions as `reply[3]` / `svc[2]` / `mfr[8]`. Leave out sections with nothing to say. A family's protocol in one file with a section per device beats several files per feature. Credit third-party sources (other projects, their licence) in the note.

## Reverse engineering and private data

- **No app internals in the repository.** Describe what the app does in plain words ("the SwitchBot app 10.10 sends…", "as the app does"). Do not put the app's internals into code, comments, tests or docs: file or asset names from the APK, decompiled class, method or function names, plugin names and versions, the app's internal numeric service ids, or quoted source code and comments. Frames, byte layouts and values are fine: they are what the device speaks.
- **No private data.** No real Bluetooth addresses, encryption keys or key ids, account ids, tokens, passcodes or NFC card ids in tests, docs, screenshots or diagnostics output. Tests use `AA:BB:CC:DD:EE:FF` and the dummy key from `tests/sbble/recorded/common.py`. Before you commit bytes captured from a real device, check that they carry no such values; replace them if they do.

## Texts

- **Translations:** new keys go into `translations/en.json` (`entity.<platform>.<translation_key>.name` / `.state.<option>`, errors under `exceptions`). Other languages are optional; the maintainer completes them. The files are JSON with 4-space indentation and non-ASCII characters escaped (`ensure_ascii`), without a trailing newline.
- **README:** update the device's row in the feature table of `README.md`: what the device gets, in the same terse style as the other rows.
- **Panel texts** live in `frontend-src/src/localize/en.ts` (the source of keys) and `pl.ts`.

## Panel

```sh
cd frontend-src && npm ci && npm run build
```

The built bundle (`custom_components/ha_switchbot_ble/frontend/switchbot-panel.js`) is committed: the integration is installed from the repository as it is. CI fails when it is not rebuilt after a change in `frontend-src/`.

End-to-end test with Playwright, driving every demo device and wizard: `python3 tests/panel/run_panel.py <screenshot directory>` (about 14 minutes). Add `--changed` to run only the families your change needs: `tests/panel/affected.py` maps the changed files to families (`sensors`, `locks`, `keypads`, `plugs`, `buttons`, `covers`, `lights`, `air`, `climate`, `hubs`, `panel`), and shared panel code runs everything. `--only <family> ...` picks them by hand.

Conventions (layout in `frontend-src/README.md`):

- The panel looks and behaves like Home Assistant's own pages: shared styles from `styles.ts`, HA's components and spacing, no own design language.
- A new view or wizard gets a demo device in its family's module `frontend-src/src/demo/demo-<family>.ts` and checks in that family's parts of `tests/panel/run_panel.py`, so it can be tested without hardware.
- Keep family code out of the shared files: a family's views and its entity-row control live in its folder under `components/`, its demo devices and simulated backend in its demo module (a `DemoFamily`, see `demo/demo-core.ts`). A new family folder or module gets a line in `tests/panel/affected.py`.
- Texts go into `localize/en.ts` and `localize/pl.ts`, never inline.
- Per-model behaviour (wizards, art, icons) keys on `device.type`, the catalog's model type (`curtain_3`, `lock_ultra`); `device.model` is the library value and `device.model_name` the product name to show. Calibration wizards extend `calibration-base.ts` (status subscription, waiting for a status, demo actions).
- **Device art:** every model gets its own illustrations (`lock-art.ts`, `cover-art.ts`, `light-art.ts`), not one picture per family. Draw them as our own SVG, modelled on how the device and the app's pictures look; never copy the app's images or bitmaps. States follow the live device data.

## CI

`.github/workflows/ci.yml` runs on every push to `main` and every pull request: ruff and pytest, the panel build (and that the committed bundle is current), hassfest and the HACS validation.

`main` requires these four checks before a pull request merges (administrators may push directly). Dependabot keeps the GitHub Actions up to date weekly; its patch and minor updates merge by themselves once the checks pass (`dependabot-automerge.yml`), major updates wait for a review.

## Releasing

1. Set the new version in `custom_components/ha_switchbot_ble/manifest.json` (semantic versioning) and commit it.
2. Tag and push: `git tag v1.0.1 && git push origin main v1.0.1`.

`.github/workflows/release.yml` runs CI again, checks that the tag matches the manifest version, builds `ha_switchbot_ble.zip` (the content of `custom_components/ha_switchbot_ble/`) and creates the GitHub release with generated notes (Dependabot's pull requests are left out, `.github/release.yml`). The release notes are what users see in Home Assistant's update entity: edit them on GitHub when they need more than the list of pull requests, user actions first. A tag with a suffix (`v1.1.0-beta.1`) becomes a pre-release. The Marketplace installs the zip of the chosen release (`hacs.json`: `zip_release`).
