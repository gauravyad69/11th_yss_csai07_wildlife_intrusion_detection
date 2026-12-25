#!/usr/bin/env python3
"""Local browser launcher for the Wildlife Alert app.

Run ``./start_launcher.sh`` (or ``.venv/bin/python launcher.py``) and open the
printed local URL.  The page starts/stops the existing ``wildlife_alert.py``
live modes and experiment presets without typing CLI flags manually.

This module uses only the Python standard library.  The app itself still runs
from this project's virtual environment with the same models, profiles,
dashboard, append-only logging, snapshot collision handling and safety rules.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import error as urlerror
from urllib import request as urlrequest
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
APP_SCRIPT = BASE_DIR / "wildlife_alert.py"
LAUNCHER_HTML = BASE_DIR / "launcher.html"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8090
MAX_POST_BYTES = 4096
MAX_OUTPUT_LINES = 200
MAX_TRIAL_CONDITION = 120


def _iso_now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def find_app_python(base_dir: Path = BASE_DIR) -> str:
    """Prefer the project's virtualenv interpreter for the actual app."""
    candidate = base_dir / ".venv" / "bin" / "python"
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return sys.executable


# Each card in launcher.html starts one of the existing live demo profiles.
# ``args`` are passed directly to wildlife_alert.py (list form, no shell).
LIVE_MODES = [
    {
        "id": "monkey_phone",
        "title": "Monkey Watch",
        "subtitle": "Phone camera · USB or wireless ADB",
        "description": "Default live demo. Alerts on Monkey only; Human is shown ignored.",
        "badge": "Default",
        "args": ("--source", "phone", "--profile", "monkey"),
    },
    {
        "id": "animals_phone",
        "title": "Animal Watch",
        "subtitle": "Phone camera · selected COCO animals",
        "description": "Ten secondary animals; person is ignored and never alerts.",
        "args": ("--source", "phone", "--profile", "animals"),
    },
    {
        "id": "combined_phone",
        "title": "Monkey + Animals",
        "subtitle": "Phone camera · both models",
        "description": "Runs both models and merges alerts; Human/person stay ignored.",
        "args": ("--source", "phone", "--profile", "combined"),
    },
    {
        "id": "hotspot_monkey",
        "title": "Wireless hotspot",
        "subtitle": "Phone camera over its Wi-Fi hotspot",
        "description": "Auto-detects the hotspot gateway on ADB port 5555; starts in Monkey Watch.",
        "args": ("--source", "phone", "--profile", "monkey", "--hotspot"),
    },
    {
        "id": "webcam_monkey",
        "title": "Laptop webcam",
        "subtitle": "Built-in camera · Monkey Watch",
        "description": "Useful without a phone; switch profiles in the dashboard once running.",
        "args": ("--source", "webcam", "--profile", "monkey"),
    },
    {
        "id": "image_test",
        "title": "Still-image test",
        "subtitle": "No camera needed · test_monkey1.jpg",
        "description": "Loops a test image to verify the pipeline and dashboard quickly.",
        "args": (
            "--source",
            "image",
            "--image",
            "test_monkey1.jpg",
            "--profile",
            "monkey",
        ),
    },
]

# Mirrors EXPERIMENT_PROFILES in wildlife_alert.py (a unit test enforces the
# keys stay in sync).  Experiments lock the profile to the chosen preset.
EXPERIMENT_CHOICES = [
    {
        "id": "exp_monkey_416",
        "label": "Exp: Monkey 416",
        "description": "Monkey Watch baseline: custom Monkey/Human model at 416 px",
        "condition": "Positive/negative tabletop trials + 416-vs-640 comparison (baseline)",
    },
    {
        "id": "exp_monkey_640",
        "label": "Exp: Monkey 640",
        "description": "Monkey Watch higher resolution: custom Monkey/Human model at 640 px",
        "condition": "416-vs-640 comparison (higher resolution, slower)",
    },
    {
        "id": "exp_monkey_320",
        "label": "Exp: Monkey 320",
        "description": "Monkey Watch fast variant: custom Monkey/Human model at 320 px",
        "condition": "Optional speed/accuracy reference (fastest monkey model)",
    },
    {
        "id": "exp_animals_640",
        "label": "Exp: Animals 640",
        "description": "COCO YOLOv8n restricted to selected animal classes at 640 px",
        "condition": "Secondary animal pilot + human/person suppression (person ignored)",
    },
    {
        "id": "exp_combined_416_640",
        "label": "Exp: Combined 416+640",
        "description": "Combined Monkey (416 px) + COCO animals (640 px) on every frame",
        "condition": "Combined multi-species and latency check (current combined config)",
    },
    {
        "id": "exp_combined_640_640",
        "label": "Exp: Combined 640+640",
        "description": "Combined Monkey (640 px) + COCO animals (640 px) on every frame",
        "condition": "Combined higher-resolution monkey comparison",
    },
]

