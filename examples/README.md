# Examples

Each folder is a complete POORIA Mobile app's POORIA side (`main.pooria`).
Generate a full runnable/buildable project from one with:

```sh
pooria-mobile new my-calc --template calculator
pooria-mobile new my-notes --template notes
pooria-mobile new my-weather --template weather
pooria-mobile new my-camera --template camera
pooria-mobile new my-vault --template vault
pooria-mobile new my-app --template blank
```

| Example | Shows |
|---|---|
| `calculator/` | Pure POORIA logic, buttons grid, numeric formatting, state machine |
| `notes/` | Multiple screens, text inputs, file storage (`Mobile.storage_*`), dynamic lists |
| `weather/` | `http.request` effect (Open-Meteo), JSON parsing, offline error branch |
| `camera/` | Camera capture, runtime permissions → location chain, sensor snapshot, microphone, notifications |
| `vault/` | Keystore secure storage (`secure.*`), SQLite create/insert/query, long-press and back events |

Canonical sources live in `src/pooria_mobile/resources/templates/`;
these copies are kept in sync by `tests/test_embed_runner.py::SyncTests`.
