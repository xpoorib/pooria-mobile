"""Native embed test: build the desktop runner from the exact C sources the
Android build uses (por_mobile.c + mobile_http_stub.c + pinned VM core) and
run a real app .pbc through it. This is the host-side proof that the Android
libpooria.so code path executes POORIA Mobile programs.

Skipped unless the pinned pooria-language sources and a C compiler exist.
CI's host-e2e job always provides both.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pooria_mobile.pooria_env import ensure_por, find_pooria_sources
from pooria_mobile.scaffold import new_project

REPO = Path(__file__).resolve().parents[1]
CPP = REPO / "src/pooria_mobile/resources/android/app/src/main/cpp"

CORE_SOURCES = [
    "common.c", "bc.c", "format.c", "verify.c", "value.c", "gc.c", "vm.c",
    "natives.c", "net.c", "binio.c", "json.c", "fs.c",
]


def _cc() -> str | None:
    return shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")


@unittest.skipUnless(_cc(), "no C compiler")
class EmbedRunnerTests(unittest.TestCase):
    def test_runner_executes_calculator_pbc(self):
        sources = find_pooria_sources(REPO)
        por = None
        try:
            por = ensure_por(REPO, fetch=False)
        except Exception:
            por = None
        if sources is None or por is None:
            self.skipTest("pinned pooria sources / por not available")

        tmp = Path(tempfile.mkdtemp(prefix="pooria-embed-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        project = tmp / "app"
        new_project(project, template="calculator")

        runner = tmp / "por_runner"
        cmd = [
            _cc(), "-std=c11", "-O2",
            f"-I{sources / 'src'}", f"-I{CPP}",
            "-o", str(runner),
            str(REPO / "runtime/native/por_runner.c"),
            str(CPP / "por_mobile.c"),
            str(CPP / "mobile_http_stub.c"),
        ] + [str(sources / "src" / name) for name in CORE_SOURCES] + ["-lm"]
        build = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        self.assertEqual(build.returncode, 0, build.stdout + build.stderr)

        # Compile the app with the stock compiler, then run events through
        # the embed runner exactly like the Android host does.
        pbc = tmp / "app.pbc"
        compiled = subprocess.run(
            [str(por), "build", str(project / "src/main.pooria"), "-o", str(pbc)],
            cwd=str(project),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)

        home = tmp / "home"
        mobile = home / ".pooria-mobile"
        mobile.mkdir(parents=True)
        state: dict = {}
        env = dict(os.environ, POORIA_MOBILE_HOME=str(home))

        def run_event(event: dict) -> dict:
            (mobile / "event.json").write_text(json.dumps(event))
            (mobile / "state.json").write_text(json.dumps(state))
            result_path = mobile / "result.json"
            if result_path.exists():
                result_path.unlink()
            proc = subprocess.run(
                [str(runner), str(pbc)],
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            result = json.loads(result_path.read_text())
            state.update(result["state"])
            return result

        run_event({"type": "boot", "screen": "calc", "payload": {"inputs": {}}, "services": {}})
        for button in ("d7", "add", "d8"):
            run_event({"type": "tap", "id": button, "payload": {"inputs": {}}, "services": {}})
        result = run_event(
            {"type": "tap", "id": "equals", "payload": {"inputs": {}}, "services": {}}
        )
        display = result["ui"]["body"]["child"]["children"][0]["text"]
        self.assertEqual(display, "15")  # 7 + 8, computed by libpooria's code path


class SyncTests(unittest.TestCase):
    """Root-level copies must not drift from the canonical package resources."""

    def test_mobile_por_synced(self):
        canonical = (REPO / "src/pooria_mobile/resources/lib/Mobile.pooria").read_text()
        root_copy = (REPO / "runtime/lib/Mobile.pooria").read_text()
        self.assertEqual(canonical, root_copy)

    def test_examples_synced(self):
        for name in ("calculator", "notes", "weather", "camera", "vault"):
            canonical = (
                REPO / f"src/pooria_mobile/resources/templates/{name}/main.pooria"
            ).read_text()
            example = (REPO / f"examples/{name}/main.pooria").read_text()
            self.assertEqual(canonical, example, name)


if __name__ == "__main__":
    unittest.main()
