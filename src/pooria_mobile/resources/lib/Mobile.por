# Mobile.por - the POORIA Mobile application shim.
#
# This is the user-facing standard library for POORIA Mobile apps. It is
# written in pure POORIA on top of the stock modules (Files, JSON, Strings,
# Collections, Conversion), so the exact same code runs:
#   * on the desktop, with the stock `por` binary (pooria-mobile run), and
#   * on Android, inside the POORIA VM (libpooria.so), invoked per event by
#     the Kotlin host.
#
# Execution model (MVP v0.1, honest): the host runs your top-level program
# once per event._before_ each run it writes:
#     $POORIA_MOBILE_HOME/.pooria-mobile/event.json   {"type":..., ...}
#     $POORIA_MOBILE_HOME/.pooria-mobile/state.json   your previous state
# and _after_ the run it reads:
#     $POORIA_MOBILE_HOME/.pooria-mobile/result.json
#         {"ui": <ui tree>, "state": <new state>, "effects": [<effects>]}
# Your program must therefore always finish by calling Mobile.respond(...)
# (or Mobile.show(...)). Effects are device services the host executes
# (camera, GPS, HTTP, SQLite, ...) and returns in the next event's
# "services" map. See docs/API.md for the full effect catalog.
#
# Keep top-level code short: read the event once, branch, respond.

use Files.
use JSON.
use Strings.
use Collections.
use Conversion.

# ---- host file protocol ---------------------------------------------------

function home() as Text
  return Files.env_or("POORIA_MOBILE_HOME", ".").
end

function mobile_dir() as Text
  return Files.join(home(), ".pooria-mobile").
end

function ensure_dir(path as Text) as Void
  attempt
    Files.mkdir(path).
  rescue e as Error
    print("Mobile: mkdir failed for " + path + ": " + e.message).
  end
end

function read_map_file(path as Text) as Map[Any, Any]
  let out as Map[Any, Any] be {}.
  if Files.exists(path) then
    attempt
      let data as Any be JSON.parse(Files.read(path)).
      set out to Conversion.expect_map(data).
    rescue e as Error
      print("Mobile: ignoring unreadable json at " + path).
    end
  end
  return out.
end

function write_map_file(path as Text, value as Map[Any, Any]) as Void
  attempt
    Files.write(path, JSON.stringify(value)).
  rescue e as Error
    print("Mobile: cannot write " + path + ": " + e.message).
  end
end

function event_path() as Text
  return Files.join(mobile_dir(), "event.json").
end

function state_path() as Text
  return Files.join(mobile_dir(), "state.json").
end

function result_path() as Text
  return Files.join(mobile_dir(), "result.json").
end

# ---- event / state / services ---------------------------------------------

# The full event map written by the host for this run.
function event() as Map[Any, Any]
  return read_map_file(event_path()).
end

# Your state as of the previous run ({} on the first run).
function state() as Map[Any, Any]
  return read_map_file(state_path()).
end

# Results of effects you requested in the previous run, keyed by effect id.
# Example: after fx camera.capture with id "shot", services()["shot"] is
# {"path": "...", "width": 640, ...} (or {"error": "..."} on failure).
function services() as Map[Any, Any]
  let ev as Map[Any, Any] be event().
  let out as Map[Any, Any] be {}.
  if Collections.has(ev, "services") then
    attempt
      set out to Conversion.expect_map(ev["services"]).
    rescue e as Error
      print("Mobile: services is not a map").
    end
  end
  return out.
end

function device() as Map[Any, Any]
  let ev as Map[Any, Any] be event().
  let out as Map[Any, Any] be {}.
  if Collections.has(ev, "device") then
    attempt
      set out to Conversion.expect_map(ev["device"]).
    rescue e as Error
      print("Mobile: device is not a map").
    end
  end
  return out.
end

function event_type() as Text
  let ev as Map[Any, Any] be event().
  if Collections.has(ev, "type") then
    return Conversion.expect_text(ev["type"]).
  end
  return "boot".
end

function event_id() as Text
  let ev as Map[Any, Any] be event().
  if Collections.has(ev, "id") then
    return Conversion.expect_text(ev["id"]).
  end
  return "".
end

# Text typed values typed by the user into input fields, keyed by input id.
# The host collects every input's current text on each tap event.
function inputs() as Map[Any, Any]
  let ev as Map[Any, Any] be event().
  let out as Map[Any, Any] be {}.
  if Collections.has(ev, "payload") then
    attempt
      let payload as Map[Any, Any] be Conversion.expect_map(ev["payload"]).
      if Collections.has(payload, "inputs") then
        set out to Conversion.expect_map(payload["inputs"]).
      end
    rescue e as Error
      print("Mobile: payload.inputs is not a map").
    end
  end
  return out.
end

