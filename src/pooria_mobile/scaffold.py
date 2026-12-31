"""Project scaffolding for `pooria-mobile new`.

A generated project looks like:

    <name>/
      pooria.json            (stock `por` manifest)
      pooria-mobile.json     (Android applicationId, version, permissions)
      src/main.pooria           (your POORIA application)
      lib/Mobile.pooria         (POORIA Mobile shim, pure POORIA)
      android/               (Kotlin host + CMake/JNI runtime template)
      README.md, .gitignore

The Android template sources live in package resources
(`resources/android`) and are token-substituted (__APPLICATION_ID__ etc.)
at scaffold time, so the same canonical template builds every example.
"""

from __future__ import annotations

import json
import re
import shutil
import xml.sax.saxutils
from pathlib import Path

from . import __version__

RESOURCES = Path(__file__).resolve().parent / "resources"

TEMPLATES = {
    "blank": {
        "title": "POORIA Mobile",
        "description": "Smallest complete POORIA Mobile app (counter).",
        "permissions": [],
    },
    "calculator": {
        "title": "Calculator",
        "description": "Four-function calculator written in POORIA.",
        "permissions": [],
    },
    "notes": {
        "title": "Notes",
        "description": "Notes app with screens, inputs and file storage.",
        "permissions": [],
    },
    "weather": {
        "title": "Weather",
        "description": "Weather UI driven by the host HTTP effect (Open-Meteo).",
        "permissions": ["android.permission.INTERNET"],
    },
    "camera": {
        "title": "Camera & Device Demo",
        "description": "Camera, location, sensors, microphone and notifications.",
        "permissions": [
            "android.permission.CAMERA",
            "android.permission.RECORD_AUDIO",
            "android.permission.ACCESS_FINE_LOCATION",
            "android.permission.ACCESS_COARSE_LOCATION",
            "android.permission.POST_NOTIFICATIONS",
        ],
    },
    "vault": {
        "title": "Vault & Data",
        "description": "Keystore secure storage, SQLite, long-press and back events.",
        "permissions": [],
    },
}

_TEXT_SUFFIXES = {".kts", ".xml", ".properties", ".pro", ".txt", ".md"}
_TEXT_NAMES = {"CMakeLists.txt", "gradle.properties"}


class ScaffoldError(Exception):
    pass


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug or "pooria-app"


def app_id_segment(name: str) -> str:
    segment = re.sub(r"[^a-z0-9_]", "_", name.lower())
    segment = re.sub(r"_+", "_", segment).strip("_")
    if not segment:
        segment = "app"
    if segment[0].isdigit():
        segment = "app_" + segment
    return segment


def default_application_id(name: str) -> str:
    return f"com.pooria.{app_id_segment(name)}"


def validate_application_id(app_id: str) -> None:
    if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", app_id):
        raise ScaffoldError(
            f"invalid applicationId {app_id!r}: expected dot-separated "
            "lowercase identifiers, e.g. com.example.myapp"
        )


def _copy_android_template(dest: Path, values: dict[str, str]) -> None:
    source = RESOURCES / "android"
    if not source.is_dir():
        raise ScaffoldError(f"Android template resources missing: {source}")
    for src in sorted(source.rglob("*")):
        rel = src.relative_to(source)
        target = dest / rel
        if src.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in _TEXT_SUFFIXES or src.name in _TEXT_NAMES:
            text = src.read_text(encoding="utf-8")
            effective = dict(values)
            if src.suffix == ".xml":
                # App titles may contain & or < (e.g. "Camera & Device Demo").
                effective["__APP_NAME__"] = xml.sax.saxutils.escape(values["__APP_NAME__"])
            for token, value in effective.items():
                text = text.replace(token, value)
            target.write_text(text, encoding="utf-8")
        else:
            shutil.copyfile(src, target)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def android_template_values(
    title: str, application_id: str, version_name: str, version_code: int, slug: str
) -> dict[str, str]:
    return {
        "__APPLICATION_ID__": application_id,
        "__APP_NAME__": title,
        "__APP_NAME_SLUG__": slug,
        "__VERSION_NAME__": version_name,
        "__VERSION_CODE__": str(version_code),
    }


