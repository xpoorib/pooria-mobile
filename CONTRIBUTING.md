# Contributing

## Dev setup

```sh
python3 -m venv .venv && .venv/bin/pip install -e .
python3 scripts/fetch-pooria.py        # pinned pooria-language into third_party/
make -C third_party/pooria-language    # builds the `por` compiler
make test                              # unit tests (por-dependent ones use the fetch above)
make host-e2e                          # everything, incl. native embed-runner test
```

`make test` needs `POR_BIN`/`POORIA_SRC` pointing at the fetched checkout for
the e2e/embed tests (see `host-e2e` target); without them those tests skip,
unit/scaffold tests still run.

## Ground rules

- **Never commit** signing keys, keystores, passwords, `keystore.properties`
  or `local.properties` (see `SECURITY.md`).
- Keep the Android template dependency-free (framework APIs only). New
  AndroidX dependencies need a justification in the PR.
- POORIA examples/templates must run on the desktop simulator *and* compile
  for Android from the same source. Add/extend tests in `tests/` for any
  behavioural change to `lib/Mobile.pooria`, the host protocol, or effects.
- Honest status: document limitations in `docs/RUNTIME.md` when a feature
  is partial; don't claim capabilities a test can't demonstrate.
- Canonical resources live in `src/pooria_mobile/resources/`. Root copies
  (`runtime/lib/Mobile.pooria`, `examples/*/main.pooria`) are synced copies —
  `tests/test_embed_runner.py::SyncTests` fails if they drift.
- Conventional commits welcome (`feat:`, `fix:`, `docs:`, `ci:`).

## Pull requests

CI (`.github/workflows/ci.yml`) must be green: Python tests, host e2e with a
real `por`, and the Android APK/AAB build with artifact verification.