function input_value(id as Text, fallback as Text) as Text
  let ins as Map[Any, Any] be inputs().
  let out as Text be fallback.
  if Collections.has(ins, id) then
    attempt
      set out to Conversion.expect_text(ins[id]).
    rescue e as Error
      print("Mobile: input " + id + " is not text").
    end
  end
  return out.
end

# ---- checked state accessors (state values are Any after JSON) ------------

function state_text(st as Map[Any, Any], key as Text, fallback as Text) as Text
  let out as Text be fallback.
  if Collections.has(st, key) then
    attempt
      set out to Conversion.expect_text(st[key]).
    rescue e as Error
      print("Mobile: state." + key + " is not text").
    end
  end
  return out.
end

function state_int(st as Map[Any, Any], key as Text, fallback as Int) as Int
  let out as Int be fallback.
  if Collections.has(st, key) then
    attempt
      set out to Conversion.expect_int(st[key]).
    rescue e as Error
      print("Mobile: state." + key + " is not int").
    end
  end
  return out.
end

function state_num(st as Map[Any, Any], key as Text, fallback as Num) as Num
  let out as Num be fallback.
  if Collections.has(st, key) then
    attempt
      set out to Conversion.expect_num(st[key]).
    rescue e as Error
      print("Mobile: state." + key + " is not num").
    end
  end
  return out.
end

function state_bool(st as Map[Any, Any], key as Text, fallback as Bool) as Bool
  let out as Bool be fallback.
  if Collections.has(st, key) then
    attempt
      set out to Conversion.expect_bool(st[key]).
    rescue e as Error
      print("Mobile: state." + key + " is not bool").
    end
  end
  return out.
end

function state_list(st as Map[Any, Any], key as Text) as List[Any]
  let out as List[Any] be [].
  if Collections.has(st, key) then
    attempt
      set out to Conversion.expect_list(st[key]).
    rescue e as Error
      print("Mobile: state." + key + " is not a list").
    end
  end
  return out.
end

function state_map(st as Map[Any, Any], key as Text) as Map[Any, Any]
  let out as Map[Any, Any] be {}.
  if Collections.has(st, key) then
    attempt
      set out to Conversion.expect_map(st[key]).
    rescue e as Error
      print("Mobile: state." + key + " is not a map").
    end
  end
  return out.
end

# ---- responding ------------------------------------------------------------

# Finish this run: hand a UI tree, the next state and any effects to the host.
function respond(ui as Map[Any, Any], next_state as Map[Any, Any], effects as List[Any]) as Void
  ensure_dir(mobile_dir()).
  let result as Map[Any, Any] be {"ui": ui, "state": next_state, "effects": effects}.
  write_map_file(result_path(), result).
end

# Convenience: respond with no effects.
function show(ui as Map[Any, Any], next_state as Map[Any, Any]) as Void
  let effects as List[Any] be [].
  respond(ui, next_state, effects).
end

# ---- declarative UI builders ------------------------------------------------
# Every builder returns a Map node. The Android host renders these trees to
# real Android views; the desktop simulator prints them. Add extra fields by
# mutating the returned map, e.g.:
#   let t as Map[Any, Any] be Mobile.text("Hello").
#   set t["size"] to 28.

function node(kind as Text, attrs as Map[Any, Any]) as Map[Any, Any]
  set attrs["kind"] to kind.
  return attrs.
end

function column(children as List[Any]) as Map[Any, Any]
  return {"kind": "column", "children": children}.
end

function row(children as List[Any]) as Map[Any, Any]
  return {"kind": "row", "children": children}.
end

function scroll(child as Map[Any, Any]) as Map[Any, Any]
  return {"kind": "scroll", "child": child}.
end

function card(child as Map[Any, Any]) as Map[Any, Any]
  return {"kind": "card", "child": child}.
end

function text(value as Text) as Map[Any, Any]
  return {"kind": "text", "text": value}.
end

function button(id as Text, label as Text) as Map[Any, Any]
  return {"kind": "button", "id": id, "label": label}.
end

function input(id as Text, label as Text, value as Text) as Map[Any, Any]
  return {"kind": "input", "id": id, "label": label, "value": value}.
end

function checkbox(id as Text, label as Text, checked as Bool) as Map[Any, Any]
  return {"kind": "checkbox", "id": id, "label": label, "checked": checked}.
end

# src: absolute app-private file path, content:// Uri, or asset name.
function image(src as Text) as Map[Any, Any]
  return {"kind": "image", "src": src}.
end

function spacer(height_dp as Int) as Map[Any, Any]
  return {"kind": "spacer", "height": height_dp}.
end

function progress(value as Int) as Map[Any, Any]
  return {"kind": "progress", "value": value}.
end

