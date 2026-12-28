#!/usr/bin/env python3
"""Small phone-accessible web dashboard for the Wildlife Alert app.

The dashboard is served by the laptop with Python's standard library only
(no extra dependencies, no internet/CDN assets).  A phone on the same Wi-Fi /
hotspot can open ``http://<laptop-ip>:<port>/``; when the phone camera source
is used, the app also tries ``adb reverse tcp:<port> tcp:<port>`` so the
phone browser can open ``http://127.0.0.1:<port>/`` over the existing ADB
connection (USB or wireless hotspot).

It shows the live annotated preview, current profile, FPS/latency, targets,
ignored human/person detections, recent alerts with snapshot links, and
provides large touch controls to switch profile or request a manual snapshot.
The main app loop owns inference and file/log work; HTTP handlers only update a
locked state snapshot and enqueue small action tuples for the loop.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import ipaddress
import json
import queue
import shutil
import socket
import subprocess
import threading
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

DEFAULT_DASHBOARD_PORT = 8080
MAX_POST_BYTES = 4096


def _iso_now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


@dataclasses.dataclass
class DashboardState:
    """Thread-safe state shared between the inference loop and HTTP threads."""

    profiles: list[dict]
    snapshot_dir: Path
    source: str = ""
    max_recent: int = 10

    def __post_init__(self) -> None:
        self.profiles = [dict(p) for p in self.profiles]
        self.snapshot_dir = Path(self.snapshot_dir)
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._profile_order = [p["key"] for p in self.profiles]
        self._profile_labels = {p["key"]: p["label"] for p in self.profiles}
        self._current_profile = self._profile_order[0] if self._profile_order else ""
        self._status = "starting"
        self._error: str | None = None
        self._fps = 0.0
        self._latency_ms = 0.0
        self._frame_index = 0
        self._targets: dict[str, float] = {}
        self._ignored: dict[str, float] = {}
        self._banner: dict[str, float] = {}
        self._confirmed: list[str] = []
        self._alerts_total = 0
        self._last_alert: dict | None = None
        self._recent_alerts: deque[dict] = deque(maxlen=int(self.max_recent))
        self._last_snapshot: str | None = None
        self._last_snapshot_at: str | None = None
        self._last_snapshot_kind: str | None = None
        self._jpeg: bytes | None = None
        self._frame_seq = 0
        self._started_at = _iso_now()

    @property
    def profile_order(self) -> list[str]:
        return list(self._profile_order)

    def set_status(self, status: str, error: str | None = None) -> None:
        with self._lock:
            self._status = status
            self._error = error

    def set_current_profile(self, profile_key: str) -> None:
        with self._lock:
            if profile_key in self._profile_labels:
                self._current_profile = profile_key

    def update_frame(
        self,
        *,
        profile_key: str,
        fps: float,
        latency_ms: float,
        frame_index: int,
        targets: dict[str, float],
        ignored: dict[str, float],
        banner: dict[str, float],
        confirmed: list[str] | set[str],
        alerts_total: int,
        jpeg: bytes | None = None,
    ) -> None:
        with self._cond:
            if profile_key in self._profile_labels:
                self._current_profile = profile_key
            self._fps = float(fps)
            self._latency_ms = float(latency_ms)
            self._frame_index = int(frame_index)
            self._targets = {str(k): float(v) for k, v in targets.items()}
            self._ignored = {str(k): float(v) for k, v in ignored.items()}
            self._banner = {str(k): float(v) for k, v in banner.items()}
            self._confirmed = sorted(str(s) for s in confirmed)
            self._alerts_total = int(alerts_total)
            if jpeg is not None:
                self._jpeg = bytes(jpeg)
                self._frame_seq += 1
                self._cond.notify_all()

    def record_alert(self, event: dict) -> None:
        """Record one triggered alert event (may contain several species)."""
        species = {
            str(k): round(float(v), 3) for k, v in (event.get("species") or {}).items()
        }
        stored = {
            "timestamp": event.get("timestamp") or _iso_now(),
            "event_id": str(event.get("event_id") or ""),
            "profile": str(event.get("profile") or ""),
            "profile_label": str(event.get("profile_label") or ""),
            "species": species,
            "latency_ms": round(float(event.get("latency_ms") or 0.0), 1),
            "frame_index": int(event.get("frame_index") or 0),
            "snapshot": Path(str(event.get("snapshot") or "")).name,
        }
        with self._lock:
            # The app loop passes the authoritative running total so a
            # multi-species alert and subsequent frame updates cannot
            # double-count the same event.  Standalone callers may omit it.
            if "alerts_total" in event:
                self._alerts_total = int(event["alerts_total"])
            else:
                self._alerts_total += len(species)
            self._last_alert = stored
            self._recent_alerts.appendleft(stored)
            if stored["snapshot"]:
                self._last_snapshot = stored["snapshot"]
                self._last_snapshot_at = stored["timestamp"]
                self._last_snapshot_kind = "alert"

    def record_snapshot(
        self, filename: str | Path, kind: str = "manual", timestamp: str | None = None
    ) -> None:
        name = Path(str(filename)).name
        if not name:
            return
        with self._lock:
            self._last_snapshot = name
            self._last_snapshot_at = timestamp or _iso_now()
            self._last_snapshot_kind = kind

    def latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._jpeg

    def wait_for_frame(
        self, after_seq: int, timeout: float = 0.5
    ) -> tuple[bytes | None, int]:
        with self._cond:
            if self._frame_seq <= after_seq:
                self._cond.wait(timeout=timeout)
            if self._frame_seq <= after_seq or self._jpeg is None:
                return None, self._frame_seq
            return self._jpeg, self._frame_seq

    def wake(self) -> None:
        with self._cond:
            self._cond.notify_all()

    @staticmethod
    def _snapshot_url(name: str | None) -> str | None:
        if not name:
            return None
        return "/api/snapshot/" + quote(name, safe="")

    def _event_payload(self, event: dict) -> dict:
        out = dict(event)
        out["snapshot_url"] = self._snapshot_url(out.get("snapshot"))
        return out

    def as_dict(self) -> dict:
        with self._lock:
            current = self._current_profile
            profiles = [
                {**p, "active": p["key"] == current} for p in self.profiles
            ]
            recent = [self._event_payload(e) for e in self._recent_alerts]
            last_alert = (
                self._event_payload(self._last_alert)
                if self._last_alert is not None
                else None
            )
            return {
                "ok": True,
                "status": self._status,
                "error": self._error,
                "source": self.source,
                "started_at": self._started_at,
                "server_time": _iso_now(),
                "profile": current,
                "profile_label": self._profile_labels.get(current, current),
                "profiles": profiles,
                "fps": round(self._fps, 1),
                "latency_ms": round(self._latency_ms, 1),
                "frame_index": self._frame_index,
                "targets": dict(self._targets),
                "ignored": dict(self._ignored),
                "banner": dict(self._banner),
                "confirmed": list(self._confirmed),
                "alerts_total": self._alerts_total,
                "last_alert": last_alert,
                "recent_alerts": recent,
                "last_snapshot": self._last_snapshot,
                "last_snapshot_at": self._last_snapshot_at,
                "last_snapshot_kind": self._last_snapshot_kind,
                "snapshot_url": self._snapshot_url(self._last_snapshot),
                "stream_url": "/api/stream.mjpg",
                "latest_frame_url": f"/api/latest.jpg?seq={self._frame_seq}",
            }


DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0b1117">
<title>Wildlife Watch Dashboard</title>
<style>
:root{color-scheme:dark;--bg:#0b1117;--card:#141e28;--line:#243241;--text:#e8eef5;--muted:#95a6b8;--amber:#b87312;--green:#35d39a;--red:#f05252;--blue:#4aa3df}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;line-height:1.4}
.wrap{max-width:560px;margin:0 auto;padding:12px 12px 28px}
header{display:flex;justify-content:space-between;align-items:center;gap:10px;margin:6px 2px 12px}
h1{font-size:1.3rem;margin:0}
#subtitle{margin:2px 0 0;color:var(--muted);font-size:.82rem}
.pill{font-size:.75rem;font-weight:700;border-radius:999px;padding:5px 10px;background:#243241;white-space:nowrap}
.pill.live{background:#124b36;color:#7ef0bd}
.pill.starting{background:#4a3b16;color:#ffd58a}
.pill.offline{background:#5a2020;color:#ffb3b3}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;margin-bottom:12px}
h2{font-size:.85rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:0 0 10px}
h3{font-size:.78rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);margin:12px 0 6px}
.preview-card{padding:8px;background:#05090d}
#stream{display:block;width:100%;aspect-ratio:3/2;object-fit:contain;background:#05090d;border-radius:9px}
.preview-meta{display:flex;justify-content:space-between;gap:6px;padding:8px 4px 2px;font-size:.8rem;color:var(--muted)}
.profiles{display:grid;grid-template-columns:1fr;gap:8px}
.profile-btn{display:flex;justify-content:space-between;align-items:center;gap:8px;width:100%;min-height:54px;border-radius:11px;border:2px solid var(--line);background:#1a2733;color:var(--text);font:inherit;font-weight:650;padding:10px 12px;text-align:left;cursor:pointer}
.profile-btn.active{border-color:#fff;background:var(--amber);color:#fff}
.profile-btn:disabled{opacity:1;cursor:default}
.profile-btn:not(.active):active{background:#24384a}
.profile-btn .tag{font-size:.7rem;font-weight:600;opacity:.85;white-space:nowrap}
.muted{color:var(--muted)}
.small{font-size:.78rem}
#profileDesc{margin:9px 2px 10px;font-size:.8rem}
.snap-btn{width:100%;min-height:52px;border:0;border-radius:11px;background:var(--blue);color:#06121c;font:inherit;font-weight:800;font-size:1rem;cursor:pointer}
.snap-btn:active{transform:scale(.99)}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{background:#1e3345;border:1px solid #2d4c66;border-radius:999px;padding:5px 10px;font-size:.82rem;font-weight:600}
.ignored{margin-top:8px;font-size:.76rem;color:#9aa8b5;min-height:1em}
.alert-box{margin-top:6px;background:#5a1b1b;border:1px solid var(--red);border-radius:10px;padding:10px 12px;font-weight:800;color:#ffe3e3}
.hidden{display:none}
.recent{display:flex;flex-direction:column;gap:8px}
.alert-row{display:flex;justify-content:space-between;gap:8px;align-items:center;background:#101922;border:1px solid var(--line);border-radius:10px;padding:8px 10px;font-size:.8rem}
.alert-row a{color:#8fd0ff;font-weight:650;white-space:nowrap}
.empty{color:var(--muted);font-size:.82rem}
footer{color:var(--muted);font-size:.75rem;text-align:center;padding:2px 8px}
footer a{color:#8fd0ff}
.toast{position:fixed;left:50%;bottom:18px;transform:translate(-50%,20px);opacity:0;transition:all .2s;background:#e8eef5;color:#0b1117;font-weight:700;font-size:.88rem;padding:10px 16px;border-radius:999px;pointer-events:none;max-width:90vw;text-align:center;z-index:10}
.toast.show{opacity:1;transform:translate(-50%,0)}
</style>
</head>
<body>
<main class="wrap">
  <header>
    <div>
      <h1>Wildlife Watch</h1>
      <p id="subtitle">Connecting to laptop…</p>
    </div>
    <span id="livePill" class="pill">Connecting</span>
  </header>

  <section class="card preview-card">
    <img id="stream" alt="Live annotated camera preview" src="/api/stream.mjpg">
    <div class="preview-meta">
      <span id="fps">– FPS</span>
      <span id="latency">– ms</span>
      <span id="frame">Frame –</span>
    </div>
  </section>

  <section class="card">
    <h2>Detection profile</h2>
    <div id="profiles" class="profiles"></div>
    <p id="profileDesc" class="muted"></p>
    <button id="snapshotBtn" type="button" class="snap-btn">Take Snapshot</button>
    <p id="lastSnap" class="muted small" style="margin:9px 2px 0">No snapshot saved yet.</p>
  </section>

  <section class="card">
    <h2>Live detections</h2>
    <div id="targets" class="chips"><span class="muted">Waiting for frames…</span></div>
    <div id="ignored" class="ignored"></div>
    <h3>Alert status</h3>
    <div id="alertBox" class="alert-box hidden"><span id="alertText"></span></div>
    <p id="alertIdle" class="muted small" style="margin:6px 2px 0">No active alert. Human / person detections never alert.</p>
  </section>

  <section class="card">
    <h2>Recent alerts</h2>
    <div id="recent" class="recent"><span class="empty">No alerts yet.</span></div>
  </section>

  <footer>Local network only • no internet • <a href="/api/latest.jpg" target="_blank" rel="noopener">latest frame</a></footer>
</main>
<div id="toast" class="toast"></div>
<script>
const $ = (id) => document.getElementById(id);
const stream = $('stream');
const profileButtons = new Map();
const sourceLabels = {phone: 'phone camera', webcam: 'laptop camera', image: 'still image', url: 'URL stream'};
let profilesBuilt = false;
let busy = false;
let toastTimer = null;

function plural(n, word) { return `${n} ${word}${Number(n) === 1 ? '' : 's'}`; }

function toast(msg) {
  const box = $('toast');
  box.textContent = msg;
  box.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.classList.remove('show'), 1800);
}
function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}
function pct(value) { return Math.round(Number(value || 0) * 100) + '%'; }
function fmtTime(iso) {
  try { return new Date(iso).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit', second:'2-digit'}); }
  catch (e) { return iso || ''; }
}
function pairs(obj) { return Object.entries(obj || {}).sort((a, b) => b[1] - a[1]); }

function buildProfiles(profiles) {
  if (profilesBuilt) return;
  profilesBuilt = true;
  const wrap = $('profiles');
  wrap.textContent = '';
  for (const p of profiles) {
    const btn = el('button', 'profile-btn');
    btn.type = 'button';
    btn.dataset.key = p.key;
    btn.appendChild(el('span', '', p.label));
    const targetCount = (p.targets || []).length;
    btn.appendChild(el('span', 'tag', plural(targetCount, 'target')));
    btn.addEventListener('click', () => sendProfile(p.key));
    wrap.appendChild(btn);
    profileButtons.set(p.key, btn);
  }
}
async function post(url, body) {
  const res = await fetch(url, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body || {})
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
  return data;
}
async function sendProfile(key) {
  if (busy) return;
  busy = true;
  try {
    await post('/api/profile', {profile: key});
    toast('Profile switch requested');
    setTimeout(refresh, 150);
  } catch (e) {
    toast('Switch failed: ' + e.message);
  } finally {
    busy = false;
  }
}
$('snapshotBtn').addEventListener('click', async () => {
  if (busy) return;
  busy = true;
  try {
    await post('/api/snapshot', {});
    toast('Snapshot requested');
    setTimeout(refresh, 250);
  } catch (e) {
    toast('Snapshot failed: ' + e.message);
  } finally {
    busy = false;
  }
});
stream.addEventListener('error', () => {
  setTimeout(() => { stream.src = '/api/stream.mjpg?t=' + Date.now(); }, 1500);
});

function renderStatus(d) {
  const pill = $('livePill');
  if (d.status === 'running') {
    pill.textContent = 'LIVE';
    pill.className = 'pill live';
  } else if (d.status === 'starting') {
    pill.textContent = 'STARTING';
    pill.className = 'pill starting';
  } else {
    pill.textContent = String(d.status || 'IDLE').toUpperCase();
    pill.className = 'pill';
  }
  const sourceLabel = sourceLabels[d.source] || d.source || 'camera';
  $('subtitle').textContent = `${d.profile_label || d.profile} • ${sourceLabel} • ${plural(d.alerts_total || 0, 'alert')}${d.error ? ' • ' + d.error : ''}`;
  $('fps').textContent = `${Number(d.fps || 0).toFixed(1)} FPS`;
  $('latency').textContent = `${Math.round(d.latency_ms || 0)} ms`;
  $('frame').textContent = `Frame ${d.frame_index || 0}`;

  buildProfiles(d.profiles || []);
  let activeDesc = '';
  for (const p of d.profiles || []) {
    const btn = profileButtons.get(p.key);
    if (!btn) continue;
    const active = !!p.active;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    btn.disabled = active;
    if (active) activeDesc = p.description || '';
  }
  $('profileDesc').textContent = activeDesc;

  const targets = $('targets');
  targets.textContent = '';
  const targetPairs = pairs(d.targets);
  if (!targetPairs.length) {
    targets.appendChild(el('span', 'muted', d.frame_index ? 'No target detected' : 'Waiting for frames…'));
  } else {
    for (const [name, conf] of targetPairs) {
      targets.appendChild(el('span', 'chip', `${name} ${pct(conf)}`));
    }
  }
  const ignoredPairs = pairs(d.ignored);
  $('ignored').textContent = ignoredPairs.length
    ? 'Ignored (never alerts): ' + ignoredPairs.map(([n, c]) => `${n} ${pct(c)}`).join(', ')
    : '';

  const bannerPairs = pairs(d.banner);
  const alertBox = $('alertBox');
  if (bannerPairs.length) {
    alertBox.classList.remove('hidden');
    $('alertText').textContent = 'ALERT: ' + bannerPairs.map(([n, c]) => `${n.toUpperCase()} ${pct(c)}`).join(', ');
    $('alertIdle').classList.add('hidden');
  } else {
    alertBox.classList.add('hidden');
    $('alertIdle').classList.remove('hidden');
  }

  const lastSnap = $('lastSnap');
  lastSnap.textContent = '';
  if (d.snapshot_url) {
    const kind = d.last_snapshot_kind || 'saved';
    lastSnap.appendChild(document.createTextNode(`Last ${kind} snapshot: `));
    const link = el('a', '', d.last_snapshot || 'open');
    link.href = d.snapshot_url;
    link.target = '_blank';
    link.rel = 'noopener';
    link.style.color = '#8fd0ff';
    lastSnap.appendChild(link);
  } else {
    lastSnap.textContent = 'No snapshot saved yet.';
  }

  const recent = $('recent');
  recent.textContent = '';
  const alerts = d.recent_alerts || [];
  if (!alerts.length) {
    recent.appendChild(el('span', 'empty', 'No alerts yet — humans/person never alert.'));
  } else {
    for (const a of alerts) {
      const row = el('div', 'alert-row');
      const left = el('div');
      const species = Object.entries(a.species || {}).map(([n, c]) => `${n} ${pct(c)}`).join(', ');
      left.appendChild(el('div', '', `${fmtTime(a.timestamp)} • ${a.profile_label || a.profile || ''}`));
      left.appendChild(el('div', 'small muted', `${species} • ${Math.round(a.latency_ms || 0)} ms • frame ${a.frame_index || '?'}`));
      row.appendChild(left);
      if (a.snapshot_url) {
        const link = el('a', '', 'Snapshot');
        link.href = a.snapshot_url;
        link.target = '_blank';
        link.rel = 'noopener';
        row.appendChild(link);
      }
      recent.appendChild(row);
    }
  }
}

async function refresh() {
  try {
    const res = await fetch('/api/status', {cache: 'no-store'});
    if (!res.ok) throw new Error('HTTP ' + res.status);
    renderStatus(await res.json());
  } catch (e) {
    const pill = $('livePill');
    pill.textContent = 'OFFLINE';
    pill.className = 'pill offline';
    $('subtitle').textContent = 'Dashboard server unreachable';
  }
}
refresh();
setInterval(refresh, 700);
</script>
</body>
</html>
"""


