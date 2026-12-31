# Security policy

## Signing keys & secrets — hard rules

- **Never commit signing keys, keystores, passwords, tokens or `.env` files.**
  `.gitignore` excludes `*.keystore`, `*.jks`, `keystore.properties` and
  `local.properties`; CI specimens use repository secrets only.
- If a key is ever committed by mistake: treat it as compromised, rotate it,
  and rewrite history with the repository owner's coordination.
- Release signing material lives only in CI secrets
  (`POORIA_RELEASE_*`) or a developer's local `keystore.properties`.

## Reporting

Report vulnerabilities privately to the repository owners (GitHub private
vulnerability reporting on `xpoorib/pooria-mobile`) rather than opening a
public issue. Please include steps to reproduce and affected versions.

## Notes for app developers

- `secure.get/set` uses the Android Keystore (AES-GCM). Plain `storage_*`
  files and the desktop simulator's secure-store file are **plaintext** —
  never put secrets there.
- The simulator's simulated device services are for development only;
  validate on a real device before publishing.
- Trim manifest permissions to what your app actually uses.
- The pinned POORIA runtime is fetched from `xpoorib/pooria-language`;
  review the pinned commit (`c346c1c121d65733a61b16bea3baedefc8c06f7f`)
  before bumping it. Upstream ships an MIT `LICENSE` at the pinned
  commit; sources are fetched, not vendored — see `docs/RUNTIME.md`.
