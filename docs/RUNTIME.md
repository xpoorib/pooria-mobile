# POORIA runtime inspection & capability matrix

This document records what POORIA Mobile is built on — inspected from the
actual [pooria-language](https://github.com/xpoorib/pooria-language)
repository at commit `c346c1c121d65733a61b16bea3baedefc8c06f7f`
(`pooria 0.1.0`) — and, honestly, what does **not** exist yet.

> **Pin note (audit fix):** the previous pin (`b52ee819…`) predated
> upstream's `.por` → `.pooria` source-extension rename. Its module
> loader only fell back to `.por` files (and named extensionful imports
> `Mobile.pooria`, not `Mobile`), so **no template compiled at all**.
> The pin was bumped to `c346c1c…`, whose loader accepts both
> extensions — verified by the full host test suite (simulator e2e +
> embed runner + all-template compile checks). `scripts/fetch-pooria.py`
> and the CLI now also align an existing managed checkout to the pin
> instead of silently reusing a stale fetch, and the pin constant is
> consistency-tested across `__init__.py`, the fetch script and the
> Android `CMakeLists.txt`.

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
| HTTP (desktop) | `HTTP.*` → `http_request` native → upstream `src/http.c`: at the pinned commit, `http://` uses a built-in socket client and `https://` **fork+execs the system `curl` binary**. Neither desktop transport is the mobile contract: POORIA Mobile provides HTTP through the Kotlin host effect (`Mobile.fx_http`, `HttpURLConnection`, bounded 2 MiB responses), and `mobile_http_stub.c` replaces `http.c` in `libpooria.so` (local files work; `http(s)` faults with a clear error pointing at the effect). |
| Sockets (Net/Web) | TCP natives exist and compile for Android, but a mobile UI program must terminate each run (see execution model), so server-style `Web.serve` loops are **not** a mobile pattern. Not exposed as a mobile service in MVP. |
| Package manager | Host-side (`por init/install/...`). Used at build time to produce `.pbc`; device runtime does not need it. |
| Licence of upstream | pooria-language ships an **MIT `LICENSE`** at the pinned commit. POORIA Mobile still *fetches* the pinned sources at build time instead of vendoring a copy (single source of truth, deliberately reviewed pin bumps). Review the pinned commit before bumping it (`SECURITY.md`). |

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
- Effect chaining is bounded: both hosts execute at most **3 chained
  effect rounds** per user event. After the 3rd round the final UI is
  rendered and any still-pending effects are dropped — structure longer
  flows (e.g. permission → action → follow-up) as separate steps.
- This is deliberately simple and debuggable: the same `.pbc` + protocol
  runs on the desktop simulator with the stock `por` binary.

## Capability matrix — POORIA Mobile MVP

| Requested capability | Status | How |
|---|---|---|
| App lifecycle | ✅ MVP | boot / tap / back / effects_result / background events (Kotlin host). |
| Declarative responsive UI | ✅ MVP | POORIA builds a UI tree; Kotlin renders Android Views (dp units, weights, scroll, screen size in boot event). |
| Navigation & screens | ✅ MVP | POORIA owns routing: screens are UI trees + state (`Mobile.screen`), host echoes current screen; back button is an event. |
| Touch & gestures | ◐ MVP | Tap + long-press (read via `Mobile.event_long_press()`) + text input + checkbox. Rich gestures (swipe/drag/pinch) are Phase 2. |
| Camera | ✅ MVP | `camera.capture` effect → system camera via `ACTION_IMAGE_CAPTURE` + FileProvider-style provider; returns app-private file path + dimensions. No `CAMERA` permission needed (delegated camera app). |
| Microphone | ✅ MVP | `mic.record` effect → `MediaRecorder` (3GP/AMR), runtime `RECORD_AUDIO` permission first. |
| GPS / location | ✅ MVP | `location.current` → `LocationManager` (GPS/network, last-known fast path), runtime permission first. |
| Device sensors | ◐ MVP | One-shot snapshots: accelerometer, gyroscope, gravity, light, pressure, proximity, magnetic field. Streaming sensors are Phase 2. |
| Notifications | ✅ MVP | `notify.show` → `NotificationManager` + channel; `POST_NOTIFICATIONS` on Android 13+. |
| File storage | ✅ | POORIA `Files.*` + `Mobile.storage_*` in the app sandbox; host effects for media files. |
| SQLite | ✅ MVP | `sqlite.query` / `sqlite.exec` effects → `SQLiteDatabase` (`pooria.db` in app databases). POORIA's own `DB` module also works via Files. |
| HTTP networking | ✅ MVP (host bridge) | `http.request` effect → `HttpURLConnection` (HTTPS verified by the platform; response size capped while reading). Upstream desktop HTTP transports are not used on Android (see above) and are stubbed with a clear error. |
| Permissions | ✅ MVP | `permission.request` effect → runtime `requestPermissions` dialog; results reported per permission. Manifest declares the full set; trim unused ones before publishing. |
| Background tasks | ◐ MVP | `background.schedule` → `JobScheduler` job that runs one POORIA `background` event. Respects OS deferrals/battery limits; no foreground-service types in MVP. |
| Media playback | ◐ MVP | `media.play` / `media.stop` → `MediaPlayer` (file/content/http sources; note cleartext policy). Rich media UI (seek bars, video surface) is Phase 2. |
| Secure local storage | ✅ MVP | `secure.get/set` → Android Keystore AES-GCM, ciphertext in private SharedPreferences. Desktop simulator uses a plaintext file (flagged simulated — never ship that). |
| Android native bridge | ✅ MVP | JNI: Kotlin → `libpooria.so` (VM core compiled by NDK/CMake). Device services are host effects, not direct POORIA natives (Phase 2 may add `mob_*` natives via a patched native table). |
| Debug/release builds | ✅ | Gradle `assembleDebug` / `assembleRelease` / `bundleRelease`. |
| APK + AAB | ✅ (CI-verified) | Universal APK with arm64-v8a + armeabi-v7a + x86_64 `libpooria.so`; AAB for stores. |
| Release signing | ✅ opt-in | `android/keystore.properties` (gitignored) or CI secrets. Unsigned release builds warn loudly. |
| Project templates & CLI | ✅ | `pooria-mobile new/run/build/export/doctor` (+ `check`, `clean`). |
| iOS | ❌ **Not supported** | No iOS build exists or is claimed. Feasibility investigation (incl. why no build was possible in the audit environment) in `docs/IOS.md`; support matrix in `docs/PLATFORMS.md`. `doctor` reports iOS as unsupported on every host and `build --ios` fails honestly (exit 2). |
| Live VM callbacks (POORIA closures invoked by the OS UI thread) | ⬜ Phase 2 | Would need a new embed API in upstream (`call_function(name, args)`); the per-event model above is the MVP substitute. |

## Testing evidence

- `tests/test_host_simulator.py` runs every template's real logic through
  the stock `por` compiler on the desktop (calculator arithmetic, notes
  CRUD + storage, weather HTTP-effect parsing/offline branch, camera
  effect chaining, vault secure-storage/SQLite/long-press/back) plus
  host-parity checks (current screen echoed into later events) and the
  newer shim helpers (`divider`, `fx_media_stop`, `fx_sqlite_exec`).
- `tests/test_platforms.py` runs without `por` or any mobile SDK:
  pin consistency across CLI/fetch-script/CMake, `doctor` iOS honesty,
  `build --ios`/flag-conflict validation, simulator secure/SQLite
  effect units, and `run --device` fail-fast device checks.
- `tests/test_embed_runner.py` compiles the *same* C sources the Android
  build uses (`por_mobile.c`, `mobile_http_stub.c`, pinned VM core) into a
  desktop runner and executes the calculator `.pbc` through it (7 + 8 = 15).
- CI `.github/workflows/ci.yml` builds a real debug APK and release AAB
  with the Android SDK/NDK and verifies their contents
  (`lib/arm64-v8a/libpooria.so`, `assets/app.pbc`, dex, manifest).