# Top-level screen wrapper. "name" is yours to route on (stored by the host
# and echoed back in later events); "title" is shown in the app bar.
function screen(name as Text, title as Text, body as Map[Any, Any]) as Map[Any, Any]
  return {"screen": name, "title": title, "body": body}.
end

# ---- effects (device services executed by the host) -------------------------
# An effect is {"id": ..., "kind": ..., "params": {...}}. The host executes
# the effects you return, then re-runs your program with an
# {"type": "effects_result", "services": {"<id>": <result>, ...}} event.
# Read results with Mobile.service(id).

function fx(id as Text, kind as Text, params as Map[Any, Any]) as Map[Any, Any]
  return {"id": id, "kind": kind, "params": params}.
end

function fx_http(id as Text, method as Text, url as Text, body as Text) as Map[Any, Any]
  return fx(id, "http.request", {"method": method, "url": url, "body": body}).
end

function fx_camera(id as Text) as Map[Any, Any]
  return fx(id, "camera.capture", {}).
end

function fx_location(id as Text) as Map[Any, Any]
  return fx(id, "location.current", {}).
end

function fx_microphone(id as Text, seconds as Int) as Map[Any, Any]
  return fx(id, "mic.record", {"seconds": seconds}).
end

function fx_notify(id as Text, title as Text, body as Text) as Map[Any, Any]
  return fx(id, "notify.show", {"title": title, "body": body}).
end

function fx_sensor(id as Text, sensor_type as Text) as Map[Any, Any]
  return fx(id, "sensor.read", {"sensor": sensor_type}).
end

# permissions: a List[Any] of permission name strings, e.g.
# ["android.permission.ACCESS_FINE_LOCATION"]
function fx_permissions(id as Text, permissions as List[Any]) as Map[Any, Any]
  return fx(id, "permission.request", {"permissions": permissions}).
end

function fx_secure_get(id as Text, key as Text) as Map[Any, Any]
  return fx(id, "secure.get", {"key": key}).
end

function fx_secure_set(id as Text, key as Text, value as Text) as Map[Any, Any]
  return fx(id, "secure.set", {"key": key, "value": value}).
end

function fx_sqlite_query(id as Text, sql as Text) as Map[Any, Any]
  return fx(id, "sqlite.query", {"sql": sql}).
end

function fx_media_play(id as Text, src as Text) as Map[Any, Any]
  return fx(id, "media.play", {"src": src}).
end

function fx_background(id as Text, delay_seconds as Int) as Map[Any, Any]
  return fx(id, "background.schedule", {"delay_seconds": delay_seconds}).
end

# ---- service results ---------------------------------------------------------

function service(id as Text) as Map[Any, Any]
  let svcs as Map[Any, Any] be services().
  let out as Map[Any, Any] be {}.
  if Collections.has(svcs, id) then
    attempt
      set out to Conversion.expect_map(svcs[id]).
    rescue e as Error
      print("Mobile: service " + id + " is not a map").
    end
  end
  return out.
end

function service_has(id as Text) as Bool
  return Collections.has(services(), id).
end

# "" when the service succeeded (or is absent), else its error text.
function service_error(id as Text) as Text
  let svc as Map[Any, Any] be service(id).
  let out as Text be "".
  if Collections.has(svc, "error") then
    attempt
      set out to Conversion.expect_text(svc["error"]).
    rescue e as Error
      set out to "service error".
    end
  end
  return out.
end

# ---- app-private file storage ------------------------------------------------
# Plain files under $POORIA_MOBILE_HOME/storage/. On Android this is the
# app-private files directory (sandboxed, not shared storage). For secrets
# use the secure.* effects (Android Keystore) instead of these files.

function storage_dir() as Text
  return Files.join(home(), "storage").
end

function storage_put(key as Text, value as Any) as Void
  ensure_dir(storage_dir()).
  let path as Text be Files.join(storage_dir(), key + ".json").
  attempt
    Files.write(path, JSON.stringify(value)).
  rescue e as Error
    print("Mobile: storage_put failed for " + key + ": " + e.message).
  end
end

function storage_get(key as Text) as Any
  let out as Any be nil.
  let path as Text be Files.join(storage_dir(), key + ".json").
  if Files.exists(path) then
    attempt
      set out to JSON.parse(Files.read(path)).
    rescue e as Error
      print("Mobile: storage_get failed for " + key + ": " + e.message).
    end
  end
  return out.
end

function storage_exists(key as Text) as Bool
  return Files.exists(Files.join(storage_dir(), key + ".json")).
end

# Read a text file by absolute path (or "" when missing/unreadable).
function read_text_file(path as Text) as Text
  let out as Text be "".
  if Files.exists(path) then
    attempt
      set out to Files.read(path).
    rescue e as Error
      print("Mobile: cannot read " + path + ": " + e.message).
    end
  end
  return out.
end
