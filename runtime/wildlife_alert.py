#!/usr/bin/env python3
"""Wildlife Intrusion Detection and Alert System.

Smartphone-as-camera + laptop YOLOv8n inference for low-cost early warning.

Features
--------
* Phone camera over ADB (scrcpy camera source) or optional webcam / MJPEG /
  still-image sources.
* Three switchable profiles:
    - monkey  : custom YOLOv8n detector (Monkey, Human); alerts on Monkey only
    - animals : COCO YOLOv8n detector restricted to selected wild/domestic
                animals; alerts on those classes only, person ignored
    - combined: runs both monkey and animals models on every frame; alerts on
                Monkey or any of the selected animals, ignoring Human/person
* Multi-frame confirmation (default: 3 of last 5 frames) and per-species
  cooldown (default 10 s).
* On-screen alert banner, audible beep, CSV event log, JPEG snapshot per event.
* Human / person detections are shown as ignored and NEVER trigger an alert.
* Field controls for touchscreen-only or phone-only use: large on-screen
  profile buttons and Snapshot button, plus phone hardware volume keys
  (VOLUME UP = next profile, VOLUME DOWN = previous profile) read over ADB.
* USB or fully wireless operation: ADB can run over the phone's own Wi-Fi
  hotspot (``--hotspot`` connects to the hotspot gateway on TCP 5555).
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime as dt
import io
import json
import math
import os
import queue
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections import deque
from pathlib import Path

# OpenCV's bundled Qt can lack the Wayland plugin; use XWayland/X11 when a
# display is available (same approach as detect_webcam.py).
if os.environ.get("DISPLAY") and (
    os.environ.get("XDG_SESSION_TYPE") == "wayland"
    or "wayland" in os.environ.get("QT_QPA_PLATFORM", "")
):
    os.environ["QT_QPA_PLATFORM"] = "xcb"

import cv2
import numpy as np
import onnxruntime as ort

# Small draw/resize operations do not benefit from OpenCV's worker pool, and
# its spinning threads compete with inference and the camera pipeline.
cv2.setNumThreads(1)

from dashboard import (
    DEFAULT_DASHBOARD_PORT,
    DashboardServer,
    DashboardState,
    dashboard_urls,
    remove_adb_reverse,
    setup_adb_reverse,
)
from detect_webcam import COCO_NAMES, infer
from esp32_feed import MJPEGSource, SnapshotSource
from field_controls import (
    PhoneKeyListener,
    TouchLayout,
    build_touch_layout,
    cycle_profile,
    hit_test_touch,
)
from phone_camera import PhoneCamera
from wireless_adb import DEFAULT_ADB_PORT, connect_hotspot

BASE_DIR = Path(__file__).resolve().parent
WINDOW_TITLE = "Wildlife Intrusion Detection and Alert System"
CSV_HEADER = [
    "timestamp",
    "event_id",
    "profile",
    "species",
    "confidence",
    "latency_ms",
    "frame_index",
    "snapshot",
]


@dataclasses.dataclass(frozen=True)
class ModelSpec:
    model: str
    imgsz: int


@dataclasses.dataclass(frozen=True)
class Profile:
    key: str
    label: str
    model: str
    imgsz: int
    target_classes: tuple[str, ...]
    ignored_classes: tuple[str, ...]
    description: str
    extra_models: tuple[ModelSpec, ...] = ()


ANIMAL_CLASSES = (
    "dog",
    "cat",
    "bird",
    "cow",
    "elephant",
    "sheep",
    "horse",
    "bear",
    "zebra",
    "giraffe",
)

PROFILES: dict[str, Profile] = {
    "monkey": Profile(
        key="monkey",
        label="Monkey Watch",
        model="monkey_yolov8n_416.onnx",
        imgsz=416,
        target_classes=("Monkey",),
        ignored_classes=("Human",),
        description="Custom YOLOv8n model (Monkey / Human), 416 px input",
    ),
    "animals": Profile(
        key="animals",
        label="Animal Watch",
        model="yolov8n.onnx",
        imgsz=640,
        target_classes=ANIMAL_CLASSES,
        ignored_classes=("person",),
        description="COCO YOLOv8n restricted to selected animal classes, 640 px input",
    ),
    "combined": Profile(
        key="combined",
        label="Monkey + Animals",
        model="monkey_yolov8n_416.onnx",
        imgsz=416,
        target_classes=("Monkey",) + ANIMAL_CLASSES,
        ignored_classes=("Human", "person"),
        description=(
            "Combined: custom Monkey/Human model + COCO animal model on every frame"
        ),
        extra_models=(ModelSpec("yolov8n.onnx", 640),),
    ),
}


@dataclasses.dataclass(frozen=True)
class ExperimentProfile:
    """Named trial preset with its own detector config and metadata."""

    key: str
    label: str
    description: str
    condition: str
    base_profile: str
    profile: Profile
    conf: float = 0.40
    iou: float = 0.45
    hits: int = 3
    window: int = 5
    cooldown: float = 10.0


def _make_experiment(
    key: str,
    label: str,
    description: str,
    condition: str,
    base_profile: str,
    *,
    model: str | None = None,
    imgsz: int | None = None,
    extra_models: tuple[ModelSpec, ...] | None = None,
    conf: float = 0.40,
    iou: float = 0.45,
    hits: int = 3,
    window: int = 5,
    cooldown: float = 10.0,
) -> ExperimentProfile:
    base = PROFILES[base_profile]
    profile = Profile(
        key=key,
        label=label,
        model=model if model is not None else base.model,
        imgsz=imgsz if imgsz is not None else base.imgsz,
        target_classes=base.target_classes,
        ignored_classes=base.ignored_classes,
        description=description,
        extra_models=base.extra_models if extra_models is None else extra_models,
    )
    return ExperimentProfile(
        key=key,
        label=label,
        description=description,
        condition=condition,
        base_profile=base_profile,
        profile=profile,
        conf=conf,
        iou=iou,
        hits=hits,
        window=window,
        cooldown=cooldown,
    )


# Separate from the three live demo PROFILES so field controls/dashboard stay
# unchanged.  Selecting one with --experiment locks the run to that preset.
EXPERIMENT_PROFILES: dict[str, ExperimentProfile] = {
    "exp_monkey_416": _make_experiment(
        "exp_monkey_416",
        "Exp: Monkey 416",
        "Monkey Watch baseline: custom Monkey/Human model at 416 px",
        "Positive/negative tabletop trials + 416-vs-640 comparison (baseline)",
        "monkey",
    ),
    "exp_monkey_640": _make_experiment(
        "exp_monkey_640",
        "Exp: Monkey 640",
        "Monkey Watch higher resolution: custom Monkey/Human model at 640 px",
        "416-vs-640 comparison (higher resolution, slower)",
        "monkey",
        model="monkey_yolov8n.onnx",
        imgsz=640,
    ),
    "exp_monkey_320": _make_experiment(
        "exp_monkey_320",
        "Exp: Monkey 320",
        "Monkey Watch fast variant: custom Monkey/Human model at 320 px",
        "Optional speed/accuracy reference (fastest monkey model)",
        "monkey",
        model="monkey_yolov8n_320.onnx",
        imgsz=320,
    ),
    "exp_animals_640": _make_experiment(
        "exp_animals_640",
        "Exp: Animals 640",
        "COCO YOLOv8n restricted to selected animal classes at 640 px",
        "Secondary animal pilot + human/person suppression (person ignored)",
        "animals",
    ),
    "exp_combined_416_640": _make_experiment(
        "exp_combined_416_640",
        "Exp: Combined 416+640",
        "Combined Monkey (416 px) + COCO animals (640 px) on every frame",
        "Combined multi-species and latency check (current combined config)",
        "combined",
    ),
    "exp_combined_640_640": _make_experiment(
        "exp_combined_640_640",
        "Exp: Combined 640+640",
        "Combined Monkey (640 px) + COCO animals (640 px) on every frame",
        "Combined higher-resolution monkey comparison",
        "combined",
        model="monkey_yolov8n.onnx",
        imgsz=640,
    ),
}


@dataclasses.dataclass
class Detection:
    box: np.ndarray
    species: str
    conf: float
    ignored: bool = False


# --------------------------------------------------------------------------- model
class Detector:
    """YOLOv8n ONNX detector for one profile."""

    def __init__(
        self,
        profile: Profile,
        model_path: Path,
        imgsz: int,
        conf: float = 0.40,
        iou: float = 0.45,
        threads: int = 4,
    ):
        if not model_path.exists():
            raise FileNotFoundError(f"Model not found: {model_path}")
        self.profile = profile
        self.model_path = model_path
        self.imgsz = int(imgsz)
        self.conf = float(conf)
        self.iou = float(iou)

        options = ort.SessionOptions()
        options.intra_op_num_threads = int(threads)
        options.inter_op_num_threads = 1
        # Critical for low latency: ORT worker threads spin-wait between runs
        # by default, burning all CPU cores while the app waits for the next
        # camera frame and starving the camera/decoder/display pipeline.
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        options.add_session_config_entry("session.inter_op.allow_spinning", "0")
        self.session = ort.InferenceSession(
            str(model_path), options, providers=["CPUExecutionProvider"]
        )
        self.names = self._load_names()
        self.target_set = set(profile.target_classes)
        self.ignored_set = set(profile.ignored_classes)

    def _load_names(self) -> list[str]:
        names_file = Path(str(self.model_path) + ".names")
        if names_file.exists():
            raw = names_file.read_text().replace("\n", ",")
            names = [n.strip() for n in raw.split(",") if n.strip()]
            if names:
                return names
        out_shape = self.session.get_outputs()[0].shape
        nc = None
        if out_shape and len(out_shape) > 1 and out_shape[1] is not None:
            nc = int(out_shape[1]) - 4
        if nc == 80:
            return list(COCO_NAMES)
        if nc is not None and nc > 0:
            return [f"class_{i}" for i in range(nc)]
        return list(COCO_NAMES)

    def detect(self, frame: np.ndarray) -> list[Detection]:
        raw = infer(self.session, frame, self.imgsz, self.conf, self.iou)
        detections: list[Detection] = []
        for box, cls_id, conf in raw:
            species = self.names[cls_id] if 0 <= cls_id < len(self.names) else f"class_{cls_id}"
            if species in self.target_set:
                detections.append(Detection(box=box, species=species, conf=float(conf), ignored=False))
            elif species in self.ignored_set:
                detections.append(Detection(box=box, species=species, conf=float(conf), ignored=True))
        return detections


class CombinedDetector:
    """Run several single-model Detectors on every frame and merge results."""

    def __init__(self, detectors: list[Detector] | tuple[Detector, ...]):
        if not detectors:
            raise ValueError("CombinedDetector needs at least one detector")
        self.detectors = tuple(detectors)
        self.profile = self.detectors[0].profile
        self.imgsz = tuple(d.imgsz for d in self.detectors)

    def detect(self, frame: np.ndarray) -> list[Detection]:
        detections: list[Detection] = []
        for detector in self.detectors:
            detections.extend(detector.detect(frame))
        return detections


# ------------------------------------------------------------------- alert logic
class ConfirmationTracker:
    """Temporal confirmation: target present in >= hits of last window frames."""

    def __init__(
        self,
        target_classes: tuple[str, ...] | list[str],
        window: int = 5,
        hits: int = 3,
        cooldown: float = 10.0,
    ):
        if window < 1:
            raise ValueError("window must be >= 1")
        if hits < 1:
            raise ValueError("hits must be >= 1")
        if hits > window:
            raise ValueError("hits cannot exceed window")
        self.target_classes = tuple(target_classes)
        self.window = int(window)
        self.hits = int(hits)
        self.cooldown = float(cooldown)
        self.histories: dict[str, deque[bool]] = {
            c: deque(maxlen=self.window) for c in self.target_classes
        }
        self.confirmed: set[str] = set()
        self.last_alert: dict[str, float] = {}

    def update(self, present: set[str] | dict[str, float], now: float) -> list[str]:
        """Update histories for one frame; return newly-confirmed species to alert."""
        triggered: list[str] = []
        new_confirmed: set[str] = set()
        for c in self.target_classes:
            hist = self.histories[c]
            hist.append(c in present)
            if sum(hist) >= self.hits:
                new_confirmed.add(c)

        for c in new_confirmed:
            if c not in self.confirmed:
                last = self.last_alert.get(c)
                if last is None or now - last >= self.cooldown:
                    triggered.append(c)
                    self.last_alert[c] = now

        self.confirmed = new_confirmed
        return triggered

    def reset(self) -> None:
        for hist in self.histories.values():
            hist.clear()
        self.confirmed.clear()
        self.last_alert.clear()


# ------------------------------------------------------------------------- log
_LOG_FLUSH = object()
_LOG_STOP = object()


def _now_iso_ms() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="milliseconds")


def _json_default(obj):
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


class EventLogger:
    """Append-only logger that never truncates existing logs.

    - ``alerts.csv`` keeps the original alert summary schema and is appended
      synchronously (alerts are rare, so CSV rows are immediately durable).
    - ``frames.jsonl`` records one JSON object per processed frame: every
      detection (including ignored Human/person detections and boxes), target
      and ignored score maps, confirmed/banner state, FPS, latency, triggered
      alerts and snapshot links.
    - ``events.jsonl`` records session start/end, profile switches, manual
      snapshots, alerts, dashboard/touch/phone/keyboard sources, and errors.

    JSONL writes are queued to a background writer thread and flushed in
    batches, so per-frame logging does not block inference.  All files are
    opened in append mode; snapshot filenames are claimed with ``O_EXCL`` so
    two runs can never overwrite an existing snapshot.
    """

    def __init__(self, log_dir: Path, snapshot_dir: Path):
        self.log_dir = Path(log_dir)
        self.snapshot_dir = Path(snapshot_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.csv_path = self.log_dir / "alerts.csv"
        self.frames_path = self.log_dir / "frames.jsonl"
        self.events_path = self.log_dir / "events.jsonl"
        self._ensure_alert_csv()
        self._ensure_newline(self.frames_path)
        self._ensure_newline(self.events_path)

        now = dt.datetime.now().astimezone()
        self.started_at = now.isoformat(timespec="seconds")
        self.run_token = secrets.token_hex(3)
        self.session_id = f"{now.strftime('%Y%m%d_%H%M%S')}_{self.run_token}"
        self.counter = 0

        self._csv_lock = threading.Lock()
        self._close_lock = threading.Lock()
        self._queue: queue.Queue = queue.Queue()
        self._closed = False
        self._write_error: str | None = None
        self._writer: threading.Thread | None = threading.Thread(
            target=self._writer_loop,
            name="wildlife-log-writer",
            daemon=True,
        )
        self._writer.start()

    def _ensure_alert_csv(self) -> None:
        try:
            fd = os.open(self.csv_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            if self.csv_path.stat().st_size == 0:
                with open(self.csv_path, "a", newline="", encoding="utf-8") as fh:
                    csv.writer(fh).writerow(CSV_HEADER)
                    fh.flush()
            else:
                self._ensure_newline(self.csv_path)
            return
        try:
            with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerow(CSV_HEADER)
                fh.flush()
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise

    @staticmethod
    def _ensure_newline(path: Path) -> None:
        """Make an existing append-only file end with a newline, never truncating."""
        try:
            if path.stat().st_size <= 0:
                return
            with open(path, "rb+") as fh:
                fh.seek(-1, os.SEEK_END)
                if fh.read(1) != b"\n":
                    fh.write(b"\n")
                    fh.flush()
        except OSError:
            pass

    @property
    def write_error(self) -> str | None:
        return self._write_error

    def new_event_id(self) -> str:
        self.counter += 1
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{stamp}_{self.run_token}_{self.counter:03d}"

    def _write_jpeg_exclusive(
        self, frame: np.ndarray, base_path: Path, quality: int = 92
    ) -> Path:
        """Encode and write a JPEG without ever replacing an existing file."""
        ok, buf = cv2.imencode(
            ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)]
        )
        if not ok:
            raise RuntimeError(f"Could not encode JPEG snapshot: {base_path}")
        data = buf.tobytes()
        base_path = Path(base_path)
        suffix = base_path.suffix or ".jpg"
        stem = base_path.stem
        parent = base_path.parent
        for index in range(1, 10000):
            name = f"{stem}{suffix}" if index == 1 else f"{stem}_{index}{suffix}"
            candidate = parent / name
            try:
                fd = os.open(
                    candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644
                )
            except FileExistsError:
                continue
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                    fh.flush()
            except Exception:
                try:
                    candidate.unlink()
                except OSError:
                    pass
                raise
            return candidate
        raise RuntimeError(f"Could not find a free snapshot filename for {base_path}")

    def save_snapshot(
        self, frame: np.ndarray, event_id: str, profile_key: str, species: list[str]
    ) -> Path:
        safe_species = "+".join(species).replace(" ", "_") or "target"
        base = self.snapshot_dir / f"{event_id}_{profile_key}_{safe_species}.jpg"
        return self._write_jpeg_exclusive(frame, base)

    def save_manual_snapshot(self, frame: np.ndarray, profile_key: str) -> Path:
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        base = (
            self.snapshot_dir
            / f"manual_{stamp}_{self.run_token}_{profile_key}.jpg"
        )
        return self._write_jpeg_exclusive(frame, base)

    def log_alert(
        self,
        event_id: str,
        profile_key: str,
        species_conf: dict[str, float],
        latency_ms: float,
        frame_index: int,
        snapshot_path: Path,
    ) -> None:
        timestamp = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        buf = io.StringIO()
        writer = csv.writer(buf)
        for species, conf in species_conf.items():
            writer.writerow(
                [
                    timestamp,
                    event_id,
                    profile_key,
                    species,
                    f"{conf:.3f}",
                    f"{latency_ms:.1f}",
                    frame_index,
                    str(snapshot_path),
                ]
            )
        data = buf.getvalue().encode("utf-8")
        with self._csv_lock:
            fd = os.open(
                self.csv_path,
                os.O_WRONLY | os.O_CREAT | os.O_APPEND,
                0o644,
            )
            try:
                view = memoryview(data)
                while view:
                    written = os.write(fd, view)
                    view = view[written:]
            finally:
                os.close(fd)

    def log_event(self, event: str, **fields) -> None:
        record = {
            "type": "event",
            "event": event,
            "timestamp": _now_iso_ms(),
            "session_id": self.session_id,
        }
        record.update(fields)
        self._enqueue("event", record)

    def log_frame(self, **fields) -> None:
        record = {
            "type": "frame",
            "timestamp": _now_iso_ms(),
            "session_id": self.session_id,
        }
        record.update(fields)
        self._enqueue("frame", record)

    def _enqueue(self, stream: str, record: dict) -> None:
        if self._closed:
            return
        self._queue.put((stream, record))

    def _writer_loop(self) -> None:
        try:
            frames_fh = open(self.frames_path, "ab")
            events_fh = open(self.events_path, "ab")
        except OSError as exc:
            self._write_error = f"{type(exc).__name__}: {exc}"
            return
        try:
            while True:
                kind, payload = self._queue.get()
                if kind is _LOG_STOP:
                    break
                if kind is _LOG_FLUSH:
                    payload.set()
                    continue
                batch = [(kind, payload)]
                flush_events: list[threading.Event] = []
                stop_after = False
                while len(batch) < 512:
                    try:
                        nxt_kind, nxt_payload = self._queue.get_nowait()
                    except queue.Empty:
                        break
                    if nxt_kind is _LOG_FLUSH:
                        flush_events.append(nxt_payload)
                        break
                    if nxt_kind is _LOG_STOP:
                        stop_after = True
                        break
                    batch.append((nxt_kind, nxt_payload))

                frame_chunks: list[bytes] = []
                event_chunks: list[bytes] = []
                for stream, record in batch:
                    try:
                        line = (
                            json.dumps(
                                record,
                                ensure_ascii=False,
                                separators=(",", ":"),
                                default=_json_default,
                            )
                            + "\n"
                        ).encode("utf-8")
                    except (TypeError, ValueError) as exc:
                        self._write_error = f"JSON serialize failed: {exc}"
                        continue
                    if stream == "frame":
                        frame_chunks.append(line)
                    else:
                        event_chunks.append(line)
                try:
                    if frame_chunks:
                        frames_fh.write(b"".join(frame_chunks))
                        frames_fh.flush()
                    if event_chunks:
                        events_fh.write(b"".join(event_chunks))
                        events_fh.flush()
                except OSError as exc:
                    self._write_error = f"{type(exc).__name__}: {exc}"
                for event_done in flush_events:
                    event_done.set()
                if stop_after:
                    break
        finally:
            for fh in (frames_fh, events_fh):
                try:
                    fh.close()
                except OSError:
                    pass

    def flush(self, timeout: float = 5.0) -> bool:
        """Wait until all records queued so far have been written and flushed."""
        writer = self._writer
        if writer is None or not writer.is_alive():
            return False
        done = threading.Event()
        self._queue.put((_LOG_FLUSH, done))
        deadline = time.monotonic() + max(0.0, timeout)
        while not done.is_set() and writer.is_alive():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            done.wait(min(0.1, remaining))
        return done.is_set()

    def close(self, timeout: float = 5.0) -> None:
        """Drain queued records, flush, and stop the background writer."""
        with self._close_lock:
            self._closed = True
            writer = self._writer
            if writer is None:
                return
            if writer.is_alive():
                done = threading.Event()
                self._queue.put((_LOG_FLUSH, done))
                deadline = time.monotonic() + max(0.0, timeout)
                while not done.is_set() and writer.is_alive():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    done.wait(min(0.1, remaining))
                if writer.is_alive():
                    self._queue.put((_LOG_STOP, None))
                    writer.join(timeout=max(0.1, deadline - time.monotonic()))
            self._writer = None

    def __enter__(self) -> "EventLogger":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


# ------------------------------------------------------------------------ audio
class BeepPlayer:
    """Non-blocking alert beep using paplay / pw-play / aplay if available."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.cmd = None
        self.wav_path = None
        self.procs: list[subprocess.Popen] = []
        if not enabled:
            return
        for name in ("paplay", "pw-play", "aplay"):
            path = shutil.which(name)
            if path:
                self.cmd = (name, path)
                break
        if self.cmd:
            self.wav_path = Path(tempfile.gettempdir()) / "wildlife_alert_beep.wav"
            self._ensure_wav()

    def _ensure_wav(self) -> None:
        if self.wav_path and self.wav_path.exists():
            return
        sr = 44100

        def tone(freq: float, dur: float, amp: float = 0.35) -> list[float]:
            n = int(sr * dur)
            return [amp * math.sin(2.0 * math.pi * freq * i / sr) for i in range(n)]

        samples = tone(880.0, 0.14) + [0.0] * int(sr * 0.045) + tone(1320.0, 0.18)
        with wave.open(str(self.wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            frames = b"".join(int(max(-1.0, min(1.0, s)) * 32767).to_bytes(2, "little", signed=True) for s in samples)
            wf.writeframes(frames)

    def trigger(self) -> None:
        if not self.enabled:
            return
        # reap any finished players
        self.procs = [p for p in self.procs if p.poll() is None]
        if not self.cmd or not self.wav_path:
            print("\a", end="", flush=True)
            return
        name, path = self.cmd
        args = [path, "-q", str(self.wav_path)] if name == "aplay" else [path, str(self.wav_path)]
        try:
            self.procs.append(
                subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            )
        except OSError:
            print("\a", end="", flush=True)


# ----------------------------------------------------------------------- sources
class ImageSource:
    def __init__(self, path: str):
        self.frame = cv2.imread(path)
        if self.frame is None:
            raise RuntimeError(f"Cannot read image: {path}")
        self.path = path

    def read(self):
        return True, self.frame.copy()

    def release(self):
        pass


class CvVideoSource:
    def __init__(self, index: int = 0, width: int = 640, height: int = 480):
        self.cap = cv2.VideoCapture(index, cv2.CAP_V4L2)
        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open laptop camera /dev/video{index}")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def read(self):
        ok, frame = self.cap.read()
        return (True, frame) if ok and frame is not None else (False, None)

    def release(self):
        self.cap.release()


def open_source(args):
    if args.source == "phone":
        return PhoneCamera(
            serial=args.serial,
            camera_id=args.camera_id,
            width=args.width,
            height=args.height,
            fps=args.camera_fps,
            bit_rate=args.bit_rate,
            close_camera_apps=not args.keep_camera_apps,
        )
    if args.source == "image":
        if not args.image:
            raise SystemExit("--image PATH is required with --source image")
        return ImageSource(args.image)
    if args.source == "url":
        if not args.url:
            raise SystemExit("--url URL is required with --source url")
        if args.snapshot or "/capture" in args.url:
            return SnapshotSource(args.url)
        return MJPEGSource(args.url)
    if args.source == "webcam":
        return CvVideoSource(args.webcam_index, args.width, args.height)
    raise SystemExit(f"Unknown source: {args.source}")


# ----------------------------------------------------------------------- drawing
def _draw_button(
    img: np.ndarray,
    rect: tuple[int, int, int, int],
    label: str,
    fill: tuple[int, int, int],
    border: tuple[int, int, int],
    font_scale: float = 0.55,
) -> None:
    x1, y1, x2, y2 = rect
    cv2.rectangle(img, (x1, y1), (x2, y2), fill, -1)
    cv2.rectangle(img, (x1, y1), (x2, y2), border, 2)
    while font_scale > 0.30:
        thickness = 2 if font_scale >= 0.5 else 1
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
        if tw <= (x2 - x1) - 8:
            break
        font_scale -= 0.02
    thickness = 2 if font_scale >= 0.5 else 1
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
    tx = max(x1 + 4, x1 + (x2 - x1 - tw) // 2)
    ty = y1 + (y2 - y1 + th) // 2
    cv2.putText(
        img,
        label,
        (tx, ty),
        cv2.FONT_HERSHEY_SIMPLEX,
        font_scale,
        (255, 255, 255),
        thickness,
        cv2.LINE_AA,
    )


def annotate_frame(
    frame: np.ndarray,
    detections: list[Detection],
    profile_label: str,
    fps: float,
    latency_ms: float,
    banner: dict[str, float] | None,
    display_scale: float = 1.0,
    touch_layout: TouchLayout | None = None,
    profile_buttons: dict[str, str] | None = None,
    active_profile: str | None = None,
    toast: str | None = None,
    help_text: str | None = None,
) -> np.ndarray:
    img = frame.copy()
    alert_active = bool(banner)

    for det in detections:
        x1, y1, x2, y2 = det.box.astype(int)
        h, w = img.shape[:2]
        x1, x2 = max(0, min(w - 1, x1)), max(0, min(w - 1, x2))
        y1, y2 = max(0, min(h - 1, y1)), max(0, min(h - 1, y2))

        if det.ignored:
            color = (150, 150, 150)
            label = f"{det.species} (ignored)"
        else:
            color = (20, 20, 230) if alert_active else (20, 170, 20)
            label = f"{det.species} {det.conf:.0%}"

        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
        ty = y1 - th - 8 if y1 - th - 8 > 0 else y1 + 2
        cv2.rectangle(img, (x1, ty), (x1 + tw + 8, ty + th + baseline + 6), color, -1)
        cv2.putText(
            img,
            label,
            (x1 + 4, ty + th + 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

    h, w = img.shape[:2]
    bar_h = 30
    bottom = 24
    overlay = img.copy()
    cv2.rectangle(overlay, (0, 0), (w, bar_h), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.72, img, 0.28, 0, img)
    status = f"{profile_label}  |  {fps:4.1f} FPS  |  {latency_ms:4.0f} ms"
    cv2.putText(img, status, (10, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (240, 240, 240), 1, cv2.LINE_AA)

    if alert_active and banner:
        species_text = ", ".join(f"{name.upper()} {conf:.0%}" for name, conf in sorted(banner.items(), key=lambda kv: -kv[1]))
        text = f"ALERT: {species_text}"
        banner_h = 46
        # Keep the alert banner above the touch buttons when they are shown.
        bottom_edge = (touch_layout.bar_top - 8) if touch_layout is not None else (h - bottom)
        top = max(bar_h + 4, bottom_edge - banner_h)
        cv2.rectangle(img, (0, top), (w, top + banner_h), (15, 15, 220), -1)
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.85, 2)
        cv2.putText(
            img,
            text,
            (max(8, (w - tw) // 2), top + (banner_h + th) // 2 + 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.85,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

    overlay = img.copy()
    cv2.rectangle(overlay, (0, h - bottom), (w, h), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.65, img, 0.35, 0, img)
    help_line = help_text or (
        "M: Monkey profile   A: Animal profile   B: Combined profile   "
        "S: snapshot   Q: quit"
    )
    help_scale = 0.42
    while help_scale > 0.24 and cv2.getTextSize(help_line, cv2.FONT_HERSHEY_SIMPLEX, help_scale, 1)[0][0] > w - 16:
        help_scale -= 0.02
    cv2.putText(img, help_line, (8, h - 7), cv2.FONT_HERSHEY_SIMPLEX, help_scale, (230, 230, 230), 1, cv2.LINE_AA)

    if touch_layout is not None and profile_buttons:
        for key, rect in touch_layout.profiles.items():
            active = key == active_profile
            _draw_button(
                img,
                rect,
                profile_buttons.get(key, key),
                fill=(18, 115, 184) if active else (52, 52, 56),
                border=(255, 255, 255) if active else (185, 185, 185),
                font_scale=0.55,
            )
        _draw_button(
            img,
            touch_layout.snapshot,
            "Snapshot",
            fill=(70, 70, 76),
            border=(185, 185, 185),
            font_scale=0.50,
        )

    if toast:
        toast_scale = 0.56
        (tw, th), _ = cv2.getTextSize(toast, cv2.FONT_HERSHEY_SIMPLEX, toast_scale, 2)
        tx = max(6, (w - tw - 20) // 2)
        ty = bar_h + 8
        cv2.rectangle(img, (tx, ty), (tx + tw + 20, ty + th + 16), (38, 38, 42), -1)
        cv2.rectangle(img, (tx, ty), (tx + tw + 20, ty + th + 16), (18, 115, 184), 2)
        cv2.putText(
            img,
            toast,
            (tx + 10, ty + th + 9),
            cv2.FONT_HERSHEY_SIMPLEX,
            toast_scale,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

    if display_scale != 1.0:
        img = cv2.resize(img, None, fx=display_scale, fy=display_scale, interpolation=cv2.INTER_LINEAR)
    return img


# ------------------------------------------------------------------- dashboard
def dashboard_profile_info(
    profiles: dict[str, Profile] | None = None,
) -> list[dict]:
    """Profile metadata consumed by the phone dashboard."""
    source = PROFILES if profiles is None else profiles
    return [
        {
            "key": p.key,
            "label": p.label,
            "targets": list(p.target_classes),
            "ignored": list(p.ignored_classes),
            "description": p.description,
        }
        for p in source.values()
    ]


def experiment_metadata(
    experiment: ExperimentProfile, trial_condition: str | None = None
) -> dict:
    """JSON-safe metadata describing an experiment preset for session logs."""
    models = [
        {"model": experiment.profile.model, "imgsz": experiment.profile.imgsz}
    ] + [
        {"model": extra.model, "imgsz": extra.imgsz}
        for extra in experiment.profile.extra_models
    ]
    return {
        "key": experiment.key,
        "label": experiment.label,
        "description": experiment.description,
        "condition": experiment.condition,
        "base_profile": experiment.base_profile,
        "models": models,
        "target_classes": list(experiment.profile.target_classes),
        "ignored_classes": list(experiment.profile.ignored_classes),
        "preset": {
            "conf": experiment.conf,
            "iou": experiment.iou,
            "hits": experiment.hits,
            "window": experiment.window,
            "cooldown": experiment.cooldown,
        },
        "trial_condition": trial_condition or None,
    }


def format_experiment_list() -> str:
    """Human-readable table printed by ``--list-experiments``."""
    lines = ["Experiment profiles (use --experiment KEY):"]
    for exp in EXPERIMENT_PROFILES.values():
        model_specs = ", ".join(
            [f"{exp.profile.model}@{exp.profile.imgsz}"]
            + [f"{m.model}@{m.imgsz}" for m in exp.profile.extra_models]
        )
        lines.append(f"  {exp.key} — {exp.label} [base: {exp.base_profile}]")
        lines.append(f"    models: {model_specs}")
        lines.append(f"    targets: {', '.join(exp.profile.target_classes)}")
        lines.append(f"    ignored: {', '.join(exp.profile.ignored_classes)}")
        lines.append(
            f"    thresholds: conf={exp.conf:.2f} iou={exp.iou:.2f} "
            f"confirm={exp.hits}/{exp.window} cooldown={exp.cooldown:.1f}s"
        )
        lines.append(f"    what: {exp.description}")
        lines.append(f"    trials: {exp.condition}")
    return "\n".join(lines)


def encode_dashboard_jpeg(image: np.ndarray, max_width: int = 640, quality: int = 75) -> bytes | None:
    """Downscale + JPEG-encode one annotated preview frame for the dashboard."""
    h, w = image.shape[:2]
    preview = image
    if max_width > 0 and w > max_width:
        new_h = max(1, int(round(h * (max_width / float(w)))))
        preview = cv2.resize(image, (int(max_width), new_h), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", preview, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    if not ok:
        return None
    return buf.tobytes()


# -------------------------------------------------------------------------- main
def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="Wildlife Intrusion Detection and Alert System (YSS-2026)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("--source", choices=["phone", "webcam", "url", "image"], default="phone",
                    help="camera source (default: Android phone over ADB)")
    ap.add_argument("--profile", choices=list(PROFILES), default=argparse.SUPPRESS,
                    help="initial live detection profile (default: monkey; cannot combine with --experiment)")
    ap.add_argument("--experiment", choices=list(EXPERIMENT_PROFILES), default=argparse.SUPPRESS,
                    help="run one locked experiment preset (see --list-experiments)")
    ap.add_argument("--list-experiments", action="store_true",
                    help="list experiment presets with models/targets/thresholds/conditions and exit")
    ap.add_argument("--trial-condition", default=argparse.SUPPRESS,
                    help="free-form trial condition label for --experiment (e.g. positive_0.5m_bright)")
    ap.add_argument("--image", help="still image path for --source image")
    ap.add_argument("--url", help="MJPEG / JPEG URL for --source url")
    ap.add_argument("--snapshot-url", action="store_true",
                    help="treat --url as single-JPEG endpoint")
    ap.add_argument("--webcam-index", type=int, default=0, help="laptop camera index for --source webcam")

    # phone / ADB camera
    ap.add_argument("--serial", help="ADB serial (default: auto)")
    ap.add_argument("--hotspot", action="store_true",
                    help="connect ADB over the phone's Wi-Fi hotspot (auto-detect gateway, port 5555)")
    ap.add_argument("--hotspot-port", type=int, default=DEFAULT_ADB_PORT,
                    help="ADB TCP port used with --hotspot")
    ap.add_argument("--camera-id", type=int, default=0,
                    help="phone camera id (0 = main back camera; see scrcpy --list-cameras)")
    ap.add_argument("--width", type=int, default=640, help="camera width")
    ap.add_argument("--height", type=int, default=480, help="camera height")
    ap.add_argument("--camera-fps", type=int, default=15, help="phone camera capture FPS")
    ap.add_argument("--bit-rate", default="2M", help="scrcpy video bitrate")
    ap.add_argument("--keep-camera-apps", action="store_true",
                    help="do not force-stop camera apps before opening phone camera")

    # model / detection
    ap.add_argument("--model", help="override model path for initial profile/experiment primary model")
    ap.add_argument("--imgsz", type=int, help="override model input size for initial profile/experiment primary model")
    ap.add_argument("--conf", type=float, default=argparse.SUPPRESS,
                    help="confidence threshold (default: 0.40 or experiment preset)")
    ap.add_argument("--iou", type=float, default=argparse.SUPPRESS,
                    help="NMS IoU threshold (default: 0.45 or experiment preset)")
    ap.add_argument("--threads", type=int, default=3,
                    help="ONNX Runtime CPU threads (leave cores for camera/display)")
    ap.add_argument("--window", type=int, default=argparse.SUPPRESS,
                    help="confirmation window in frames (default: 5 or experiment preset)")
    ap.add_argument("--hits", type=int, default=argparse.SUPPRESS,
                    help="required detections in window (default: 3 or experiment preset)")
    ap.add_argument("--cooldown", type=float, default=argparse.SUPPRESS,
                    help="per-species alert cooldown seconds (default: 10.0 or experiment preset)")

    # output / UI
    ap.add_argument("--no-display", action="store_true", help="headless mode (terminal output only)")
    ap.add_argument("--no-sound", action="store_true", help="disable audible beep")
    ap.add_argument("--no-touch-controls", action="store_true",
                    help="hide on-screen touch profile and Snapshot buttons")
    ap.add_argument("--no-phone-keys", action="store_true",
                    help="disable phone volume-key profile switching over ADB")
    ap.add_argument("--display-scale", type=float, default=1.5, help="on-screen video scale")
    ap.add_argument("--dashboard", action="store_true",
                    help="serve the phone-accessible local web dashboard (live preview, profile switch, snapshot, recent alerts)")
    ap.add_argument("--dashboard-port", type=int, default=DEFAULT_DASHBOARD_PORT,
                    help="TCP port for --dashboard (0 chooses a free port)")
    ap.add_argument("--dashboard-host", default="0.0.0.0",
                    help="bind address for --dashboard (0.0.0.0 allows phone access on same Wi-Fi/hotspot)")
    ap.add_argument("--log-dir", default=str(BASE_DIR / "logs"),
                    help="directory for alerts.csv, frames.jsonl and events.jsonl")
    ap.add_argument("--snapshot-dir", default=str(BASE_DIR / "snapshots"), help="directory for alert snapshots")
    ap.add_argument("--max-frames", type=int, default=0, help="stop after N frames (0 = unlimited)")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.list_experiments:
        print(format_experiment_list())
        return 0
    experiment_key = getattr(args, "experiment", None)
    trial_condition = getattr(args, "trial_condition", None)
    profile_arg = getattr(args, "profile", None)
    if experiment_key and profile_arg:
        print(
            "--profile cannot be combined with --experiment "
            "(experiment presets lock the detection profile)",
            file=sys.stderr,
        )
        return 2
    if trial_condition and not experiment_key:
        print("--trial-condition requires --experiment", file=sys.stderr)
        return 2

    experiment = EXPERIMENT_PROFILES[experiment_key] if experiment_key else None
    args.experiment = experiment_key
    args.trial_condition = trial_condition
    args.profile = (
        profile_arg
        if profile_arg is not None
        else (experiment.base_profile if experiment is not None else "monkey")
    )
    preset_defaults = {
        "conf": experiment.conf if experiment is not None else 0.40,
        "iou": experiment.iou if experiment is not None else 0.45,
        "hits": experiment.hits if experiment is not None else 3,
        "window": experiment.window if experiment is not None else 5,
        "cooldown": experiment.cooldown if experiment is not None else 10.0,
    }
    for name, value in preset_defaults.items():
        if not hasattr(args, name):
            setattr(args, name, value)

    if args.display_scale <= 0:
        raise SystemExit("--display-scale must be positive")
    if args.window < 1 or args.hits < 1 or args.hits > args.window:
        raise SystemExit("Require 1 <= --hits <= --window")
    if args.cooldown < 0:
        raise SystemExit("--cooldown must be >= 0")
    if args.dashboard and not (0 <= args.dashboard_port <= 65535):
        raise SystemExit("--dashboard-port must be between 0 and 65535")
    if args.hotspot and args.source != "phone":
        print("--hotspot is only valid with --source phone", file=sys.stderr)
        return 2
    if args.hotspot and args.serial:
        print(
            "--hotspot auto-detects the hotspot gateway; do not combine it with --serial "
            "(use --serial IP:5555 alone to skip auto-detection)",
            file=sys.stderr,
        )
        return 2

    initial_profile_key = experiment.key if experiment is not None else args.profile
    runtime_profiles: dict[str, Profile] = (
        {experiment.key: experiment.profile}
        if experiment is not None
        else dict(PROFILES)
    )
    experiment_info = (
        experiment_metadata(experiment, args.trial_condition)
        if experiment is not None
        else None
    )
    experiment_frame_fields: dict[str, object] = {}
    if experiment is not None:
        experiment_frame_fields["experiment"] = experiment.key
        if args.trial_condition:
            experiment_frame_fields["trial_condition"] = args.trial_condition

    logger = EventLogger(Path(args.log_dir), Path(args.snapshot_dir))

    def log_event(event: str, **fields) -> None:
        if experiment is not None:
            fields.setdefault("experiment", experiment.key)
            if args.trial_condition:
                fields.setdefault("trial_condition", args.trial_condition)
        logger.log_event(event, **fields)

    start_fields: dict[str, object] = {
        "started_at": logger.started_at,
        "source": args.source,
        "initial_profile": initial_profile_key,
        "profile_label": runtime_profiles[initial_profile_key].label,
        "log_dir": str(logger.log_dir),
        "snapshot_dir": str(logger.snapshot_dir),
        "frames_log": str(logger.frames_path),
        "events_log": str(logger.events_path),
        "config": dict(vars(args)),
    }
    if experiment_info is not None:
        start_fields["experiment_info"] = experiment_info
    log_event("session_start", **start_fields)
    beep = BeepPlayer(enabled=not args.no_sound)
    detector_cache: dict[str, Detector | CombinedDetector] = {}

    def close_logs_with_end(
        exit_code_value: int,
        *,
        frames_done: int = 0,
        elapsed_s: float = 0.0,
        alerts_done: int = 0,
        error: str | None = None,
        interrupted: bool = False,
    ) -> None:
        log_event(
            "session_end",
            started_at=logger.started_at,
            frames=frames_done,
            elapsed_s=round(max(elapsed_s, 0.0), 3),
            avg_fps=round(frames_done / elapsed_s, 2) if frames_done and elapsed_s > 0 else 0.0,
            alerts_total=alerts_done,
            exit_code=int(exit_code_value),
            interrupted=bool(interrupted),
            error=error,
        )
        logger.close()

    if args.hotspot:
        try:
            link = connect_hotspot(port=args.hotspot_port)
        except Exception as exc:
            print(f"Phone hotspot ADB connection failed: {exc}", file=sys.stderr)
            log_event(
                "error",
                stage="hotspot",
                error=str(exc),
                error_type=type(exc).__name__,
            )
            close_logs_with_end(1, error=f"hotspot: {exc}")
            return 1
        args.serial = link.serial
        suffix = " (already connected)" if link.already_connected else ""
        print(f"Phone hotspot: ADB connected at {link.serial}{suffix}", flush=True)
        log_event(
            "hotspot_connected",
            gateway=link.gateway,
            port=link.port,
            serial=link.serial,
            already_connected=link.already_connected,
        )

    def get_detector(profile_key: str) -> Detector | CombinedDetector:
        if profile_key in detector_cache:
            return detector_cache[profile_key]
        prof = runtime_profiles[profile_key]
        specs = [(prof.model, prof.imgsz)] + [
            (extra.model, extra.imgsz) for extra in prof.extra_models
        ]
        components: list[Detector] = []
        for index, (model_name, default_imgsz) in enumerate(specs):
            # --model/--imgsz override only the primary model of the initial
            # profile (for combined, that is the monkey component).
            use_override = profile_key == initial_profile_key and index == 0
            model_path = Path(args.model) if (args.model and use_override) else BASE_DIR / model_name
            imgsz = args.imgsz if (args.imgsz and use_override) else default_imgsz
            print(f"Loading {prof.label}: {model_path.name} at {imgsz}px ...", flush=True)
            det = Detector(prof, model_path, imgsz, conf=args.conf, iou=args.iou, threads=args.threads)
            components.append(det)
        detector: Detector | CombinedDetector = (
            components[0] if len(components) == 1 else CombinedDetector(components)
        )
        detector_cache[profile_key] = detector
        return detector

    profile_key = initial_profile_key
    try:
        detector = get_detector(profile_key)
    except Exception as exc:
        print(f"Error loading model: {exc}", file=sys.stderr)
        log_event(
            "error",
            stage="model_load",
            error=str(exc),
            error_type=type(exc).__name__,
        )
        close_logs_with_end(1, error=f"model_load: {exc}")
        return 1

    tracker = ConfirmationTracker(
        runtime_profiles[profile_key].target_classes,
        window=args.window,
        hits=args.hits,
        cooldown=args.cooldown,
    )

    profile_keys = list(runtime_profiles)
    profile_buttons = {key: runtime_profiles[key].label for key in profile_keys}
    touch_enabled = (not args.no_display) and (not args.no_touch_controls)
    phone_keys_enabled = (args.source == "phone") and (not args.no_phone_keys)

    dashboard_state: DashboardState | None = None
    dashboard_server: DashboardServer | None = None
    dashboard_actions: queue.Queue[tuple[str, str]] = queue.Queue()
    dashboard_reverse = False
    if args.dashboard:
        dashboard_state = DashboardState(
            dashboard_profile_info(runtime_profiles),
            Path(args.snapshot_dir),
            source=args.source,
        )
        dashboard_state.set_current_profile(profile_key)
        dashboard_server = DashboardServer(
            dashboard_state,
            dashboard_actions,
            host=args.dashboard_host,
            port=args.dashboard_port,
        )
        try:
            dashboard_server.start()
        except OSError as exc:
            print(
                f"Could not start dashboard on {args.dashboard_host}:{args.dashboard_port}: {exc}",
                file=sys.stderr,
                flush=True,
            )
            log_event(
                "error",
                stage="dashboard_start",
                error=str(exc),
                error_type=type(exc).__name__,
            )
            close_logs_with_end(1, error=f"dashboard_start: {exc}")
            return 1
        port = dashboard_server.port
        host = args.dashboard_host
        if host in ("", "0.0.0.0", "::"):
            print(f"Dashboard (this laptop): http://127.0.0.1:{port}", flush=True)
            for url in dashboard_urls(port, host):
                if url.startswith("http://127.0.0.1"):
                    continue
                print(f"Dashboard (phone on same Wi-Fi/hotspot): {url}", flush=True)
        elif host in ("127.0.0.1", "localhost", "::1"):
            print(f"Dashboard (this laptop): http://127.0.0.1:{port}", flush=True)
        else:
            displayed_host = f"[{host}]" if ":" in host and not host.startswith("[") else host
            print(f"Dashboard: http://{displayed_host}:{port}", flush=True)
        if args.source == "phone":
            dashboard_reverse = setup_adb_reverse(args.serial, port)
            if dashboard_reverse:
                print(
                    f"Dashboard on phone via ADB reverse: http://127.0.0.1:{port}",
                    flush=True,
                )
        print(
            "Dashboard controls: live view, profile buttons, Snapshot, recent alerts.",
            flush=True,
        )

    source = None
    phone_listener: PhoneKeyListener | None = None
    frames = 0
    alerts_total = 0
    start_time = time.perf_counter()
    last_fps_time = start_time
    fps = 0.0
    last_latency_ms = 0.0
    last_console = start_time
    last_banner: dict[str, float] = {}
    banner_until = 0.0
    toast_text = ""
    toast_until = 0.0
    pending_actions: deque[tuple[str, str, str]] = deque()
    snapshot_requests: list[str] = []
    touch_layout: TouchLayout | None = None
    layout_size: tuple[int, int] | None = None
    window_sized = False
    exit_code = 0
    end_time = start_time
    interrupted = False
    error_message: str | None = None

    def switch_profile(
        new_key: str, source: str = "unknown", frame_index: int = 0
    ) -> bool:
        nonlocal profile_key, detector, tracker, last_banner, banner_until, toast_text, toast_until
        if new_key not in runtime_profiles:
            if experiment is not None:
                toast_text = "Experiment profile locked"
                toast_until = time.monotonic() + 1.2
            log_event(
                "profile_switch_unavailable",
                to_profile=new_key,
                source=source,
                frame_index=frame_index,
            )
            return False
        if new_key == profile_key:
            toast_text = f"Profile: {runtime_profiles[new_key].label}"
            toast_until = time.monotonic() + 1.2
            log_event(
                "profile_select",
                from_profile=profile_key,
                to_profile=new_key,
                profile_label=runtime_profiles[new_key].label,
                source=source,
                frame_index=frame_index,
                changed=False,
            )
            return True
        old_key = profile_key
        try:
            new_detector = get_detector(new_key)
        except Exception as exc:
            print(f"\nCould not switch profile: {exc}", file=sys.stderr, flush=True)
            log_event(
                "profile_switch_failed",
                from_profile=old_key,
                to_profile=new_key,
                source=source,
                frame_index=frame_index,
                error=str(exc),
                error_type=type(exc).__name__,
            )
            return False
        detector = new_detector
        profile_key = new_key
        if dashboard_state is not None:
            dashboard_state.set_current_profile(new_key)
        tracker = ConfirmationTracker(
            runtime_profiles[profile_key].target_classes,
            window=args.window,
            hits=args.hits,
            cooldown=args.cooldown,
        )
        last_banner = {}
        banner_until = 0.0
        toast_text = f"Profile: {runtime_profiles[profile_key].label}"
        toast_until = time.monotonic() + 1.6
        print(f"\nSwitched to {runtime_profiles[profile_key].label}", flush=True)
        log_event(
            "profile_switch",
            from_profile=old_key,
            to_profile=new_key,
            profile_label=runtime_profiles[new_key].label,
            source=source,
            frame_index=frame_index,
            changed=True,
        )
        return True

    def save_manual_snapshot(
        annotated_frame: np.ndarray, source: str = "unknown"
    ) -> Path:
        nonlocal toast_text, toast_until
        manual = logger.save_manual_snapshot(annotated_frame, profile_key)
        if dashboard_state is not None:
            dashboard_state.record_snapshot(manual, kind="manual")
        toast_text = "Snapshot saved"
        toast_until = time.monotonic() + 1.5
        print(f"\nSaved manual snapshot: {manual}", flush=True)
        log_event(
            "manual_snapshot",
            snapshot=str(manual),
            snapshot_name=manual.name,
            profile=profile_key,
            profile_label=runtime_profiles[profile_key].label,
            source=source,
            frame_index=frames,
        )
        return manual

    def _handle_terminate(signum, frame):
        raise KeyboardInterrupt

    try:
        signal.signal(signal.SIGTERM, _handle_terminate)
        signal.signal(signal.SIGHUP, _handle_terminate)
    except Exception:
        pass

    try:
        print(f"Opening source: {args.source} ...", flush=True)
        source = open_source(args)
        if args.source == "phone":
            print(
                f"Phone camera ready ({args.width}x{args.height} @ {args.camera_fps} fps, camera {args.camera_id})",
                flush=True,
            )
        if not args.no_display:
            # WINDOW_GUI_NORMAL hides OpenCV's toolbar so the frame (and the
            # touch buttons on it) fills the window cleanly.
            cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_NORMAL | cv2.WINDOW_GUI_NORMAL)
            if touch_enabled:
                def _on_mouse(event, x, y, flags, param):
                    if event != cv2.EVENT_LBUTTONDOWN or touch_layout is None:
                        return
                    # OpenCV reports coordinates in the displayed image space.
                    nx = int(round(x / args.display_scale))
                    ny = int(round(y / args.display_scale))
                    hit = hit_test_touch(touch_layout, nx, ny)
                    if hit is not None:
                        pending_actions.append((hit[0], hit[1], "touch"))

                cv2.setMouseCallback(WINDOW_TITLE, _on_mouse)

        if phone_keys_enabled:
            phone_listener = PhoneKeyListener(serial=args.serial)
            if phone_listener.start():
                print(
                    "Phone keys: VOLUME UP = next profile, VOLUME DOWN = previous profile",
                    flush=True,
                )
            else:
                print(
                    f"Phone volume-key control unavailable: {phone_listener.error}",
                    file=sys.stderr,
                    flush=True,
                )
                log_event(
                    "phone_keys_unavailable",
                    stage="startup",
                    error=str(phone_listener.error),
                )
                phone_keys_enabled = False

        if dashboard_state is not None:
            dashboard_state.set_status("running")

        # Measure processing FPS from here (exclude camera startup / model load).
        start_time = time.perf_counter()
        last_fps_time = start_time
        last_console = start_time

        print(
            f"Profile: {runtime_profiles[profile_key].label} | conf={args.conf} | confirm {args.hits}/{args.window} | "
            f"cooldown={args.cooldown:.1f}s | log={logger.csv_path} | frames={logger.frames_path.name} | "
            f"events={logger.events_path.name}",
            flush=True,
        )
        print("Press Q in the video window to quit (or Ctrl+C in the terminal).", flush=True)
        if touch_enabled:
            print(
                "Touch controls: tap a profile button or Snapshot at the bottom of the video window.",
                flush=True,
            )

        while True:
            if args.max_frames and frames >= args.max_frames:
                break
            ok, frame = source.read()
            if not ok:
                print("Camera frame read failed or timed out.", file=sys.stderr)
                diag = None
                if hasattr(source, "diagnostics"):
                    diag = source.diagnostics()
                    if diag:
                        print(diag, file=sys.stderr)
                if dashboard_state is not None:
                    dashboard_state.set_status("error", "camera frame read failed or timed out")
                error_message = "camera frame read failed or timed out"
                log_event(
                    "error",
                    stage="camera_read",
                    error=error_message,
                    frame_index=frames,
                    diagnostics=diag,
                )
                exit_code = 2
                break

            # Merge phone-dashboard requests (POSTed over HTTP) with touch taps.
            while True:
                try:
                    kind, value = dashboard_actions.get_nowait()
                except queue.Empty:
                    break
                if kind == "profile":
                    pending_actions.append(("profile", value, "dashboard"))
                elif kind == "snapshot":
                    pending_actions.append(("snapshot", "", "dashboard"))

            # Apply touchscreen/dashboard actions queued before inference so a
            # profile switch takes effect on this frame.
            while pending_actions:
                kind, value, action_source = pending_actions.popleft()
                if kind == "profile":
                    switch_profile(value, source=action_source, frame_index=frames)
                elif kind == "snapshot":
                    snapshot_requests.append(action_source)

            # Phone volume keys (background thread -> queue).
            if phone_keys_enabled and phone_listener is not None:
                while True:
                    action = phone_listener.poll()
                    if action is None:
                        break
                    step = 1 if action == "next" else -1
                    switch_profile(
                        cycle_profile(profile_key, profile_keys, step),
                        source="phone_keys",
                        frame_index=frames,
                    )
                if phone_listener.error:
                    print(
                        f"\nPhone volume-key control unavailable: {phone_listener.error}",
                        file=sys.stderr,
                        flush=True,
                    )
                    log_event(
                        "phone_keys_unavailable",
                        stage="runtime",
                        error=str(phone_listener.error),
                        frame_index=frames,
                    )
                    phone_keys_enabled = False

            frames += 1
            t_frame = time.perf_counter()

            frame_h, frame_w = frame.shape[:2]
            if not args.no_display:
                if not window_sized:
                    cv2.resizeWindow(
                        WINDOW_TITLE,
                        max(320, int(round(frame_w * args.display_scale))),
                        max(200, int(round(frame_h * args.display_scale))),
                    )
                    window_sized = True
                if touch_enabled and (touch_layout is None or layout_size != (frame_w, frame_h)):
                    touch_layout = build_touch_layout(frame_w, frame_h, profile_keys)
                    layout_size = (frame_w, frame_h)

            profile = runtime_profiles[profile_key]
            detections = detector.detect(frame)
            best_conf: dict[str, float] = {}
            ignored_conf: dict[str, float] = {}
            for det in detections:
                target_map = ignored_conf if det.ignored else best_conf
                target_map[det.species] = max(target_map.get(det.species, 0.0), det.conf)

            now_mono = time.monotonic()
            triggered = tracker.update(best_conf, now_mono)
            now = time.perf_counter()
            latency_ms = (now - t_frame) * 1000.0
            last_latency_ms = latency_ms
            inst_dt = max(now - last_fps_time, 1e-6)
            inst_fps = 1.0 / inst_dt
            fps = inst_fps if fps == 0 else 0.9 * fps + 0.1 * inst_fps
            last_fps_time = now

            triggered_conf = {s: best_conf[s] for s in triggered if s in best_conf}
            confirmed_conf = {s: best_conf.get(s, 0.0) for s in tracker.confirmed}
            alert_event_id: str | None = None
            alert_snapshot: Path | None = None
            if triggered:
                event_id = logger.new_event_id()
                alert_event_id = event_id
                banner = triggered_conf
                last_banner = dict(triggered_conf)
                banner_until = now_mono + max(1.5, args.cooldown / 5.0)
                beep.trigger()
                alerts_total += len(triggered_conf)
            elif confirmed_conf:
                banner = confirmed_conf
                last_banner = dict(confirmed_conf)
                banner_until = now_mono + 0.5
            elif now_mono < banner_until and last_banner:
                banner = last_banner
            else:
                banner = {}
                last_banner = {}

            if experiment is not None:
                help_line = (
                    "Experiment profile locked | Tap Snapshot | S: snapshot | Q: quit"
                    if touch_enabled
                    else "Experiment profile locked | S: snapshot | Q: quit"
                )
            elif touch_enabled and phone_keys_enabled:
                help_line = "Tap profile or phone VOL +/- | M/A/B keys | S: snapshot | Q: quit"
            elif touch_enabled:
                help_line = "Tap a profile button | M/A/B keys | S: snapshot | Q: quit"
            elif phone_keys_enabled:
                help_line = "Phone VOL +/- switches profile | M/A/B keys | S: snapshot | Q: quit"
            else:
                help_line = None
            toast = toast_text if time.monotonic() < toast_until else None
            annotated = annotate_frame(
                frame,
                detections,
                profile.label,
                fps,
                latency_ms,
                banner,
                display_scale=args.display_scale,
                touch_layout=touch_layout if touch_enabled else None,
                profile_buttons=profile_buttons if touch_enabled else None,
                active_profile=profile_key,
                toast=toast,
                help_text=help_line,
            )

            if triggered:
                # Alert snapshot uses the frame with the red alert banner.
                snap = logger.save_snapshot(annotated, event_id, profile_key, sorted(triggered_conf))
                alert_snapshot = snap
                logger.log_alert(
                    event_id,
                    profile_key,
                    triggered_conf,
                    latency_ms,
                    frames,
                    snap,
                )
                alert_text = ", ".join(f"{s} {triggered_conf[s]:.0%}" for s in sorted(triggered_conf))
                print(
                    f"\n[ALERT] {dt.datetime.now().strftime('%H:%M:%S')} | {profile.label} | "
                    f"{alert_text} | latency {latency_ms:.0f} ms | snapshot {snap}",
                    flush=True,
                )
                log_event(
                    "alert",
                    event_id=event_id,
                    profile=profile_key,
                    profile_label=profile.label,
                    species={s: round(float(c), 4) for s, c in triggered_conf.items()},
                    latency_ms=round(float(latency_ms), 2),
                    fps=round(float(fps), 2),
                    frame_index=frames,
                    snapshot=str(snap),
                    snapshot_name=snap.name,
                    alerts_total=alerts_total,
                    targets={s: round(float(c), 4) for s, c in best_conf.items()},
                    ignored={s: round(float(c), 4) for s, c in ignored_conf.items()},
                )
                if dashboard_state is not None:
                    dashboard_state.record_alert(
                        {
                            "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                            "event_id": event_id,
                            "profile": profile_key,
                            "profile_label": profile.label,
                            "species": triggered_conf,
                            "latency_ms": latency_ms,
                            "frame_index": frames,
                            "snapshot": snap,
                            "alerts_total": alerts_total,
                        }
                    )

            manual_snaps: list[Path] = []
            for request_source in snapshot_requests:
                manual_snaps.append(save_manual_snapshot(annotated, source=request_source))
            snapshot_requests.clear()

            detection_records = [
                {
                    "species": det.species,
                    "confidence": round(float(det.conf), 4),
                    "ignored": bool(det.ignored),
                    "box": [
                        round(float(v), 1)
                        for v in np.asarray(det.box).reshape(-1)[:4]
                    ],
                }
                for det in detections
            ]
            logger.log_frame(
                frame_index=frames,
                profile=profile_key,
                profile_label=profile.label,
                source=args.source,
                fps=round(float(fps), 3),
                latency_ms=round(float(latency_ms), 3),
                frame_width=frame_w,
                frame_height=frame_h,
                detections=detection_records,
                targets={s: round(float(c), 4) for s, c in best_conf.items()},
                ignored={s: round(float(c), 4) for s, c in ignored_conf.items()},
                confirmed=sorted(tracker.confirmed),
                banner={s: round(float(c), 4) for s, c in banner.items()},
                triggered=sorted(triggered_conf),
                alert_event_id=alert_event_id,
                alert_snapshot=str(alert_snapshot) if alert_snapshot else None,
                manual_snapshots=[str(p) for p in manual_snaps],
                alerts_total=alerts_total,
                dropped_frames=int(getattr(source, "dropped_frames", 0)),
                **experiment_frame_fields,
            )

            if dashboard_state is not None:
                dashboard_state.update_frame(
                    profile_key=profile_key,
                    fps=fps,
                    latency_ms=latency_ms,
                    frame_index=frames,
                    targets=best_conf,
                    ignored=ignored_conf,
                    banner=banner,
                    confirmed=tracker.confirmed,
                    alerts_total=alerts_total,
                    jpeg=encode_dashboard_jpeg(annotated),
                )

            if args.no_display:
                if now - last_console >= 1.0 or triggered or frames == 1:
                    target_summary = ", ".join(
                        f"{s} {c:.0%}" for s, c in sorted(best_conf.items(), key=lambda kv: -kv[1])
                    )
                    if not target_summary:
                        target_summary = "none"
                    drops = int(getattr(source, "dropped_frames", 0))
                    drop_text = f" | dropped {drops}" if drops else ""
                    print(
                        f"{profile.label} | {fps:4.1f} FPS | {latency_ms:4.0f} ms | targets: {target_summary}{drop_text}",
                        flush=True,
                    )
                    last_console = now
            else:
                cv2.imshow(WINDOW_TITLE, annotated)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if key in (ord("s"), ord("S")):
                    save_manual_snapshot(annotated, source="keyboard")
                if key in (ord("m"), ord("M")):
                    switch_profile("monkey", source="keyboard", frame_index=frames)
                if key in (ord("a"), ord("A")):
                    switch_profile("animals", source="keyboard", frame_index=frames)
                if key in (ord("b"), ord("B")):
                    switch_profile("combined", source="keyboard", frame_index=frames)

    except KeyboardInterrupt:
        interrupted = True
        print("\nInterrupted by user.", flush=True)
    except Exception as exc:
        error_message = f"{type(exc).__name__}: {exc}"
        print(f"\nError: {exc}", file=sys.stderr)
        if dashboard_state is not None:
            dashboard_state.set_status("error", str(exc))
        log_event(
            "error",
            stage="runtime",
            error=str(exc),
            error_type=type(exc).__name__,
            frame_index=frames,
        )
        exit_code = 1
    finally:
        end_time = time.perf_counter()
        if dashboard_state is not None and exit_code == 0:
            dashboard_state.set_status("stopped")
        if phone_listener is not None:
            try:
                phone_listener.close()
            except Exception:
                pass
        if source is not None:
            try:
                source.release()
            except Exception:
                pass
        if dashboard_server is not None:
            if dashboard_reverse:
                try:
                    remove_adb_reverse(args.serial, dashboard_server.port)
                except Exception:
                    pass
            try:
                dashboard_server.stop()
            except Exception:
                pass
        if not args.no_display:
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass
        close_logs_with_end(
            exit_code,
            frames_done=frames,
            elapsed_s=max(end_time - start_time, 0.0),
            alerts_done=alerts_total,
            error=error_message,
            interrupted=interrupted,
        )

    elapsed = max(end_time - start_time, 1e-6)
    print(
        f"\nSummary: {frames} frames in {elapsed:.1f}s ({frames / elapsed:.1f} FPS avg) | "
        f"{alerts_total} alert event(s) | log: {logger.csv_path} | "
        f"frames: {logger.frames_path} | events: {logger.events_path}",
        flush=True,
    )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
