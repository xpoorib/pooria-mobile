# iOS — feasibility investigation (not implemented, no build claimed)

**POORIA Mobile does not support iOS in this release.** There is no
Swift host, no Xcode project, no Darwin build of the VM, and no CLI
path that produces an `.ipa` or an iOS simulator build.
`pooria-mobile build --ios` exits with an explanation instead of an
artifact, and `pooria-mobile doctor` reports an `ios toolchain`
warning on every host OS so its output can never be misread as
claiming iOS readiness.

This document records what was investigated, what evidence exists,
and what would have to happen before iOS support could honestly be
claimed. It replaces the earlier "design sketch" with findings from
the current architecture.

## Investigation environment (2026-12-31)

The audit was performed on a Linux x86_64 sandbox. Toolchain probe:

| Tool | Present? |
|---|---|
| `xcodebuild` / Xcode | ❌ missing (no macOS, no `/Applications`) |
| `swift` / `swiftc` | ❌ missing |
| `clang` (Apple or otherwise) | ❌ missing (host `cc`/`gcc` only) |
| `java` / Gradle / Android SDK / `adb` | ❌ missing (Android builds likewise impossible *in this sandbox*; they are covered by CI, see [PLATFORMS.md](PLATFORMS.md)) |
| Python, git, gcc, make | ✅ present — enough for the desktop simulator, template compilation, and compiling the shipped C embed sources on the host |

Consequences, stated plainly:

- **No iOS build was attempted, because none is possible here.**
  Apple toolchains require macOS; there is no Linux path to an
  unsigned simulator build, let alone a signed device build.
- **No Darwin compilation of the VM core was attempted either.**
  The core sources compile cleanly with host gcc (`-std=c11 -Wall
  -Wextra`, embed-runner test), which is encouraging for portability
  but is *not* evidence they build or run under Apple clang/the
  Darwin SDK. Do not cite it as iOS validation.
- What *was* verified: the platform-neutral parts an iOS host would
  reuse — every template's `.pbc` compiles with the pinned compiler
  and behaves identically through the simulator protocol, and the
  exact [`por_mobile`](../src/pooria_mobile/resources/android/app/src/main/cpp/por_mobile.h)
  embed entry point (`por_mobile_run_pbc(bytes, len)`) runs real app
  bytecode outside Android (desktop embed runner).

## Why the architecture is iOS-feasible in principle

The layering was designed platform-neutrally; an iOS host would reuse
everything except the Android-specific shell:

