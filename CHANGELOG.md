# Changelog

All notable changes to POORIA Mobile are documented here.

## [Unreleased]

### Fixed

- Artifact verification is AAB-aware (`base/`-prefixed entries), so valid
  release bundles are no longer rejected by `pooria-mobile build --aab`.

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
