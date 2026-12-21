#!/usr/bin/env python3
"""Wildlife Intrusion Detection and Alert System.

Smartphone-as-camera + laptop YOLOv8n inference for low-cost early warning.

Features
--------
* Phone camera over ADB (scrcpy camera source) or optional webcam / MJPEG /
  still-image sources.
* Two switchable profiles:
    - monkey : custom YOLOv8n detector (Monkey, Human); alerts on Monkey only
    - animals: COCO YOLOv8n detector restricted to selected wild/domestic
               animals; alerts on those classes only, person ignored
* Multi-frame confirmation (default: 3 of last 5 frames) and per-species
  cooldown (default 10 s).
* On-screen alert banner, audible beep, CSV event log, JPEG snapshot per event.
* Human / person detections are shown as ignored and NEVER trigger an alert.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime as dt
import json
import math
import os
import queue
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

from detect_webcam import COCO_NAMES, infer
from esp32_feed import MJPEGSource, SnapshotSource
from phone_camera import PhoneCamera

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
class Profile:
    key: str
    label: str
    model: str
    imgsz: int
    target_classes: tuple[str, ...]
    ignored_classes: tuple[str, ...]
    description: str
    extra_model: str | None = None
    extra_imgsz: int | None = None
    primary_min_conf: float = 0.0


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
        target_classes=(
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
        ),
        ignored_classes=("person",),
        description="COCO YOLOv8n restricted to selected animal classes, 640 px input",
    ),
    "expo": Profile(
        key="expo",
        label="Expo Mode",
        model="monkey_yolov8n_416.onnx",
        imgsz=416,
        target_classes=("Monkey", "cow", "elephant"),
        ignored_classes=("Human", "person"),
        description="Expo mode: Monkey (custom model) + Cow/Elephant (COCO), spoken alerts",
        extra_model="yolov8n.onnx",
        extra_imgsz=640,
        # The small monkey model can score out-of-domain human/elephant images
        # as Monkey at low-to-mid confidence; require a stronger score and let
        # overlapping COCO cow/elephant/person boxes suppress Monkey in expo.
        primary_min_conf=0.70,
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


class EnsembleDetector:
    """Run a primary and a secondary model, merging their detections.

    Used by Expo Mode: the custom monkey model handles Monkey/Human while the
    COCO model handles Cow/Elephant/person.  Each underlying Detector filters
    through the same profile target/ignored sets.
    """

    def __init__(
        self,
        profile: Profile,
        model_path: Path,
        imgsz: int,
        extra_model_path: Path,
        extra_imgsz: int,
        conf: float = 0.40,
        iou: float = 0.45,
        threads: int = 4,
    ):
        self.profile = profile
        self.detectors = [
            Detector(profile, model_path, imgsz, conf=conf, iou=iou, threads=threads),
            Detector(profile, extra_model_path, extra_imgsz, conf=conf, iou=iou, threads=threads),
        ]

    @staticmethod
    def _iou(a: np.ndarray, b: np.ndarray) -> float:
        x1, y1 = max(float(a[0]), float(b[0])), max(float(a[1]), float(b[1]))
        x2, y2 = min(float(a[2]), float(b[2])), min(float(a[3]), float(b[3]))
        inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        area_a = max(0.0, float(a[2] - a[0])) * max(0.0, float(a[3] - a[1]))
        area_b = max(0.0, float(b[2] - b[0])) * max(0.0, float(b[3] - b[1]))
        return inter / max(area_a + area_b - inter, 1e-9)

    def detect(self, frame: np.ndarray) -> list[Detection]:
        primary = self.detectors[0].detect(frame)
        secondary = self.detectors[1].detect(frame)
        # Keep COCO targets (cow/elephant) and ignored people as evidence that
        # an overlapping "Monkey" from the small custom model is a confusion.
        blockers = [
            d
            for d in secondary
            if d.species in ("cow", "elephant") or (d.ignored and d.conf >= 0.50)
        ]
        kept: list[Detection] = []
        for det in primary:
            if det.species == "Monkey":
                if det.conf < self.profile.primary_min_conf:
                    continue
                if any(self._iou(det.box, b.box) >= 0.35 for b in blockers):
                    continue
            kept.append(det)
        kept.extend(secondary)
        return kept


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
class EventLogger:
    def __init__(self, log_dir: Path, snapshot_dir: Path):
        self.log_dir = Path(log_dir)
        self.snapshot_dir = Path(snapshot_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.csv_path = self.log_dir / "alerts.csv"
        if not self.csv_path.exists():
            with open(self.csv_path, "w", newline="") as fh:
                csv.writer(fh).writerow(CSV_HEADER)
        self.counter = 0

    def new_event_id(self) -> str:
        self.counter += 1
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{stamp}_{self.counter:03d}"

    def save_snapshot(self, frame: np.ndarray, event_id: str, profile_key: str, species: list[str]) -> Path:
        safe_species = "+".join(species).replace(" ", "_") or "target"
        path = self.snapshot_dir / f"{event_id}_{profile_key}_{safe_species}.jpg"
        cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        return path

    def save_manual_snapshot(self, frame: np.ndarray, profile_key: str) -> Path:
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        path = self.snapshot_dir / f"manual_{stamp}_{profile_key}.jpg"
        cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        return path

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
        with open(self.csv_path, "a", newline="") as fh:
            writer = csv.writer(fh)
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


class LiveStatusWriter:
    """Atomically write a small JSON snapshot for the web dashboard.

    Writes at most every 0.5 s (or immediately with force=True) so the live
    camera/inference loop is not slowed by disk I/O.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.started_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        self.last_write = 0.0

    def write(self, force: bool = False, **payload) -> None:
        now = time.monotonic()
        if not force and now - self.last_write < 0.5:
            return
        self.last_write = now
        data = {
            "updated": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "started_at": self.started_at,
            **payload,
        }
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            tmp.write_text(json.dumps(data), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass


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

    def trigger(self, species: list[str] | None = None) -> None:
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

    def close(self) -> None:
        for proc in self.procs:
            if proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
        self.procs = []


class SpeechAnnouncer:
    """Non-blocking spoken alert using recorded clips first, then espeak TTS.

    Looks for recorded clips named ``<species>.(mp3|wav|ogg|flac|m4a)`` in
    ``sound_dir`` (e.g. the recorded "Monkey detected" / "cow detected" /
    "elephant detected" clips in ``assets/expo_sounds/``).  Non-WAV clips are
    converted once with ffmpeg into a cached WAV for reliable playback.  If no
    clip exists for a species, espeak-ng/espeak synthesises the phrase offline.
    Playback runs sequentially on a background worker so it never blocks
    inference or the camera loop; terminal bell is the final fallback.
    """

    def __init__(
        self,
        enabled: bool = True,
        species: tuple[str, ...] | list[str] = (),
        rate: int = 150,
        voice: str = "en-us",
        sound_dir: str | Path | None = None,
    ):
        self.enabled = enabled
        self.rate = int(rate)
        self.voice = voice
        self.synth = shutil.which("espeak-ng") or shutil.which("espeak")
        self.ffmpeg = shutil.which("ffmpeg")
        self.sound_dir = Path(sound_dir) if sound_dir else None
        self.recorded: dict[str, Path] = {}
        if self.sound_dir and self.sound_dir.is_dir():
            for clip in sorted(self.sound_dir.iterdir()):
                if clip.suffix.lower() in (".mp3", ".wav", ".ogg", ".flac", ".m4a"):
                    self.recorded.setdefault(clip.stem.lower(), clip)
        self.cmd = None
        self.cache_dir = Path(tempfile.gettempdir()) / "wildlife_alert_speech"
        self.queue: queue.Queue[str | None] = queue.Queue()
        self.thread: threading.Thread | None = None
        if not enabled:
            return
        for name in ("paplay", "pw-play", "aplay"):
            path = shutil.which(name)
            if path:
                self.cmd = (name, path)
                break
        if not self.cmd or (not self.synth and not self.recorded):
            return
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            for name in species:
                try:
                    self._wav_for(name)
                except Exception:
                    pass
        except OSError:
            pass
        self.thread = threading.Thread(target=self._worker, name="alert-speech", daemon=True)
        self.thread.start()

    def _wav_for(self, species: str) -> Path:
        safe = "".join(ch if ch.isalnum() else "_" for ch in species.lower()) or "target"
        clip = self.recorded.get(species.lower())
        if clip is not None:
            if clip.suffix.lower() == ".wav":
                return clip
            cached = self.cache_dir / f"recorded_{safe}.wav"
            if cached.exists() and cached.stat().st_size > 0:
                return cached
            if self.ffmpeg:
                tmp = cached.with_name(f"{cached.stem}.tmp.wav")
                subprocess.run(
                    [
                        self.ffmpeg, "-y", "-loglevel", "error", "-i", str(clip),
                        "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", str(tmp),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                )
                tmp.replace(cached)
                return cached
            return clip
        if not self.synth:
            raise RuntimeError("no recorded clip and no TTS engine")
        path = self.cache_dir / f"{safe}.wav"
        if path.exists() and path.stat().st_size > 0:
            return path
        tmp = path.with_name(f"{path.stem}.tmp.wav")
        phrase = f"{species} detected"
        subprocess.run(
            [self.synth, "-v", self.voice, "-s", str(self.rate), "-w", str(tmp), phrase],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
        tmp.replace(path)
        return path

    def _play(self, wav: Path) -> None:
        if not self.cmd:
            raise OSError("no audio player")
        name, path = self.cmd
        args = [path, "-q", str(wav)] if name == "aplay" else [path, str(wav)]
        subprocess.run(
            args,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )

    def _worker(self) -> None:
        while True:
            species = self.queue.get()
            if species is None:
                return
            try:
                wav = self._wav_for(species)
                self._play(wav)
            except Exception:
                print("\a", end="", flush=True)

    def trigger(self, species: list[str] | None = None) -> None:
        if not self.enabled:
            return
        names = [s for s in (species or []) if s]
        if not self.cmd or not self.thread:
            print("\a", end="", flush=True)
            return
        for name in names:
            self.queue.put(name)

    def close(self) -> None:
        if self.thread is not None:
            self.queue.put(None)
            self.thread.join(timeout=3.0)
            self.thread = None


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
def annotate_frame(
    frame: np.ndarray,
    detections: list[Detection],
    profile_label: str,
    fps: float,
    latency_ms: float,
    banner: dict[str, float] | None,
    display_scale: float = 1.0,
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
        top = h - bottom - banner_h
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
    help_text = "M: Monkey   A: Animal   E: Expo   S: snapshot   Q: quit"
    cv2.putText(img, help_text, (8, h - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 230), 1, cv2.LINE_AA)

    if display_scale != 1.0:
        img = cv2.resize(img, None, fx=display_scale, fy=display_scale, interpolation=cv2.INTER_LINEAR)
    return img


# -------------------------------------------------------------------------- main
def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="Wildlife Intrusion Detection and Alert System (YSS-2026)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("--source", choices=["phone", "webcam", "url", "image"], default="phone",
                    help="camera source (default: Android phone over ADB)")
    ap.add_argument("--profile", choices=list(PROFILES), default="monkey",
                    help="initial detection profile")
    ap.add_argument("--expo", action="store_true",
                    help="Expo Mode: Monkey/Cow/Elephant profile with spoken alerts")
    ap.add_argument("--image", help="still image path for --source image")
    ap.add_argument("--url", help="MJPEG / JPEG URL for --source url")
    ap.add_argument("--snapshot-url", action="store_true",
                    help="treat --url as single-JPEG endpoint")
    ap.add_argument("--webcam-index", type=int, default=0, help="laptop camera index for --source webcam")

    # phone / ADB camera
    ap.add_argument("--serial", help="ADB serial (default: auto)")
    ap.add_argument("--camera-id", type=int, default=0,
                    help="phone camera id (0 = main back camera; see scrcpy --list-cameras)")
    ap.add_argument("--width", type=int, default=640, help="camera width")
    ap.add_argument("--height", type=int, default=480, help="camera height")
    ap.add_argument("--camera-fps", type=int, default=15, help="phone camera capture FPS")
    ap.add_argument("--bit-rate", default="2M", help="scrcpy video bitrate")
    ap.add_argument("--keep-camera-apps", action="store_true",
                    help="do not force-stop camera apps before opening phone camera")

    # model / detection
    ap.add_argument("--model", help="override model path for initial profile")
    ap.add_argument("--imgsz", type=int, help="override model input size for initial profile")
    ap.add_argument("--conf", type=float, default=0.40, help="confidence threshold")
    ap.add_argument("--iou", type=float, default=0.45, help="NMS IoU threshold")
    ap.add_argument("--threads", type=int, default=3,
                    help="ONNX Runtime CPU threads (leave cores for camera/display)")
    ap.add_argument("--window", type=int, default=5, help="confirmation window (frames)")
    ap.add_argument("--hits", type=int, default=3, help="required detections in window")
    ap.add_argument("--cooldown", type=float, default=10.0, help="per-species alert cooldown (seconds)")

    # output / UI
    ap.add_argument("--no-display", action="store_true", help="headless mode (terminal output only)")
    ap.add_argument("--no-sound", action="store_true", help="disable all audible alerts (beep/speech)")
    ap.add_argument("--voice", action="store_true",
                    help="speak detected animal names instead of beeping (default in Expo Mode)")
    ap.add_argument("--voice-rate", type=int, default=150, help="espeak speech rate (words/min)")
    ap.add_argument("--sound-dir", default=str(BASE_DIR / "assets" / "expo_sounds"),
                    help="directory of recorded <animal>.mp3/.wav clips (used before espeak)")
    ap.add_argument("--display-scale", type=float, default=1.5, help="on-screen video scale")
    ap.add_argument("--log-dir", default=str(BASE_DIR / "logs"), help="directory for alerts.csv")
    ap.add_argument("--snapshot-dir", default=str(BASE_DIR / "snapshots"), help="directory for alert snapshots")
    ap.add_argument("--max-frames", type=int, default=0, help="stop after N frames (0 = unlimited)")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.expo:
        args.profile = "expo"
    if args.display_scale <= 0:
        raise SystemExit("--display-scale must be positive")
    if args.window < 1 or args.hits < 1 or args.hits > args.window:
        raise SystemExit("Require 1 <= --hits <= --window")
    if args.cooldown < 0:
        raise SystemExit("--cooldown must be >= 0")

    logger = EventLogger(Path(args.log_dir), Path(args.snapshot_dir))
    status = LiveStatusWriter(Path(args.log_dir) / "live_status.json")
    session_counts: dict[str, int] = {}
    beep = BeepPlayer(enabled=not args.no_sound)
    speech = SpeechAnnouncer(
        enabled=not args.no_sound,
        species=PROFILES["expo"].target_classes,
        rate=args.voice_rate,
        sound_dir=args.sound_dir,
    )
    detector_cache: dict[str, Detector | EnsembleDetector] = {}

    def get_detector(profile_key: str) -> Detector | EnsembleDetector:
        if profile_key in detector_cache:
            return detector_cache[profile_key]
        prof = PROFILES[profile_key]
        model_path = Path(args.model) if (args.model and profile_key == args.profile) else BASE_DIR / prof.model
        imgsz = args.imgsz if (args.imgsz and profile_key == args.profile) else prof.imgsz
        if prof.extra_model:
            extra_path = BASE_DIR / prof.extra_model
            extra_imgsz = prof.extra_imgsz or prof.imgsz
            print(
                f"Loading {prof.label}: {model_path.name} at {imgsz}px + "
                f"{extra_path.name} at {extra_imgsz}px ...",
                flush=True,
            )
            det: Detector | EnsembleDetector = EnsembleDetector(
                prof,
                model_path,
                imgsz,
                extra_path,
                extra_imgsz,
                conf=args.conf,
                iou=args.iou,
                threads=args.threads,
            )
        else:
            print(f"Loading {prof.label}: {model_path.name} at {imgsz}px ...", flush=True)
            det = Detector(prof, model_path, imgsz, conf=args.conf, iou=args.iou, threads=args.threads)
        detector_cache[profile_key] = det
        return det

    profile_key = args.profile
    try:
        detector = get_detector(profile_key)
    except Exception as exc:
        print(f"Error loading model: {exc}", file=sys.stderr)
        beep.close()
        speech.close()
        return 1

    tracker = ConfirmationTracker(
        PROFILES[profile_key].target_classes,
        window=args.window,
        hits=args.hits,
        cooldown=args.cooldown,
    )
    voice_enabled = bool(args.voice or profile_key == "expo")

    def switch_profile(new_key: str) -> None:
        nonlocal detector, profile_key, tracker, last_banner, banner_until, voice_enabled
        new_detector = get_detector(new_key)
        detector = new_detector
        profile_key = new_key
        tracker = ConfirmationTracker(
            PROFILES[profile_key].target_classes,
            window=args.window,
            hits=args.hits,
            cooldown=args.cooldown,
        )
        last_banner = {}
        banner_until = 0.0
        voice_enabled = bool(args.voice or profile_key == "expo")
        print(
            f"\nSwitched to {PROFILES[profile_key].label} "
            f"({'spoken alerts' if voice_enabled else 'beep'})",
            flush=True,
        )

    source = None
    frames = 0
    alerts_total = 0
    start_time = time.perf_counter()
    last_fps_time = start_time
    fps = 0.0
    last_latency_ms = 0.0
    last_console = start_time
    last_banner: dict[str, float] = {}
    banner_until = 0.0
    exit_code = 0
    end_time = start_time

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
            cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_NORMAL)

        # Measure processing FPS from here (exclude camera startup / model load).
        start_time = time.perf_counter()
        last_fps_time = start_time
        last_console = start_time

        print(
            f"Profile: {PROFILES[profile_key].label} | conf={args.conf} | confirm {args.hits}/{args.window} | "
            f"cooldown={args.cooldown:.1f}s | audio={'spoken' if voice_enabled else 'beep'} | "
            f"log={logger.csv_path}",
            flush=True,
        )
        print("Press Q in the video window to quit (or Ctrl+C in the terminal).", flush=True)

        while True:
            if args.max_frames and frames >= args.max_frames:
                break
            ok, frame = source.read()
            if not ok:
                print("Camera frame read failed or timed out.", file=sys.stderr)
                if hasattr(source, "diagnostics"):
                    diag = source.diagnostics()
                    if diag:
                        print(diag, file=sys.stderr)
                exit_code = 2
                break
            frames += 1
            t_frame = time.perf_counter()

            profile = PROFILES[profile_key]
            detections = detector.detect(frame)
            best_conf: dict[str, float] = {}
            for det in detections:
                if not det.ignored:
                    best_conf[det.species] = max(best_conf.get(det.species, 0.0), det.conf)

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
            if triggered:
                event_id = logger.new_event_id()
                banner = triggered_conf
                last_banner = dict(triggered_conf)
                banner_until = now_mono + max(1.5, args.cooldown / 5.0)
                if voice_enabled:
                    speech.trigger(sorted(triggered_conf))
                else:
                    beep.trigger()
                alerts_total += len(triggered_conf)
                for species_name in triggered_conf:
                    session_counts[species_name] = session_counts.get(species_name, 0) + 1
            elif confirmed_conf:
                banner = confirmed_conf
                last_banner = dict(confirmed_conf)
                banner_until = now_mono + 0.5
            elif now_mono < banner_until and last_banner:
                banner = last_banner
            else:
                banner = {}
                last_banner = {}

            annotated = annotate_frame(
                frame,
                detections,
                profile.label,
                fps,
                latency_ms,
                banner,
                display_scale=args.display_scale,
            )

            if triggered:
                # Alert snapshot uses the frame with the red alert banner.
                snap = logger.save_snapshot(annotated, event_id, profile_key, sorted(triggered_conf))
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

            status.write(
                force=bool(triggered) or frames == 1,
                running=True,
                profile=profile_key,
                profile_label=profile.label,
                fps=round(fps, 1),
                latency_ms=round(latency_ms, 1),
                targets={s: round(c, 3) for s, c in best_conf.items()},
                alerts_total=alerts_total,
                session_counts=dict(session_counts),
                frame=frames,
                voice=voice_enabled,
                dropped_frames=int(getattr(source, "dropped_frames", 0)),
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
                    manual = logger.save_manual_snapshot(annotated, profile_key)
                    print(f"\nSaved manual snapshot: {manual}", flush=True)
                hotkeys = {
                    ord("m"): "monkey", ord("M"): "monkey",
                    ord("a"): "animals", ord("A"): "animals",
                    ord("e"): "expo", ord("E"): "expo",
                }
                target_profile = hotkeys.get(key)
                if target_profile and target_profile != profile_key:
                    try:
                        switch_profile(target_profile)
                    except Exception as exc:
                        print(f"\nCould not switch profile: {exc}", file=sys.stderr)

    except KeyboardInterrupt:
        print("\nInterrupted by user.", flush=True)
    except Exception as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        exit_code = 1
    finally:
        end_time = time.perf_counter()
        try:
            status.write(
                force=True,
                running=False,
                profile=profile_key,
                profile_label=PROFILES[profile_key].label,
                fps=round(fps, 1),
                latency_ms=round(last_latency_ms, 1),
                targets={},
                alerts_total=alerts_total,
                session_counts=dict(session_counts),
                frame=frames,
                voice=voice_enabled,
                dropped_frames=int(getattr(source, "dropped_frames", 0)) if source is not None else 0,
            )
        except Exception:
            pass
        try:
            beep.close()
        except Exception:
            pass
        try:
            speech.close()
        except Exception:
            pass
        if source is not None:
            try:
                source.release()
            except Exception:
                pass
        if not args.no_display:
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass

    elapsed = max(end_time - start_time, 1e-6)
    print(
        f"\nSummary: {frames} frames in {elapsed:.1f}s ({frames / elapsed:.1f} FPS avg) | "
        f"{alerts_total} alert event(s) | log: {logger.csv_path}",
        flush=True,
    )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
