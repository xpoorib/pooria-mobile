# Changelog

All notable changes to POORIA Mobile are documented here.

## [Unreleased]

### Fixed

- **Runtime pin bumped `b52ee819…` → `c346c1c1…`** (pooria-language).
  The old pin predated upstream's `.por` → `.pooria` rename: its module
  loader did not resolve `use "../lib/Mobile"` against `Mobile.pooria`,
  so *no template compiled*. The new pin's loader accepts both
  extensions. `scripts/fetch-pooria.py` and the CLI now align an existing
  managed checkout to the pin (and rebuild a stale `por`) instead of
  silently reusing a pre-bump fetch; `doctor` warns on a mismatched
  checkout. Upstream ships an MIT `LICENSE` at the new pin.
- Artifact verification is AAB-aware (`base/`-prefixed entries), so valid
  release bundles are no longer rejected by `pooria-mobile build --aab`.
- Android host parity: `effects_result` events now echo the boot
  event's `device` map and carry an empty `payload`, matching the
  desktop simulator (previously `Mobile.device()` returned `{}` after
  the first effect round on Android).
- Android 15 back button: the host registers an `OnBackInvokedCallback`
  on API 33+ (predictive back is the targetSdk 35 default and bypasses
  legacy `onBackPressed()`), so POORIA `back` events fire again;
  API 26–32 keep the legacy path.
- `http.request` on Android now enforces the 2 MiB cap *while* reading
  instead of buffering the whole response first.
- `secure.set` on Android uses `SharedPreferences.commit()` so a stored
  secret is durable before success is reported.
- Desktop simulator echoes the currently shown screen into later
  events (like `PooriaRuntime.currentScreen` on Android).
- `pooria-mobile run --device` checks for adb and an authorized device
  before starting the Gradle build (fail fast).
- `doctor`: Gradle version probed once; `target abi` only passes when
  an NDK is actually present (a host C compiler no longer counts).
- `build` rejects `--release --debug` and `--apk --aab` conflicts
  instead of silently preferring one side.

### Added

- **`vault` template + example** (`templates/vault/`, `examples/vault/`):
  Keystore secure storage, SQLite create/insert/query, long-press and
  back-event handling — previously unexercised by any sample.
- Shim helpers in `lib/Mobile.pooria`: `event_screen()`,
  `event_long_press()`, `divider()`, `fx_sqlite_exec()`, `fx_media_stop()`
  (the `divider` node was already rendered by both hosts but had no
  builder, and long-press events could not be read from POORIA at all).
- `pooria-mobile build --ios`: explicitly unsupported — prints why and
  exits 2 (no silent fake artifact, no usage-error confusion).
- `doctor` gains an informational `ios toolchain` check that warns on
  every host OS and never passes while iOS is unsupported.
- `docs/PLATFORMS.md`: platform support matrix with Android device
  requirements, build-host prerequisites, simulator effect fidelity,
  and the unsupported-feature list. `docs/IOS.md` rewritten as a
  feasibility investigation with the gates required before iOS may be
  claimed.
- Tests: `tests/test_platforms.py` (pin consistency, doctor/iOS
  honesty, CLI validation, simulator secure/SQLite units, fail-fast
  device checks) and simulator e2e coverage for the `vault` template,
  screen echoing, and the new shim helpers.

## [0.1.0] - MVP

First Android MVP of the official POORIA Mobile framework, built on the
inspected `pooria-language` runtime (pinned commit
`b52ee819d0db11346a1edef8ec707cb721896152`, `pooria 0.1.0`).

### Added

- CLI (`pooria-mobile`): `new` (project templates), `run` (desktop simulator
  + `--device` via adb), `build` (debug/release APK & AAB), `export`
  (release artifacts + checksums), `doctor` (honest toolchain checks),
  `check`, `clean`.
- Pure-POORIA mobile shim `lib/Mobile.pooria`: event/state/services protocol,
  declarative UI builders, file storage, effect constructors.
- Android host (Kotlin, framework APIs only, minSdk 26 / targetSdk 35):
  declarative UI rendering to Android Views, navigation via POORIA state,
  tap/long-press/input events, back events, responsive dp/weight layout.
- Device effects: HTTP (`HttpURLConnection`), camera capture, microphone,
  GPS/location, one-shot sensors, notifications, runtime permissions,
  Keystore AES-GCM secure storage, SQLite query/exec, media playback,
  JobScheduler background runs.
- Native runtime: JNI bridge + shared embed code compiling the pinned
  POORIA VM core into `libpooria.so` (arm64-v8a primary, plus
  armeabi-v7a/x86_64), with an Android HTTP stub replacing the desktop
  curl transport.
- Templates/examples: blank counter, calculator, notes (screens + storage),
  weather (HTTP effect, Open-Meteo), camera & device demo.
- Desktop simulator with simulated device effects (real HTTP/SQLite),
  scripted and interactive modes.
- CI: Python tests, host e2e against the real `por` compiler and the native
  embed runner, Android APK/AAB builds with artifact verification.
- Release workflow (tag-triggered; signed only via repository secrets).
- Docs: architecture, CLI, UI, API/effects, Android/signing/Myket,
  runtime capability matrix, release process, iOS future-milestone design.

### Known limitations (honest)

- Per-event execution model: POORIA programs run to completion each event;
  no live-VM callbacks yet (Phase 2).
- Rich gestures, streaming sensors/media UI, foreground services and push
  are not in MVP. iOS is a documented future milestone, not implemented.
- Upstream has no `LICENSE` file at the pinned commit; sources are fetched,
  not vendored (see `docs/RUNTIME.md`).
