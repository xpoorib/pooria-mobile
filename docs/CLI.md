# CLI reference

Install (development): `pip install -e .` in a venv, or `pip install pooria-mobile` when published.
Invoke as `pooria-mobile` or `python3 -m pooria_mobile`.

## pooria-mobile new `<name>`

Creates a project: `src/main.pooria`, `lib/Mobile.pooria`, `pooria.json` (stock `por` manifest),
`pooria-mobile.json` (applicationId/version/permissions), `android/` host, README, .gitignore.

```sh
pooria-mobile new my-app --template calculator
pooria-mobile new my-app --template notes --app-id com.example.myapp
```

Templates: `blank`, `calculator`, `notes`, `weather`, `camera`.

## pooria-mobile run

Desktop simulator (default): compiles `src/main.pooria` (via `pooria.json`/`pooria-mobile.json`
`main`) to `build/app.pbc`, then loops: boot event → render UI as text → you type commands:

```
tap <button-id>            tap a button (inputs are collected first)
set <input-id> <value...>  set an input's text
longtap <button-id>        long-press event
back                       hardware back event
boot                       re-send the boot event
quit
```

Options: `--script FILE` (non-interactive event list, same syntax),
`--json` (print final result JSON / one-shot boot JSON), `--no-fetch`.
On Android: device effects are simulated locally and marked `"simulated": true`;
HTTP and SQLite effects are real in the simulator (urllib/sqlite3).

```sh
pooria-mobile run --device     # build debug APK, adb install, launch
```

## pooria-mobile build

Real Android build. Requires JDK 17+, Gradle 8.9+ (or a wrapper), Android SDK 35,
NDK 27.x, CMake 3.22.1 — run `pooria-mobile doctor` to check.

```sh
pooria-mobile build                 # debug APK (default)
pooria-mobile build --release       # release APK (signed only with keystore.properties)
pooria-mobile build --release --aab # release Android App Bundle (store format)
pooria-mobile build --no-fetch      # do not auto-fetch POORIA sources
```

Steps (fails loudly at each): ensure `por`, compile verified `app.pbc`, scaffold `android/`
if missing, stage bytecode asset, run Gradle with `-Ppooria.src=<pinned checkout>`,
verify the artifact (dex, `lib/*/libpooria.so` incl. arm64-v8a, `assets/app.pbc`, manifest).

## pooria-mobile export

`--release --apk` + `--release --aab`, copied to `<project>/dist/` (or `--out DIR`)
with `SHA256SUMS.txt` and `BUILD_INFO.json` (signed flag included).

## pooria-mobile doctor [--json]

Checks: Python ≥3.9, `por` binary (+version), pinned sources present, JDK 17+,
Gradle/wrapper, Android SDK (platform android-35, build-tools 35, NDK with CMake
toolchain for arm64, SDK CMake), adb, git. Exit 1 if any blocking check fails.
Desktop simulation needs only Python + `por`; Android builds need everything.

## pooria-mobile check / clean / version

- `check`: `por check` + verified bytecode build (fast CI gate for POORIA changes).
- `clean`: removes `build/`, `dist/`, transient simulator files and Android `app/build`
  (keeps sources, simulator `storage/`, and any signing files).
- `version`: prints the CLI version.

Environment: `POR_BIN` (path to `por`), `POORIA_SRC` (pooria-language checkout),
`ANDROID_HOME`/`ANDROID_SDK_ROOT`, `JAVA_HOME`, `POORIA_SIM_LAT`/`POORIA_SIM_LON` (simulator GPS).
