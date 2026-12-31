"""Desktop simulator for POORIA Mobile apps (`pooria-mobile run`).

Runs the app's verified bytecode with the desktop `por` binary, speaking
exactly the file protocol the Android host uses (event.json / state.json /
result.json under $POORIA_MOBILE_HOME/.pooria-mobile, storage/ for files).
Device effects are simulated locally and are clearly marked "simulated":
HTTP and SQLite are real (urllib / sqlite3), camera/location/sensors/mic/
notifications/media/permissions return canned values, and secure storage is
a plaintext file flagged as insecure (desktop only).

This simulator exists so POORIA logic can be developed and tested without
an Android device; it is not a substitute for on-device testing.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .pooria_env import PooriaEnvError, compile_pbc, ensure_por

MAX_EFFECT_ROUNDS = 3
HTTP_MAX_BYTES = 2 * 1024 * 1024


class SimulatorError(Exception):
    pass


class DesktopHost:
    def __init__(self, project_dir: Path, por: Path | None = None):
        self.project = Path(project_dir).resolve()
        self.pooria = por or ensure_por(self.project)
        self.home = self.project
        self.mobile_dir = self.home / ".pooria-mobile"
        self.mobile_dir.mkdir(parents=True, exist_ok=True)
        self.state: dict = {}
        # Screen of the last rendered UI, echoed into later events exactly
        # like PooriaRuntime.currentScreen on Android does.
        self.screen = "home"
        self.pbc = self.project / "build" / "app.pbc"
        main = self.project / "src" / "main.pooria"
        if not main.is_file():
            # fall back to pooria-mobile.json "main"
            from .scaffold import load_mobile_manifest

            main = self.project / load_mobile_manifest(self.project)["main"]
        self.main = main

    # -- plumbing ---------------------------------------------------------

    def compile(self) -> Path:
        compile_pbc(self.pooria, self.main, self.pbc, self.project)
        return self.pbc

    def _device(self) -> dict:
        return {
            "platform": "desktop-simulator",
            "sdk": 0,
            "abi": subprocess.run(
                ["uname", "-m"], capture_output=True, text=True
            ).stdout.strip()
            if os.name == "posix"
            else "",
            "width_dp": 800,
            "height_dp": 600,
            "pooria_vm": "desktop-por",
        }

    def _run_pbc(self, event: dict) -> dict:
        (self.mobile_dir / "event.json").write_text(json.dumps(event), encoding="utf-8")
        (self.mobile_dir / "state.json").write_text(
            json.dumps(self.state), encoding="utf-8"
        )
        result_path = self.mobile_dir / "result.json"
        if result_path.exists():
            result_path.unlink()
        env = dict(os.environ, POORIA_MOBILE_HOME=str(self.home))
        try:
            proc = subprocess.run(
                [str(self.pooria), "run", str(self.pbc)],
                cwd=str(self.project),
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired as exc:
            raise SimulatorError("POORIA program timed out after 30s (infinite loop?)") from exc
        if proc.stdout.strip():
            print(proc.stdout, end="" if proc.stdout.endswith("\n") else "\n")
        if proc.returncode != 0:
            raise SimulatorError(
                f"POORIA run failed (exit {proc.returncode}):\n{proc.stderr.strip()}"
            )
        if not result_path.is_file():
            raise SimulatorError(
                "POORIA program produced no result.json - did it call "
                "Mobile.show(...) / Mobile.respond(...)?"
            )
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if isinstance(result.get("state"), dict):
            self.state = result["state"]
        ui = result.get("ui")
        if isinstance(ui, dict) and ui.get("screen"):
            self.screen = str(ui["screen"])
        return result

    # -- effect simulation --------------------------------------------------

    def execute_effect(self, fx: dict) -> dict:
        kind = fx.get("kind", "")
        params = fx.get("params") or {}
        try:
            if kind == "http.request":
                return self._fx_http(params)
            if kind == "camera.capture":
                return {
                    "ok": True,
                    "simulated": True,
                    "path": "",
                    "width": 0,
                    "height": 0,
                    "note": "desktop simulator: no camera; run on Android for a real photo",
                }
            if kind == "location.current":
                return {
                    "ok": True,
                    "simulated": True,
                    "latitude": float(os.environ.get("POORIA_SIM_LAT", "59.4372")),
                    "longitude": float(os.environ.get("POORIA_SIM_LON", "24.7536")),
                    "accuracy": 25.0,
                    "provider": "simulator",
                }
            if kind == "sensor.read":
                sensor = params.get("sensor", "accelerometer")
                values = [0.0, 9.81, 0.0] if sensor == "accelerometer" else [0.0, 0.0, 0.0]
                return {"ok": True, "simulated": True, "sensor": sensor, "values": values}
            if kind == "mic.record":
                seconds = int(params.get("seconds", 3))
                return {
                    "ok": True,
                    "simulated": True,
                    "path": "",
                    "duration_ms": seconds * 1000,
                    "note": "desktop simulator: no microphone capture",
                }
            if kind == "notify.show":
                print(
                    f"[simulated notification] {params.get('title', '')}: "
                    f"{params.get('body', '')}"
                )
                return {"ok": True, "simulated": True}
            if kind == "secure.get":
                store = self._secure_store()
                key = params.get("key", "")
                return {
                    "ok": True,
                    "found": key in store,
                    "value": store.get(key, ""),
                    "simulated": True,
                }
            if kind == "secure.set":
                store = self._secure_store()
                store[params.get("key", "")] = params.get("value", "")
                self._save_secure_store(store)
                return {"ok": True, "simulated": True}
            if kind == "sqlite.query":
                return self._fx_sqlite(params.get("sql", ""), query=True)
            if kind == "sqlite.exec":
                self._fx_sqlite(params.get("sql", ""), query=False)
                return {"ok": True, "simulated": False}
            if kind == "media.play":
                print(f"[simulated media.play] {params.get('src', '')}")
                return {"ok": True, "simulated": True}
            if kind == "media.stop":
                return {"ok": True, "simulated": True}
            if kind == "background.schedule":
                print(
                    f"[simulated background.schedule] delay={params.get('delay_seconds', 0)}s "
                    "(on Android this uses JobScheduler)"
                )
                return {"ok": True, "simulated": True}
            if kind == "permission.request":
                perms = params.get("permissions") or []
                return {
                    "ok": True,
                    "simulated": True,
                    "granted": True,
                    "permissions": {p: True for p in perms},
                }
            return {"error": f"unsupported effect kind in simulator: {kind}"}
        except Exception as exc:  # simulator errors become service errors
            return {"error": f"{kind} failed in simulator: {exc}"}

    def _fx_http(self, params: dict) -> dict:
        url = params.get("url", "")
        method = str(params.get("method", "GET")).upper()
        body = str(params.get("body", "")).encode("utf-8") if params.get("body") else None
        headers = {"User-Agent": "POORIA-Mobile/0.1 (desktop simulator)"}
        raw_headers = params.get("headers") or {}
        if isinstance(raw_headers, dict):
            headers.update({str(k): str(v) for k, v in raw_headers.items()})
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read(HTTP_MAX_BYTES + 1)
                if len(data) > HTTP_MAX_BYTES:
                    return {"error": "http.request: response too large"}
                return {
                    "status": resp.status,
                    "body": data.decode("utf-8", errors="replace"),
                    "headers": dict(resp.headers.items()),
                }
        except urllib.error.HTTPError as exc:
            data = exc.read(HTTP_MAX_BYTES)
            return {
                "status": exc.code,
                "body": data.decode("utf-8", errors="replace"),
                "headers": dict(exc.headers.items()) if exc.headers else {},
            }
        except Exception as exc:
            return {"error": f"http.request failed: {exc}"}

    def _secure_path(self) -> Path:
        return self.mobile_dir / "secure-sim.json"

    def _secure_store(self) -> dict:
        path = self._secure_path()
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}
        return {}

    def _save_secure_store(self, store: dict) -> None:
        # WARNING: plaintext desktop simulation only. Android uses the
        # Android Keystore (AES-GCM); never ship this file format.
        self.mobile_dir.mkdir(parents=True, exist_ok=True)
        self._secure_path().write_text(json.dumps(store), encoding="utf-8")

    def _fx_sqlite(self, sql: str, query: bool) -> dict:
        db_path = self.mobile_dir / "app.db"
        con = sqlite3.connect(str(db_path))
        try:
            cur = con.execute(sql)
            if query:
                cols = [d[0] for d in cur.description] if cur.description else []
                rows = [dict(zip(cols, row)) for row in cur.fetchall()]
                return {"ok": True, "rows": rows, "simulated": False}
            con.commit()
            return {"ok": True}
        finally:
            con.close()

    # -- event pipeline -------------------------------------------------------

    def run_event(self, event: dict) -> dict:
        event = dict(event)
        event.setdefault("device", self._device())
        event.setdefault("payload", {})
        event.setdefault("services", {})
        event.setdefault("screen", self.screen)
        result = self._run_pbc(event)
        rounds = 0
        while rounds < MAX_EFFECT_ROUNDS:
            effects = result.get("effects") or []
            if not effects:
                break
            services: dict[str, dict] = {}
            for fx in effects:
                if not isinstance(fx, dict):
                    continue
                fx_id = fx.get("id", "")
                if not fx_id:
                    continue
                services[str(fx_id)] = self.execute_effect(fx)
            if not services:
                break
            next_event = {
                "type": "effects_result",
                "screen": (result.get("ui") or {}).get("screen", event.get("screen", "home")),
                "device": self._device(),
                "payload": {},
                "services": services,
            }
            result = self._run_pbc(next_event)
            rounds += 1
        return result

    # -- text rendering ---------------------------------------------------------

    def render_text(self, ui: dict) -> str:
        lines: list[str] = []
        title = ui.get("title")
        if title:
            lines.append(f"== {title} ==")
        body = ui.get("body") or ui
        self._render_node(body, 0, lines)
        return "\n".join(lines)

    def _render_node(self, node, indent: int, lines: list[str]) -> None:
        pad = "  " * indent
        if not isinstance(node, dict):
            lines.append(f"{pad}{node}")
            return
        kind = node.get("kind", "")
        if kind in ("column", "row"):
            for child in node.get("children") or []:
                self._render_node(child, indent, lines)
        elif kind in ("scroll", "card"):
            self._render_node(node.get("child") or {}, indent, lines)
        elif kind == "text":
            lines.append(f"{pad}{node.get('text', '')}")
        elif kind == "button":
            lines.append(f"{pad}[button:{node.get('id', '')}] {node.get('label', '')}")
        elif kind == "input":
            lines.append(
                f"{pad}[input:{node.get('id', '')}] {node.get('label', '')} = "
                f"{node.get('value', '')!r}"
            )
        elif kind == "checkbox":
            mark = "x" if node.get("checked") else " "
            lines.append(f"{pad}[checkbox:{node.get('id', '')}][{mark}] {node.get('label', '')}")
        elif kind == "image":
            lines.append(f"{pad}[image] {node.get('src', '')}")
        elif kind == "spacer":
            lines.append("")
        elif kind == "progress":
            lines.append(f"{pad}[progress] {node.get('value', 0)}%")
        elif kind == "divider":
            lines.append(f"{pad}---")
        else:
            lines.append(f"{pad}[{kind or '?'}] {json.dumps(node, ensure_ascii=False)}")


def parse_script_line(line: str, inputs: dict[str, str]) -> dict | None:
    """Parse one simulator script/interactive command line into an event."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    parts = line.split()
    cmd = parts[0].lower()
    if cmd in ("quit", "exit", "q"):
        return {"type": "__quit__"}
    if cmd == "boot":
        return {"type": "boot", "screen": "home", "payload": {"inputs": dict(inputs)}}
    if cmd == "tap" and len(parts) >= 2:
        return {
            "type": "tap",
            "id": parts[1],
            "payload": {"inputs": dict(inputs), "long_press": False},
        }
    if cmd == "longtap" and len(parts) >= 2:
        return {
            "type": "tap",
            "id": parts[1],
            "payload": {"inputs": dict(inputs), "long_press": True},
        }
    if cmd == "back":
        return {"type": "back", "payload": {"inputs": dict(inputs)}}
    if cmd == "set" and len(parts) >= 2:
        inputs[parts[1]] = " ".join(parts[2:])
        return {"type": "__set__"}
    raise SimulatorError(
        f"unknown command {line!r} (use: boot | tap <id> | longtap <id> | "
        "set <input> <value...> | back | quit)"
    )