DASHBOARD_PREFIXES = (
    ("Dashboard (this laptop): ", "Laptop"),
    ("Dashboard (phone on same Wi-Fi/hotspot): ", "Phone / LAN"),
    ("Dashboard on phone via ADB reverse: ", "Phone via ADB reverse"),
    ("Dashboard: ", "Dashboard"),
)


class LauncherValidationError(ValueError):
    """The start request was malformed or named an unknown mode/preset."""


class LauncherBusyError(RuntimeError):
    """A launched app process is already running."""


class LauncherProcessError(RuntimeError):
    """The app subprocess could not be spawned."""


def parse_dashboard_line(line: str) -> tuple[str, str] | None:
    """Extract (label, URL) from a dashboard startup line printed by the app."""
    text = line.strip()
    for prefix, label in DASHBOARD_PREFIXES:
        if text.startswith(prefix):
            url = text[len(prefix) :].strip().split()[0] if text[len(prefix) :].strip() else ""
            if url.startswith(("http://", "https://")):
                return label, url
    return None


def _select_dashboard_url(urls: list[dict]) -> str | None:
    for preferred in ("Laptop", "Dashboard", "Phone / LAN", "Phone via ADB reverse"):
        for entry in urls:
            if entry.get("label") == preferred and entry.get("url"):
                return str(entry["url"])
    for entry in urls:
        if entry.get("url"):
            return str(entry["url"])
    return None


def _display_argv(argv: list[str], cwd: Path) -> str:
    shown: list[str] = []
    for index, part in enumerate(argv):
        p = Path(part)
        if index < 2 and p.is_absolute():
            try:
                shown.append(str(p.relative_to(cwd)))
                continue
            except ValueError:
                pass
        shown.append(part)
    return shlex.join(shown)


