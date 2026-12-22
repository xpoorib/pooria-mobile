# Blank starter - a POORIA Mobile example.
#
# A counter screen: the smallest complete POORIA Mobile app. The host sends
# a "boot" event first, then a "tap" event (with the button id) for every
# press. Your state map is persisted by the host between runs.
#
# Run on desktop:  pooria-mobile run
# Run on Android:  pooria-mobile build && pooria-mobile run --device

use "../lib/Mobile".

let st as Map[Any, Any] be Mobile.state().
let count as Int be Mobile.state_int(st, "count", 0).

if Mobile.event_type() == "tap" then
  if Mobile.event_id() == "increment" then
    set count to count + 1.
  else if Mobile.event_id() == "reset" then
    set count to 0.
  end
end

set st["count"] to count.

let label as Map[Any, Any] be Mobile.text("Count: " + to_text(count)).
set label["size"] to 32.

let ui as Map[Any, Any] be Mobile.screen("home", "POORIA Mobile", Mobile.column([
  Mobile.text("Hello from POORIA!"),
  Mobile.spacer(12),
  label,
  Mobile.row([Mobile.button("increment", "Increment"), Mobile.button("reset", "Reset")])
])).

Mobile.show(ui, st).
