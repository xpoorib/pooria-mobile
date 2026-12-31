# POORIA Mobile

**Build real Android applications in [POORIA](https://github.com/xpoorib/pooria-language)** —
the statically-typed language with its own compiler, verified bytecode (`.pbc`)
and C11 virtual machine. Your app logic, UI and navigation are written in
POORIA; the framework compiles them to verified bytecode, bundles the real
POORIA VM into `libpooria.so` (arm64-v8a primary), and ships installable
APK/AAB artifacts.

```pooria
use "../lib/Mobile".

let st as Map[Any, Any] be Mobile.state().
let count as Int be Mobile.state_int(st, "count", 0).
if Mobile.event_type() == "tap" and Mobile.event_id() == "increment" then
  set count to count + 1.
end
set st["count"] to count.
Mobile.show(
  Mobile.screen("home", "POORIA Mobile",
    Mobile.column([Mobile.text("Count: " + to_text(count)),
                   Mobile.button("increment", "Increment")])),
  st).
```

## Status — honest MVP (v0.1.0)

What works today, and what deliberately doesn't yet, is documented in
[docs/RUNTIME.md](docs/RUNTIME.md). The short version:

- ✅ Real Android builds: debug APK + release APK/AAB, arm64-v8a (+ armeabi-v7a,
  x86_64), minSdk 26, targetSdk 35 (Android 15), verified in CI.
- ✅ Declarative responsive UI rendered from POORIA trees, navigation in
  POORIA state, tap/long-press/text-input events.
- ✅ Device effects from POORIA: camera, GPS, sensors (snapshots), microphone,
  notifications, HTTP, SQLite, permissions, Keystore secure storage, media
  playback, JobScheduler background runs.
- ✅ Desktop simulator (`pooria-mobile run`) exercising the *same* bytecode
  and protocol — develop and test POORIA logic without a device.
- ⚠️ Execution model: the host runs your program **once per event** and you
  return UI + state + effects (see "How it works"). Programs must terminate
  each run. Live-VM callbacks are Phase 2.
- ⚠️ POORIA's desktop HTTP native uses the system `curl` binary, which
  Android apps don't have — so HTTP goes through the host bridge effect
  instead (documented, with a clear runtime error from the native path).
- ❌ iOS: **not supported** — feasibility investigation in
  [docs/IOS.md](docs/IOS.md); `pooria-mobile build --ios` fails honestly
  instead of producing an artifact. Full matrix:
  [docs/PLATFORMS.md](docs/PLATFORMS.md).

No store approval is guaranteed by this framework (Google Play, Myket, or
any other store) — see [docs/ANDROID.md](docs/ANDROID.md).

## Quick start

```sh
# 1. Install the CLI (Python 3.9+; use a venv)
python3 -m venv .venv && .venv/bin/pip install -e .
source .venv/bin/activate

# 2. Create an app and try it on the desktop simulator (no Android SDK needed;
#    a `por` compiler is fetched/built automatically at the pinned commit)
pooria-mobile new my-notes --template notes
cd my-notes
pooria-mobile run            # tap <id> / set <input> <value> / quit

# 3. Check the Android toolchain, then build a real APK
pooria-mobile doctor
pooria-mobile build                          # debug APK
pooria-mobile build --release --aab          # store bundle (signing: docs/ANDROID.md)
pooria-mobile run --device                   # install + launch via adb
```

Templates: `blank` (counter starter), `calculator`, `notes`, `weather`
(HTTP effect), `camera` (camera/GPS/sensors/mic/notifications demo),
`vault` (Keystore secure storage, SQLite, long-press and back events).
Runnable copies live in [`examples/`](examples/).

## How it works

```
pooria-mobile build:  por build ─► app.pbc ─► assets/app.pbc ─┐
Gradle/CMake/NDK:     pinned pooria-language C core ─► libpooria.so (arm64-v8a…)
Android host (Kotlin): writes event.json + state.json ─► JNI nativeRun ─► result.json
                       renders the UI tree, executes effects, loops
```

- Your program runs to completion per event, ending in
  `Mobile.show(ui, state)` or `Mobile.respond(ui, state, effects)`.
- Effects (`camera.capture`, `http.request`, `location.current`, …) are
  executed by the Kotlin host; results return in the next run's
  `services` map. Full catalog: [docs/API.md](docs/API.md).
- The VM core is **fetched at a pinned commit**, never vendored
  (`scripts/fetch-pooria.py`); upstream ships an MIT `LICENSE` at the pin —
  see [docs/RUNTIME.md](docs/RUNTIME.md).

## Documentation

| Doc | Contents |
|---|---|
| [docs/PLATFORMS.md](docs/PLATFORMS.md) | Platform support matrix: device requirements, build prerequisites, unsupported features |
| [docs/RUNTIME.md](docs/RUNTIME.md) | Inspected runtime facts + capability matrix (what's real, what's Phase 2) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layers, protocol, key decisions |
| [docs/CLI.md](docs/CLI.md) | `new/run/build/export/doctor/check/clean` reference |
| [docs/UI.md](docs/UI.md) | Declarative UI nodes, events, navigation |
| [docs/API.md](docs/API.md) | `Mobile.pooria` functions + effect catalog |
| [docs/ANDROID.md](docs/ANDROID.md) | Toolchain, signing, publishing (Play/Myket), troubleshooting |
| [docs/RELEASE.md](docs/RELEASE.md) | Framework release process |
| [docs/IOS.md](docs/IOS.md) | iOS feasibility investigation (not implemented; no build claimed) |

## Development

```sh
make test        # unit/scaffold tests
make host-e2e    # + real `por` compiler, embed-runner test, all templates
```

CI (`.github/workflows/ci.yml`) runs Python tests, host e2e against the real
compiler, and builds/verifies Android APK + AAB artifacts. Releases are
tag-triggered (`.github/workflows/release.yml`) and signed only from
repository secrets — **never commit signing keys or secrets**
(see [SECURITY.md](SECURITY.md)).

## Repository layout

```
src/pooria_mobile/            CLI (Python, stdlib-only)
  resources/lib/Mobile.pooria    POORIA Mobile shim (pure POORIA)
  resources/templates/        blank/calculator/notes/weather/camera apps
  resources/android/          Kotlin host + JNI/CMake runtime template
runtime/lib/Mobile.pooria        synced copy of the shim (test-enforced)
runtime/native/por_runner.c   desktop runner for the embed code path
examples/                     synced runnable examples
scripts/fetch-pooria.py       fetch pinned pooria-language sources
tests/                        scaffold/CLI, simulator e2e, embed-runner tests
docs/ .github/workflows/      documentation, CI + release automation
```

Framework code is MIT-licensed (see `LICENSE`); the POORIA language runtime
is fetched from upstream at build time under its owner's terms.