class LauncherController:
    """Owns at most one wildlife_alert.py subprocess and its recent output."""

    def __init__(
        self,
        *,
        app_python: str | None = None,
        app_script: str | Path | None = None,
        cwd: str | Path | None = None,
        live_modes: list[dict] | None = None,
        experiments: list[dict] | None = None,
    ):
        self.cwd = Path(cwd or BASE_DIR).resolve()
        self.app_python = str(app_python or find_app_python(self.cwd))
        raw_script = Path(app_script) if app_script is not None else self.cwd / APP_SCRIPT.name
        if not raw_script.is_absolute():
            raw_script = self.cwd / raw_script
        self.app_script = raw_script
        self.live_modes = [dict(m) for m in (live_modes or LIVE_MODES)]
        self.experiments = [dict(e) for e in (experiments or EXPERIMENT_CHOICES)]
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._running = False
        self._active: dict | None = None
        self._output: deque[str] = deque(maxlen=MAX_OUTPUT_LINES)
        self._urls: list[dict] = []
        self._exit_code: int | None = None
        self._started_mono = 0.0
        self._finished_mono: float | None = None

    # -------------------------------------------------------------- options
    def options(self) -> dict:
        return {
            "ok": True,
            "live_modes": [
                {k: v for k, v in mode.items() if k != "args"}
                for mode in self.live_modes
            ],
            "experiments": [dict(exp) for exp in self.experiments],
            "defaults": {"dashboard": True, "display": True, "sound": True},
            "limits": {"trial_condition": MAX_TRIAL_CONDITION},
            "app_script": self.app_script.name,
        }

    # --------------------------------------------------------------- command
    @staticmethod
    def _bool_option(payload: dict, key: str) -> bool:
        if key not in payload:
            return True
        value = payload[key]
        if not isinstance(value, bool):
            raise LauncherValidationError(f"{key} must be true or false")
        return value

    @staticmethod
    def _trial_condition(payload: dict) -> str:
        value = payload.get("trial_condition", "")
        if value is None:
            return ""
        if not isinstance(value, str):
            raise LauncherValidationError("trial_condition must be text")
        cleaned = value.strip()
        if len(cleaned) > MAX_TRIAL_CONDITION:
            raise LauncherValidationError(
                f"trial_condition is limited to {MAX_TRIAL_CONDITION} characters"
            )
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
            raise LauncherValidationError("trial_condition contains control characters")
        return cleaned

    def build_command(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise LauncherValidationError("request body must be a JSON object")
        kind = payload.get("kind")
        target = payload.get("id")
        if kind not in ("live", "experiment"):
            raise LauncherValidationError("kind must be 'live' or 'experiment'")
        if not isinstance(target, str) or not target:
            raise LauncherValidationError("id is required")
        dashboard = self._bool_option(payload, "dashboard")
        display = self._bool_option(payload, "display")
        sound = self._bool_option(payload, "sound")
        condition = self._trial_condition(payload)

        if kind == "live":
            if condition:
                raise LauncherValidationError(
                    "trial_condition is only valid for experiment runs"
                )
            mode = next((m for m in self.live_modes if m["id"] == target), None)
            if mode is None:
                raise LauncherValidationError(f"unknown live mode: {target}")
            args = list(mode["args"])
            title = str(mode["title"])
            action_id = str(mode["id"])
        else:
            exp = next((e for e in self.experiments if e["id"] == target), None)
            if exp is None:
                raise LauncherValidationError(f"unknown experiment: {target}")
            args = ["--experiment", str(exp["id"])]
            if condition:
                args += ["--trial-condition", condition]
            title = str(exp["label"])
            action_id = str(exp["id"])

        if dashboard:
            args += ["--dashboard", "--dashboard-port", "0"]
        if not display:
            args.append("--no-display")
        if not sound:
            args.append("--no-sound")

        argv = [self.app_python, str(self.app_script), *args]
        return {
            "kind": kind,
            "id": action_id,
            "title": title,
            "trial_condition": condition or None,
            "dashboard": dashboard,
            "display": display,
            "sound": sound,
            "argv": argv,
            "display_command": _display_argv(argv, self.cwd),
        }

    # --------------------------------------------------------------- process
    def start(self, payload: dict) -> dict:
        built = self.build_command(payload)
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                raise LauncherBusyError("an app run is already active; stop it first")
            self._output.clear()
            self._urls.clear()
            self._exit_code = None
            self._finished_mono = None
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            try:
                proc = subprocess.Popen(
                    built["argv"],
                    cwd=str(self.cwd),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    env=env,
                    start_new_session=True,
                )
            except OSError as exc:
                raise LauncherProcessError(f"could not start app: {exc}") from exc
            self._started_mono = time.monotonic()
            self._active = {
                "kind": built["kind"],
                "id": built["id"],
                "title": built["title"],
                "trial_condition": built["trial_condition"],
                "dashboard": built["dashboard"],
                "display": built["display"],
                "sound": built["sound"],
                "display_command": built["display_command"],
                "pid": proc.pid,
                "started_at": _iso_now(),
                "finished_at": None,
                "exit_code": None,
            }
            self._proc = proc
            self._running = True
            self._reader = threading.Thread(
                target=self._reader_loop,
                args=(proc,),
                name="launcher-app-reader",
                daemon=True,
            )
            self._reader.start()
        return self.status()

    def _append_output(self, line: str) -> None:
        parsed = parse_dashboard_line(line)
        with self._lock:
            self._output.append(line)
            if parsed is not None:
                label, url = parsed
                if not any(
                    entry.get("label") == label and entry.get("url") == url
                    for entry in self._urls
                ):
                    self._urls.append({"label": label, "url": url})

    def _reader_loop(self, proc: subprocess.Popen[str]) -> None:
        stream = proc.stdout
        try:
            if stream is not None:
                for raw in stream:
                    self._append_output(raw.rstrip("\r\n"))
        except Exception as exc:  # keep the launcher alive if the pipe breaks
            self._append_output(f"[launcher] output reader error: {exc}")
        finally:
            try:
                code = proc.wait()
            except Exception:
                code = -1
            try:
                if stream is not None:
                    stream.close()
            except Exception:
                pass
            finished_at = _iso_now()
            with self._lock:
                if self._proc is proc:
                    self._proc = None
                    self._running = False
                    self._exit_code = code
                    self._finished_mono = time.monotonic()
                    if self._active is not None:
                        self._active["finished_at"] = finished_at
                        self._active["exit_code"] = code
                    self._output.append(f"[app exited with code {code}]")

    @staticmethod
    def _signal_group(proc: subprocess.Popen, sig: int) -> bool:
        try:
            os.killpg(os.getpgid(proc.pid), sig)
            return True
        except (ProcessLookupError, PermissionError, OSError):
            return False

    def is_running(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def stop(self, *, wait: bool = False) -> bool:
        with self._lock:
            proc = self._proc
            if proc is None or proc.poll() is not None:
                return False
            self._append_output("[launcher] Stopping app (SIGINT)…")
            if not self._signal_group(proc, signal.SIGINT):
                try:
                    proc.send_signal(signal.SIGINT)
                except OSError:
                    pass
        if wait:
            self._wait_for_exit(proc)
            self._join_reader()
        else:
            threading.Thread(
                target=self._stop_worker,
                args=(proc,),
                name="launcher-stop-watchdog",
                daemon=True,
            ).start()
        return True

    def _stop_worker(self, proc: subprocess.Popen) -> None:
        self._wait_for_exit(proc)
        self._join_reader()

    def _join_reader(self) -> None:
        with self._lock:
            reader = self._reader
        if reader is not None and reader is not threading.current_thread():
            if reader.is_alive():
                reader.join(timeout=1.0)

    def _wait_for_exit(self, proc: subprocess.Popen) -> None:
        if self._wait_poll(proc, 6.0):
            return
        with self._lock:
            self._append_output("[launcher] App did not stop; sending SIGTERM…")
        if not self._signal_group(proc, signal.SIGTERM):
            try:
                proc.terminate()
            except OSError:
                pass
        if self._wait_poll(proc, 2.0):
            return
        with self._lock:
            self._append_output("[launcher] App did not stop; sending SIGKILL…")
        if not self._signal_group(proc, signal.SIGKILL):
            try:
                proc.kill()
            except OSError:
                pass
        self._wait_poll(proc, 2.0)

    @staticmethod
    def _wait_poll(proc: subprocess.Popen, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                return True
            time.sleep(0.05)
        return proc.poll() is not None

    # ---------------------------------------------------------------- status
    def status(self) -> dict:
        with self._lock:
            active = dict(self._active) if self._active is not None else None
            running = self._running
            if active is None:
                elapsed = 0.0
            elif running:
                elapsed = time.monotonic() - self._started_mono
            elif self._finished_mono is not None:
                elapsed = max(self._finished_mono - self._started_mono, 0.0)
            else:
                elapsed = 0.0
            urls = [dict(entry) for entry in self._urls]
            return {
                "ok": True,
                "running": running,
                "active": active,
                "pid": active.get("pid") if active else None,
                "exit_code": self._exit_code,
                "elapsed_s": round(max(elapsed, 0.0), 1),
                "output": list(self._output),
                "urls": urls,
                "dashboard_url": _select_dashboard_url(urls),
                "server_time": _iso_now(),
                "app_python": self.app_python,
                "app_script": str(self.app_script),
            }


class LauncherRequestHandler(BaseHTTPRequestHandler):
    """HTTP endpoints for launcher.html and the start/stop/status API."""

    launcher: "LauncherServer"
    server_version = "WildlifeLauncher/1.0"

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_bytes(
        self,
        data: bytes,
        content_type: str,
        status: int = 200,
        cache: str = "no-store",
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", status=status)

    def _read_payload(self) -> dict | None:
        # Require application/json so another web page cannot trigger local
        # app starts with a simple cross-origin form POST.
        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            return None
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            return None
        if length < 0 or length > MAX_POST_BYTES:
            return None
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            loaded = json.loads(raw.decode("utf-8"))
            return loaded if isinstance(loaded, dict) else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send_bytes(
                self.launcher.html_bytes, "text/html; charset=utf-8"
            )
            return
        if path == "/api/options":
            self._send_json(self.launcher.controller.options())
            return
        if path == "/api/status":
            self._send_json(self.launcher.controller.status())
            return
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        self._send_json({"ok": False, "error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        payload = self._read_payload()
        if payload is None:
            self._send_json({"ok": False, "error": "invalid request body"}, 400)
            return
        controller = self.launcher.controller
        if path == "/api/start":
            try:
                state = controller.start(payload)
            except LauncherBusyError as exc:
                self._send_json(
                    {"ok": False, "error": str(exc), "status": controller.status()},
                    409,
                )
                return
            except LauncherValidationError as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
                return
            except LauncherProcessError as exc:
                self._send_json({"ok": False, "error": str(exc)}, 500)
                return
            self._send_json(state)
            return
        if path == "/api/stop":
            stopping = controller.stop()
            self._send_json(
                {"ok": True, "stopping": stopping, "status": controller.status()}
            )
            return
        if path == "/api/quit":
            self._send_json({"ok": True, "quitting": True})
            threading.Thread(
                target=self.launcher.stop,
                name="launcher-quit",
                daemon=True,
            ).start()
            return
        self._send_json({"ok": False, "error": "not found"}, 404)


class LauncherServer:
    """Run the local launcher HTTP server in a background thread."""

    def __init__(
        self,
        controller: LauncherController | None = None,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        html_path: str | Path | None = None,
    ):
        self.controller = controller or LauncherController()
        self.host = str(host)
        self.requested_port = int(port)
        self.port = int(port)
        self.html_path = Path(html_path) if html_path is not None else LAUNCHER_HTML
        self.html_bytes = b""
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self._stop_lock = threading.Lock()
        self._stopped = False

    def start(self) -> "LauncherServer":
        self.html_bytes = self.html_path.read_bytes()
        launcher_ref = self

        class Handler(LauncherRequestHandler):
            launcher = launcher_ref

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.httpd = Server((self.host, self.requested_port), Handler)
        self.port = int(self.httpd.server_address[1])
        self.thread = threading.Thread(
            target=self.httpd.serve_forever,
            kwargs={"poll_interval": 0.2},
            name="wildlife-launcher",
            daemon=True,
        )
        self.thread.start()
        return self

    @property
    def url(self) -> str:
        host = self.host
        if host in ("", "0.0.0.0", "::"):
            host = "127.0.0.1"
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        return f"http://{host}:{self.port}/"

    def stop(self) -> None:
        with self._stop_lock:
            if self._stopped:
                return
            self._stopped = True
        self.controller.stop(wait=True)
        httpd = self.httpd
        thread = self.thread
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=2.0)
        self.httpd = None
        self.thread = None


def _existing_launcher_url(host: str, port: int) -> str | None:
    """Return the URL if a Wildlife Alert launcher already answers on host:port."""
    if port <= 0:
        return None
    connect_host = host
    if connect_host in ("", "0.0.0.0", "::"):
        connect_host = "127.0.0.1"
    if ":" in connect_host and not connect_host.startswith("["):
        connect_host = f"[{connect_host}]"
    base = f"http://{connect_host}:{port}"
    try:
        with urlrequest.urlopen(base + "/api/options", timeout=1.0) as resp:
            ctype = resp.headers.get("Content-Type", "")
            if "application/json" not in ctype:
                return None
            data = json.loads(resp.read(MAX_POST_BYTES).decode("utf-8"))
    except (urlerror.URLError, OSError, ValueError, UnicodeDecodeError):
        return None
    if (
        isinstance(data, dict)
        and data.get("ok") is True
        and isinstance(data.get("live_modes"), list)
        and isinstance(data.get("experiments"), list)
    ):
        return base + "/"
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Wildlife Alert local browser launcher (starts/stops wildlife_alert.py modes)"
    )
    ap.add_argument("--host", default=DEFAULT_HOST, help="bind address for the launcher page")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="port for the launcher page (0 = free port)")
    ap.add_argument("--no-open", action="store_true", help="do not open a browser window automatically")
    args = ap.parse_args(argv)
    if not (0 <= args.port <= 65535):
        print("--port must be between 0 and 65535", file=sys.stderr)
        return 2

    server = LauncherServer(host=args.host, port=args.port)
    try:
        server.start()
    except OSError as exc:
        existing = _existing_launcher_url(args.host, args.port)
        if existing is not None:
            print(f"Wildlife Alert launcher is already running: {existing}", flush=True)
            if not args.no_open:
                try:
                    webbrowser.open(existing)
                except Exception:
                    pass
            return 0
        print(
            f"Could not start launcher on {args.host}:{args.port}: {exc}",
            file=sys.stderr,
        )
        return 1
    print(f"Wildlife Alert launcher: {server.url}", flush=True)
    print(
        "Click a live mode or experiment in the browser page. "
        "Press Ctrl+C or use Quit launcher to stop.",
        flush=True,
    )
    if not args.no_open:
        try:
            webbrowser.open(server.url)
        except Exception:
            pass
    try:
        while server.thread is not None and server.thread.is_alive():
            server.thread.join(timeout=0.5)
    except KeyboardInterrupt:
        print("\nStopping launcher...", flush=True)
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