def scaffold_android(
    project_dir: Path,
    title: str,
    application_id: str,
    version_name: str,
    version_code: int,
) -> Path:
    """Create (or refresh tokens in) the android/ host project. Returns its path."""
    android_dir = project_dir / "android"
    values = android_template_values(
        title, application_id, version_name, version_code, slugify(title)
    )
    if android_dir.exists():
        # Re-tokenize in place so `build` can repair a bare `por init` project.
        _copy_android_template(android_dir, values)
    else:
        _copy_android_template(android_dir, values)
    assets = android_dir / "app" / "src" / "main" / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    keep = assets / ".gitkeep"
    if not keep.exists():
        keep.write_text("", encoding="utf-8")
    return android_dir


PROJECT_GITIGNORE = """\
# POORIA Mobile generated files (never commit signing keys or secrets)
build/
dist/
.pooria-mobile/
storage/
third_party/
android/.gradle/
android/build/
android/app/build/
android/local.properties
android/keystore.properties
*.keystore
*.jks
android/app/src/main/assets/app.pbc
__pycache__/
*.pyc
"""


def new_project(
    dest: Path,
    template: str = "blank",
    application_id: str | None = None,
    force: bool = False,
) -> Path:
    if template not in TEMPLATES:
        raise ScaffoldError(
            f"unknown template {template!r} (choose from: {', '.join(TEMPLATES)})"
        )
    name = dest.resolve().name if dest.name not in ("", ".") else "pooria-app"
    slug = slugify(name)
    meta = TEMPLATES[template]
    app_id = application_id or default_application_id(name)
    validate_application_id(app_id)

    if dest.exists() and any(dest.iterdir()) and not force:
        raise ScaffoldError(f"destination {dest} already exists and is not empty (use --force)")

    template_dir = RESOURCES / "templates" / template
    main_por = template_dir / "main.pooria"
    if not main_por.is_file():
        raise ScaffoldError(f"template {template!r} is missing main.pooria in {template_dir}")

    dest.mkdir(parents=True, exist_ok=True)
    (dest / "src").mkdir(parents=True, exist_ok=True)
    (dest / "lib").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(main_por, dest / "src" / "main.pooria")
    shutil.copyfile(RESOURCES / "lib" / "Mobile.pooria", dest / "lib" / "Mobile.pooria")

    _write(
        dest / "pooria.json",
        json.dumps(
            {
                "name": slug,
                "version": "0.1.0",
                "main": "src/main.pooria",
                "pooria": ">=0.1.0",
            },
            indent=2,
        )
        + "\n",
    )
    _write(
        dest / "pooria-mobile.json",
        json.dumps(
            {
                "name": slug,
                "title": meta["title"],
                "description": meta["description"],
                "applicationId": app_id,
                "versionName": "0.1.0",
                "versionCode": 1,
                "minSdk": 26,
                "targetSdk": 35,
                "main": "src/main.pooria",
                "template": template,
                "pooriaMobile": __version__,
                "permissions": meta["permissions"],
            },
            indent=2,
        )
        + "\n",
    )
    scaffold_android(dest, meta["title"], app_id, "0.1.0", 1)
    _write(dest / ".gitignore", PROJECT_GITIGNORE)
    _write(
        dest / "README.md",
        f"# {meta['title']}\n\n"
        f"{meta['description']}\n\n"
        "Generated with `pooria-mobile new`.\n\n"
        "## Desktop simulator (no Android SDK needed)\n\n"
        "```sh\npooria-mobile run\n```\n\n"
        "Type `tap <button-id>`, `set <input-id> <value>` or `quit`.\n\n"
        "## Android (APK)\n\n"
        "```sh\npooria-mobile doctor   # check the Android toolchain\n"
        "pooria-mobile build          # debug APK\n"
        "pooria-mobile build --release --aab   # store bundle (see signing docs)\n"
        "```\n\n"
        f"Application id: `{app_id}`. Your app logic is `src/main.pooria`; the\n"
        "POORIA Mobile shim is `lib/Mobile.pooria`.\n",
    )
    return dest


def load_mobile_manifest(project_dir: Path) -> dict:
    path = project_dir / "pooria-mobile.json"
    if not path.is_file():
        raise ScaffoldError(
            f"{path} not found - is {project_dir} a POORIA Mobile project? "
            "Create one with: pooria-mobile new <name>"
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("main", "src/main.pooria")
    data.setdefault("title", data.get("name", "POORIA Mobile"))
    data.setdefault("applicationId", default_application_id(data.get("name", "app")))
    data.setdefault("versionName", "0.1.0")
    data.setdefault("versionCode", 1)
    return data
