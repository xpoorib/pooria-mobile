#!/usr/bin/env python3
"""Verify an APK/AAB built by POORIA Mobile (used by CI).

Usage: python3 scripts/verify-apk.py <artifact.apk|artifact.aab>

Checks the zip contents: dex files, lib/arm64-v8a/libpooria.so (the real
POORIA VM), assets/app.pbc (the app's verified bytecode) and the manifest.
Exits non-zero with a specific message when anything is missing - this is
what makes "the APK built" a verified claim rather than an assumption.
"""

import sys
import zipfile
from pathlib import Path


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print("usage: verify-apk.py <artifact>", file=sys.stderr)
        return 2
    path = Path(argv[0])
    if not path.is_file():
        print(f"error: artifact not found: {path}", file=sys.stderr)
        return 1
    if not zipfile.is_zipfile(path):
        print(f"error: not a zip/APK file: {path}", file=sys.stderr)
        return 1
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        infos = {i.filename: i.file_size for i in zf.infolist()}

    # APK entries are at the zip root; AAB entries live under base/.
    rel = [n[len("base/"):] if n.startswith("base/") else n for n in names]
    problems = []
    dex = [n for n in rel if (n.startswith("classes") or n.startswith("dex/classes")) and n.endswith(".dex")]
    if not dex:
        problems.append("no classes*.dex found")
    if "lib/arm64-v8a/libpooria.so" not in rel:
        problems.append("lib/arm64-v8a/libpooria.so missing (POORIA VM not packaged)")
    if "assets/app.pbc" not in rel:
        problems.append("assets/app.pbc missing (app bytecode not bundled)")
    manifest = any(n.endswith("AndroidManifest.xml") for n in rel)
    if not manifest:
        problems.append("AndroidManifest.xml missing")

    print(f"{path}: {path.stat().st_size} bytes")
    for label, needle in (
        ("dex", dex[0] if dex else None),
        ("libpooria (arm64-v8a)", "lib/arm64-v8a/libpooria.so"),
        ("app.pbc", "assets/app.pbc"),
    ):
        if needle:
            for full_name, size in infos.items():
                if full_name == needle or full_name == "base/" + needle:
                    print(f"  {label}: {full_name} ({size} bytes)")
                    break
    if problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        return 1
    print("artifact verification OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
