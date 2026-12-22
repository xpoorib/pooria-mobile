# Release process

## Versioning

- Framework/CLI version lives in `pyproject.toml` + `src/pooria_mobile/__init__.py`
  (`__version__`) and `CHANGELOG.md`. Keep both in sync for a release.
- App versions live in each project's `pooria-mobile.json` (`versionName`/`versionCode`);
  increment `versionCode` for every store upload.

## Cutting a framework release

1. Update `CHANGELOG.md` (Unreleased → version section).
2. `git tag v0.1.0 && git push origin v0.1.0`
3. `.github/workflows/release.yml` builds:
   - the example app's release APK + AAB via `pooria-mobile export`
     (signed **only** if the signing secrets below are configured;
     otherwise clearly-labelled unsigned smoke artifacts),
   - the Python wheel (`dist-py/*.whl`),
   and publishes a GitHub release with generated notes + artifacts.

Signing secrets (optional, repository-level, never committed):
`POORIA_RELEASE_KEYSTORE_BASE64`, `POORIA_RELEASE_STORE_PASSWORD`,
`POORIA_RELEASE_KEY_ALIAS`, `POORIA_RELEASE_KEY_PASSWORD`.

## CI gates before release

`ci.yml`: Python tests → host e2e (real `por` + embed runner + all templates
compile) → Android build (debug APK verified, release AAB). A red Android
job means no release artifacts — do not tag over it.

## Publishing an *app* built with POORIA Mobile

See `docs/ANDROID.md` (“Publishing”). In short: signed AAB/APK → store
console listing → review → publication. Approval is the store's decision;
this framework guarantees only that artifacts are genuinely built,
verified, and signed with the key *you* configured.
