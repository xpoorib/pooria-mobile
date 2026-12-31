# Architecture

```
┌────────────────────────────── host (developer machine / CI) ─────────────────────────────┐
│  por build src/main.pooria ──► build/app.pbc   (verified bytecode, stdlib compiled in)       │
│  pooria-mobile build: stage app.pbc ─► android/app/src/main/assets/app.pbc                │
│  Gradle + CMake/NDK:  pinned pooria-language C core ─► lib/arm64-v8a/libpooria.so (+v7a,x86_64) │
└───────────────────────────────────────┬───────────────────────────────────────────────────┘
                                        │ APK / AAB (universal, multi-ABI)
┌───────────────────────────────────────▼─────────────────── Android device ────────────────┐
│  Kotlin host (framework APIs only, no AndroidX)                                            │
│    MainActivity ── UiRenderer (POORIA UI tree ─► Android Views)                            │
│    PooriaRuntime ── writes event.json/state.json, calls JNI nativeRun(pbc, filesDir)       │
│    Effects ── camera/GPS/sensors/mic/HTTP/SQLite/secure-store/notifications/media/jobs     │
│  libpooria.so (JNI bridge + por_mobile embed + pinned VM core + mobile_http_stub)          │
│    pbc_load (verifies) ─► vm_run_program ─► Mobile.respond writes result.json              │
│  App sandbox: files/.pooria-mobile/{event,state,result}.json, files/storage/, databases/  │
└────────────────────────────────────────────────────────────────────────────────────────────┘
```

## Layers

1. **POORIA application** (`src/main.pooria` + `lib/Mobile.pooria`). Pure POORIA.
   Reads the event, computes a declarative UI tree + effects + next state,
   calls `Mobile.respond`. Runs identically on desktop (`por run app.pbc`)
   and on Android (inside the VM). This is the developer's primary language
   surface.

2. **Host file protocol** (the contract between 1 and 3):
   `$POORIA_MOBILE_HOME/.pooria-mobile/event.json|state.json` in,
   `result.json` out. Chosen because it needs no upstream VM changes,
   works with the stock compiler today, and is trivially testable.

3. **Android host** (Kotlin, `com.pooria.mobile`): renders UI trees to real
   Android Views, collects inputs on taps, executes effects, owns lifecycle
   (including the Android 15 edge-to-edge insets handling), permissions and
   camera activity results. Framework APIs only — the template has **zero**
   third-party Android dependencies, which keeps builds robust.

4. **Native runtime** (`libpooria.so`): JNI bridge → shared embed code
   (`por_mobile.c`, also used by the desktop test runner) → pinned upstream
   VM core (`common/bc/format/verify/value/gc/vm/natives/net/binio/json/fs`),
   with `mobile_http_stub.c` replacing upstream's curl-based `http.c`
   (local files work; http(s) directs to the host effect). The compiler,
   package manager and stdlib *compiler* sources are not shipped on device:
   the `.pbc` already contains compiled modules.

## Key decisions & trade-offs

- **Per-event execution, not a live VM.** Upstream has no public API to
  invoke a named POORIA function with host-supplied values after startup.
  Re-running the whole program per event (with persisted state) needs zero
  upstream changes, keeps each run crash-isolated, and makes the desktop
  simulator an exact behavioural match. Cost: programs must terminate each
  run and thread state explicitly. Phase 2 (below) removes this.
- **Fetch, don't vendor, the VM.** Builds clone `xpoorib/pooria-language`
  at a pinned commit (`scripts/fetch-pooria.py`, overridable via
  `POORIA_SRC`). One source of truth. The pin must be understood by the
  compiler's module loader (`.pooria` imports included) — a stale pin
  once broke every template; fetch/ensure now align managed checkouts
  to the pin (see `docs/RUNTIME.md`).
- **Effects for device services.** POORIA's native table is fixed upstream;
  adding `mob_*` natives would require patching `natives.c`. Effects keep
  the boundary explicit, serialisable and simulator-friendly. Downside:
  device calls are round-trips through a new POORIA run (fine for
  capture/lookup-style APIs; streaming APIs are Phase 2).
- **Framework-only Kotlin.** No AndroidX/Compose: fewer moving parts,
  no version-matrix surprises, universal APK possible. UI is rendered from
  POORIA trees to Views programmatically.

## Phase 2 sketch (not in MVP — do not mistake for shipped features)

1. Upstream embed API `por_call(vm, "handler", args) -> value` (new C file
   in pooria-language, or a small patch carried by this repo), enabling a
   live VM: POORIA registers handlers once; the host calls them per event.
2. Direct JNI-backed `mob_*` natives for streaming sensors, audio players,
   HTTP streaming — replacing effect round-trips where latency matters.
3. Richer gestures (swipe/drag), video surface node, list virtualisation.
4. iOS host (Swift shell + same `.pbc` + Darwin build of the VM core) —
   feasibility investigated, **not implemented**; see `docs/IOS.md` for
   the component mapping and the gates that must pass before support
   may be claimed, and `docs/PLATFORMS.md` for the support matrix.
