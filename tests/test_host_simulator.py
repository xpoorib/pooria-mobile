"""End-to-end desktop-simulator tests driving the real `por` compiler.

These run the exact app logic the Android host will run (same .pbc, same
event/state/result file protocol). Skipped when no `por` binary is available
(CI's host-e2e job builds one from the pinned pooria-language checkout).
"""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from pooria_mobile.hostrun import DesktopHost
from pooria_mobile.pooria_env import ensure_por
from pooria_mobile.scaffold import new_project

REPO = Path(__file__).resolve().parents[1]


def _por() -> Path | None:
    try:
        return ensure_por(REPO, fetch=False)
    except Exception:
        return None


POR = _por()


def ui_texts(ui) -> list[str]:
    out: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("kind") == "text":
                out.append(str(node.get("text", "")))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(ui)
    return out


def button_ids(ui) -> list[str]:
    out: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("kind") == "button":
                out.append(str(node.get("id", "")))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(ui)
    return out


@unittest.skipUnless(POR is not None, "por binary not available (set POR_BIN or fetch sources)")
class SimulatorTests(unittest.TestCase):
    def make_host(self, template: str) -> DesktopHost:
        tmp = tempfile.mkdtemp(prefix=f"pooria-{template}-")
        self.addCleanup(shutil.rmtree, tmp, True)
        project = Path(tmp) / "app"
        new_project(project, template=template)
        host = DesktopHost(project, por=POR)
        host.compile()
        return host

    def tap(self, host: DesktopHost, button_id: str, inputs=None) -> dict:
        return host.run_event(
            {
                "type": "tap",
                "id": button_id,
                "screen": host.state.get("screen", "home") if isinstance(host.state, dict) else "home",
                "payload": {"inputs": inputs or {}},
            }
        )

    def test_blank_counter(self):
        host = self.make_host("blank")
        result = host.run_event({"type": "boot", "screen": "home"})
        self.assertTrue(any("Count: 0" in t for t in ui_texts(result["ui"])))
        result = self.tap(host, "increment")
        self.assertTrue(any("Count: 1" in t for t in ui_texts(result["ui"])))
        result = self.tap(host, "increment")
        self.assertTrue(any("Count: 2" in t for t in ui_texts(result["ui"])))
        result = self.tap(host, "reset")
        self.assertTrue(any("Count: 0" in t for t in ui_texts(result["ui"])))

    def test_calculator_arithmetic(self):
        host = self.make_host("calculator")
        host.run_event({"type": "boot", "screen": "calc"})

        def display(result):
            texts = ui_texts(result["ui"])
            return texts[1] if len(texts) > 1 else texts[0]

        self.tap(host, "d1")
        self.tap(host, "d2")
        self.tap(host, "add")
        self.tap(host, "d3")
        result = self.tap(host, "d4")
        result = self.tap(host, "equals")
        self.assertEqual(display(result), "46")  # 12 + 34

        self.tap(host, "clear")
        self.tap(host, "d1")
        self.tap(host, "dot")
        self.tap(host, "d5")
        self.tap(host, "mul")
        self.tap(host, "d2")
        result = self.tap(host, "equals")
        self.assertEqual(display(result), "3")  # 1.5 * 2

        self.tap(host, "clear")
        self.tap(host, "d9")
        self.tap(host, "div")
        self.tap(host, "d3")
        result = self.tap(host, "equals")
        self.assertEqual(display(result), "3")  # 9 / 3

    def test_notes_crud_and_storage(self):
        host = self.make_host("notes")
        result = host.run_event({"type": "boot", "screen": "list"})
        self.assertIn("new", button_ids(result["ui"]))
        self.tap(host, "new")
        result = self.tap(host, "save", inputs={"title": "Shopping", "body": "milk and eggs"})
        self.assertTrue(any("Shopping" in t for t in result_texts(result)))
        ids = [i for i in button_ids(result["ui"]) if i.startswith("open:")]
        self.assertTrue(ids)
        result = self.tap(host, ids[0])
        result = self.tap(host, "save", inputs={"title": "Shopping done", "body": "milk"})
        self.assertTrue(any("Shopping done" in t for t in result_texts(result)))
        # File storage persisted under the project (desktop) home.
        stored = host.home / "storage" / "notes.json"
        self.assertTrue(stored.is_file())
        self.assertIn("Shopping done", stored.read_text())

    def test_weather_http_effect_and_offline_branch(self):
        host = self.make_host("weather")
        result = host.run_event({"type": "boot", "screen": "weather"})
        result = self.tap(host, "refresh")
        # Two-phase: refresh emits the http effect; the simulator executes it
        # (real urllib) and feeds the result back automatically. Either a
        # parsed temperature or an explicit unavailable message is correct,
        # but the screen must stay the weather screen with a refresh button.
        self.assertIn("refresh", button_ids(result["ui"]))
        texts = result_texts(result)
        self.assertTrue(
            any(" C" in t or "unavailable" in t or "Tap Refresh" in t for t in texts),
            texts,
        )

    def test_camera_demo_effect_chain(self):
        host = self.make_host("camera")
        host.run_event({"type": "boot", "screen": "device"})
        # capture: simulator returns a simulated result; UI shows the line.
        result = self.tap(host, "capture")
        self.assertTrue(any("Photo:" in t for t in result_texts(result)))
        # locate: permission effect -> location effect chain (simulated).
        result = self.tap(host, "locate")
        self.assertTrue(any("Location:" in t for t in result_texts(result)))
        result = self.tap(host, "sensor")
        self.assertTrue(any("Accelerometer" in t for t in result_texts(result)))

    def test_vault_secure_sqlite_longpress_and_back(self):
        host = self.make_host("vault")
        result = host.run_event({"type": "boot", "screen": "vault"})
        for button in ("save_secret", "load_secret", "add_item", "help"):
            self.assertIn(button, button_ids(result["ui"]))
        self.assertIn("divider", ui_kinds(result["ui"]))
        # SQLite: create (round 1) -> insert + query (round 2), quote escaped.
        result = self.tap(host, "add_item", inputs={"item": "O'Brien tools"})
        texts = result_texts(result)
        self.assertTrue(any("Item added." in t for t in texts), texts)
        self.assertTrue(any("O'Brien tools" in t for t in texts), texts)
        self.assertTrue((host.mobile_dir / "app.db").is_file())
        # Secure storage round-trip; the secret itself is never rendered.
        result = self.tap(host, "save_secret", inputs={"secret": "s3cr3t"})
        self.assertTrue(
            any("Secret saved securely." in t for t in result_texts(result))
        )
        result = self.tap(host, "load_secret")
        texts = result_texts(result)
        self.assertTrue(any("Secret found (length 6)" in t for t in texts), texts)
        self.assertFalse(any("s3cr3t" in t for t in texts), texts)
        # Long-press vs tap, and the hardware/system back event.
        result = host.run_event(
            {
                "type": "tap",
                "id": "help",
                "payload": {"inputs": {}, "long_press": True},
            }
        )
        self.assertTrue(
            any("Long-press detected" in t for t in result_texts(result))
        )
        result = self.tap(host, "help")
        self.assertTrue(any("That was a tap" in t for t in result_texts(result)))
        result = host.run_event({"type": "back", "payload": {"inputs": {}}})
        self.assertTrue(
            any("Back pressed" in t for t in result_texts(result))
        )

    def test_event_screen_is_echoed_to_later_events(self):
        # Parity with Android's PooriaRuntime.currentScreen: after a run
        # reports screen "calc", the next event the host sends carries it
        # even when the caller did not set one explicitly.
        host = self.make_host("calculator")
        host.run_event({"type": "boot", "screen": "calc"})
        host.run_event({"type": "tap", "id": "d1", "payload": {"inputs": {}}})
        import json as _json

        event = _json.loads((host.mobile_dir / "event.json").read_text())
        self.assertEqual(event["screen"], "calc")

    def test_shim_helpers_divider_media_stop_sqlite_exec(self):
        tmp = tempfile.mkdtemp(prefix="pooria-helpers-")
        self.addCleanup(shutil.rmtree, tmp, True)
        project = Path(tmp) / "app"
        new_project(project, template="blank")
        (project / "src" / "main.pooria").write_text(
            'use "../lib/Mobile".\n'
            'let st as Map[Any, Any] be Mobile.state().\n'
            'if Mobile.event_type() == "effects_result" then\n'
            '  if Mobile.service_error("ms") == "" and Mobile.service_error("dbx") == "" then\n'
            '    set st["msg"] to "helpers ok".\n'
            "  else\n"
            '    set st["msg"] to "helpers failed".\n'
            "  end\n"
            '  Mobile.show(Mobile.screen("helpers", "Helpers", Mobile.column([Mobile.text(Mobile.state_text(st, "msg", "")), Mobile.divider()])), st).\n'
            "else\n"
            '  Mobile.respond(Mobile.screen("helpers", "Helpers", Mobile.column([Mobile.text("working"), Mobile.divider()])), st, [Mobile.fx_media_stop("ms"), Mobile.fx_sqlite_exec("dbx", "CREATE TABLE IF NOT EXISTS t(x TEXT)")]).\n'
            "end\n"
        )
        host = DesktopHost(project, por=POR)
        host.compile()
        result = host.run_event({"type": "boot", "screen": "helpers"})
        self.assertIn("divider", ui_kinds(result["ui"]))
        self.assertTrue(
            any("helpers ok" in t for t in result_texts(result)),
            result_texts(result),
        )

    def test_missing_respond_is_an_error(self):
        # A program that never calls Mobile.respond must surface as an error,
        # not a silent hang: write a broken main and expect SimulatorError.
        from pooria_mobile.hostrun import SimulatorError

        tmp = tempfile.mkdtemp(prefix="pooria-broken-")
        self.addCleanup(shutil.rmtree, tmp, True)
        project = Path(tmp) / "app"
        new_project(project, template="blank")
        (project / "src" / "main.pooria").write_text('print("hello").\n')
        host = DesktopHost(project, por=POR)
        host.compile()
        with self.assertRaises(SimulatorError):
            host.run_event({"type": "boot", "screen": "home"})


def result_texts(result: dict) -> list[str]:
    return ui_texts(result.get("ui") or {})


def ui_kinds(ui) -> list[str]:
    out: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("kind"):
                out.append(str(node["kind"]))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(ui)
    return out


if __name__ == "__main__":
    unittest.main()
