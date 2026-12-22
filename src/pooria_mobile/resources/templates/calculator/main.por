# Calculator - a POORIA Mobile example.
#
# Classic four-function calculator. All logic lives in POORIA; the host only
# renders the UI tree and sends tap events back. State is carried in the
# state map the host persists between runs.
#
# Run on desktop:  pooria-mobile run
# Run on Android:  pooria-mobile build && pooria-mobile run --device

use "../lib/Mobile".
use Strings.
use Collections.
use Math.
use Conversion.

function fmt(n as Num) as Text
  let rounded as Num be Conversion.expect_num(Math.round(n * 10000000000.0)) / 10000000000.0.
  let whole as Int be Math.floor(rounded).
  let out as Text be to_text(rounded).
  if Conversion.expect_num(whole) == rounded then
    set out to to_text(whole).
  end
  return out.
end

function apply_op(left as Num, op as Text, right as Num) as Num
  let out as Num be right.
  if op == "+" then
    set out to left + right.
  else if op == "-" then
    set out to left - right.
  else if op == "*" then
    set out to left * right.
  else if op == "/" then
    if right == 0.0 then
      set out to 0.0.
    else
      set out to left / right.
    end
  end
  return out.
end

function is_digit_id(id as Text) as Bool
  let ok as Bool be false.
  let digits as Text be "0123456789".
  let i as Int be 0.
  while i < Strings.length(digits) do
    if id == "d" + Strings.slice(digits, i, i + 1) then
      set ok to true.
    end
    set i to i + 1.
  end
  return ok.
end

function digit_of(id as Text) as Text
  return Strings.slice(id, 1, Strings.length(id)).
end

function parse_display(s as Text) as Num
  let out as Num be 0.0.
  attempt
    set out to to_num(s).
  rescue e as Error
    set out to 0.0.
  end
  return out.
end

function reset_state() as Map[Any, Any]
  return {"display": "0", "left": 0, "op": "", "fresh": true, "error": false}.
end

function digit_row(first as Text, second as Text, third as Text) as Map[Any, Any]
  return Mobile.row([Mobile.button(first, Strings.slice(first, 1, Strings.length(first))), Mobile.button(second, Strings.slice(second, 1, Strings.length(second))), Mobile.button(third, Strings.slice(third, 1, Strings.length(third)))]).
end

function build_ui(st as Map[Any, Any]) as Map[Any, Any]
  let display as Text be Mobile.state_text(st, "display", "0").
  let disp as Map[Any, Any] be Mobile.text(display).
  set disp["size"] to 40.
  let children as List[Any] be [disp, Mobile.spacer(12)].
  Collections.push(children, digit_row("d7", "d8", "d9")).
  Collections.push(children, digit_row("d4", "d5", "d6")).
  Collections.push(children, digit_row("d1", "d2", "d3")).
  Collections.push(children, Mobile.row([Mobile.button("d0", "0"), Mobile.button("dot", "."), Mobile.button("equals", "=")])).
  Collections.push(children, Mobile.row([Mobile.button("add", "+"), Mobile.button("sub", "-"), Mobile.button("mul", "*"), Mobile.button("div", "/")])).
  Collections.push(children, Mobile.row([Mobile.button("clear", "C"), Mobile.button("neg", "+/-")])).
  return Mobile.screen("calc", "Calculator", Mobile.scroll(Mobile.column(children))).
end

let st as Map[Any, Any] be Mobile.state().
if Collections.has(st, "display") == false then
  set st to reset_state().
end

let etype as Text be Mobile.event_type().
let eid as Text be Mobile.event_id().
let display as Text be Mobile.state_text(st, "display", "0").
let left as Num be Mobile.state_num(st, "left", 0.0).
let has_left as Bool be Collections.has(st, "left").

if etype == "tap" then
  if is_digit_id(eid) then
    let fresh as Bool be Mobile.state_bool(st, "fresh", true).
    if fresh then
      set display to digit_of(eid).
    else if display == "0" then
      set display to digit_of(eid).
    else
      set display to display + digit_of(eid).
    end
    set st["fresh"] to false.
    set st["error"] to false.
  else if eid == "dot" then
    let fresh2 as Bool be Mobile.state_bool(st, "fresh", true).
    if fresh2 then
      set display to "0.".
      set st["fresh"] to false.
    else if Strings.contains(display, ".") == false then
      set display to display + ".".
    end
  else if eid == "add" or eid == "sub" or eid == "mul" or eid == "div" then
    let opname as Text be "+".
    if eid == "sub" then
      set opname to "-".
    else if eid == "mul" then
      set opname to "*".
    else if eid == "div" then
      set opname to "/".
    end
    let pending as Text be Mobile.state_text(st, "op", "").
    let fresh3 as Bool be Mobile.state_bool(st, "fresh", true).
    let current as Num be parse_display(display).
    if pending != "" and fresh3 == false and has_left then
      let result as Num be apply_op(left, pending, current).
      set left to result.
      set display to fmt(result).
    else
      set left to current.
    end
    set has_left to true.
    set st["left"] to left.
    set st["op"] to opname.
    set st["fresh"] to true.
  else if eid == "equals" then
    let pending2 as Text be Mobile.state_text(st, "op", "").
    let current2 as Num be parse_display(display).
    if pending2 == "/" and current2 == 0.0 then
      set display to "Error".
      set st["op"] to "".
      set st["fresh"] to true.
    else if pending2 != "" and has_left then
      let result2 as Num be apply_op(left, pending2, current2).
      set display to fmt(result2).
      set st["op"] to "".
      set st["fresh"] to true.
      set st["left"] to result2.
    end
  else if eid == "neg" then
    attempt
      let v as Num be to_num(display).
      set display to fmt(0.0 - v).
    rescue e4 as Error
      print("calculator: neg on non-numeric display").
    end
  else if eid == "clear" then
    set st to reset_state().
    set display to "0".
  end
end

set st["display"] to display.
Mobile.show(build_ui(st), st).
