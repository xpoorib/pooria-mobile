# Camera & device demo - a POORIA Mobile example.
#
# Exercises host device effects from POORIA:
#   * camera.capture       (delegates to the system camera app; the photo is
#                           returned as an app-private file path and rendered
#                           with an image node)
#   * location.current     (ACCESS_FINE_LOCATION requested at runtime first)
#   * sensor.read          (one-shot accelerometer snapshot)
#   * mic.record           (RECORD_AUDIO requested at runtime first)
#   * notify.show          (system notification)
#
# On the desktop simulator these effects return clearly-marked simulated
# results so the POORIA logic can be tested without a device.
# Run on Android:  pooria-mobile build && pooria-mobile run --device

use "../lib/Mobile".
use Collections.
use Conversion.

fix PERM_LOCATION be "android.permission.ACCESS_FINE_LOCATION".
fix PERM_MIC be "android.permission.RECORD_AUDIO".

function result_line(st as Map[Any, Any], key as Text) as Text
  return Mobile.state_text(st, "line_" + key, "").
end

function build_ui(st as Map[Any, Any]) as Map[Any, Any]
  let children as List[Any] be [Mobile.text("Device demo"), Mobile.spacer(8)].
  let shot_path as Text be Mobile.state_text(st, "shot_path", "").
  if shot_path != "" then
    Collections.push(children, Mobile.image(shot_path)).
  end
  if Mobile.state_text(st, "line_shot", "") != "" then
    Collections.push(children, Mobile.text(Mobile.state_text(st, "line_shot", ""))).
  else if shot_path == "" then
    Collections.push(children, Mobile.text("No photo yet.")).
  end
  Collections.push(children, Mobile.button("capture", "Take photo")).
  Collections.push(children, Mobile.spacer(12)).
  let loc as Text be result_line(st, "location").
  if loc != "" then
    Collections.push(children, Mobile.text(loc)).
  end
  Collections.push(children, Mobile.button("locate", "Get location")).
  Collections.push(children, Mobile.spacer(12)).
  let sen as Text be result_line(st, "sensor").
  if sen != "" then
    Collections.push(children, Mobile.text(sen)).
  end
  Collections.push(children, Mobile.button("sensor", "Read accelerometer")).
  Collections.push(children, Mobile.spacer(12)).
  let mic as Text be result_line(st, "mic").
  if mic != "" then
    Collections.push(children, Mobile.text(mic)).
  end
  Collections.push(children, Mobile.button("mic", "Record 3s audio")).
  Collections.push(children, Mobile.spacer(12)).
  Collections.push(children, Mobile.button("notify", "Show notification")).
  return Mobile.screen("device", "Camera & Device Demo", Mobile.scroll(Mobile.column(children))).
end

function store_service_line(st as Map[Any, Any], service_id as Text, line_key as Text) as Void
  let err as Text be Mobile.service_error(service_id).
  if err != "" then
    set st["line_" + line_key] to service_id + " failed: " + err.
  else if Mobile.service_has(service_id) then
    let svc as Map[Any, Any] be Mobile.service(service_id).
    if line_key == "shot" then
      set st["shot_path"] to Mobile.state_text(svc, "path", "").
      set st["line_shot"] to "Photo: " + Mobile.state_text(svc, "path", "") + " (" + to_text(Mobile.state_int(svc, "width", 0)) + "x" + to_text(Mobile.state_int(svc, "height", 0)) + ")".
    else if line_key == "location" then
      attempt
        let lat as Num be Conversion.expect_num(svc["latitude"]).
        let lon as Num be Conversion.expect_num(svc["longitude"]).
        let acc as Num be Conversion.expect_num(svc["accuracy"]).
        set st["line_location"] to "Location: " + to_text(lat) + ", " + to_text(lon) + " (+/-" + to_text(acc) + " m)".
      rescue e as Error
        set st["line_location"] to "Location unavailable: " + e.message.
      end
    else if line_key == "sensor" then
      attempt
        let xs as List[Any] be Conversion.expect_list(svc["values"]).
        if len(xs) >= 3 then
          set st["line_sensor"] to "Accelerometer x=" + to_text(Conversion.expect_num(xs[0])) + " y=" + to_text(Conversion.expect_num(xs[1])) + " z=" + to_text(Conversion.expect_num(xs[2])).
        end
      rescue e2 as Error
        set st["line_sensor"] to "Sensor unavailable: " + e2.message.
      end
    else if line_key == "mic" then
      set st["line_mic"] to "Recorded: " + Mobile.state_text(svc, "path", "") + " (" + to_text(Mobile.state_int(svc, "duration_ms", 0)) + " ms)".
    end
  end
end

let st as Map[Any, Any] be Mobile.state().
let etype as Text be Mobile.event_type().
let eid as Text be Mobile.event_id().

if etype == "tap" then
  if eid == "capture" then
    set st["pending"] to "shot".
    Mobile.respond(build_ui(st), st, [Mobile.fx_camera("shot")]).
  else if eid == "locate" then
    set st["pending"] to "location".
    Mobile.respond(build_ui(st), st, [Mobile.fx_permissions("perm_location", [PERM_LOCATION])]).
  else if eid == "sensor" then
    set st["pending"] to "sensor".
    Mobile.respond(build_ui(st), st, [Mobile.fx_sensor("sensor", "accelerometer")]).
  else if eid == "mic" then
    set st["pending"] to "mic".
    Mobile.respond(build_ui(st), st, [Mobile.fx_permissions("perm_mic", [PERM_MIC])]).
  else if eid == "notify" then
    Mobile.respond(build_ui(st), st, [Mobile.fx_notify("ntf", "POORIA Mobile", "Hello from POORIA!")]). 
  else
    Mobile.show(build_ui(st), st).
  end
else if etype == "effects_result" then
  let pending as Text be Mobile.state_text(st, "pending", "").
  if pending == "location" and Mobile.service_has("perm_location") then
    store_service_line(st, "perm_location", "location").
    if Mobile.service_error("perm_location") == "" then
      Mobile.respond(build_ui(st), st, [Mobile.fx_location("location")]).
    else
      Mobile.show(build_ui(st), st).
    end
  else if pending == "mic" and Mobile.service_has("perm_mic") then
    store_service_line(st, "perm_mic", "mic").
    if Mobile.service_error("perm_mic") == "" then
      Mobile.respond(build_ui(st), st, [Mobile.fx_microphone("mic", 3)]).
    else
      Mobile.show(build_ui(st), st).
    end
  else if pending == "shot" then
    store_service_line(st, "shot", "shot").
    Mobile.show(build_ui(st), st).
  else if pending == "location" then
    store_service_line(st, "location", "location").
    Mobile.show(build_ui(st), st).
  else if pending == "sensor" then
    store_service_line(st, "sensor", "sensor").
    Mobile.show(build_ui(st), st).
  else if pending == "mic" then
    store_service_line(st, "mic", "mic").
    Mobile.show(build_ui(st), st).
  else
    Mobile.show(build_ui(st), st).
  end
else
  Mobile.show(build_ui(st), st).
end