class DashboardRequestHandler(BaseHTTPRequestHandler):
    """HTTP endpoints: HTML dashboard, status JSON, preview, snapshots, controls."""

    dashboard: "DashboardServer"
    server_version = "WildlifeDashboard/1.0"

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        # Keep the app console clean; camera/alert logs already go there.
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
        # Require application/json so a web page on another origin cannot
        # trigger local controls with a simple cross-origin form POST.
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

    def _serve_stream(self) -> None:
        dash = self.dashboard
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        last_seq = -1
        try:
            while not dash._stop.is_set():
                jpeg, seq = dash.state.wait_for_frame(last_seq, timeout=0.5)
                if jpeg is None or seq == last_seq:
                    continue
                header = (
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(jpeg)).encode("ascii")
                    + b"\r\n\r\n"
                )
                self.wfile.write(header + jpeg + b"\r\n")
                self.wfile.flush()
                last_seq = seq
                # About 10 preview frames/second is plenty for a phone page
                # and leaves hotspot bandwidth/CPU for the inference pipeline.
                dash._stop.wait(0.10)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _serve_snapshot(self, raw_name: str) -> None:
        name = unquote(raw_name)
        if not name or "/" in name or "\\" in name or name in (".", ".."):
            self._send_json({"ok": False, "error": "invalid snapshot name"}, 400)
            return
        try:
            snap_dir = self.dashboard.state.snapshot_dir.resolve()
            candidate = (snap_dir / name).resolve()
            candidate.relative_to(snap_dir)
        except (OSError, ValueError):
            self._send_json({"ok": False, "error": "invalid snapshot path"}, 400)
            return
        if candidate.suffix.lower() not in (".jpg", ".jpeg") or not candidate.is_file():
            self._send_json({"ok": False, "error": "snapshot not found"}, 404)
            return
        try:
            data = candidate.read_bytes()
        except OSError:
            self._send_json({"ok": False, "error": "snapshot unreadable"}, 404)
            return
        self._send_bytes(data, "image/jpeg", cache="no-store")

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send_bytes(
                DASHBOARD_HTML.encode("utf-8"), "text/html; charset=utf-8"
            )
            return
        if path == "/api/status":
            self._send_json(self.dashboard.state.as_dict())
            return
        if path == "/api/latest.jpg":
            jpeg = self.dashboard.state.latest_jpeg()
            if jpeg is None:
                self._send_json({"ok": False, "error": "no frame yet"}, 503)
            else:
                self._send_bytes(jpeg, "image/jpeg")
            return
        if path == "/api/stream.mjpg":
            self._serve_stream()
            return
        if path.startswith("/api/snapshot/"):
            self._serve_snapshot(path[len("/api/snapshot/") :])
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
        if path == "/api/profile":
            key = str(payload.get("profile") or "").strip()
            if key not in self.dashboard.state.profile_order:
                self._send_json(
                    {
                        "ok": False,
                        "error": "unknown profile",
                        "allowed": self.dashboard.state.profile_order,
                    },
                    400,
                )
                return
            self.dashboard.actions.put(("profile", key))
            self._send_json({"ok": True, "queued": "profile", "profile": key})
            return
        if path == "/api/snapshot":
            self.dashboard.actions.put(("snapshot", ""))
            self._send_json({"ok": True, "queued": "snapshot"})
            return
        self._send_json({"ok": False, "error": "not found"}, 404)


