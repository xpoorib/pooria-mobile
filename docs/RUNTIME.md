# POORIA runtime inspection & capability matrix

This document records what POORIA Mobile is built on — inspected from the
actual [pooria-language](https://github.com/xpoorib/pooria-language)
repository at commit `b52ee819d0db11346a1edef8ec707cb721896152`
(`pooria 0.1.0`) — and, honestly, what does **not** exist yet.

## What POORIA provides today (verified by building and running it)

| Capability | Reality |
|---|---|
| Compiler | C11, from scratch. `por build <file.pooria>` → verified bytecode `.pbc`; `por check`, `por fmt`, `por test`, `por lint`, `por doc` exist. |
| Bytecode | Custom stack-machine ISA (~60 opcodes), CRC-protected `.pbc`, verified on load (`pbc_load` runs the verifier). |
| VM | Embeddable C API: `pbc_load`, `vm_create`, `vm_run_program`, `vm_destroy`. A complete program runs to completion synchronously; there is **no public "call a named function later" API** — `vm_run_snippet` exists for the REPL but takes bytecode protos, not host values. |
| GC / values | Mark-sweep GC, tagged values (Nil/Bool/Int/Num/Object), records, closures, maps/lists, try/rescue errors. |
| Stdlib | Pure-POORIA modules embedded by the host compiler: Math, Strings, Collections, Conversion, IO, Files, JSON, Binary, Encoding, Time, Net, HTTP, Web, API, DB. `.pbc` images are self-contained (used modules are compiled in). |
| Files | POSIX file natives (`Files.*`) — work on Android with absolute app-private paths. |
| JSON | `JSON.parse/stringify` natives — used by the mobile host protocol. |
| DB | `DB.pooria` key-value engine on Binary/Files natives — available inside POORIA Mobile apps (app-private files). |
| HTTP (desktop) | `HTTP.*` → `http_request` native → upstream `src/http.c`, which **fork+execs the system `curl` binary**. Android apps have no `curl`, so this native honestly faults on Android. POORIA Mobile therefore provides HTTP through the Kotlin host effect (`Mobile.fx_http`), implemented with `HttpURLConnection`. |
| Sockets (Net/Web) | TCP natives exist and compile for Android, but a mobile UI program must terminate each run (see execution model), so server-style `Web.serve` loops are **not** a mobile pattern. Not exposed as a mobile service in MVP. |
| Package manager | Host-side (`por init/install/...`). Used at build time to produce `.pbc`; device runtime does not need it. |
| Licence of upstream | pooria-language currently ships **no LICENSE file**. POORIA Mobile therefore *fetches* the pinned sources at build time instead of vendoring a copy into this repository. The upstream owner should add a licence (and this repo notes the gap in `SECURITY.md`); until then, redistribution terms are the upstream owner's to clarify. |

## Execution model (MVP v0.1) — read this before writing apps

The host (Kotlin, Android) runs your compiled program **once per event**
(boot, tap, back, effects_result, background):

1. Host writes `.pooria-mobile/event.json` + `state.json` under the
   app-private files directory (`$POORIA_MOBILE_HOME`).
2. `libpooria.so` loads your verified `.pbc` and runs it to completion.
3. Your program ends with `Mobile.show(ui, state)` or
   `Mobile.respond(ui, state, effects)`, writing `result.json`.
4. Host renders the UI tree and executes any effects (camera, GPS, HTTP,
   SQLite, …), then re-runs you with an `effects_result` event carrying
   service results.

Consequences, honestly:

- Your program **must terminate** on every run. Long-blocking loops will
  stall the background VM thread (the UI stays responsive, the app does
  not progress). A preemptive watchdog is a Phase-2 item.
- State lives in the state map you return (plus `Mobile.storage_*` files).
  There is no live VM kept between events in MVP.
- This is deliberately simple and debuggable: the same `.pbc` + protocol
  runs on the desktop simulator with the stock `por` binary.

## Capability matrix — POORIA Mobile MVP

| Requested capability | Status | How |
|---|---|---|
| App lifecycle | ✅ MVP | boot / tap / back / effects_result / background events (Kotlin host). |
| Declarative responsive UI | ✅ MVP | POORIA builds a UI tree; Kotlin renders Android Views (dp units, weights, scroll, screen size in boot event). |
| Navigation & screens | ✅ MVP | POORIA owns routing: screens are UI trees + state (`Mobile.screen`), host echoes current screen; back button is an event. |
| Touch & gestures | ◐ MVP | Tap + long-press + text input + checkbox. Rich gestures (swipe/drag/pinch) are Phase 2. |
| Camera | ✅ MVP | `camera.capture` effect → system camera via `ACTION_IMAGE_CAPTURE` + FileProvider-style provider; returns app-private file path + dimensions. No `CAMERA` permission needed (delegated camera app). |
| Microphone | ✅ MVP | `mic.record` effect → `MediaRecorder` (3GP/AMR), runtime `RECORD_AUDIO` permission first. |
| GPS / location | ✅ MVP | `location.current` → `LocationManager` (GPS/network, last-known fast path), runtime permission first. |
| Device sensors | ◐ MVP | One-shot snapshots: accelerometer, gyroscope, gravity, light, pressure, proximity, magnetic field. Streaming sensors are Phase 2. |
| Notifications | ✅ MVP | `notify.show` → `NotificationManager` + channel; `POST_NOTIFICATIONS` on Android 13+. |
| File storage | ✅ | POORIA `Files.*` + `Mobile.storage_*` in the app sandbox; host effects for media files. |
| SQLite | ✅ MVP | `sqlite.query` / `sqlite.exec` effects → `SQLiteDatabase` (`pooria.db` in app databases). POORIA's own `DB` module also works via Files. |
| HTTP networking | ✅ MVP (host bridge) | `http.request` effect → `HttpURLConnection` (HTTPS verified by the platform). Upstream curl native is unavailable on Android (see above) and is stubbed with a clear error. |
| Permissions | ✅ MVP | `permission.request` effect → runtime `requestPermissions` dialog; results reported per permission. Manifest declares the full set; trim unused ones before publishing. |
| Background tasks | ◐ MVP | `background.schedule` → `JobScheduler` job that runs one POORIA `background` event. Respects OS deferrals/battery limits; no foreground-service types in MVP. |
| Media playback | ◐ MVP | `media.play` / `media.stop` → `MediaPlayer` (file/content/http sources; note cleartext policy). Rich media UI (seek bars, video surface) is Phase 2. |
| Secure local storage | ✅ MVP | `secure.get/set` → Android Keystore AES-GCM, ciphertext in private SharedPreferences. Desktop simulator uses a plaintext file (flagged simulated — never ship that). |
| Android native bridge | ✅ MVP | JNI: Kotlin → `libpooria.so` (VM core compiled by NDK/CMake). Device services are host effects, not direct POORIA natives (Phase 2 may add `mob_*` natives via a patched native table). |
| Debug/release builds | ✅ | Gradle `assembleDebug` / `assembleRelease` / `bundleRelease`. |
| APK + AAB | ✅ (CI-verified) | Universal APK with arm64-v8a + armeabi-v7a + x86_64 `libpooria.so`; AAB for stores. |
| Release signing | ✅ opt-in | `android/keystore.properties` (gitignored) or CI secrets. Unsigned release builds warn loudly. |
| Project templates & CLI | ✅ | `pooria-mobile new/run/build/export/doctor` (+ `check`, `clean`). |
| iOS | ⬜ later milestone | Design in `docs/IOS.md`. No iOS claim is made by this release. |
| Live VM callbacks (POORIA closures invoked by the OS UI thread) | ⬜ Phase 2 | Would need a new embed API in upstream (`call_function(name, args)`); the per-event model above is the MVP substitute. |

## Testing evidence

- `tests/test_host_simulator.py` runs every template's real logic through
  the stock `por` compiler on the desktop (calculator arithmetic, notes
  CRUD + storage, weather HTTP-effect parsing/offline branch, camera
  effect chaining).
- `tests/test_embed_runner.py` compiles the *same* C sources the Android
  build uses (`por_mobile.c`, `mobile_http_stub.c`, pinned VM core) into a
  desktop runner and executes the calculator `.pbc` through it (7 + 8 = 15).
- CI `.github/workflows/ci.yml` builds a real debug APK and release AAB
  with the Android SDK/NDK and verifies their contents
  (`lib/arm64-v8a/libpooria.so`, `assets/app.pbc`, dex, manifest).
