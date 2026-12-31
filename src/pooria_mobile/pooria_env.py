"""Locating/building the upstream `por` compiler and fetching its sources.

POORIA Mobile does not vendor the language runtime. Host builds need the
`por` binary (to compile .pooria -> .pbc and to run the desktop simulator);
Android builds need the pinned C sources (to compile libpooria.so with the
NDK). Both come from xpoorib/pooria-language at POORIA_LANGUAGE_COMMIT.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import POORIA_LANGUAGE_COMMIT, POORIA_LANGUAGE_REPO

REPO_ROOT = Path(__file__).resolve().parents[2]


class PooriaEnvError(Exception):
    pass


def candidate_source_dirs(project_dir: Path | None = None) -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("POORIA_SRC")
    if env:
        dirs.append(Path(env))
    if project_dir is not None:
        dirs.append(project_dir / "third_party" / "pooria-language")
    dirs.append(REPO_ROOT / "third_party" / "pooria-language")
    dirs.append(Path.cwd() / "third_party" / "pooria-language")
    # de-duplicate, keep order
    seen: set[Path] = set()
    out: list[Path] = []
    for d in dirs:
        key = str(d)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def find_pooria_sources(project_dir: Path | None = None) -> Path | None:
    for d in candidate_source_dirs(project_dir):
        if (d / "src" / "vm.c").is_file():
            return d
    return None


def sources_commit(dest: Path) -> str | None:
    """HEAD commit of a pooria-language checkout, or None if not a git repo."""
    try:
        r = subprocess.run(
            ["git", "-C", str(dest), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception:
        return None
    head = (r.stdout or "").strip()
    return head if r.returncode == 0 and head else None


def checkout_pinned(dest: Path, log=lambda msg: print(msg)) -> bool:
    """Switch a managed checkout to the pinned commit if it is behind/ahead.

    Returns True when HEAD moved, so callers know a previously built `por`
    binary in that checkout is stale and must be rebuilt. A directory that
    is not a git checkout is left untouched (we cannot verify it, and it
    may be a copy the user placed there deliberately).
    """
    if not (dest / "src" / "vm.c").is_file():
        return False
    head = sources_commit(dest)
    if head is None or head == POORIA_LANGUAGE_COMMIT:
        return False
    log(
        f"POORIA sources at {dest} are at {head[:12]}... but this "
        f"pooria-mobile pins {POORIA_LANGUAGE_COMMIT[:12]}... - checking out the pin."
    )
    _run(["git", "-C", str(dest), "checkout", "--quiet", POORIA_LANGUAGE_COMMIT])
    return True


def fetch_pooria_sources(dest: Path, log=lambda msg: print(msg)) -> Path:
    """Clone pooria-language at the pinned commit into dest (idempotent)."""
    if (dest / "src" / "vm.c").is_file():
        checkout_pinned(dest, log=log)
        log(f"POORIA sources already present at {dest}")
        return dest
    if shutil.which("git") is None:
        raise PooriaEnvError(
            "git is required to fetch the POORIA runtime sources "
            f"({POORIA_LANGUAGE_REPO} @ {POORIA_LANGUAGE_COMMIT[:12]}). "
            "Install git or set POORIA_SRC to an existing checkout."
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and any(dest.iterdir()):
        raise PooriaEnvError(
            f"{dest} exists but does not look like a pooria-language checkout; "
            "remove it or set POORIA_SRC."
        )
    log(f"Fetching POORIA runtime sources -> {dest}")
    run = _run
    run(["git", "clone", "--quiet", POORIA_LANGUAGE_REPO, str(dest)])
    run(["git", "-C", str(dest), "checkout", "--quiet", POORIA_LANGUAGE_COMMIT])
    if not (dest / "src" / "vm.c").is_file():
        raise PooriaEnvError(f"fetch failed: {dest}/src/vm.c not found after checkout")
    return dest


def ensure_pooria_sources(
    project_dir: Path | None = None, fetch: bool = True, log=lambda msg: print(msg)
) -> Path:
    sources, _switched = _ensure_pooria_sources(project_dir, fetch=fetch, log=log)
    return sources


def _ensure_pooria_sources(
    project_dir: Path | None = None, fetch: bool = True, log=lambda msg: print(msg)
) -> tuple[Path, bool]:
    """Like ensure_pooria_sources, but also reports whether HEAD moved."""
    found = find_pooria_sources(project_dir)
    if found is not None:
        # A checkout explicitly chosen via $POORIA_SRC is the user's own:
        # never rewrite it. Managed third_party/ checkouts are aligned to
        # the pin so a stale fetch from before a pin bump cannot silently
        # produce a compiler/VM that differs from the tested one.
        env_src = os.environ.get("POORIA_SRC")
        if env_src and Path(env_src) == found:
            return found, False
        return found, checkout_pinned(found, log=log)
    if not fetch:
        raise PooriaEnvError(
            "POORIA runtime sources not found. Fetch them with "
            "`python3 scripts/fetch-pooria.py` or set POORIA_SRC."
        )
    dest = (project_dir or Path.cwd()) / "third_party" / "pooria-language"
    return fetch_pooria_sources(dest, log=log), True


def find_por(project_dir: Path | None = None) -> Path | None:
    env = os.environ.get("POR_BIN")
    if env:
        p = Path(env)
        return p if p.is_file() else None
    for base in (project_dir, REPO_ROOT, Path.cwd()):
        if base is None:
            continue
        for candidate in (base / "third_party" / "pooria-language" / "por", base / "por"):
            if candidate.is_file():
                return candidate
    on_path = shutil.which("por")
    return Path(on_path) if on_path else None


def _build_por(sources: Path, log=lambda msg: print(msg)) -> Path:
    binary = sources / "por"
    log(f"Building the `por` compiler in {sources} (make) ...")
    if shutil.which("make") is None or (
        shutil.which("cc") is None and shutil.which("gcc") is None
    ):
        raise PooriaEnvError(
            "a C compiler and make are required to build `por`; "
            "install gcc/clang + make, or set POR_BIN to a prebuilt binary."
        )
    _run(["make", "-s", "-C", str(sources)])
    if not binary.is_file():
        raise PooriaEnvError(f"`make` did not produce {binary}")
    return binary


def ensure_por(
    project_dir: Path | None = None, fetch: bool = True, log=lambda msg: print(msg)
) -> Path:
    # An explicit $POR_BIN is the user's own compiler choice: trust it.
    env_bin = os.environ.get("POR_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
    # A `por` binary inside a managed third_party/ checkout is only trusted
    # if that checkout is still at the pinned commit; after a pin bump the
    # old binary must be rebuilt from the new sources (this is what made
    # `.pooria` templates fail against a stale fetch).
    for base in (project_dir, REPO_ROOT, Path.cwd()):
        if base is None:
            continue
        managed = base / "third_party" / "pooria-language"
        binary = managed / "por"
        if binary.is_file() and (managed / "src" / "vm.c").is_file():
            if not checkout_pinned(managed, log=log):
                return binary
            return _build_por(managed, log=log)
    # Binaries the user placed themselves (project-local ./por or PATH) are
    # trusted as-is, exactly as before; only tool-managed checkouts are
    # pin-policed above.
    por = find_por(project_dir)
    if por is not None:
        return por
    try:
        sources, switched = _ensure_pooria_sources(project_dir, fetch=fetch, log=log)
    except PooriaEnvError:
        por = find_por(project_dir)
        if por is not None:
            return por
        raise
    binary = sources / "por"
    if not binary.is_file() or switched:
        return _build_por(sources, log=log)
    return binary


def _run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True)
    if result.returncode != 0:
        raise PooriaEnvError(
            f"command failed ({' '.join(cmd)}):\n{result.stdout}\n{result.stderr}"
        )
    return result


def por_version(por: Path) -> str:
    try:
        r = subprocess.run([str(por), "version"], capture_output=True, text=True, timeout=15)
        return (r.stdout or r.stderr or "").strip()
    except Exception as exc:  # pragma: no cover - defensive
        return f"unknown ({exc})"


def run_por(args: list[str], cwd: Path, env_extra: dict | None = None, timeout: int = 180):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        args, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout
    )


def compile_pbc(por: Path, main_por: Path, out_pbc: Path, project_dir: Path) -> Path:
    out_pbc.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_pbc.with_suffix(".tmp.pbc")
    result = run_por(
        [str(por), "build", str(main_por), "-o", str(tmp)], cwd=project_dir, timeout=300
    )
    if result.returncode != 0:
        raise PooriaEnvError(
            f"POORIA compilation failed:\n{result.stdout}\n{result.stderr}"
        )
    if not tmp.is_file() or tmp.stat().st_size == 0:
        raise PooriaEnvError("compiler reported success but produced no .pbc output")
    tmp.replace(out_pbc)
    return out_pbc


def python_executable() -> str:
    return sys.executable or "python3"