class DashboardServer:
    """Run a local ThreadingHTTPServer for the phone dashboard."""

    def __init__(
        self,
        state: DashboardState,
        actions: "queue.Queue[tuple[str, str]]",
        host: str = "0.0.0.0",
        port: int = DEFAULT_DASHBOARD_PORT,
    ):
        self.state = state
        self.actions = actions
        self.host = host
        self.requested_port = int(port)
        self.port = int(port)
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> "DashboardServer":
        dash = self

        class Handler(DashboardRequestHandler):
            dashboard = dash

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.httpd = Server((self.host, self.requested_port), Handler)
        self.port = int(self.httpd.server_address[1])
        self.thread = threading.Thread(
            target=self.httpd.serve_forever,
            kwargs={"poll_interval": 0.2},
            name="wildlife-dashboard",
            daemon=True,
        )
        self.thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        self.state.wake()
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
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        self.httpd = None
        self.thread = None


def parse_global_ipv4_addresses(ip_output: str) -> list[str]:
    """Extract reachable IPv4 addresses from ``ip -4 -o addr show scope global``.

    Wireless/hotspot interfaces are preferred first (phone and laptop usually
    share the phone's Wi-Fi hotspot), then wired/USB interfaces. Loopback,
    link-local, container, VPN and tunnel addresses are skipped because a phone
    on the local Wi-Fi/hotspot cannot reach them.
    """
    virtual_prefixes = (
        "lo", "docker", "veth", "br-", "virbr", "tailscale", "tun", "tap",
        "wg", "zt", "vmnet", "vboxnet",
    )
    found: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for order, line in enumerate(ip_output.splitlines()):
        parts = line.split()
        if "inet" not in parts or len(parts) < 2:
            continue
        try:
            idx = parts.index("inet")
            cidr = parts[idx + 1]
            iface = parts[1].split("@", 1)[0]
        except (ValueError, IndexError):
            continue
        if iface.startswith(virtual_prefixes):
            continue
        addr_text = cidr.split("/", 1)[0]
        try:
            ip = ipaddress.IPv4Address(addr_text)
        except ValueError:
            continue
        if (
            ip.is_loopback
            or ip.is_link_local
            or ip.is_unspecified
            or ip.is_multicast
            or str(ip) in seen
        ):
            continue
        seen.add(str(ip))
        if iface.startswith(("wl", "wifi")):
            priority = 0
        elif iface.startswith(("en", "eth")):
            priority = 1
        elif iface.startswith(("usb", "rndis")):
            priority = 2
        else:
            priority = 3
        found.append((priority, order, str(ip)))
    found.sort()
    return [addr for _, _, addr in found]


