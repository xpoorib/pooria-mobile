#!/usr/bin/env python3
"""Fetch the pinned POORIA runtime sources (xpoorib/pooria-language).

Usage:
    python3 scripts/fetch-pooria.py [--dest third_party/pooria-language]

Clones the repository at the pinned commit into --dest (default:
third_party/pooria-language next to this script's repository root).
Idempotent: an existing checkout at the pinned commit is left untouched;
an existing checkout at a different commit is switched to the pin (a stale
fetch from before a pin bump would otherwise silently keep providing the
old compiler/VM). The runtime is fetched, never vendored, so there is
exactly one source of truth for the language VM. See
src/pooria_mobile/__init__.py for the pinned commit.
"""

import argparse
import subprocess
import sys
from pathlib import Path

REPO = "https://github.com/xpoorib/pooria-language"
COMMIT = "c346c1c121d65733a61b16bea3baedefc8c06f7f"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dest",
        default=str(Path(__file__).resolve().parents[1] / "third_party" / "pooria-language"),
    )
    args = parser.parse_args(argv)
    dest = Path(args.dest)
    if (dest / "src" / "vm.c").is_file():
        head = subprocess.run(
            ["git", "-C", str(dest), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
        )
        current = head.stdout.strip() if head.returncode == 0 else ""
        if current and current != COMMIT:
            print(
                f"POORIA sources at {dest} are at {current[:12]}...; "
                f"switching to pinned {COMMIT[:12]}..."
            )
            subprocess.run(
                ["git", "-C", str(dest), "checkout", "--quiet", COMMIT], check=True
            )
            print("Rebuild the compiler afterwards:  make -C " + str(dest))
        else:
            print(f"POORIA sources already present: {dest}")
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Cloning {REPO} -> {dest}")
    subprocess.run(["git", "clone", "--quiet", REPO, str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "checkout", "--quiet", COMMIT], check=True)
    if not (dest / "src" / "vm.c").is_file():
        print("error: src/vm.c missing after checkout", file=sys.stderr)
        return 1
    print(f"POORIA sources ready at {dest} (commit {COMMIT[:12]}...)")
    print("Build the desktop compiler with:  make -C " + str(dest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
