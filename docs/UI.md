# Declarative UI

Your POORIA program returns a **UI tree** of maps. Builders live in
`lib/Mobile.pooria`; the Android host renders them to Android Views and the
desktop simulator renders them as text. Layout is responsive: dp units,
weights, scrolling, and the boot event reports the real screen size
(`event["device"] = {"width_dp": …, "height_dp": …, "sdk": …, "abi": …}`)
so POORIA code can adapt (e.g. wider layouts on tablets).

## Top level: screens & navigation

```pooria
let ui as Map[Any, Any] be Mobile.screen("home", "Notes", Mobile.column([...])).
Mobile.show(ui, st).
```

- The host shows `title` in the app bar and remembers `screen`, echoing it
  in later events (`event["screen"]`).
- Navigation is POORIA state: keep a screen name (and a back stack if you
  want one) in your state map. The hardware back button arrives as
  `{"type": "back"}` — decide what it means.
- Every tap event carries `payload.inputs` with the current text of all
  inputs on screen (the host collects them when any button is tapped).

## Node catalog

| Builder | Node | Host rendering | Useful attrs |
|---|---|---|---|
| `Mobile.column(children)` | `column` | vertical LinearLayout | `padding` (dp) |
| `Mobile.row(children)` | `row` | horizontal LinearLayout | `padding`; child `weight` |
| `Mobile.scroll(child)` | `scroll` | ScrollView | — |
| `Mobile.card(child)` | `card` | elevated rounded panel | — |
| `Mobile.text(s)` | `text` | TextView | `size` (sp, default 18), `bold`, `color` (`"#FF0000"`), `gravity_center` |
| `Mobile.button(id, label)` | `button` | Button; tap → `{"type":"tap","id":id}` | long-press → same event with `payload.long_press = true` |
| `Mobile.input(id, label, value)` | `input` | EditText (hint = label) | `multiline: true` for multi-line |
| `Mobile.checkbox(id, label, checked)` | `checkbox` | CheckBox, value in `payload.inputs` | — |
| `Mobile.image(src)` | `image` | ImageView (file path, `content://`, or asset) | remote `http(s)` srcs are *not* fetched silently — fetch via the `http.request` effect, save, then use the file path |
| `Mobile.spacer(dp)` | `spacer` | empty space | — |
| `Mobile.progress(value)` | `progress` | horizontal ProgressBar (0–100) | — |
| `Mobile.divider()` | `divider` | 1dp horizontal rule | — |
| `Mobile.node(kind, attrs)` | any | escape hatch / custom attrs | set `weight`, `padding`, … |

Add attributes by mutating the returned map (maps are reference values):

```pooria
let title as Map[Any, Any] be Mobile.text("Hello").
set title["size"] to 28.
set title["bold"] to true.
```

## Events you receive

| `type` | Meaning | Key fields |
|---|---|---|
| `boot` | first run (and retries) | `device` |
| `tap` | button pressed | `id`, `payload.inputs`, `payload.long_press` (read it with `Mobile.event_long_press()`); `screen` echoes the currently shown screen (`Mobile.event_screen()`) |
| `back` | Android back button | `screen` |
| `effects_result` | device services answered | `services` (see API.md) |
| `background` | a scheduled job fired (no Activity) | — |

## Example: a screen with an input and a dynamic list

See `templates/notes` — list screen with cards/buttons per note, editor
screen with two inputs, save/delete/back routing all in POORIA state.