def detect_local_ipv4_addresses(ip_cmd: str | None = None, timeout: float = 2.0) -> list[str]:
    exe = ip_cmd or shutil.which("ip")
    if exe:
        try:
            res = subprocess.run(
                [exe, "-4", "-o", "addr", "show", "scope", "global"],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if res.returncode == 0:
                addresses = parse_global_ipv4_addresses(res.stdout)
                if addresses:
                    return addresses
        except (OSError, subprocess.TimeoutExpired):
            pass
    # Fallback: hostname addresses (no packets sent).
    addresses: list[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addr = info[4][0]
            try:
                ip = ipaddress.IPv4Address(addr)
            except ValueError:
                continue
            if not ip.is_loopback and addr not in addresses:
                addresses.append(addr)
    except OSError:
        pass
    return addresses


def dashboard_urls(port: int, host: str = "0.0.0.0") -> list[str]:
    """Return browser URLs to open the dashboard on laptop/phone."""
    if host not in ("", "0.0.0.0", "::"):
        return [f"http://{host}:{port}"]
    addresses = detect_local_ipv4_addresses()
    if not addresses:
        return [f"http://127.0.0.1:{port}"]
    return [f"http://{addr}:{port}" for addr in addresses]


def setup_adb_reverse(
    serial: str | None,
    port: int,
    adb: str | None = None,
    timeout: float = 3.0,
) -> bool:
    """Forward phone ``localhost:<port>`` to the laptop via ``adb reverse``."""
    exe = adb or shutil.which("adb")
    if not exe:
        return False
    cmd = [exe]
    if serial:
        cmd += ["-s", str(serial)]
    cmd += ["reverse", f"tcp:{int(port)}", f"tcp:{int(port)}"]
    try:
        res = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return res.returncode == 0


def remove_adb_reverse(
    serial: str | None,
    port: int,
    adb: str | None = None,
    timeout: float = 3.0,
) -> bool:
    exe = adb or shutil.which("adb")
    if not exe:
        return False
    cmd = [exe]
    if serial:
        cmd += ["-s", str(serial)]
    cmd += ["reverse", "--remove", f"tcp:{int(port)}"]
    try:
        res = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return res.returncode == 0
