"""`pooria-mobile doctor` - honest toolchain diagnostics.

Every check reports pass/warn/fail with the concrete fix. Nothing here is
faked: a missing Android SDK is a FAIL (exit 1), because Android builds
genuinely cannot run without it. Desktop-simulator work only needs Python
and a `por` binary, so those checks are reported separately.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import POORIA_LANGUAGE_COMMIT
from .pooria_env import candidate_source_dirs, find_pooria_sources, por_version, sources_commit
from .build_android import find_adb

PASS, WARN, FAIL = "pass", "warn", "fail"


def _run_text(cmd: list[str], timeout: int = 20) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "") + (r.stderr or "")
    except Exception as exc:
        return f"<{exc}>"


def _java_major(version_text: str) -> int | None:
    m = re.search(r'"(?:1\.)?(\d+)', version_text)
    return int(m.group(1)) if m else None


def find_sdk() -> Path | None:
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(env):
            return Path(os.environ[env])
    home = Path.home()
    for candidate in (
        home / "Android" / "Sdk",
        home / "Library" / "Android" / "sdk",
        Path("/usr/lib/android-sdk"),
        Path("/opt/android-sdk"),
    ):
        if candidate.is_dir():
            return candidate
    return None


def run_checks(project_dir: Path | None = None) -> list[dict]:
    checks: list[dict] = []

    def add(name, status, detail, hint=""):
        checks.append(
            {"name": name, "status": status, "detail": detail, "hint": hint}
        )

    # Python
    py = sys.version_info
    if py >= (3, 9):
        add("python", PASS, f"{py.major}.{py.minor}.{py.micro} (>= 3.9)")
    else:
        add("python", FAIL, f"{py.major}.{py.minor} (need >= 3.9)")

    # por compiler
    por_env = os.environ.get("POR_BIN")
    por_path = Path(por_env) if por_env and Path(por_env).is_file() else None
    if por_path is None:
        on_path = shutil.which("por")
        por_path = Path(on_path) if on_path else None
    if por_path is None and project_dir is not None:
        for cand in (
            project_dir / "third_party" / "pooria-language" / "por",
            project_dir / "por",
        ):
            if cand.is_file():
                por_path = cand
                break
    if por_path is not None:
        add("por compiler", PASS, f"{por_path} ({por_version(por_path)})")
    else:
        add(
            "por compiler",
            WARN,
            "not found (desktop simulator unavailable until built)",
            "run scripts/fetch-pooria.py, or set POR_BIN=/path/to/por",
        )

    sources = find_pooria_sources(project_dir)
    if sources is not None:
        head = sources_commit(sources)
        if head is not None and head != POORIA_LANGUAGE_COMMIT:
            add(
                "pooria-language sources",
                WARN,
                f"{sources} (commit {head[:12]}..., pin {POORIA_LANGUAGE_COMMIT[:12]}...)",
                "run scripts/fetch-pooria.py to align the checkout with the pin "
                "(a stale checkout may not understand .pooria imports)",
            )
        else:
            add("pooria-language sources", PASS, str(sources))
    else:
        add(
            "pooria-language sources",
            WARN,
            "not fetched yet (needed for libpooria.so + por build)",
            "run: python3 scripts/fetch-pooria.py  (pinned commit)",
        )

    # Java (required by Gradle/AGP)
    java_home = os.environ.get("JAVA_HOME")
    java_bin = shutil.which("java")
    if not java_bin and java_home:
        cand = Path(java_home) / "bin" / "java"
        java_bin = str(cand) if cand.is_file() else None
    if java_bin:
        text = _run_text([java_bin, "-version"])
        major = _java_major(text)
        first = text.strip().splitlines()[0] if text.strip() else "?"
        if major is not None and major >= 17:
            add("java", PASS, f"{java_bin}: {first}")
        else:
            add("java", FAIL, f"{java_bin}: {first}", "install JDK 17+ (AGP 8.7 requires 17)")
    else:
        add(
            "java",
            FAIL,
            "not found",
            "install JDK 17+, e.g. Temurin 17, and set JAVA_HOME",
        )

    # Gradle
    gradle = shutil.which("gradle")
    wrapper = (project_dir / "android" / "gradlew") if project_dir else None
    if wrapper is not None and wrapper.is_file():
        add("gradle", PASS, f"wrapper at {wrapper}")
    elif gradle:
        version_text = _run_text([gradle, "--version"], 30).strip()
        first = version_text.splitlines()[0] if version_text else "?"
        add("gradle", PASS, f"{gradle} ({first})")
    else:
        add(
            "gradle",
            WARN,
            "no gradle on PATH and no wrapper in this project",
            "install Gradle 8.9+ or Android Studio; the CLI generates a wrapper when gradle exists",
        )

    # Android SDK
    sdk = find_sdk()
    ndk_found = False
    if sdk is None:
        add(
            "android sdk",
            FAIL,
            "ANDROID_HOME unset and no SDK in ~/Android/Sdk",
            "install Android Studio or cmdline-tools; set ANDROID_HOME",
        )
    else:
        add("android sdk", PASS, str(sdk))
        platforms = sdk / "platforms" / "android-35"
        if platforms.is_dir():
            add("platform android-35", PASS, str(platforms))
        else:
            add(
                "platform android-35",
                FAIL,
                f"{platforms} missing",
                "sdkmanager \"platforms;android-35\"",
            )
        build_tools = sdk / "build-tools" / "35.0.0"
        if build_tools.is_dir():
            add("build-tools 35.0.0", PASS, str(build_tools))
        else:
            add("build-tools 35.0.0", WARN, "not installed", 'sdkmanager "build-tools;35.0.0"')
        ndk_dir = sdk / "ndk"
        ndks = sorted(ndk_dir.iterdir()) if ndk_dir.is_dir() else []
        arm64_toolchain = any(
            (n / "build" / "cmake" / "android.toolchain.cmake").is_file() for n in ndks
        )
        if ndks and arm64_toolchain:
            ndk_found = True
            add("android ndk (arm64)", PASS, ", ".join(n.name for n in ndks))
        else:
            add(
                "android ndk (arm64)",
                FAIL,
                "no NDK with CMake toolchain found",
                'sdkmanager "ndk;27.2.12479018"  (27.x LTS; builds arm64-v8a/armeabi-v7a/x86_64)',
            )
        cmake_dir = sdk / "cmake"
        cmakes = sorted(cmake_dir.iterdir()) if cmake_dir.is_dir() else []
        if cmakes:
            add("cmake (sdk)", PASS, ", ".join(c.name for c in cmakes))
        else:
            add("cmake (sdk)", WARN, "no SDK-bundled CMake", 'sdkmanager "cmake;3.22.1"')

    adb = find_adb()
    if adb is not None:
        add("adb", PASS, str(adb))
    else:
        add("adb", WARN, "not found (needed for `run --device`)", "install platform-tools")

    git = shutil.which("git")
    add(
        "git",
        PASS if git else WARN,
        git or "not found (needed to fetch POORIA runtime sources)",
        "" if git else "install git",
    )
    add(
        "target abi",
        PASS if ndk_found else WARN,
        "arm64-v8a primary; armeabi-v7a + x86_64 also built"
        if ndk_found
        else "arm64-v8a primary target, but no NDK found above, so no "
        "device binaries can be built yet (a host C compiler alone does not "
        "produce Android binaries)",
        "" if ndk_found else 'sdkmanager "ndk;27.2.12479018"',
    )
    # iOS: informational only, on every host OS. pooria-mobile ships no iOS
    # build (see docs/IOS.md), so this check must never report PASS; it
    # exists so `doctor` output can never be read as claiming iOS support.
    xcodebuild = shutil.which("xcodebuild")
    if xcodebuild:
        add(
            "ios toolchain",
            WARN,
            f"{xcodebuild} present, but pooria-mobile has no iOS build command - "
            "iOS is not supported in this release (see docs/IOS.md)",
            "do not rely on iOS builds from this version",
        )
    elif sys.platform == "darwin":
        add(
            "ios toolchain",
            WARN,
            "macOS without xcodebuild on PATH; iOS builds would also need "
            "Xcode and a signing identity - iOS is not supported in this "
            "release (see docs/IOS.md)",
            "install Xcode from the App Store; still unsupported by pooria-mobile (docs/IOS.md)",
        )
    else:
        add(
            "ios toolchain",
            WARN,
            f"not available on {sys.platform} (iOS builds require macOS + Xcode); "
            "pooria-mobile does not support iOS in this release (see docs/IOS.md)",
            "",
        )
    _ = candidate_source_dirs(project_dir)  # kept for debugging parity
    return checks


def format_report(checks: list[dict]) -> str:
    symbols = {PASS: "PASS", WARN: "WARN", FAIL: "FAIL"}
    width = max(len(c["name"]) for c in checks) if checks else 10
    lines = ["pooria-mobile doctor", "======================"]
    for c in checks:
        lines.append(f"[{symbols[c['status']]}] {c['name']:<{width}}  {c['detail']}")
        if c["hint"] and c["status"] != PASS:
            lines.append(f"       -> {c['hint']}")
    fails = sum(1 for c in checks if c["status"] == FAIL)
    warns = sum(1 for c in checks if c["status"] == WARN)
    lines.append("")
    if fails:
        lines.append(
            f"{fails} blocking check(s) failed, {warns} warning(s). "
            "Desktop simulation may still work; Android builds will not."
        )
    elif warns:
        lines.append(f"No blocking failures ({warns} warning(s)).")
    else:
        lines.append("All checks passed - toolchain is ready for Android builds.")
    return "\n".join(lines)


def doctor(project_dir: Path | None = None, as_json: bool = False) -> int:
    checks = run_checks(project_dir)
    if as_json:
        print(json.dumps({"checks": checks}, indent=2))
    else:
        print(format_report(checks))
    return 1 if any(c["status"] == FAIL for c in checks) else 0