| Layer today | iOS analogue | Notes / risk |
|---|---|---|
| `lib/Mobile.pooria` + app `main.pooria` → verified `.pbc` | **Unchanged** | Same bytecode; templates run as-is (proven via the simulator protocol). |
| File protocol (`event.json` / `state.json` / `result.json` under `$POORIA_MOBILE_HOME/.pooria-mobile`) | **Unchanged** | Host writes/reads the same JSON in the app sandbox (Documents/Application Support). |
| Embed entry `por_mobile_run_pbc()` (C11, no JNI) | Linked into the app as a static library/framework, called from Swift via a C bridging module | `jni_bridge.c` is Android-only and would be replaced, not ported. `setenv(POORIA_MOBILE_HOME)` in the JNI layer becomes app-sandbox path setup. |
| Pinned VM core (`common/bc/format/verify/value/gc/vm/natives/net/binio/json/fs`) | Compiled with Xcode clang for `arm64` (device) + `arm64`/`x86_64` (simulator) | POSIX `fs`/`net` *should* map to Darwin, but this is **unverified** — the first spike must compile the core untouched and run the calculator `.pbc` before any host work. |
| `mobile_http_stub.c` (replaces upstream `http.c`) | Reused as-is | Upstream desktop HTTP relies on desktop transports (socket client for `http://`, curl process for `https://`); neither assumption should be carried into a sandboxed app. The stub keeps local-file reads and directs `http(s)` to the host effect — the right boundary on iOS too. |
| Kotlin host: `UiRenderer` (UI tree → `View`s) | Swift host building `UIView` hierarchies from the same tree JSON | Largest single work item; node-for-node parity with `UiRenderer.kt` + conformance fixtures. |
| Kotlin host: `Effects` catalog | Swift implementations: `URLSession` (http), `CLLocationManager` (location), `AVCaptureSession`/`UIImagePickerController` (camera), `AVAudioRecorder` (mic), `CMMotionManager` (sensor snapshots), `UNUserNotificationCenter` (notify), `sqlite3` C API (already in the OS) | Effect *kinds and result shapes stay identical* so POORIA code is portable; only the host implementations differ. |
| Android Keystore AES-GCM (`secure.*`) | Keychain Services (`kSecClassGenericPassword`) | Different OS API, same contract (`found`/`value`). Simulator already documents the plaintext stand-in. |
| Runtime permissions (`requestPermissions`) | `Info.plist` usage-description strings + per-API authorization (`CLLocationManager`, `AVCapture`/`AVAudio`, `UNUserNotificationCenter`) | No single generic dialog: each effect needs its purpose string declared at scaffold time — a CLI/scaffold change, not just host code. |
| `JobScheduler` (`background.schedule`) | `BGTaskScheduler` (`BGAppRefreshTask`/`BGProcessingTask`) | Best-effort windows only; App Store background limits are stricter. The effect must keep reporting `{ok}` scheduling semantics honestly (no exact-alarm promise). |
| Camera via `ACTION_IMAGE_CAPTURE` + FileProvider | `UIImagePickerController` / `AVCaptureSession` writing into the sandbox | No `CAMERA` permission dance identical to Android's: iOS photo capture needs its own authorization + `NSCameraUsageDescription`. |
| Gradle/NDK/CMake APK build | Xcode project + `xcodebuild` on macOS runners; code signing + provisioning for device `.ipa` | Paid Apple Developer Program membership is required for device distribution and App Store submission. |

## Known iOS-specific work items (for whoever starts the milestone)

- Privacy manifest (`PrivacyInfo.xcprivacy`) and required-reason API
  declarations for store submission.
- Per-effect `Info.plist` usage descriptions generated by the CLI at
  scaffold time (location, camera, microphone, notifications).
- Background-task identifiers declared in `Info.plist`
  (`BGTaskSchedulerPermittedIdentifiers`) or `background.schedule`
  must degrade to an honest error.
- 16 KB page alignment is an Android 15 concern; on iOS the analogous
  gates are current Xcode/SDK versions and App Store review rules.
- Swift/Kotlin host parity: keep the effect catalog identical and add
  a conformance test that replays the simulator protocol fixtures
  (boot/tap/effects_result sequences) against both hosts.

## Gate for claiming iOS support (all must pass; none has)

1. The pinned VM core compiles untouched under Xcode clang for
   simulator `arm64`, and the embed runner equivalent executes the
   calculator template (`7 + 8 = 15`) through `por_mobile_run_pbc`.
2. A Swift host renders every template's UI tree and round-trips
   boot/tap/effects_result events identically to the Android host and
   desktop simulator (shared protocol fixtures pass on all three).
3. Each effect either works on a physical iOS device (camera, GPS,
   sensor snapshot, mic, notification, HTTP, SQLite, Keychain
   secure storage, background task) or returns a documented
   `{"error": ...}` — with at least secure storage + SQLite +
   location smoke-tested on device, not only in the simulator.
4. `pooria-mobile build --ios` builds and signs a simulator app (and,
   with a signing identity, a device `.ipa`) in CI on a macOS runner;
   `doctor` then reports the iOS toolchain from real probes.
5. `docs/PLATFORMS.md` is updated from "not supported" with the
   evidence above.

Until then: **Android + desktop simulator only, honestly labelled.**
