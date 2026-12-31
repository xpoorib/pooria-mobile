# Platform support matrix

What POORIA Mobile genuinely supports today, what each platform needs,
and what is deliberately **not** supported. This page is the reference
for support claims; `docs/RUNTIME.md` has the capability-by-capability
matrix and `docs/IOS.md` the iOS feasibility investigation.

## Summary

| Platform | Support | Evidence |
|---|---|---|
| Android (APK/AAB builds) | ✅ Supported | CI `android-build` job builds and structurally verifies a debug APK + release AAB (`lib/arm64-v8a/libpooria.so`, `assets/app.pbc`, dex, manifest). The device code path (`por_mobile.c` + `mobile_http_stub.c` + pinned VM core) is compiled and executed on every host test run (`tests/test_embed_runner.py`). |
| Android (on-device runtime) | ✅ Supported, with the MVP execution model | Kotlin host + JNI bridge in the template; POORIA logic is additionally exercised end-to-end by the desktop simulator, which speaks the identical event/state/result protocol. Physical-device testing is still recommended before publishing — no emulator/device run is part of the automated suite. |
| Desktop simulator (`pooria-mobile run`) | ✅ Supported (development/testing) | Runs the *same* verified `.pbc` with the stock `por` binary on Linux/macOS/Windows hosts. Device effects are simulated and marked `"simulated": true` (real HTTP/SQLite; see below). |
| iOS | ❌ **Not supported** | No Swift host, no Xcode project, no Darwin build, no CLI build path exists. `pooria-mobile build --ios` fails with an explanation (exit 2) and `pooria-mobile doctor` reports the iOS toolchain as unsupported on every host OS. Feasibility: [docs/IOS.md](IOS.md). |
| Other (web, desktop apps, embedded) | ❌ Not supported | The `.pbc` + file protocol are portable in principle, but no host is shipped. |

**Validation honesty:** the automated suite proves (a) all templates
compile with the pinned compiler, (b) their logic behaves correctly
through the simulator protocol, and (c) the exact C sources shipped in
`libpooria.so` execute real app bytecode on the host. It does **not**
run an emulator or physical device, and APK/AAB assembly depends on
the CI job (or your local SDK/NDK install). Do not read "supported"
here as "tested on your device" — install on a real device before
publishing.

## Android

### Device requirements (running an app)

