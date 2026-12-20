# Instructions for AI coding agents

AI-assisted contributions are welcome. Most of this project's own code is written with AI. These rules exist because agents tend to build a working but parallel structure next to the existing one.

Before writing code, read `CONTRIBUTING.md`: "How it fits together", "Adding a model", "Adding a setting", the catalog helpers, where tests go, the protocol-note outline and the rules for texts. Then open the closest existing model or family and follow it. Lights, covers, locks and keypads are complete examples of each layer.

## Scope
- One feature per pull request. For anything larger than a model or a few settings, open an issue first with what you found (commands, registers, values, what was tested on which device and firmware).
- Do not change `sbble/core/` (connection, encryption, device base) in a device PR. A transport fix is its own PR, with tests in `tests/sbble/test_transport.py`.
- Writes that have not been tested on the real model stay out: show the value read-only until someone confirms the write on hardware.
- Leave the version in `manifest.json` unchanged.

## Library (`sbble/`)
- One module per concrete device in `devices/<family>/`. Shared code goes into the family's `*_base.py`. Protocol commands and decoding are methods of the device classes, in the same file. Do not add per-feature helper modules (`<device>_volume.py`, `<device>_settings.py`).
- Talk to the device through `Device.request()` / `command()` / `commands()`. Do not add a second session mode, your own locking or your own retry logic.
- After a successful write, `merge()` the new value. When a read fails or is skipped, keep the previously known values. Never blank data you did not re-read.
- Errors are `OperationError` with a short message. Do not add status enums, attempt or report dataclasses, or diagnostics for single operations.
- No defensive code for things that cannot happen: in asyncio nothing runs between two lines without an `await`. If two methods share a try/except/finally block, factor it out once.

## Entities (`catalog/`)
- Describe entities with the existing helpers from `catalog/base.py`.
- One entity per setting. A writable setting is a select / switch / number that shows the current value. Do not add a read-only sensor next to it or a "… control" entity.
- Reuse existing data keys and translation keys when the meaning is the same (`backlight_mode`, `sound_enabled`, `voice_language`, …). No model-prefixed copies.
- Settings are read through `ModelSpec(..., refresh=...)` (after startup and every 6 h), with the standard `refresh_button("-refresh_settings", ...)`.
- Never change a released `type`, `key` or `uid`: entity ids and history depend on them.
- No `if model == …` branches in `panel/`, platforms or `diagnostics.py`. Everything is derived from the catalog; if the derivation does not fit a new case, fix it generically.

## Tests, docs, texts
- Tests go into the existing files listed in `CONTRIBUTING.md`. Do not add a new test file per feature. Regenerate the entity snapshot only for intended entity changes.
- One protocol note per device or family, `docs/<device>.md`, following the outline in `CONTRIBUTING.md`.
- New strings only in `translations/en.json`; update the device's row in the README.

## Reverse engineering and private data
- No app internals in code, comments, tests or docs: no APK file or asset names, decompiled class, method or function names, plugin names or versions, internal service ids, or quoted app source. Describe behaviour in plain words; frames and byte layouts are fine.
- No real Bluetooth addresses, keys, key ids, account ids, tokens, passcodes or card ids anywhere. Use `AA:BB:CC:DD:EE:FF` and the dummy key from the tests; scrub captured bytes before committing them.

## Style and panel
- Follow "Code style" and "Panel" in `CONTRIBUTING.md`: comments only for the why (date device observations), delete unused code, no compatibility shims.
- Panel changes: HA look, texts in `localize/en.ts` + `pl.ts`, a demo device and a Playwright check for each new view, and per-model SVG art drawn by us, never copied from the app. Keep family code in the family's folder and demo module, not in the shared files, and run `tests/panel/run_panel.py OUT --changed`.

## Pull request
- Fill in the template. Say which model and firmware were tested on real hardware and what was only tested with mocks.
- Keep the diff small: less code that follows the existing structure beats more code with extra safety layers.
