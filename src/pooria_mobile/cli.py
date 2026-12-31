"""pooria-mobile command line.

Commands (mirroring the requested surface):
  pooria-mobile new <name> [--template blank|calculator|notes|weather|camera]
  pooria-mobile run [--device] [--script FILE] [--json]
  pooria-mobile build [--release] [--aab|--apk]
  pooria-mobile export [--out DIR]
  pooria-mobile doctor [--json]
Plus helpers: check (compile-check), clean, version.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import __version__
from .build_android import BuildError, export_release, run_on_device, build_android
from .doctor import doctor as run_doctor
from .hostrun import DesktopHost, SimulatorError, run_interactive, run_script
from .pooria_env import PooriaEnvError, compile_pbc, ensure_por, run_por
from .scaffold import ScaffoldError, TEMPLATES, load_mobile_manifest, new_project, slugify


def _project_dir(args) -> Path:
    return Path(getattr(args, "project", ".")).resolve()


def cmd_new(args) -> int:
    name = args.name
    dest = Path(args.dir) if args.dir else Path(name)
    if dest.name in ("", "."):
        dest = Path(slugify(name))
    new_project(dest, template=args.template, application_id=args.app_id, force=args.force)
    print(f"Created POORIA Mobile project '{dest.resolve().name}' ({args.template}) at {dest.resolve()}")
    print("\nNext steps:")
    print(f"  cd {dest}")
    print("  pooria-mobile run          # desktop simulator")
    print("  pooria-mobile doctor       # check the Android toolchain")
    print("  pooria-mobile build        # debug APK (needs Android SDK)")
    return 0


def cmd_run(args) -> int:
    project = _project_dir(args)
    if args.device:
        if args.script or args.json:
            print("pooria-mobile run: --script/--json cannot be combined with --device", file=sys.stderr)
            return 2
        return run_on_device(project, fetch=not args.no_fetch)
    por = ensure_por(project, fetch=not args.no_fetch)
    host = DesktopHost(project, por=por)
    host.compile()
    if args.script:
        return run_script(host, Path(args.script), as_json=args.json)
    if args.json:
        # One-shot boot with JSON output (useful for scripting/tests).
        result = host.run_event({"type": "boot", "screen": "home"})
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    return run_interactive(host)


def cmd_build(args) -> int:
    if getattr(args, "ios", False):
        print(
            "pooria-mobile build: iOS builds are not supported in this release. "
            "POORIA Mobile currently builds Android (debug/release APK/AAB) only; "
            "the same POORIA logic can be developed in the desktop simulator "
            "(`pooria-mobile run`). See docs/IOS.md for the feasibility "
            "investigation and docs/PLATFORMS.md for the support matrix.",
            file=sys.stderr,
        )
        return 2
    if getattr(args, "release", False) and getattr(args, "debug", False):
        print("pooria-mobile build: --release and --debug cannot be combined", file=sys.stderr)
        return 2
    if getattr(args, "apk", False) and getattr(args, "aab", False):
        print("pooria-mobile build: --apk and --aab cannot be combined", file=sys.stderr)
        return 2
    project = _project_dir(args)
    release = bool(args.release)
    kind = "aab" if args.aab else "apk"
    artifact = build_android(project, release=release, kind=kind, fetch=not args.no_fetch)
    print(f"\nArtifact: {artifact}")
    return 0


def cmd_export(args) -> int:
    project = _project_dir(args)
    out = export_release(project, out_dir=Path(args.out) if args.out else None, fetch=not args.no_fetch)
    print(f"Release export ready in {out}")
    return 0


def cmd_doctor(args) -> int:
    project = _project_dir(args)
    if not (project / "pooria-mobile.json").exists():
        project = None
    return run_doctor(project, as_json=args.json)


def cmd_check(args) -> int:
    project = _project_dir(args)
    manifest = load_mobile_manifest(project)
    main = project / manifest["main"]
    por = ensure_por(project, fetch=not args.no_fetch)
    print(f"por check {main} ...")
    result = run_por([str(por), "check", str(main)], cwd=project, timeout=300)
    print(result.stdout, end="")
    print(result.stderr, end="", file=sys.stderr)
    if result.returncode != 0:
        return result.returncode
    pbc = compile_pbc(por, main, project / "build" / "app.pbc", project)
    print(f"OK - compiles to verified bytecode ({pbc.stat().st_size} bytes): {pbc}")
    return 0


def cmd_clean(args) -> int:
    project = _project_dir(args)
    removed = []
    for rel in ("build", "dist"):
        target = project / rel
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
            removed.append(str(target))
    mobile_dir = project / ".pooria-mobile"
    if mobile_dir.exists():
        # Keep storage/ (user data in the simulator); drop transient run files.
        for name in ("event.json", "state.json", "result.json"):
            f = mobile_dir / name
            if f.exists():
                f.unlink()
                removed.append(str(f))
    android_app_build = project / "android" / "app" / "build"
    if android_app_build.exists():
        shutil.rmtree(android_app_build, ignore_errors=True)
        removed.append(str(android_app_build))
    staged = project / "android" / "app" / "src" / "main" / "assets" / "app.pbc"
    if staged.exists():
        staged.unlink()
        removed.append(str(staged))
    if removed:
        print("Removed:")
        for path in removed:
            print(f"  {path}")
    else:
        print("Nothing to clean.")
    return 0


def cmd_version(args) -> int:
    print(f"pooria-mobile {__version__}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pooria-mobile",
        description=(
            "Build Android applications in POORIA. "
            "Desktop: `pooria-mobile run` (simulator). "
            "Android: `pooria-mobile build` (real APK/AAB with libpooria.so)."
        ),
    )
    parser.add_argument("--version", action="store_true", help="print version and exit")
    sub = parser.add_subparsers(dest="command")

    p_new = sub.add_parser("new", help="create a new POORIA Mobile project")
    p_new.add_argument("name", help="project name (also the directory, unless --dir)")
    p_new.add_argument("--template", choices=sorted(TEMPLATES), default="blank")
    p_new.add_argument("--app-id", default=None, help="applicationId, e.g. com.example.myapp")
    p_new.add_argument("--dir", default=None, help="destination directory (default: <name>)")
    p_new.add_argument("--force", action="store_true", help="overwrite an existing non-empty directory")
    p_new.set_defaults(func=cmd_new)

    p_run = sub.add_parser("run", help="run the desktop simulator (or --device for Android)")
    p_run.add_argument("--project", default=".", help="project directory (default: .)")
    p_run.add_argument("--device", action="store_true", help="build, install and launch on Android via adb")
    p_run.add_argument("--script", default=None, help="run scripted events file instead of interactive mode")
    p_run.add_argument("--json", action="store_true", help="print the final result as JSON")
    p_run.add_argument("--no-fetch", action="store_true", help="do not auto-fetch POORIA runtime sources")
    p_run.set_defaults(func=cmd_run)

    p_build = sub.add_parser("build", help="build an Android APK (default) or AAB")
    p_build.add_argument("--project", default=".", help="project directory (default: .)")
    p_build.add_argument("--release", action="store_true", help="release build (signed only if keystore.properties exists)")
    p_build.add_argument("--debug", action="store_true", help="debug build (default)")
    p_build.add_argument("--apk", action="store_true", help="build APK (default)")
    p_build.add_argument("--aab", action="store_true", help="build Android App Bundle")
    p_build.add_argument(
        "--ios",
        action="store_true",
        help="not supported: explain why (iOS builds are a future milestone, see docs/IOS.md)",
    )
    p_build.add_argument("--no-fetch", action="store_true", help="do not auto-fetch POORIA runtime sources")
    p_build.set_defaults(func=cmd_build)

    p_export = sub.add_parser("export", help="build release APK+AAB into dist/ with checksums")
    p_export.add_argument("--project", default=".", help="project directory (default: .)")
    p_export.add_argument("--out", default=None, help="output directory (default: <project>/dist)")
    p_export.add_argument("--no-fetch", action="store_true", help="do not auto-fetch POORIA runtime sources")
    p_export.set_defaults(func=cmd_export)

    p_doctor = sub.add_parser("doctor", help="check the toolchain (por, JDK, Android SDK/NDK, ...)")
    p_doctor.add_argument("--project", default=".", help="project directory (default: .)")
    p_doctor.add_argument("--json", action="store_true", help="machine-readable JSON report")
    p_doctor.set_defaults(func=cmd_doctor)

    p_check = sub.add_parser("check", help="compile-check the POORIA app (por check + bytecode build)")
    p_check.add_argument("--project", default=".", help="project directory (default: .)")
    p_check.add_argument("--no-fetch", action="store_true", help="do not auto-fetch POORIA runtime sources")
    p_check.set_defaults(func=cmd_check)

    p_clean = sub.add_parser("clean", help="remove build artifacts (keeps sources and simulator storage)")
    p_clean.add_argument("--project", default=".", help="project directory (default: .)")
    p_clean.set_defaults(func=cmd_clean)

    sub.add_parser("version", help="print version").set_defaults(func=cmd_version)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "version", False):
        print(f"pooria-mobile {__version__}")
        return 0
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help()
        return 2
    try:
        return func(args)
    except (ScaffoldError, BuildError, PooriaEnvError, SimulatorError) as exc:
        print(f"pooria-mobile: error: {exc}", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"pooria-mobile: error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
