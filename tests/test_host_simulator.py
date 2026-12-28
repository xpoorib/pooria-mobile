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


if __name__ == "__main__":
    unittest.main()
