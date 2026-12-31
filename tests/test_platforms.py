"""Platform-support tests (no Android SDK, Xcode or `por` required).

Covers the honesty surface of the platform matrix (docs/PLATFORMS.md):
the pinned upstream commit cannot drift between the CLI, the fetch
script and the Android CMake template; `doctor` reports iOS as
unsupported on every host; `build --ios` fails with an explanation
instead of pretending to build; conflicting build flags are rejected;
the desktop simulator's secure-store/SQLite effects behave as
documented; and `run --device` checks for adb/a device *before* it
starts an expensive Gradle build.
"""

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pooria_mobile
from pooria_mobile import build_android as build_android_mod
from pooria_mobile.build_android import BuildError, first_authorized_device, run_on_device
from pooria_mobile.cli import main as cli_main
from pooria_mobile.doctor import WARN, run_checks
from pooria_mobile.hostrun import DesktopHost, parse_script_line
from pooria_mobile.scaffold import new_project

REPO = Path(__file__).resolve().parents[1]


class PinConsistencyTests(unittest.TestCase):
    """One pin, three places: CLI constant, fetch script, CMake message.

    Regression guard for the .pooria breakage: the templates were renamed
    to the `.pooria` extension while the pinned compiler still only
    understood `.por` imports, so nothing compiled. Keeping every copy
    of the pin in sync is what prevents a half-applied bump.
    """

    def test_pin_matches_fetch_script_and_cmake(self):
        pin = pooria_mobile.POORIA_LANGUAGE_COMMIT
        self.assertRegex(pin, r"^[0-9a-f]{40}$")
        fetch_script = (REPO / "scripts" / "fetch-pooria.py").read_text()
        match = re.search(r'COMMIT = "([0-9a-f]{40})"', fetch_script)
        self.assertIsNotNone(match, "fetch script COMMIT not found")
        self.assertEqual(match.group(1), pin)
        cmake = (
            REPO
            / "src/pooria_mobile/resources/android/app/src/main/cpp/CMakeLists.txt"
        ).read_text()
        self.assertIn(pin, cmake)


class DoctorPlatformTests(unittest.TestCase):
    def test_ios_check_never_claims_support(self):
        checks = {c["name"]: c for c in run_checks(None)}
        self.assertIn("ios toolchain", checks)
        ios = checks["ios toolchain"]
        # iOS is a documented future milestone (docs/IOS.md): doctor must
        # warn on every host OS, never pass.
        self.assertEqual(ios["status"], WARN)
        self.assertIn("docs/IOS.md", ios["detail"] + ios["hint"])

    def test_target_abi_check_exists(self):
        names = {c["name"] for c in run_checks(None)}
        self.assertIn("target abi", names)


class CliBuildValidationTests(unittest.TestCase):
    def run_build(self, argv):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = cli_main(argv)
        return code, stderr.getvalue()

    def test_build_ios_is_an_honest_failure(self):
        code, stderr = self.run_build(["build", "--ios"])
        self.assertEqual(code, 2)
        self.assertIn("iOS builds are not supported", stderr)
        self.assertIn("docs/IOS.md", stderr)

    def test_release_and_debug_conflict(self):
        code, stderr = self.run_build(["build", "--release", "--debug"])
        self.assertEqual(code, 2)
        self.assertIn("--release and --debug cannot be combined", stderr)

    def test_apk_and_aab_conflict(self):
        code, stderr = self.run_build(["build", "--apk", "--aab"])
        self.assertEqual(code, 2)
        self.assertIn("--apk and --aab cannot be combined", stderr)


class SimulatorEffectUnitTests(unittest.TestCase):
    """DesktopHost effect implementations, without needing a `por` binary."""

    def make_host(self, tmp: str) -> DesktopHost:
        host = DesktopHost.__new__(DesktopHost)
        host.home = Path(tmp)
        host.mobile_dir = Path(tmp) / ".pooria-mobile"
        host.mobile_dir.mkdir(parents=True)
        return host

    def test_secure_store_round_trip_is_flagged_simulated(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = self.make_host(tmp)
            self.assertTrue(
                host.execute_effect(
                    {"id": "s", "kind": "secure.set", "params": {"key": "k", "value": "v1"}}
                )["ok"]
            )
            got = host.execute_effect(
                {"id": "g", "kind": "secure.get", "params": {"key": "k"}}
            )
            self.assertEqual(got["value"], "v1")
            self.assertTrue(got["found"])
            self.assertTrue(got["simulated"], "desktop secure store must stay flagged")
            missing = host.execute_effect(
                {"id": "g", "kind": "secure.get", "params": {"key": "absent"}}
            )
            self.assertFalse(missing["found"])
            self.assertEqual(missing["value"], "")

    def test_sqlite_exec_then_query_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = self.make_host(tmp)
            host.execute_effect(
                {"kind": "sqlite.exec", "params": {"sql": "CREATE TABLE t(x TEXT)"}}
            )
            host.execute_effect(
                {"kind": "sqlite.exec", "params": {"sql": "INSERT INTO t VALUES ('a')"}}
            )
            result = host.execute_effect(
                {"kind": "sqlite.query", "params": {"sql": "SELECT x FROM t"}}
            )
            self.assertEqual(result["rows"], [{"x": "a"}])

    def test_unknown_effect_is_an_error_not_a_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = self.make_host(tmp)
            result = host.execute_effect({"kind": "teleport.now", "params": {}})
            self.assertIn("unsupported effect kind", result["error"])

    def test_permission_request_is_marked_simulated(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = self.make_host(tmp)
            result = host.execute_effect(
                {
                    "kind": "permission.request",
                    "params": {"permissions": ["android.permission.CAMERA"]},
                }
            )
            self.assertTrue(result["simulated"])
            self.assertEqual(
                result["permissions"], {"android.permission.CAMERA": True}
            )

    def test_parse_script_line_events(self):
        inputs = {"title": "hi"}
        longtap = parse_script_line("longtap save", inputs)
        self.assertEqual(longtap["type"], "tap")
        self.assertEqual(longtap["id"], "save")
        self.assertTrue(longtap["payload"]["long_press"])
        self.assertEqual(longtap["payload"]["inputs"], {"title": "hi"})
        back = parse_script_line("back", inputs)
        self.assertEqual(back["type"], "back")
        self.assertIsNone(parse_script_line("# comment", inputs))


class RunOnDeviceFailFastTests(unittest.TestCase):
    def test_missing_adb_fails_before_any_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "app"
            new_project(project, template="blank")
            with mock.patch.object(build_android_mod, "find_adb", return_value=None), \
                mock.patch.object(
                    build_android_mod,
                    "build_android",
                    side_effect=AssertionError("build must not start without adb"),
                ):
                with self.assertRaises(BuildError) as ctx:
                    run_on_device(project)
            self.assertIn("adb not found", str(ctx.exception))

    def test_first_authorized_device_parsing(self):
        class Proc:
            stdout = "List of devices attached\nemulator-5554\tdevice\n\n"

        with mock.patch.object(build_android_mod.subprocess, "run", return_value=Proc()):
            self.assertEqual(
                first_authorized_device(Path("adb")), "emulator-5554"
            )

    def test_no_authorized_device(self):
        class Proc:
            stdout = "List of devices attached\n00a1b2\tunauthorized\n\n"

        with mock.patch.object(build_android_mod.subprocess, "run", return_value=Proc()):
            with self.assertRaises(BuildError):
                first_authorized_device(Path("adb"))


if __name__ == "__main__":
    unittest.main()
