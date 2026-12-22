# Weather - a POORIA Mobile example.
#
# Demonstrates the host HTTP effect: tap Refresh, POORIA returns an
# http.request effect, the host performs the request (works on Android,
# where POORIA's desktop curl-based HTTP native is unavailable), and
# POORIA re-runs with the response in Mobile.service("wx").
#
# Data: Open-Meteo (no API key) for Tallinn, Estonia.
# Run on desktop:  pooria-mobile run        (desktop simulator uses urllib)
# Run on Android:  pooria-mobile build && pooria-mobile run --device

use "../lib/Mobile".
use Strings.
use Collections.
use Conversion.
use JSON.

fix WX_URL be "https://api.open-meteo.com/v1/forecast?latitude=59.4372&longitude=24.7536&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m&timezone=Europe%2FTallinn".

function weather_label(code as Int) as Text
  let out as Text be "Unknown conditions".
  if code == 0 then
    set out to "Clear sky".
  else if code == 1 then
    set out to "Mainly clear".
  else if code == 2 then
    set out to "Partly cloudy".
  else if code == 3 then
    set out to "Overcast".
  else if code == 45 or code == 48 then
    set out to "Foggy".
  else if code >= 51 and code <= 57 then
    set out to "Drizzle".
  else if code >= 61 and code <= 67 then
    set out to "Rain".
  else if code >= 71 and code <= 77 then
    set out to "Snow".
  else if code >= 80 and code <= 82 then
    set out to "Rain showers".
  else if code >= 95 then
    set out to "Thunderstorm".
  end
  return out.
end

function num_field(m as Map[Any, Any], key as Text, fallback as Num) as Num
  let out as Num be fallback.
  if Collections.has(m, key) then
    attempt
      set out to Conversion.expect_num(m[key]).
    rescue e as Error
      set out to fallback.
    end
  end
  return out.
end

function build_ui(st as Map[Any, Any]) as Map[Any, Any]
  let status as Text be Mobile.state_text(st, "status", "Tap Refresh to load the weather for Tallinn.").
  let temp as Text be Mobile.state_text(st, "temp", "").
  let details as Text be Mobile.state_text(st, "details", "").
  let children as List[Any] be [Mobile.text("Tallinn weather"), Mobile.spacer(8), Mobile.text(status)].
  if temp != "" then
    let big as Map[Any, Any] be Mobile.text(temp).
    set big["size"] to 36.
    Collections.push(children, big).
  end
  if details != "" then
    Collections.push(children, Mobile.text(details)).
  end
  Collections.push(children, Mobile.spacer(12)).
  Collections.push(children, Mobile.button("refresh", "Refresh")).
  return Mobile.screen("weather", "Weather", Mobile.scroll(Mobile.column(children))).
end

let st as Map[Any, Any] be Mobile.state().
let etype as Text be Mobile.event_type().
let eid as Text be Mobile.event_id().

if etype == "tap" and eid == "refresh" then
  set st["status"] to "Loading...".
  let effects as List[Any] be [Mobile.fx_http("wx", "GET", WX_URL, "")].
  Mobile.respond(build_ui(st), st, effects).
else if etype == "effects_result" then
  let err as Text be Mobile.service_error("wx").
  if err != "" then
    set st["status"] to "Weather unavailable: " + err.
    set st["temp"] to "".
    set st["details"] to "".
  else if Mobile.service_has("wx") then
    let svc as Map[Any, Any] be Mobile.service("wx").
    let body as Text be Mobile.state_text(svc, "body", "").
    attempt
      let data as Map[Any, Any] be Conversion.expect_map(JSON.parse(body)).
      let current as Map[Any, Any] be Conversion.expect_map(data["current"]).
      let temp_v as Num be num_field(current, "temperature_2m", 0.0).
      let hum_v as Num be num_field(current, "relative_humidity_2m", 0.0).
      let wind_v as Num be num_field(current, "wind_speed_10m", 0.0).
      let code_v as Int be 0.
      attempt
        set code_v to Conversion.expect_int(current["weather_code"]).
      rescue e2 as Error
        set code_v to 0.
      end
      set st["temp"] to to_text(temp_v) + " C".
      set st["details"] to weather_label(code_v) + " - humidity " + to_text(hum_v) + "% - wind " + to_text(wind_v) + " km/h".
      set st["status"] to "Updated just now (Open-Meteo).".
    rescue e3 as Error
      set st["status"] to "Could not parse the weather response (" + e3.message + ").".
    end
  end
  Mobile.show(build_ui(st), st).
else
  Mobile.show(build_ui(st), st).
end
