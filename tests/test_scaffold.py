"""Scaffold + CLI surface tests (no Android SDK or `por` binary required)."""

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from pooria_mobile.cli import main as cli_main
from pooria_mobile.scaffold import (
    TEMPLATES,
    default_application_id,
    new_project,
    slugify,
    validate_application_id,
)

REPO = Path(__file__).resolve().parents[1]


class ScaffoldTests(unittest.TestCase):
    def test_slugify_and_app_id(self):
        self.assertEqual(slugify("My Cool App!"), "my-cool-app")
        self.assertEqual(default_application_id("My Cool App"), "com.pooria.my_cool_app")
        validate_application_id("com.example.my_app2")
        with self.assertRaises(Exception):
            validate_application_id("Com.Example")

    def test_new_project_all_templates(self):
        with tempfile.TemporaryDirectory() as tmp:
            for template in TEMPLATES:
                dest = Path(tmp) / f"app-{template}"
                new_project(dest, template=template)
                self.assertTrue((dest / "src" / "main.pooria").is_file(), template)
                self.assertTrue((dest / "lib" / "Mobile.pooria").is_file(), template)
                manifest = json.loads((dest / "pooria-mobile.json").read_text())
                self.assertEqual(manifest["template"], template)
                self.assertTrue(manifest["applicationId"].startswith("com.pooria."))
                pooria_json = json.loads((dest / "pooria.json").read_text())
                self.assertEqual(pooria_json["main"], "src/main.pooria")
                # Android template token-substituted, host sources present.
                gradle = (dest / "android" / "app" / "build.gradle.kts").read_text()
                self.assertNotIn("__APPLICATION_ID__", gradle)
                self.assertIn(manifest["applicationId"], gradle)
                self.assertIn("arm64-v8a", gradle)
                manifest_xml = (dest / "android" / "app" / "src" / "main" / "AndroidManifest.xml").read_text()
                self.assertNotIn("__APP_NAME__", manifest_xml)
                ET.fromstring(manifest_xml)  # must be well-formed XML
                for kt in ("MainActivity.kt", "PooriaRuntime.kt", "UiRenderer.kt", "Effects.kt"):
                    self.assertTrue(
                        (dest / "android" / "app" / "src" / "main" / "java" / "com" / "pooria" / "mobile" / kt).is_file(),
                        kt,
                    )
                for c in ("jni_bridge.c", "por_mobile.c", "mobile_http_stub.c", "CMakeLists.txt"):
                    self.assertTrue((dest / "android" / "app" / "src" / "main" / "cpp" / c).is_file(), c)

    def test_new_refuses_existing_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "x"
            new_project(dest, template="blank")
            with self.assertRaises(Exception):
                new_project(dest, template="blank")
            new_project(dest, template="blank", force=True)

    def test_unknown_template_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(Exception):
                new_project(Path(tmp) / "x", template="nope")

    def test_no_secrets_committed_in_template(self):
        template = REPO / "src/pooria_mobile/resources/android"
        forbidden = [".keystore", ".jks", "keystore.properties", "local.properties"]
        for path in template.rglob("*"):
            if path.is_file():
                for bad in forbidden:
                    self.assertNotEqual(path.name, bad, f"secret file in template: {path}")
        gitignore = (template / ".." / ".." / ".." / ".." / ".." / ".gitignore")
        # root .gitignore must exclude signing material
        root_ignore = (REPO / ".gitignore").read_text()
        for pattern in ("*.keystore", "*.jks", "keystore.properties", "local.properties"):
            self.assertIn(pattern, root_ignore)


class CliSurfaceTests(unittest.TestCase):
    def test_help_and_version(self):
        self.assertEqual(cli_main(["--version"]), 0)
        self.assertEqual(cli_main(["version"]), 0)
        self.assertEqual(cli_main([]), 2)  # prints help, usage error

    def test_doctor_runs_and_reports(self):
        # Exit code depends on the host toolchain; the report must be sane.
        self.assertIn(cli_main(["doctor"]), (0, 1))

    def test_new_via_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "cliapp"
            code = cli_main(["new", str(dest), "--template", "calculator"])
            self.assertEqual(code, 0)
            self.assertTrue((dest / "src" / "main.pooria").is_file())


if __name__ == "__main__":
    unittest.main()
