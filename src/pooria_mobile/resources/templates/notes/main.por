# Notes - a POORIA Mobile example.
#
# A tiny notes app demonstrating:
#   * multiple screens (list + editor) routed in POORIA state,
#   * text inputs (the host collects input values on every tap),
#   * app-private file storage (Mobile.storage_put / storage_get),
#   * dynamic lists of records rendered as cards with buttons.
#
# Run on desktop:  pooria-mobile run
# Run on Android:  pooria-mobile build && pooria-mobile run --device

use "../lib/Mobile".
use Strings.
use Collections.
use Conversion.
use Time.

function load_notes(st as Map[Any, Any]) as List[Any]
  let notes as List[Any] be Mobile.state_list(st, "notes").
  if len(notes) == 0 then
    attempt
      let stored as Any be Mobile.storage_get("notes").
      if stored != nil then
        set notes to Conversion.expect_list(stored).
      end
    rescue e as Error
      print("notes: stored notes unreadable").
    end
  end
  return notes.
end

function save_notes(notes as List[Any]) as Void
  Mobile.storage_put("notes", notes).
end

function find_note(notes as List[Any], id as Text) as Map[Any, Any]
  let out as Map[Any, Any] be {}.
  let i as Int be 0.
  while i < len(notes) do
    let item as Map[Any, Any] be Conversion.expect_map(notes[i]).
    if Mobile.state_text(item, "id", "") == id then
      set out to item.
    end
    set i to i + 1.
  end
  return out.
end

function build_list_ui(notes as List[Any], msg as Text) as Map[Any, Any]
  let children as List[Any] be [Mobile.text("My Notes"), Mobile.spacer(8)].
  if msg != "" then
    Collections.push(children, Mobile.text(msg)).
    Collections.push(children, Mobile.spacer(8)).
  end
  Collections.push(children, Mobile.button("new", "New note")).
  Collections.push(children, Mobile.spacer(12)).
  let i as Int be 0.
  while i < len(notes) do
    let item as Map[Any, Any] be Conversion.expect_map(notes[i]).
    let title as Text be Mobile.state_text(item, "title", "(untitled)").
    let body as Text be Mobile.state_text(item, "body", "").
    let preview as Text be title.
    if body != "" then
      set preview to title + " - " + body.
    end
    let open_id as Text be "open:" + Mobile.state_text(item, "id", "").
    Collections.push(children, Mobile.card(Mobile.column([Mobile.text(preview), Mobile.button(open_id, "Open")]))).
    Collections.push(children, Mobile.spacer(8)).
    set i to i + 1.
  end
  if len(notes) == 0 then
    Collections.push(children, Mobile.text("No notes yet. Tap New note.")).
  end
  return Mobile.screen("list", "Notes", Mobile.scroll(Mobile.column(children))).
end

function build_edit_ui(st as Map[Any, Any]) as Map[Any, Any]
  let title as Text be Mobile.state_text(st, "draft_title", "").
  let body as Text be Mobile.state_text(st, "draft_body", "").
  let children as List[Any] be [Mobile.input("title", "Title", title), Mobile.spacer(8), Mobile.input("body", "Note", body), Mobile.spacer(12), Mobile.row([Mobile.button("save", "Save"), Mobile.button("delete", "Delete"), Mobile.button("back", "Back")])].
  return Mobile.screen("edit", "Edit note", Mobile.scroll(Mobile.column(children))).
end

let st as Map[Any, Any] be Mobile.state().
let notes as List[Any] be load_notes(st).
let screen_name as Text be Mobile.state_text(st, "screen", "list").
let editing as Text be Mobile.state_text(st, "editing", "").
let msg as Text be Mobile.state_text(st, "msg", "").

let etype as Text be Mobile.event_type().
let eid as Text be Mobile.event_id().

if etype == "tap" then
  set msg to "".
  if eid == "new" then
    set editing to "new".
    set st["draft_title"] to "".
    set st["draft_body"] to "".
    set screen_name to "edit".
  else if Strings.starts_with(eid, "open:") then
    let target_id as Text be Strings.slice(eid, 5, Strings.length(eid)).
    let item2 as Map[Any, Any] be find_note(notes, target_id).
    set editing to target_id.
    set st["draft_title"] to Mobile.state_text(item2, "title", "").
    set st["draft_body"] to Mobile.state_text(item2, "body", "").
    set screen_name to "edit".
  else if eid == "save" then
    let new_title as Text be Mobile.input_value("title", Mobile.state_text(st, "draft_title", "")).
    let new_body as Text be Mobile.input_value("body", Mobile.state_text(st, "draft_body", "")).
    if editing == "new" then
      let fresh_id as Text be "n" + to_text(Time.now_ms()).
      Collections.push(notes, {"id": fresh_id, "title": new_title, "body": new_body}).
    else
      let i as Int be 0.
      while i < len(notes) do
        let item3 as Map[Any, Any] be Conversion.expect_map(notes[i]).
        if Mobile.state_text(item3, "id", "") == editing then
          set notes[i] to {"id": editing, "title": new_title, "body": new_body}.
        end
        set i to i + 1.
      end
    end
    save_notes(notes).
    set screen_name to "list".
    set msg to "Saved.".
  else if eid == "delete" then
    let kept as List[Any] be [].
    let j as Int be 0.
    while j < len(notes) do
      let item4 as Map[Any, Any] be Conversion.expect_map(notes[j]).
      if Mobile.state_text(item4, "id", "") != editing then
        Collections.push(kept, item4).
      end
      set j to j + 1.
    end
    set notes to kept.
    save_notes(notes).
    set screen_name to "list".
    set msg to "Deleted.".
  else if eid == "back" then
    set st["draft_title"] to Mobile.input_value("title", Mobile.state_text(st, "draft_title", "")).
    set st["draft_body"] to Mobile.input_value("body", Mobile.state_text(st, "draft_body", "")).
    set screen_name to "list".
  end
end

set st["notes"] to notes.
set st["screen"] to screen_name.
set st["editing"] to editing.
set st["msg"] to msg.
save_notes(notes).

if screen_name == "edit" then
  Mobile.show(build_edit_ui(st), st).
else
  Mobile.show(build_list_ui(notes, msg), st).
end
