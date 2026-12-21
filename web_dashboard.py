#!/usr/bin/env python3
"""Small local web dashboard for the Wildlife Intrusion Detection app.

Stdlib-only HTTP server: reads the app's live_status.json + alerts.csv and
serves a dark, auto-refreshing dashboard with per-animal counts, live FPS /
latency, recent alerts and the latest annotated snapshot.  No cloud, no
external JS/CSS libraries.

Run in a second terminal:
    .venv/bin/python web_dashboard.py
    .venv/bin/python web_dashboard.py --host 0.0.0.0 --port 8080
Then open http://127.0.0.1:8080/ (or http://<laptop-ip>:8080/ from a phone on
the same network).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
EXPO_SPECIES = (
    ("Monkey", "Monkey", "🐒"),
    ("cow", "Cow", "🐄"),
    ("elephant", "Elephant", "🐘"),
)
SNAPSHOT_EXTS = {".jpg", ".jpeg", ".png"}


def _parse_iso(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.astimezone()
        return parsed
    except Exception:
        return None


class DashboardData:
    def __init__(self, log_dir: Path, snapshot_dir: Path, limit: int = 20):
        self.log_dir = Path(log_dir)
        self.snapshot_dir = Path(snapshot_dir)
        self.limit = max(1, int(limit))

    def load_status(self) -> dict:
        path = self.log_dir / "live_status.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(data, dict):
            return {}
        updated = _parse_iso(data.get("updated"))
        now = dt.datetime.now().astimezone()
        age = (now - updated).total_seconds() if updated else None
        data["online"] = bool(data.get("running")) and age is not None and age <= 4.0
        data["age_s"] = round(age, 1) if age is not None else None
        return data

    def load_alerts(self, started_at: dt.datetime | None = None) -> list[dict]:
        path = self.log_dir / "alerts.csv"
        rows: list[dict] = []
        try:
            with open(path, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    ts = _parse_iso(row.get("timestamp"))
                    if started_at is not None and ts is not None and ts < started_at:
                        continue
                    snap = row.get("snapshot") or ""
                    rows.append(
                        {
                            "timestamp": row.get("timestamp", ""),
                            "event_id": row.get("event_id", ""),
                            "profile": row.get("profile", ""),
                            "species": row.get("species", ""),
                            "confidence": float(row.get("confidence") or 0.0),
                            "latency_ms": float(row.get("latency_ms") or 0.0),
                            "snapshot": snap,
                            "snapshot_url": "/snapshot/" + Path(snap).name if snap else "",
                        }
                    )
        except Exception:
            return []
        return rows[-self.limit :][::-1]

    def build_state(self) -> dict:
        status = self.load_status()
        started_at = _parse_iso(status.get("started_at")) if status else None
        alerts = self.load_alerts(started_at=started_at)
        if status and isinstance(status.get("session_counts"), dict):
            counts = {str(k): int(v) for k, v in status["session_counts"].items()}
        else:
            counts = {}
            for row in alerts:
                counts[row["species"]] = counts.get(row["species"], 0) + 1
        targets = status.get("targets") if isinstance(status.get("targets"), dict) else {}
        return {
            "now": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "status": status,
            "counts": counts,
            "targets": targets,
            "alerts": alerts,
            "species": [
                {"key": key, "label": label, "icon": icon}
                for key, label, icon in EXPO_SPECIES
            ],
        }

    def snapshot_path(self, name: str) -> Path | None:
        safe = Path(unquote(name)).name
        if not safe or Path(safe).name != safe:
            return None
        if Path(safe).suffix.lower() not in SNAPSHOT_EXTS:
            return None
        path = (self.snapshot_dir / safe).resolve()
        try:
            path.relative_to(self.snapshot_dir.resolve())
        except ValueError:
            return None
        return path if path.is_file() else None


DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wildlife Alert — Expo Dashboard</title>
<style>
  :root {
    --bg: #0b1020; --panel: #141b31; --panel2: #1b2440; --text: #eef2ff;
    --muted: #9aa6c7; --green: #34d399; --red: #f87171; --amber: #fbbf24;
    --blue: #60a5fa; --border: #263150;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
    background: radial-gradient(circle at top, #172242 0, var(--bg) 55%);
    color: var(--text); min-height: 100vh;
  }
  .wrap { max-width: 1180px; margin: 0 auto; padding: 22px 18px 40px; }
  header { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; margin-bottom: 18px; }
  h1 { font-size: 1.45rem; margin: 0; letter-spacing: .2px; }
  h1 span { color: var(--green); }
  .sub { color: var(--muted); font-size: .85rem; margin-top: 4px; }
  .pill { display: inline-flex; align-items: center; gap: 7px; padding: 6px 12px; border-radius: 999px; font-size: .8rem; font-weight: 700; border: 1px solid var(--border); background: var(--panel); }
  .dot { width: 9px; height: 9px; border-radius: 50%; background: #64748b; }
  .pill.online { color: var(--green); border-color: #1f6f55; }
  .pill.online .dot { background: var(--green); box-shadow: 0 0 10px var(--green); }
  .pill.offline { color: var(--muted); }
  .grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
  .card { background: linear-gradient(180deg, var(--panel), #11182c); border: 1px solid var(--border); border-radius: 14px; padding: 14px; }
  .stat .label { color: var(--muted); font-size: .74rem; text-transform: uppercase; letter-spacing: .08em; }
  .stat .value { font-size: 1.55rem; font-weight: 800; margin-top: 5px; font-variant-numeric: tabular-nums; }
  .stat .hint { color: var(--muted); font-size: .78rem; margin-top: 3px; }
  .animals { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
  .animal { position: relative; overflow: hidden; }
  .animal .top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .animal .name { font-size: 1.05rem; font-weight: 700; }
  .animal .icon { font-size: 1.8rem; line-height: 1; }
  .animal .count { font-size: 2rem; font-weight: 800; margin-top: 6px; font-variant-numeric: tabular-nums; }
  .animal .count small { font-size: .78rem; color: var(--muted); font-weight: 500; margin-left: 4px; }
  .bar { height: 7px; border-radius: 999px; background: #0b1225; margin-top: 10px; overflow: hidden; }
  .bar > i { display: block; height: 100%; width: 0%; background: linear-gradient(90deg, var(--blue), var(--green)); transition: width .3s ease; }
  .animal .conf { color: var(--muted); font-size: .76rem; margin-top: 6px; }
  .animal.active { border-color: var(--green); box-shadow: 0 0 0 1px rgba(52, 211, 153, .25), 0 0 24px rgba(52, 211, 153, .12); }
  .animal.active .conf { color: var(--green); font-weight: 700; }
  .two { display: grid; grid-template-columns: 1.35fr 1fr; gap: 12px; align-items: start; }
  h2 { font-size: .95rem; margin: 0 0 10px; color: #dbe4ff; }
  table { width: 100%; border-collapse: collapse; font-size: .84rem; }
  th { text-align: left; color: var(--muted); font-weight: 600; font-size: .72rem; text-transform: uppercase; letter-spacing: .06em; padding: 0 8px 8px 0; }
  td { padding: 8px 8px 8px 0; border-top: 1px solid #202a47; vertical-align: middle; }
  td.num { font-variant-numeric: tabular-nums; }
  .tag { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: .74rem; font-weight: 700; background: #243056; }
  .tag.Monkey { color: #fbbf24; } .tag.cow { color: #93c5fd; } .tag.elephant { color: #c4b5fd; }
  .muted { color: var(--muted); }
  .snap { width: 100%; border-radius: 10px; border: 1px solid var(--border); display: block; background: #0a0f1e; }
  .snapmeta { color: var(--muted); font-size: .78rem; margin-top: 8px; line-height: 1.4; }
  .empty { color: var(--muted); font-size: .85rem; padding: 12px 0; }
  footer { color: var(--muted); font-size: .76rem; margin-top: 18px; line-height: 1.5; }
  @media (max-width: 900px) { .grid { grid-template-columns: repeat(2, 1fr); } .two { grid-template-columns: 1fr; } }
  @media (max-width: 560px) { .animals { grid-template-columns: 1fr; } h1 { font-size: 1.2rem; } }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Wildlife Intrusion <span>Alert Dashboard</span></h1>
      <div class="sub">Expo Mode · Monkey / Cow / Elephant · local only, no cloud</div>
    </div>
    <div>
      <span id="pill" class="pill offline"><span class="dot"></span><span id="pillText">waiting for app…</span></span>
    </div>
  </header>

  <div class="grid">
    <div class="card stat"><div class="label">Profile</div><div class="value" id="profile" style="font-size:1.05rem">—</div><div class="hint" id="updated">—</div></div>
    <div class="card stat"><div class="label">Processing speed</div><div class="value" id="fps">—</div><div class="hint" id="drops">FPS</div></div>
    <div class="card stat"><div class="label">Inference latency</div><div class="value" id="latency">—</div><div class="hint">per frame</div></div>
    <div class="card stat"><div class="label">Session alerts</div><div class="value" id="alertsTotal">0</div><div class="hint" id="targets">targets: none</div></div>
  </div>

  <div class="animals" id="animals"></div>

  <div class="two">
    <div class="card">
      <h2>Recent alerts</h2>
      <div id="alertsBox"><div class="empty">No alerts yet this session.</div></div>
    </div>
    <div class="card">
      <h2>Latest alert snapshot</h2>
      <div id="snapBox"><div class="empty">Snapshot will appear after the first alert.</div></div>
    </div>
  </div>

  <footer>
    Auto-refreshes every second from <code>logs/live_status.json</code> and <code>logs/alerts.csv</code>.
    Keep the dashboard running in a second terminal while <code>wildlife_alert.py --expo</code> runs.
  </footer>
</div>

<script>
const REFRESH_MS = __REFRESH_MS__;
const SPECIES = [
  {key: "Monkey", label: "Monkey", icon: "🐒"},
  {key: "cow", label: "Cow", icon: "🐄"},
  {key: "elephant", label: "Elephant", icon: "🐘"}
];
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function fmtTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return isNaN(d) ? String(iso) : d.toLocaleTimeString([], {hour12: false});
}
function renderAnimals(counts, targets) {
  const box = document.getElementById("animals");
  box.innerHTML = SPECIES.map(sp => {
    const count = Number(counts[sp.key] || 0);
    const conf = Number(targets[sp.key] || 0);
    const active = conf > 0;
    return `<div class="card animal ${active ? "active" : ""}">
      <div class="top"><div><div class="name">${esc(sp.label)}</div><div class="conf">${active ? "detected now · " + Math.round(conf*100) + "%" : "not in view"}</div></div><div class="icon">${sp.icon}</div></div>
      <div class="count">${count}<small>alert${count === 1 ? "" : "s"}</small></div>
      <div class="bar"><i style="width:${Math.max(0, Math.min(100, conf*100))}%"></i></div>
    </div>`;
  }).join("");
}
function renderAlerts(alerts) {
  const box = document.getElementById("alertsBox");
  if (!alerts.length) {
    box.innerHTML = '<div class="empty">No alerts yet this session.</div>';
    return;
  }
  const rows = alerts.map(a => `<tr>
    <td class="num muted">${esc(fmtTime(a.timestamp))}</td>
    <td><span class="tag ${esc(a.species)}">${esc(a.species)}</span></td>
    <td class="num">${Math.round(Number(a.confidence || 0) * 100)}%</td>
    <td class="num muted">${Math.round(Number(a.latency_ms || 0))} ms</td>
    <td>${a.snapshot_url ? `<a href="${esc(a.snapshot_url)}" target="_blank" style="color:#93c5fd">view</a>` : "—"}</td>
  </tr>`).join("");
  box.innerHTML = `<table><thead><tr><th>Time</th><th>Animal</th><th>Conf.</th><th>Latency</th><th>Snapshot</th></tr></thead><tbody>${rows}</tbody></table>`;
}
function renderSnapshot(alerts) {
  const box = document.getElementById("snapBox");
  const withSnap = alerts.find(a => a.snapshot_url);
  if (!withSnap) {
    box.innerHTML = '<div class="empty">Snapshot will appear after the first alert.</div>';
    return;
  }
  const url = withSnap.snapshot_url + "?t=" + encodeURIComponent(withSnap.event_id || Date.now());
  box.innerHTML = `<a href="${esc(withSnap.snapshot_url)}" target="_blank"><img class="snap" src="${esc(url)}" alt="Latest alert snapshot"></a>
    <div class="snapmeta"><b>${esc(withSnap.species)}</b> · ${Math.round(Number(withSnap.confidence||0)*100)}% · ${esc(fmtTime(withSnap.timestamp))}<br>${esc(withSnap.event_id || "")}</div>`;
}
async function refresh() {
  try {
    const res = await fetch("/api/state", {cache: "no-store"});
    if (!res.ok) throw new Error("bad status");
    const data = await res.json();
    const st = data.status || {};
    const online = !!st.online;
    const pill = document.getElementById("pill");
    pill.className = "pill " + (online ? "online" : "offline");
    document.getElementById("pillText").textContent = online ? "LIVE" : "app offline";
    document.getElementById("profile").textContent = st.profile_label || "—";
    document.getElementById("updated").textContent = online ? ("updated " + (st.age_s ?? "?") + " s ago") : (st.updated ? "last seen " + fmtTime(st.updated) : "start wildlife_alert.py --expo");
    document.getElementById("fps").textContent = online && st.fps != null ? Number(st.fps).toFixed(1) : "—";
    document.getElementById("drops").textContent = online ? ("FPS" + (st.dropped_frames ? " · dropped " + st.dropped_frames : "")) : "FPS";
    document.getElementById("latency").textContent = online && st.latency_ms != null ? Math.round(st.latency_ms) + " ms" : "—";
    document.getElementById("alertsTotal").textContent = st.alerts_total ?? 0;
    const tgt = data.targets || {};
    const tgtText = Object.entries(tgt).map(([k,v]) => k + " " + Math.round(v*100) + "%").join(", ");
    document.getElementById("targets").textContent = "targets: " + (tgtText || "none");
    renderAnimals(data.counts || {}, tgt);
    renderAlerts(data.alerts || []);
    renderSnapshot(data.alerts || []);
  } catch (e) {
    const pill = document.getElementById("pill");
    pill.className = "pill offline";
    document.getElementById("pillText").textContent = "dashboard error";
  }
}
refresh();
setInterval(refresh, REFRESH_MS);
</script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    data: DashboardData
    refresh_ms: int = 1000

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            html = DASHBOARD_HTML.replace("__REFRESH_MS__", str(self.refresh_ms)).encode("utf-8")
            self._send(200, html, "text/html; charset=utf-8")
            return
        if path == "/api/state":
            body = json.dumps(self.data.build_state()).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")
            return
        if path.startswith("/snapshot/"):
            snap = self.data.snapshot_path(path[len("/snapshot/"):])
            if snap is None:
                self._send(404, b"snapshot not found", "text/plain; charset=utf-8")
                return
            ctype = mimetypes.guess_type(str(snap))[0] or "image/jpeg"
            self._send(200, snap.read_bytes(), ctype)
            return
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        self._send(404, b"not found", "text/plain; charset=utf-8")


def make_server(host: str, port: int, log_dir: Path, snapshot_dir: Path, limit: int = 20, refresh_ms: int = 1000):
    data = DashboardData(log_dir, snapshot_dir, limit=limit)

    class Handler(DashboardHandler):
        pass

    Handler.data = data
    Handler.refresh_ms = max(250, int(refresh_ms))
    return ThreadingHTTPServer((host, int(port)), Handler)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Small local web dashboard for Wildlife Alert Expo Mode")
    ap.add_argument("--host", default="127.0.0.1", help="bind address (0.0.0.0 to view from phone on same LAN)")
    ap.add_argument("--port", type=int, default=8080, help="HTTP port")
    ap.add_argument("--log-dir", default=str(BASE_DIR / "logs"), help="app log directory containing alerts.csv and live_status.json")
    ap.add_argument("--snapshot-dir", default=str(BASE_DIR / "snapshots"), help="app snapshot directory")
    ap.add_argument("--limit", type=int, default=20, help="recent alerts to show")
    ap.add_argument("--refresh-ms", type=int, default=1000, help="browser refresh interval (ms)")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    server = make_server(args.host, args.port, Path(args.log_dir), Path(args.snapshot_dir), args.limit, args.refresh_ms)
    print(f"Dashboard: http://{args.host}:{args.port}/  (Ctrl+C to stop)", flush=True)
    print(f"Reading: {args.log_dir}/live_status.json and alerts.csv | snapshots: {args.snapshot_dir}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped dashboard.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
