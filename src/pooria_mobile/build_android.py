"""Android build orchestration for `pooria-mobile build` / `export`.

Pipeline (no step is faked):
  1. compile src/main.pooria -> build/app.pbc with the stock `por` compiler
     (verified bytecode; a compile error stops the build here);
  2. stage app.pbc as the APK asset android/app/src/main/assets/app.pbc;
  3. invoke Gradle (wrapper if present, else system gradle) with
     -Ppooria.src=<pinned pooria-language checkout>; CMake/NDK compiles
     libpooria.so (arm64-v8a + armeabi-v7a + x86_64) from those sources;
  4. report the produced APK/AAB and verify its contents (dex, native
     libraries, bundled bytecode, manifest).

Release signing is read from android/keystore.properties (gitignored).
Without it, release artifacts are unsigned and the build says so loudly.
Keys are never generated, stored, or committed by this tool.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from .pooria_env import PooriaEnvError, compile_pbc, ensure_pooria_sources, ensure_por
from .scaffold import ScaffoldError, load_mobile_manifest, scaffold_android


class BuildError(Exception):
    pass


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def project_main(project: Path) -> Path:
    manifest = load_mobile_manifest(project)
    return project / manifest["main"]


def ensure_android_project(project: Path) -> Path:
    android_dir = project / "android"
    if (android_dir / "app" / "build.gradle.kts").is_file():
        return android_dir
    manifest = load_mobile_manifest(project)
    print("No android/ host project found - scaffolding the POORIA Mobile Android host ...")
    return scaffold_android(
        project,
        manifest.get("title", "POORIA Mobile"),
        manifest["applicationId"],
        manifest.get("versionName", "0.1.0"),
        int(manifest.get("versionCode", 1)),
    )


def find_gradle(android_dir: Path) -> list[str] | None:
    wrapper = android_dir / "gradlew"
    if wrapper.is_file():
        return [str(wrapper)]
    system = shutil.which("gradle")
    if system:
        return [system]
    return None


def ensure_wrapper(android_dir: Path) -> list[str]:
    cmd = find_gradle(android_dir)
    if cmd is not None and cmd[0].endswith("gradlew"):
        return cmd
    if cmd is None:
        raise BuildError(
            "No Gradle found. Install Gradle 8.9+ (or Android Studio), "
            "or run `gradle wrapper` once inside android/. "
            "See `pooria-mobile doctor`."
        )
    print("Generating the Gradle wrapper (gradle wrapper --gradle-version 8.9) ...")
    result = subprocess.run(
        [*cmd, "wrapper", "--gradle-version", "8.9"],
        cwd=str(android_dir),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise BuildError(f"Could not generate the Gradle wrapper:\n{result.stdout}\n{result.stderr}")
    wrapper = android_dir / "gradlew"
    if not wrapper.is_file():
        return cmd
    return [str(wrapper)]


def verify_apk(path: Path) -> dict:
    """Structural verification of a built APK/AAB (zip contents)."""
    if not zipfile.is_zipfile(path):
        raise BuildError(f"{path} is not a zip/APK file")
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
    # APK layout: classes.dex, lib/<abi>/libpooria.so, assets/app.pbc.
    # AAB layout: identical entries prefixed with "base/".
    rel = [n[len("base/"):] if n.startswith("base/") else n for n in names]
    dex = [n for n in rel if n.startswith("dex/classes") and n.endswith(".dex")] + \
          [n for n in rel if n.startswith("classes") and n.endswith(".dex")]
    libs = [n for n in rel if n.startswith("lib/") and n.endswith("/libpooria.so")]
    has_pbc = "assets/app.pbc" in rel
    has_manifest = any(n.endswith("AndroidManifest.xml") for n in rel)
    has_arm64 = any("arm64-v8a" in n for n in libs)
    report = {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "dex_files": dex,
        "libpooria_so": libs,
        "has_arm64_libpooria": has_arm64,
        "has_app_pbc": has_pbc,
        "has_manifest": has_manifest,
        "sha256": sha256_of(path),
    }
    problems = []
    if not dex:
        problems.append("no classes*.dex found")
    if not libs:
        problems.append("libpooria.so not packaged")
    if not has_arm64:
        problems.append("arm64-v8a libpooria.so missing")
    if not has_pbc:
        problems.append("assets/app.pbc missing")
    if not has_manifest:
        problems.append("AndroidManifest.xml missing")
    if problems:
        raise BuildError(f"Artifact verification failed for {path}: {'; '.join(problems)}")
    return report


def _gradle_outputs(android_dir: Path, kind: str, release: bool) -> list[Path]:
    flavor = "release" if release else "debug"
    if kind == "apk":
        pattern = android_dir / "app" / "build" / "outputs" / "apk" / flavor
        return sorted(pattern.glob("*.apk")) if pattern.is_dir() else []
    pattern = android_dir / "app" / "build" / "outputs" / "bundle" / flavor
    return sorted(pattern.glob("*.aab")) if pattern.is_dir() else []


def build_android(
    project: Path,
    release: bool = False,
    kind: str = "apk",
    fetch: bool = True,
) -> Path:
    project = Path(project).resolve()
    if kind not in ("apk", "aab"):
        raise BuildError(f"unknown artifact kind {kind!r} (apk|aab)")
    main = project_main(project).resolve()
    if not main.is_file():
        raise BuildError(f"POORIA entry point not found: {main}")

    por = ensure_por(project, fetch=fetch)
    sources = ensure_pooria_sources(project, fetch=fetch)
    android_dir = ensure_android_project(project)

    print(f"Compiling {main} -> build/app.pbc (verified POORIA bytecode) ...")
    pbc = compile_pbc(por, main, project / "build" / "app.pbc", project)
    print(f"  app.pbc: {pbc.stat().st_size} bytes")

    assets_dir = android_dir / "app" / "src" / "main" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pbc, assets_dir / "app.pbc")

    gradle_cmd = ensure_wrapper(android_dir)
    task = {
        ("apk", False): ":app:assembleDebug",
        ("apk", True): ":app:assembleRelease",
        ("aab", False): ":app:bundleDebug",
        ("aab", True): ":app:bundleRelease",
    }[(kind, release)]
    signed_release = (android_dir / "keystore.properties").is_file()
    if release and not signed_release:
        print(
            "WARNING: no android/keystore.properties - this release artifact "
            "will be UNSIGNED and cannot be published. See docs/RELEASE.md."
        )
    cmd = [*gradle_cmd, task, f"-Ppooria.src={sources}", "--console=plain"]
    print(f"Running Android build: {' '.join(cmd)}")
    env = dict(os.environ)
    env.setdefault("POORIA_SRC", str(sources))
    proc = subprocess.run(cmd, cwd=str(android_dir), env=env)
    if proc.returncode != 0:
        raise BuildError(
            f"Gradle build failed (exit {proc.returncode}). "
            "Run `pooria-mobile doctor` and check the log above."
        )
    outputs = _gradle_outputs(android_dir, kind, release)
    if not outputs:
        raise BuildError(f"Gradle reported success but produced no .{kind} output")
    artifact = outputs[0]
    report = verify_apk(artifact)
    print(
        f"Built {artifact.name}: {report['size_bytes']} bytes\n"
        f"  dex: {report['dex_files']}\n"
        f"  libpooria.so: {report['libpooria_so']}\n"
        f"  app.pbc bundled: {report['has_app_pbc']}\n"
        f"  sha256: {report['sha256']}"
    )
    return artifact


def export_release(project: Path, out_dir: Path | None = None, fetch: bool = True) -> Path:
    """Build release APK+AAB and copy them to dist/ with checksums."""
    project = Path(project).resolve()
    manifest = load_mobile_manifest(project)
    out = out_dir or (project / "dist")
    out.mkdir(parents=True, exist_ok=True)
    artifacts: list[Path] = []
    for kind in ("apk", "aab"):
        built = build_android(project, release=True, kind=kind, fetch=fetch)
        dest = out / built.name
        shutil.copyfile(built, dest)
        artifacts.append(dest)
    lines = []
    for artifact in artifacts:
        lines.append(f"{sha256_of(artifact)}  {artifact.name}")
    (out / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "BUILD_INFO.json").write_text(
        json.dumps(
            {
                "applicationId": manifest.get("applicationId"),
                "versionName": manifest.get("versionName"),
                "versionCode": manifest.get("versionCode"),
                "artifacts": [a.name for a in artifacts],
                "signed": (project / "android" / "keystore.properties").is_file(),
                "note": (
                    "Release artifacts are publishable only when signed with "
                    "your release key (see docs/RELEASE.md). No store approval "
                    "is guaranteed by Google Play, Myket, or any other store."
                ),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Exported release artifacts to {out}:")
    for artifact in artifacts:
        print(f"  {artifact} ({artifact.stat().st_size} bytes)")
    return out


def first_authorized_device(adb: Path) -> str:
    """First authorized device/emulator serial from `adb devices`."""
    check = subprocess.run(
        [str(adb), "devices"], capture_output=True, text=True, timeout=60
    )
    devices = [
        line.split()[0]
        for line in (check.stdout or "").splitlines()
        if line.strip().endswith("\tdevice")
    ]
    if not devices:
        raise BuildError(
            "No authorized Android device/emulator found (adb devices is empty). "
            "Connect a device with USB debugging or start an emulator."
        )
    return devices[0]


def run_on_device(project: Path, fetch: bool = True) -> int:
    manifest = load_mobile_manifest(project)
    # Fail fast: check adb and device availability *before* spending minutes
    # on a Gradle build whose APK would have nowhere to go.
    adb = find_adb()
    if adb is None:
        raise BuildError(
            "adb not found. Install Android platform-tools and set "
            "ANDROID_HOME (see `pooria-mobile doctor`)."
        )
    serial = first_authorized_device(adb)
    apk = build_android(project, release=False, kind="apk", fetch=fetch)
    print(f"Installing {apk.name} on {serial} ...")
    install = subprocess.run(
        [str(adb), "-s", serial, "install", "-r", str(apk)],
        capture_output=True,
        text=True,
        timeout=600,
    )
    if install.returncode != 0 or "Success" not in (install.stdout + install.stderr):
        raise BuildError(f"adb install failed:\n{install.stdout}\n{install.stderr}")
    component = f"{manifest['applicationId']}/com.pooria.mobile.MainActivity"
    launch = subprocess.run(
        [str(adb), "-s", serial, "shell", "am", "start", "-n", component],
        capture_output=True,
        text=True,
        timeout=120,
    )
    print(f"Launched {component}:\n{launch.stdout.strip()}")
    return 0 if launch.returncode == 0 else 1


def find_adb() -> Path | None:
    on_path = shutil.which("adb")
    if on_path:
        return Path(on_path)
    for sdk in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT")):
        if sdk:
            candidate = Path(sdk) / "platform-tools" / "adb"
            if candidate.is_file():
                return candidate
    home = Path.home()
    for candidate in (home / "Android" / "Sdk", home / "Library" / "Android" / "sdk"):
        adb = candidate / "platform-tools" / "adb"
        if adb.is_file():
            return adb
    return None
