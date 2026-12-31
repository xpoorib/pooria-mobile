# Mobile API (`lib/Mobile.pooria` + host effects)

`lib/Mobile.pooria` is pure POORIA on top of the stock stdlib, so the same code
runs on the desktop simulator and on Android. Import it in `src/main.pooria`:

```pooria
use "../lib/Mobile".
```

## Reading the host protocol

| Function | Returns |
|---|---|
| `Mobile.event()` | full event map (type/id/payload/services/device/screen) |
| `Mobile.event_type()` / `Mobile.event_id()` | convenience accessors |
| `Mobile.event_screen()` | screen the host was showing when it sent this event (`"home"` initially) |
| `Mobile.event_long_press()` | `true` when a tap event came from a long-press |
| `Mobile.state()` | your persisted state map (`{}` first run) |
| `Mobile.services()` | effect results keyed by effect id |
| `Mobile.device()` | device info from the boot event |
| `Mobile.inputs()` / `Mobile.input_value(id, fallback)` | current input values from a tap event |
| `Mobile.state_text/int/num/bool/list/map(st, key, fallback)` | checked state accessors (state values are `Any` after JSON) |

## Responding

```pooria
Mobile.show(ui, next_state).                              # no effects
Mobile.respond(ui, next_state, [Mobile.fx_http(...)])     # with effects
```

Every run must end with exactly one of these. The effects you return are
executed by the host; you are re-run with `{"type": "effects_result"}` and
the results under `Mobile.service(id)` / `Mobile.service_error(id)`.

Both hosts chain at most **3 effect rounds** per user event (Android
`PooriaRuntime.MAX_EFFECT_ROUNDS`, desktop simulator identical). If your
program still returns effects after the 3rd round, the host renders the
final UI and drops the remaining effects — split longer dependency chains
(permission → action → follow-up is fine; four chained round-trips is
not) into separate steps.

## Storage

- `Mobile.storage_put(key, value)` / `Mobile.storage_get(key)` — JSON files
  in the app sandbox (`storage/<key>.json`). Desktop: `<project>/storage/`.
- POORIA stdlib `Files.*`, `JSON.*`, `DB.*` (key-value engine) also work,
  with paths under `Mobile.home()` (`$POORIA_MOBILE_HOME`).
- Secrets: use the `secure.*` effects (Android Keystore), never `storage_*`.

## Effects catalog

`Mobile.fx(id, kind, params)` is the generic constructor; named helpers are
provided for the common kinds. Results land in `services[id]`; failures are
`{"error": "…"}` (check with `Mobile.service_error(id)`).

| Kind | Helper | Params | Result (success) | Notes |
|---|---|---|---|---|
| `http.request` | `fx_http(id, method, url, body)` | `method, url, body, headers?, timeout_ms?` | `{status, body, headers}` | `HttpURLConnection`; HTTPS verified. Body ≤ 2 MiB. Desktop: urllib. |
| `camera.capture` | `fx_camera(id)` | — | `{path, width, height, size_bytes}` | Delegates to the system camera app; photo is an app-private file you can show with `Mobile.image(path)`. |
| `location.current` | `fx_location(id)` | — | `{latitude, longitude, accuracy, altitude, bearing, provider, time_ms}` | Needs permission granted first (`permission_denied` otherwise). |
| `mic.record` | `fx_microphone(id, seconds)` | `seconds` (1–15) | `{path, duration_ms, size_bytes}` | 3GP/AMR via MediaRecorder; needs `RECORD_AUDIO`. |
| `sensor.read` | `fx_sensor(id, "accelerometer")` | `sensor`: accelerometer/gyroscope/gravity/light/pressure/proximity/magnetic_field | `{sensor, values:[…]}` | One-shot snapshot (≤2 s wait). |
| `notify.show` | `fx_notify(id, title, body)` | `title, body` | `{ok:true}` | Channel created automatically; Android 13+ needs `POST_NOTIFICATIONS`. |
| `permission.request` | `fx_permissions(id, [perms])` | `permissions`: list of Android permission strings | `{granted, permissions:{perm:bool,…}}` | Shows the system dialog; foreground only. |
| `secure.get` / `secure.set` | `fx_secure_get/set(id, key[, value])` | `key[, value]` | get: `{found, value}` | Android Keystore AES-GCM. Desktop sim: plaintext (insecure, marked simulated). |
| `sqlite.query` | `fx_sqlite_query(id, sql)` | `sql` | `{rows:[{col:val,…}]}` | Database `pooria.db` in app databases dir. |
| `sqlite.exec` | `fx_sqlite_exec(id, sql)` | `sql` | `{ok:true}` | For CREATE/INSERT/UPDATE. See the `vault` template. |
| `media.play` / `media.stop` | `fx_media_play(id, src)` / `fx_media_stop(id)` | `src` (file/content/http) | `{ok:true}` | `MediaPlayer`; one player at a time. Cleartext http is subject to Android network security policy. |
| `background.schedule` | `fx_background(id, delay_seconds)` | `delay_seconds` | `{ok:true}` | JobScheduler job → POORIA runs with `{"type":"background"}`. OS may defer; no exact-alarm guarantee. |

Permission flow pattern (see `templates/camera`):

```pooria
# tap "locate" -> respond with fx_permissions("perm_location", [...])
# effects_result, granted -> respond with fx_location("location")
# effects_result -> render Mobile.service("location")
```

## What is intentionally not here (yet)

- Streaming sensors/audio/video surfaces, POORIA-side threads, exact alarms,
  foreground services, push messaging (FCM) — Phase 2 (see `docs/RUNTIME.md`).
- Direct `mob_*` natives: device APIs are effects in MVP, by design.