| Requirement | Detail |
|---|---|
| OS version | Android 8.0 (API 26, `minSdk 26`) or newer; `targetSdk 35` (Android 15). |
| CPU ABI | **arm64-v8a** is the primary target (Android 15-era 64-bit devices). The universal APK also contains `armeabi-v7a` (older 32-bit devices) and `x86_64` (emulators). AABs are split per ABI by the store. |
| Storage | Free space for the APK plus app-private data (photos, recordings, SQLite DB, `storage/` files live in the app sandbox). |
| Installing | USB debugging enabled and the device authorized for `adb`, **or** an emulator (API 26+, x86_64 or arm64 system image) started before `pooria-mobile run --device`. |
| Optional hardware | Camera capture delegates to the system camera app (`ACTION_IMAGE_CAPTURE`) and needs a device with a camera app; GPS/sensors/microphone effects need the corresponding hardware. All `<uses-feature>` entries are `required="false"`, so devices without them can still install the app — the effects then return `{"error": ...}` service results. |
| Permissions | Runtime permissions are requested on demand via the `permission.request` effect. The template manifest declares the full MVP set; **trim unused permissions before publishing** (see [docs/ANDROID.md](ANDROID.md#permissions)). |

### Build host prerequisites (building an APK/AAB)

Run `pooria-mobile doctor` first — it checks every row below.

| Tool | Version | Notes |
|---|---|---|
| Python | ≥ 3.9 | CLI host; use a venv (`python3 -m venv .venv`). |
| git | any recent | Fetches the pinned `pooria-language` sources (network access to github.com required on first fetch). |
| C compiler + make | gcc/clang | Builds the `por` compiler from the pinned sources. |
| JDK | 17+ (Temurin recommended) | Gradle/AGP requirement; set `JAVA_HOME`. |
| Gradle | 8.9+ | On PATH, or Android Studio; the CLI generates the wrapper when Gradle is present. |
| Android SDK | platform `android-35`, build-tools `35.0.0` | `sdkmanager "platforms;android-35" "build-tools;35.0.0"` |
| Android NDK | 27.x LTS (pinned example: `27.2.12479018`) | Builds `libpooria.so` for all three ABIs; 27.x gives the 16 KB page-size alignment Android 15 devices require. |
| CMake (SDK) | 3.22.1 | Declared in the template build. |
| adb | any recent (platform-tools) | Only for `run --device`; checked *before* building so a missing device fails fast. |

First Gradle build also needs network access to Google's Maven /
Maven Central / Gradle Plugin Portal for the Android Gradle Plugin
(8.7.3) and Kotlin plugin (2.0.21). Signing a release build needs a
keystore via `android/keystore.properties` (gitignored) — see
[docs/ANDROID.md](ANDROID.md#signing-release).

### What Android gives you (and its limits)

Everything in the [capability matrix](RUNTIME.md#capability-matrix--pooria-mobile-mvp),
with these headline limits:

- **Per-event execution:** your program runs to completion once per
  event and must call `Mobile.show`/`Mobile.respond`. There is no live
  VM kept between events and no preemptive watchdog — a non-terminating
  program stalls the background VM thread (UI stays responsive).
- **Effect rounds:** the host chains at most **3 effect rounds**
  (respond-with-effects → re-run with `effects_result`). Flows like
  permission → action, or create-table → insert+query, fit; design
  longer chains as separate user-visible steps.
- **One-shot device APIs:** sensors are snapshots, microphone records
  1–15 s to a file, media is play/stop without a media UI. Streaming
  APIs are Phase 2.
- HTTP from POORIA's desktop stdlib (`HTTP.*`) does **not** work on
  Android (upstream uses desktop transports); use the `http.request`
  host effect (`Mobile.fx_http`), which is what `mobile_http_stub.c`
  directs you to with a clear error.

## Desktop simulator

Same POORIA code and protocol, no SDK needed:

| Needs | Not needed |
|---|---|
| Python ≥ 3.9, a `por` binary (auto-built from the pinned sources), a C compiler + make for that build | JDK, Gradle, Android SDK/NDK, a device |

Effect fidelity in the simulator:

| Effect | Simulator behaviour |
|---|---|
| `http.request` | **Real** (urllib, 2 MiB cap) |
| `sqlite.query` / `sqlite.exec` | **Real** (sqlite3, persisted per project) |
| `secure.get` / `secure.set` | Round-trips, but stored in a **plaintext** JSON file flagged `"simulated": true` — development only, never ship secrets to the simulator store |
| `permission.request` | Always grants, flagged simulated |
| `camera.capture`, `mic.record` | Returns a simulated result with an empty path |
| `location.current` | Returns `POORIA_SIM_LAT`/`POORIA_SIM_LON` (default Tallinn) |
| `sensor.read` | Canned accelerometer `[0, 9.81, 0]`, zeros otherwise |
| `notify.show`, `media.play/stop`, `background.schedule` | No-ops/errors reported as simulated |

## iOS

**Not supported. No iOS build exists and none is claimed.** See
[docs/IOS.md](IOS.md) for the feasibility investigation (what would be
needed, what blocked investigation in a Linux/no-Xcode environment,
and the gates that must pass before anyone may claim iOS support).
`pooria-mobile build --ios` prints that explanation instead of
producing an artifact.

## Unsupported on every platform (Phase 2, not MVP)

- Live-VM callbacks / POORIA closures invoked by the OS UI thread
  (needs a new embed API upstream).
- Streaming sensors, audio/video capture surfaces, media seek UI,
  rich gestures (swipe/drag/pinch), list virtualisation.
- POORIA-side threads, exact alarms, foreground services, push
  messaging.
- iOS host of any kind (see above).
- Store approval of any kind: building a signed AAB/APK is not a
  guarantee of Google Play, Myket, or App Store acceptance.