def run_interactive(host: DesktopHost) -> int:
    print("POORIA Mobile desktop simulator")
    print("Commands: tap <button-id> | set <input-id> <value...> | boot | back | quit")
    print("Device effects are simulated (see docs/API.md).")
    inputs: dict[str, str] = {}
    result = host.run_event({"type": "boot", "screen": "home"})
    print(host.render_text(result.get("ui") or {}))
    while True:
        try:
            line = input("\n> ")
        except EOFError:
            print()
            return 0
        except KeyboardInterrupt:
            print()
            return 130
        try:
            event = parse_script_line(line, inputs)
        except SimulatorError as exc:
            print(f"error: {exc}", file=sys.stderr)
            continue
        if event is None:
            continue
        if event["type"] == "__quit__":
            return 0
        if event["type"] == "__set__":
            continue
        result = host.run_event(event)
        print(host.render_text(result.get("ui") or {}))


def run_script(host: DesktopHost, script_path: Path, as_json: bool) -> int:
    inputs: dict[str, str] = {}
    result = host.run_event({"type": "boot", "screen": "home"})
    if not as_json:
        print(host.render_text(result.get("ui") or {}))
    for raw in script_path.read_text(encoding="utf-8").splitlines():
        event = parse_script_line(raw, inputs)
        if event is None or event["type"] == "__set__":
            continue
        if event["type"] == "__quit__":
            break
        result = host.run_event(event)
        if not as_json:
            print(host.render_text(result.get("ui") or {}))
    if as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0
