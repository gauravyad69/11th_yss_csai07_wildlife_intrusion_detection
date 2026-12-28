#!/usr/bin/env python3
"""Unit tests for the Wildlife Intrusion Detection and Alert System."""

from __future__ import annotations

import contextlib
import csv
import io
import json
import queue
import re
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

import dashboard
import launcher
import wildlife_alert
from dashboard import (
    DashboardServer,
    DashboardState,
    dashboard_urls,
    parse_global_ipv4_addresses,
    remove_adb_reverse,
    setup_adb_reverse,
)
from field_controls import (
    PhoneKeyListener,
    build_touch_layout,
    cycle_profile,
    hit_test_touch,
    parse_volume_key_line,
)
from wildlife_alert import (
    ANIMAL_CLASSES,
    BASE_DIR,
    EXPERIMENT_PROFILES,
    PROFILES,
    CombinedDetector,
    ConfirmationTracker,
    Detector,
    EventLogger,
    dashboard_profile_info,
    encode_dashboard_jpeg,
    experiment_metadata,
    format_experiment_list,
)
from wireless_adb import (
    HotspotLink,
    connect_hotspot,
    parse_default_gateway,
)


def _http_get(url: str, timeout: float = 5.0):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.headers, exc.read()
        finally:
            exc.close()


def _http_post(
    url: str,
    payload: dict | None = None,
    *,
    content_type: str = "application/json",
    raw: bytes | None = None,
    timeout: float = 5.0,
):
    data = raw if raw is not None else json.dumps({} if payload is None else payload).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": content_type},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.headers, exc.read()
        finally:
            exc.close()


class ConfirmationTrackerTests(unittest.TestCase):
    def test_requires_three_of_last_five(self):
        tr = ConfirmationTracker(["Monkey"], window=5, hits=3, cooldown=10)
        self.assertEqual(tr.update({"Monkey": 0.9}, now=0.0), [])
        self.assertEqual(tr.update({"Monkey": 0.9}, now=0.1), [])
        self.assertEqual(tr.update(set(), now=0.2), [])
        self.assertEqual(tr.update({"Monkey": 0.9}, now=0.3), ["Monkey"])
        self.assertEqual(tr.update({"Monkey": 0.9}, now=0.4), [])  # already confirmed

    def test_human_or_empty_never_triggers(self):
        tr = ConfirmationTracker(["Monkey"], window=5, hits=3, cooldown=10)
        for i in range(10):
            triggered = tr.update({"Human": 0.99} if i % 2 else {"Empty": 0.1}, now=i * 0.1)
            self.assertEqual(triggered, [])
        self.assertEqual(tr.confirmed, set())

    def test_cooldown_blocks_quick_reentry_and_rearms_after_cooldown(self):
        tr = ConfirmationTracker(["Monkey"], window=5, hits=3, cooldown=10.0)
        for i in range(3):
            self.assertEqual(tr.update({"Monkey": 0.9}, now=0.0 + i * 0.01), ["Monkey"] if i == 2 else [])
        # target leaves; clear confirmed state
        for i in range(5):
            tr.update(set(), now=1.0 + i * 0.2)
        self.assertEqual(tr.confirmed, set())
        # re-enters inside cooldown -> no new alert
        for i in range(3):
            self.assertEqual(tr.update({"Monkey": 0.9}, now=5.0 + i * 0.1), [])
        # leaves, then re-enters after cooldown -> new alert
        for i in range(5):
            tr.update(set(), now=6.0 + i * 0.2)
        for i in range(3):
            triggered = tr.update({"Monkey": 0.9}, now=11.0 + i * 0.1)
        self.assertEqual(triggered, ["Monkey"])


class EventLoggerTests(unittest.TestCase):
    def test_csv_and_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with EventLogger(root / "logs", root / "snaps") as logger:
                frame = np.full((120, 160, 3), 128, dtype=np.uint8)
                event_id = logger.new_event_id()
                snap = logger.save_snapshot(frame, event_id, "monkey", ["Monkey"])
                self.assertTrue(snap.exists())
                self.assertIsNotNone(cv2.imread(str(snap)))
                logger.log_alert(event_id, "monkey", {"Monkey": 0.94}, 21.6, 3, snap)
                with open(logger.csv_path, newline="") as fh:
                    rows = list(csv.DictReader(fh))
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["species"], "Monkey")
                self.assertEqual(rows[0]["profile"], "monkey")
                self.assertEqual(rows[0]["event_id"], event_id)
                self.assertEqual(rows[0]["snapshot"], str(snap))

    def test_existing_logs_are_preserved_and_appended(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            logs = root / "logs"
            logs.mkdir()
            old_csv = (
                "timestamp,event_id,profile,species,confidence,latency_ms,frame_index,snapshot\r\n"
                "2026-12-20T20:35:39+05:45,20261220_203539_001,monkey,Monkey,0.492,34.3,169,/old.jpg\r\n"
            )
            (logs / "alerts.csv").write_text(old_csv)
            (logs / "events.jsonl").write_text(
                '{"type":"event","event":"old_event","session_id":"old"}\n'
            )
            # Deliberately no trailing newline: it must be preserved with a
            # newline added before appending, never truncated.
            (logs / "frames.jsonl").write_text(
                '{"type":"frame","frame_index":99,"session_id":"old"}'
            )

            with EventLogger(logs, root / "snaps") as logger:
                self.assertTrue(logger.csv_path.read_bytes().startswith(old_csv.encode()))
                self.assertEqual(logger.csv_path.read_text().count("timestamp,event_id"), 1)
                first_session = logger.session_id
                first_event_id = logger.new_event_id()
                frame = np.zeros((20, 30, 3), dtype=np.uint8)
                snap = logger.save_snapshot(frame, first_event_id, "monkey", ["Monkey"])
                logger.log_alert(first_event_id, "monkey", {"Monkey": 0.9}, 12.0, 1, snap)
                logger.log_event("first_new_event", value=1)
                logger.log_frame(frame_index=0, detections=[])

            with EventLogger(logs, root / "snaps") as logger2:
                second_event_id = logger2.new_event_id()
                self.assertNotEqual(first_session, logger2.session_id)
                self.assertNotEqual(first_event_id, second_event_id)
                logger2.log_event("second_new_event")
                logger2.log_frame(frame_index=1, detections=[])

            csv_text = (logs / "alerts.csv").read_text()
            self.assertTrue((logs / "alerts.csv").read_bytes().startswith(old_csv.encode()))
            self.assertEqual(csv_text.count("timestamp,event_id"), 1)
            with open(logs / "alerts.csv", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(
                [r["event_id"] for r in rows],
                ["20261220_203539_001", first_event_id],
            )
            events = [
                json.loads(line)
                for line in (logs / "events.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertEqual(events[0]["event"], "old_event")
            self.assertEqual(
                [e["event"] for e in events[1:]],
                ["first_new_event", "second_new_event"],
            )
            frames = [
                json.loads(line)
                for line in (logs / "frames.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertEqual([f.get("frame_index") for f in frames], [99, 0, 1])

    def test_frame_and_event_logging_async_records_every_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with EventLogger(root / "logs", root / "snaps") as logger:
                logger.log_event("session_start", source="phone", config={"conf": 0.4})
                for index in range(1, 51):
                    logger.log_frame(
                        frame_index=index,
                        profile="combined",
                        profile_label="Monkey + Animals",
                        fps=9.5,
                        latency_ms=101.25,
                        frame_width=640,
                        frame_height=480,
                        detections=[
                            {
                                "species": "Monkey",
                                "confidence": 0.91,
                                "ignored": False,
                                "box": [10.0, 20.0, 110.0, 220.0],
                            },
                            {
                                "species": "Human",
                                "confidence": 0.77,
                                "ignored": True,
                                "box": [1.0, 2.0, 3.0, 4.0],
                            },
                        ],
                        targets={"Monkey": 0.91},
                        ignored={"Human": 0.77},
                        confirmed=["Monkey"],
                        banner={"Monkey": 0.91},
                        triggered=[],
                        alert_event_id=None,
                        alert_snapshot=None,
                        manual_snapshots=[],
                        alerts_total=0,
                        dropped_frames=2,
                    )
                self.assertTrue(logger.flush())
                lines = logger.frames_path.read_text().splitlines()
                self.assertEqual(len(lines), 50)
                first = json.loads(lines[0])
                self.assertEqual(first["type"], "frame")
                self.assertEqual(first["session_id"], logger.session_id)
                self.assertEqual(first["frame_index"], 1)
                self.assertEqual(first["profile"], "combined")
                self.assertEqual(first["targets"], {"Monkey": 0.91})
                self.assertEqual(first["ignored"], {"Human": 0.77})
                self.assertEqual(first["dropped_frames"], 2)
                self.assertEqual(len(first["detections"]), 2)
                ignored = [d for d in first["detections"] if d["ignored"]]
                self.assertEqual(len(ignored), 1)
                self.assertEqual(ignored[0]["species"], "Human")
                self.assertEqual(ignored[0]["box"], [1.0, 2.0, 3.0, 4.0])
                self.assertAlmostEqual(ignored[0]["confidence"], 0.77)
                events = [
                    json.loads(line)
                    for line in logger.events_path.read_text().splitlines()
                    if line.strip()
                ]
                self.assertEqual(len(events), 1)
                self.assertEqual(events[0]["event"], "session_start")
                self.assertEqual(events[0]["config"], {"conf": 0.4})
                self.assertEqual(events[0]["type"], "event")
                self.assertIsNone(logger.write_error)

    def test_snapshot_names_never_overwrite_existing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snaps = root / "snaps"
            with EventLogger(root / "logs", snaps) as logger:
                event_id = logger.new_event_id()
                red = np.zeros((24, 32, 3), dtype=np.uint8)
                red[:] = (0, 0, 255)
                blue = np.zeros((24, 32, 3), dtype=np.uint8)
                blue[:] = (255, 0, 0)

                first = logger.save_snapshot(red, event_id, "monkey", ["Monkey"])
                first_bytes = first.read_bytes()
                second = logger.save_snapshot(blue, event_id, "monkey", ["Monkey"])
                self.assertNotEqual(first, second)
                self.assertTrue(second.name.endswith("_2.jpg"))
                self.assertEqual(first.read_bytes(), first_bytes)
                self.assertIsNotNone(cv2.imread(str(second)))

                fixed = wildlife_alert.dt.datetime(2026, 12, 25, 8, 49, 17, 731000)
                base_manual = (
                    snaps
                    / f"manual_20261225_084917_731_{logger.run_token}_combined.jpg"
                )
                base_manual.write_bytes(b"pre-existing")
                with mock.patch.object(wildlife_alert.dt, "datetime") as fake_dt:
                    fake_dt.now.return_value = fixed
                    manual = logger.save_manual_snapshot(red, "combined")
                    manual2 = logger.save_manual_snapshot(blue, "combined")
                self.assertEqual(base_manual.read_bytes(), b"pre-existing")
                self.assertEqual(manual.name, base_manual.stem + "_2.jpg")
                self.assertEqual(manual2.name, base_manual.stem + "_3.jpg")
                self.assertIsNotNone(cv2.imread(str(manual)))
                self.assertIsNotNone(cv2.imread(str(manual2)))

    def test_main_saves_every_frame_and_appends_across_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = [
                "--source", "image",
                "--image", str(BASE_DIR / "test_monkey1.jpg"),
                "--profile", "monkey",
                "--max-frames", "5",
                "--no-display",
                "--no-sound",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]
            out1, err1 = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out1), contextlib.redirect_stderr(err1):
                rc1 = wildlife_alert.main(args)
            self.assertEqual(rc1, 0, err1.getvalue())
            logs = root / "logs"
            csv_after_first = (logs / "alerts.csv").read_bytes()

            frames_first = [
                json.loads(line)
                for line in (logs / "frames.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertEqual(len(frames_first), 5)
            for frame in frames_first:
                for key in (
                    "frame_index",
                    "profile",
                    "fps",
                    "latency_ms",
                    "detections",
                    "targets",
                    "ignored",
                    "confirmed",
                    "banner",
                    "alerts_total",
                    "session_id",
                ):
                    self.assertIn(key, frame)
                self.assertTrue(frame["detections"])
                for det in frame["detections"]:
                    self.assertIn("species", det)
                    self.assertIn("confidence", det)
                    self.assertIn("ignored", det)
                    self.assertEqual(len(det["box"]), 4)
            self.assertIn("Monkey", frames_first[0]["targets"])

            events_first = [
                json.loads(line)
                for line in (logs / "events.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertEqual(events_first[0]["event"], "session_start")
            self.assertEqual(events_first[-1]["event"], "session_end")
            self.assertEqual(events_first[0]["initial_profile"], "monkey")
            alerts_first = [e for e in events_first if e["event"] == "alert"]
            self.assertEqual(len(alerts_first), 1)
            alert_id = alerts_first[0]["event_id"]
            alert_frames = [f for f in frames_first if f["alert_event_id"] == alert_id]
            self.assertEqual(len(alert_frames), 1)
            self.assertTrue(Path(alert_frames[0]["alert_snapshot"]).exists())
            snapshots_first = {p.name for p in (root / "snaps").iterdir()}

            out2, err2 = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out2), contextlib.redirect_stderr(err2):
                rc2 = wildlife_alert.main(args)
            self.assertEqual(rc2, 0, err2.getvalue())
            self.assertTrue((logs / "alerts.csv").read_bytes().startswith(csv_after_first))
            self.assertEqual((logs / "alerts.csv").read_bytes().count(b"timestamp,event_id"), 1)

            frames_all = [
                json.loads(line)
                for line in (logs / "frames.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertEqual(len(frames_all), 10)
            self.assertEqual(len({f["session_id"] for f in frames_all}), 2)

            events_all = [
                json.loads(line)
                for line in (logs / "events.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertEqual(sum(e["event"] == "session_start" for e in events_all), 2)
            self.assertEqual(sum(e["event"] == "session_end" for e in events_all), 2)
            alert_ids = [e["event_id"] for e in events_all if e["event"] == "alert"]
            self.assertEqual(len(alert_ids), 2)
            self.assertEqual(len(set(alert_ids)), 2)
            snapshots_after = {p.name for p in (root / "snaps").iterdir()}
            self.assertTrue(snapshots_first.issubset(snapshots_after))
            self.assertGreater(len(snapshots_after), len(snapshots_first))


class ModelAndProfileTests(unittest.TestCase):
    def test_profiles_keep_humans_out_of_alerts(self):
        monkey = PROFILES["monkey"]
        animals = PROFILES["animals"]
        self.assertIn("Monkey", monkey.target_classes)
        self.assertNotIn("Human", monkey.target_classes)
        self.assertIn("Human", monkey.ignored_classes)
        self.assertNotIn("person", animals.target_classes)
        self.assertIn("person", animals.ignored_classes)
        self.assertIn("dog", animals.target_classes)

    def test_preliminary_monkey_image_detection(self):
        detector = Detector(
            PROFILES["monkey"],
            BASE_DIR / "monkey_yolov8n_416.onnx",
            imgsz=416,
            conf=0.40,
        )
        image = cv2.imread(str(BASE_DIR / "test_monkey1.jpg"))
        self.assertIsNotNone(image)
        dets = detector.detect(image)
        self.assertTrue(any(d.species == "Monkey" and d.conf > 0.8 for d in dets), dets)

    def test_combined_profile_includes_monkey_and_animals_ignores_humans(self):
        combined = PROFILES["combined"]
        animals = PROFILES["animals"]
        self.assertEqual(combined.target_classes, ("Monkey",) + animals.target_classes)
        self.assertEqual(set(combined.ignored_classes), {"Human", "person"})
        self.assertNotIn("Human", combined.target_classes)
        self.assertNotIn("person", combined.target_classes)
        self.assertEqual(
            [(m.model, m.imgsz) for m in combined.extra_models],
            [("yolov8n.onnx", 640)],
        )
        # Human/person never contribute hits; Monkey and an animal can confirm together.
        tracker = ConfirmationTracker(
            combined.target_classes, window=5, hits=3, cooldown=10.0
        )
        for i in range(6):
            self.assertEqual(
                tracker.update({"Human": 0.99, "person": 0.99}, now=i * 0.1), []
            )
        self.assertEqual(tracker.confirmed, set())
        for i in range(3):
            triggered = tracker.update(
                {"Monkey": 0.9, "dog": 0.8}, now=1.0 + i * 0.1
            )
        self.assertEqual(set(triggered), {"Monkey", "dog"})

    def test_combined_detector_merges_monkey_and_animal_models(self):
        prof = PROFILES["combined"]
        extra = prof.extra_models[0]
        monkey_det = Detector(
            prof, BASE_DIR / prof.model, imgsz=prof.imgsz, conf=0.40
        )
        animal_det = Detector(
            prof, BASE_DIR / extra.model, imgsz=extra.imgsz, conf=0.40
        )
        combined = CombinedDetector([monkey_det, animal_det])
        image = cv2.imread(str(BASE_DIR / "test_monkey2.jpg"))
        self.assertIsNotNone(image)
        dets = combined.detect(image)
        targets = {d.species for d in dets if not d.ignored}
        self.assertIn("Monkey", targets)
        self.assertIn("bear", targets)
        self.assertNotIn("Human", targets)
        self.assertNotIn("person", targets)
        self.assertEqual(combined.imgsz, (416, 640))

    def test_main_combined_profile_alerts(self):
        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = [
                "--source", "image",
                "--image", str(BASE_DIR / "test_monkey1.jpg"),
                "--profile", "combined",
                "--max-frames", "5",
                "--no-display",
                "--no-sound",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(args)
            self.assertEqual(rc, 0, err.getvalue())
            self.assertIn("Loading Monkey + Animals: monkey_yolov8n_416.onnx", out.getvalue())
            self.assertIn("Loading Monkey + Animals: yolov8n.onnx", out.getvalue())
            self.assertIn("Profile: Monkey + Animals", out.getvalue())
            with open(root / "logs" / "alerts.csv", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertTrue(rows)
            self.assertTrue(all(row["profile"] == "combined" for row in rows))
            self.assertIn("Monkey", {row["species"] for row in rows})
            snap = Path(rows[0]["snapshot"])
            self.assertTrue(snap.exists())
            self.assertIn("_combined_", snap.name)


class ExperimentProfileTests(unittest.TestCase):
    def test_live_profiles_unchanged_and_presets_configured(self):
        self.assertEqual(list(PROFILES), ["monkey", "animals", "combined"])
        expected = {
            "exp_monkey_416": {
                "base": "monkey",
                "models": [("monkey_yolov8n_416.onnx", 416)],
                "targets": ("Monkey",),
                "ignored": ("Human",),
            },
            "exp_monkey_640": {
                "base": "monkey",
                "models": [("monkey_yolov8n.onnx", 640)],
                "targets": ("Monkey",),
                "ignored": ("Human",),
            },
            "exp_monkey_320": {
                "base": "monkey",
                "models": [("monkey_yolov8n_320.onnx", 320)],
                "targets": ("Monkey",),
                "ignored": ("Human",),
            },
            "exp_animals_640": {
                "base": "animals",
                "models": [("yolov8n.onnx", 640)],
                "targets": ANIMAL_CLASSES,
                "ignored": ("person",),
            },
            "exp_combined_416_640": {
                "base": "combined",
                "models": [
                    ("monkey_yolov8n_416.onnx", 416),
                    ("yolov8n.onnx", 640),
                ],
                "targets": ("Monkey",) + ANIMAL_CLASSES,
                "ignored": ("Human", "person"),
            },
            "exp_combined_640_640": {
                "base": "combined",
                "models": [
                    ("monkey_yolov8n.onnx", 640),
                    ("yolov8n.onnx", 640),
                ],
                "targets": ("Monkey",) + ANIMAL_CLASSES,
                "ignored": ("Human", "person"),
            },
        }
        self.assertEqual(list(EXPERIMENT_PROFILES), list(expected))
        for key, spec in expected.items():
            exp = EXPERIMENT_PROFILES[key]
            self.assertEqual(exp.key, key)
            self.assertEqual(exp.profile.key, key)
            self.assertEqual(exp.base_profile, spec["base"])
            self.assertTrue(exp.label.startswith("Exp: "))
            self.assertTrue(exp.description)
            self.assertTrue(exp.condition)
            models = [(exp.profile.model, exp.profile.imgsz)] + [
                (extra.model, extra.imgsz) for extra in exp.profile.extra_models
            ]
            self.assertEqual(models, spec["models"])
            for model_name, _ in models:
                self.assertTrue((BASE_DIR / model_name).is_file(), model_name)
            self.assertEqual(exp.profile.target_classes, spec["targets"])
            self.assertEqual(exp.profile.ignored_classes, spec["ignored"])
            self.assertNotIn("Human", exp.profile.target_classes)
            self.assertNotIn("person", exp.profile.target_classes)
            self.assertEqual(
                (exp.conf, exp.iou, exp.hits, exp.window, exp.cooldown),
                (0.40, 0.45, 3, 5, 10.0),
            )

    def test_experiment_metadata_and_listing(self):
        exp = EXPERIMENT_PROFILES["exp_combined_640_640"]
        meta = experiment_metadata(exp, "positive_2.0m_dim")
        json.dumps(meta)
        self.assertEqual(meta["key"], "exp_combined_640_640")
        self.assertEqual(meta["base_profile"], "combined")
        self.assertEqual(meta["trial_condition"], "positive_2.0m_dim")
        self.assertEqual(
            meta["models"],
            [
                {"model": "monkey_yolov8n.onnx", "imgsz": 640},
                {"model": "yolov8n.onnx", "imgsz": 640},
            ],
        )
        self.assertEqual(meta["target_classes"], ["Monkey"] + list(ANIMAL_CLASSES))
        self.assertEqual(meta["ignored_classes"], ["Human", "person"])
        self.assertEqual(
            meta["preset"],
            {"conf": 0.40, "iou": 0.45, "hits": 3, "window": 5, "cooldown": 10.0},
        )

        listing = format_experiment_list()
        for key, item in EXPERIMENT_PROFILES.items():
            self.assertIn(key, listing)
            self.assertIn(item.label, listing)
        self.assertIn("monkey_yolov8n_416.onnx@416", listing)
        self.assertIn("yolov8n.onnx@640", listing)
        self.assertIn("targets: Monkey", listing)
        self.assertIn("ignored: Human", listing)
        self.assertIn("ignored: person", listing)
        self.assertIn("conf=0.40 iou=0.45 confirm=3/5", listing)

        runtime = {
            "exp_animals_640": EXPERIMENT_PROFILES["exp_animals_640"].profile
        }
        info = dashboard_profile_info(runtime)
        self.assertEqual([p["key"] for p in info], ["exp_animals_640"])
        self.assertEqual(info[0]["targets"], list(ANIMAL_CLASSES))
        self.assertEqual(info[0]["ignored"], ["person"])

    def test_experiment_list_and_cli_validation(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = wildlife_alert.main(["--list-experiments"])
        self.assertEqual(rc, 0, err.getvalue())
        for key in EXPERIMENT_PROFILES:
            self.assertIn(key, out.getvalue())
        self.assertIn("models:", out.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = [
                "--source", "image",
                "--image", str(BASE_DIR / "test_monkey1.jpg"),
                "--max-frames", "1",
                "--no-display",
                "--no-sound",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(
                    ["--profile", "monkey", "--experiment", "exp_monkey_416"] + base
                )
            self.assertEqual(rc, 2)
            self.assertIn("--profile cannot be combined with --experiment", err.getvalue())

            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(["--trial-condition", "orphan"] + base)
            self.assertEqual(rc, 2)
            self.assertIn("--trial-condition requires --experiment", err.getvalue())
            self.assertFalse((root / "logs").exists())

    def test_main_experiment_logs_preset_trial_and_alerts(self):
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = [
                "--source", "image",
                "--image", str(BASE_DIR / "test_monkey1.jpg"),
                "--experiment", "exp_monkey_416",
                "--trial-condition", "positive_0.5m_bright",
                "--max-frames", "5",
                "--no-display",
                "--no-sound",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(args)
            self.assertEqual(rc, 0, err.getvalue())
            self.assertIn(
                "Loading Exp: Monkey 416: monkey_yolov8n_416.onnx at 416px",
                out.getvalue(),
            )
            self.assertIn("Profile: Exp: Monkey 416 | conf=0.4 | confirm 3/5", out.getvalue())

            with open(root / "logs" / "alerts.csv", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["profile"], "exp_monkey_416")
            self.assertEqual(rows[0]["species"], "Monkey")
            self.assertEqual(rows[0]["frame_index"], "3")
            snap = Path(rows[0]["snapshot"])
            self.assertTrue(snap.exists())
            self.assertIn("_exp_monkey_416_Monkey.jpg", snap.name)

            frames = [
                json.loads(line)
                for line in (root / "logs" / "frames.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertEqual(len(frames), 5)
            for i, frame in enumerate(frames, start=1):
                self.assertEqual(frame["frame_index"], i)
                self.assertEqual(frame["profile"], "exp_monkey_416")
                self.assertEqual(frame["experiment"], "exp_monkey_416")
                self.assertEqual(frame["trial_condition"], "positive_0.5m_bright")
                self.assertEqual(frame["profile_label"], "Exp: Monkey 416")
                self.assertTrue(frame["detections"])
                self.assertTrue(any(d["species"] == "Monkey" for d in frame["detections"]))
            self.assertTrue(any(frame["triggered"] == ["Monkey"] for frame in frames))
            self.assertTrue(any(frame["alert_event_id"] for frame in frames))

            events = [
                json.loads(line)
                for line in (root / "logs" / "events.jsonl").read_text().splitlines()
                if line.strip()
            ]
            for event in events:
                self.assertEqual(event["experiment"], "exp_monkey_416")
                self.assertEqual(event["trial_condition"], "positive_0.5m_bright")
            start = events[0]
            self.assertEqual(start["event"], "session_start")
            self.assertEqual(start["initial_profile"], "exp_monkey_416")
            self.assertEqual(start["profile_label"], "Exp: Monkey 416")
            info = start["experiment_info"]
            self.assertEqual(info["key"], "exp_monkey_416")
            self.assertEqual(info["base_profile"], "monkey")
            self.assertEqual(
                info["models"], [{"model": "monkey_yolov8n_416.onnx", "imgsz": 416}]
            )
            self.assertEqual(info["target_classes"], ["Monkey"])
            self.assertEqual(info["ignored_classes"], ["Human"])
            self.assertEqual(info["trial_condition"], "positive_0.5m_bright")
            self.assertEqual(info["preset"]["conf"], 0.40)
            alert_events = [event for event in events if event["event"] == "alert"]
            self.assertEqual(len(alert_events), 1)
            self.assertEqual(alert_events[0]["profile"], "exp_monkey_416")
            self.assertEqual(alert_events[0]["event_id"], rows[0]["event_id"])
            end = events[-1]
            self.assertEqual(end["event"], "session_end")
            self.assertEqual(end["frames"], 5)
            self.assertEqual(end["alerts_total"], 1)
            self.assertEqual(end["exit_code"], 0)

    def test_main_experiment_allows_explicit_threshold_and_model_overrides(self):
        out, err = io.StringIO(), io.StringIO()
        override_model = str(BASE_DIR / "monkey_yolov8n_320.onnx")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = [
                "--source", "image",
                "--image", str(BASE_DIR / "test_monkey1.jpg"),
                "--experiment", "exp_monkey_640",
                "--trial-condition", "smoke_override",
                "--model", override_model,
                "--imgsz", "320",
                "--conf", "0.8",
                "--iou", "0.5",
                "--hits", "1",
                "--window", "1",
                "--cooldown", "0",
                "--max-frames", "1",
                "--no-display",
                "--no-sound",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(args)
            self.assertEqual(rc, 0, err.getvalue())
            self.assertIn(
                "Loading Exp: Monkey 640: monkey_yolov8n_320.onnx at 320px",
                out.getvalue(),
            )
            with open(root / "logs" / "alerts.csv", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["profile"], "exp_monkey_640")
            self.assertEqual(rows[0]["species"], "Monkey")
            self.assertEqual(rows[0]["frame_index"], "1")

            events = [
                json.loads(line)
                for line in (root / "logs" / "events.jsonl").read_text().splitlines()
                if line.strip()
            ]
            start = events[0]
            self.assertEqual(start["experiment"], "exp_monkey_640")
            self.assertEqual(start["trial_condition"], "smoke_override")
            config = start["config"]
            self.assertEqual(config["experiment"], "exp_monkey_640")
            self.assertEqual(config["profile"], "monkey")
            self.assertEqual(config["model"], override_model)
            self.assertEqual(config["imgsz"], 320)
            self.assertEqual(config["conf"], 0.8)
            self.assertEqual(config["iou"], 0.5)
            self.assertEqual(config["hits"], 1)
            self.assertEqual(config["window"], 1)
            self.assertEqual(config["cooldown"], 0.0)
            # experiment_info records the selected preset, not CLI overrides.
            self.assertEqual(
                start["experiment_info"]["models"],
                [{"model": "monkey_yolov8n.onnx", "imgsz": 640}],
            )
            self.assertEqual(start["experiment_info"]["preset"]["conf"], 0.40)

    def test_main_experiment_dashboard_is_locked_to_preset(self):
        frame = cv2.imread(str(BASE_DIR / "test_monkey1.jpg"))
        self.assertIsNotNone(frame)

        class FakeSource:
            def __init__(self):
                self.stop_event = threading.Event()
                self.released = False

            def read(self):
                if self.stop_event.is_set():
                    raise KeyboardInterrupt
                return True, frame.copy()

            def release(self):
                self.released = True

        fake_source = FakeSource()
        out, err = io.StringIO(), io.StringIO()
        result: dict[str, int] = {}

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = [
                "--source", "webcam",
                "--experiment", "exp_monkey_416",
                "--trial-condition", "negative_empty",
                "--no-display",
                "--no-sound",
                "--dashboard",
                "--dashboard-host", "127.0.0.1",
                "--dashboard-port", "0",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]

            def run_main():
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    result["rc"] = wildlife_alert.main(args)

            with mock.patch.object(wildlife_alert, "open_source", return_value=fake_source):
                worker = threading.Thread(target=run_main, daemon=True)
                worker.start()
                try:
                    port = None
                    pattern = re.compile(
                        r"Dashboard \(this laptop\): http://127\.0\.0\.1:(\d+)"
                    )
                    deadline = time.monotonic() + 15.0
                    while time.monotonic() < deadline and worker.is_alive():
                        match = pattern.search(out.getvalue())
                        if match:
                            port = int(match.group(1))
                            break
                        time.sleep(0.05)
                    self.assertIsNotNone(port, err.getvalue())
                    base = f"http://127.0.0.1:{port}"

                    def get_status():
                        code, _, body = _http_get(base + "/api/status")
                        self.assertEqual(code, 200)
                        return json.loads(body)

                    last = None
                    deadline = time.monotonic() + 15.0
                    while time.monotonic() < deadline and worker.is_alive():
                        last = get_status()
                        if (
                            last["status"] == "running"
                            and last["frame_index"] >= 5
                            and last["alerts_total"] >= 1
                        ):
                            break
                        time.sleep(0.05)
                    else:
                        self.fail(f"timed out waiting for experiment alert; last={last}")

                    self.assertEqual(last["profile"], "exp_monkey_416")
                    self.assertEqual(last["profile_label"], "Exp: Monkey 416")
                    self.assertEqual([p["key"] for p in last["profiles"]], ["exp_monkey_416"])
                    self.assertTrue(last["profiles"][0]["active"])
                    self.assertEqual(last["profiles"][0]["targets"], ["Monkey"])
                    self.assertEqual(last["profiles"][0]["ignored"], ["Human"])

                    code, _, body = _http_post(base + "/api/profile", {"profile": "monkey"})
                    self.assertEqual(code, 400)
                    self.assertIn("unknown profile", body.decode("utf-8"))
                    code, _, body = _http_post(
                        base + "/api/profile", {"profile": "exp_monkey_416"}
                    )
                    self.assertEqual(code, 200)
                    code, _, _ = _http_post(base + "/api/snapshot", {})
                    self.assertEqual(code, 200)

                    last = None
                    deadline = time.monotonic() + 15.0
                    while time.monotonic() < deadline and worker.is_alive():
                        last = get_status()
                        if (
                            last["last_snapshot_kind"] == "manual"
                            and "_exp_monkey_416.jpg" in str(last["last_snapshot"])
                        ):
                            break
                        time.sleep(0.05)
                    else:
                        self.fail(f"timed out waiting for locked dashboard action; last={last}")
                finally:
                    fake_source.stop_event.set()
                    worker.join(timeout=15.0)
                    self.assertFalse(worker.is_alive(), "main thread did not stop")

            self.assertEqual(result.get("rc"), 0, err.getvalue())
            self.assertTrue(fake_source.released)
            with open(root / "logs" / "alerts.csv", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertTrue(rows)
            self.assertTrue(all(row["profile"] == "exp_monkey_416" for row in rows))
            events = [
                json.loads(line)
                for line in (root / "logs" / "events.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertTrue(all(event["experiment"] == "exp_monkey_416" for event in events))
            self.assertTrue(
                all(event["trial_condition"] == "negative_empty" for event in events)
            )
            self.assertTrue(
                any(
                    event["event"] == "profile_select"
                    and event["source"] == "dashboard"
                    and event["to_profile"] == "exp_monkey_416"
                    and event["changed"] is False
                    for event in events
                )
            )
            self.assertFalse(
                any(
                    event["event"] in ("profile_switch", "profile_switch_unavailable")
                    for event in events
                )
            )
            self.assertTrue(
                any(
                    event["event"] == "manual_snapshot"
                    and event["source"] == "dashboard"
                    and "_exp_monkey_416.jpg" in event["snapshot_name"]
                    for event in events
                )
            )
            frames = [
                json.loads(line)
                for line in (root / "logs" / "frames.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertTrue(frames)
            self.assertTrue(all(frame["experiment"] == "exp_monkey_416" for frame in frames))
            self.assertTrue(
                all(frame["trial_condition"] == "negative_empty" for frame in frames)
            )


class FieldControlTests(unittest.TestCase):
    def test_touch_layout_hit_test_and_cycle(self):
        layout = build_touch_layout(640, 480, ["monkey", "animals"])
        self.assertEqual(list(layout.profiles), ["monkey", "animals"])
        rects = list(layout.profiles.values()) + [layout.snapshot]
        for x1, y1, x2, y2 in rects:
            self.assertGreater(x2, x1)
            self.assertLessEqual(x2, 640)
            self.assertGreaterEqual(y1, layout.bar_top)
            self.assertGreater(y2 - y1, 40)  # large touch target
        ordered = sorted(rects)
        for left, right in zip(ordered, ordered[1:]):
            self.assertLessEqual(left[2], right[0])
        for key, (x1, y1, x2, y2) in layout.profiles.items():
            hit = hit_test_touch(layout, (x1 + x2) // 2, (y1 + y2) // 2)
            self.assertEqual(hit, ("profile", key))
        x1, y1, x2, y2 = layout.snapshot
        self.assertEqual(
            hit_test_touch(layout, (x1 + x2) // 2, (y1 + y2) // 2),
            ("snapshot", ""),
        )
        self.assertIsNone(hit_test_touch(layout, 2, 2))
        self.assertEqual(cycle_profile("monkey", ["monkey", "animals"], 1), "animals")
        self.assertEqual(cycle_profile("animals", ["monkey", "animals"], 1), "monkey")
        self.assertEqual(cycle_profile("monkey", ["monkey", "animals"], -1), "animals")

        # All current profiles (including combined) still get large touch targets.
        keys = list(PROFILES)
        self.assertEqual(keys, ["monkey", "animals", "combined"])
        layout3 = build_touch_layout(640, 480, keys)
        self.assertEqual(list(layout3.profiles), keys)
        for key, (x1, y1, x2, y2) in layout3.profiles.items():
            self.assertGreater(x2 - x1, 120)
            self.assertEqual(
                hit_test_touch(layout3, (x1 + x2) // 2, (y1 + y2) // 2),
                ("profile", key),
            )
        self.assertEqual(cycle_profile("animals", keys, 1), "combined")
        self.assertEqual(cycle_profile("combined", keys, 1), "monkey")
        self.assertEqual(cycle_profile("monkey", keys, -1), "combined")

    def test_parse_volume_key_lines(self):
        self.assertEqual(
            parse_volume_key_line("/dev/input/event2: EV_KEY       KEY_VOLUMEUP        DOWN"),
            "next",
        )
        self.assertEqual(
            parse_volume_key_line("/dev/input/event2: EV_KEY       KEY_VOLUMEDOWN      DOWN"),
            "prev",
        )
        self.assertIsNone(
            parse_volume_key_line("/dev/input/event2: EV_KEY       KEY_VOLUMEUP        UP")
        )
        self.assertIsNone(
            parse_volume_key_line("/dev/input/event2: EV_KEY       KEY_VOLUMEUP        REPEAT")
        )
        self.assertIsNone(
            parse_volume_key_line("/dev/input/event2: EV_SYN       SYN_REPORT          00000000")
        )

    def test_phone_key_listener_reads_events_via_adb(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_adb = Path(tmp) / "adb"
            fake_adb.write_text(
                "#!/bin/sh\n"
                "printf '/dev/input/event1: EV_KEY KEY_VOLUMEUP DOWN\\n'\n"
                "printf '/dev/input/event1: EV_KEY KEY_VOLUMEUP UP\\n'\n"
                "printf '/dev/input/event1: EV_KEY KEY_VOLUMEDOWN DOWN\\n'\n"
                "exec sleep 5\n"
            )
            fake_adb.chmod(0o755)
            listener = PhoneKeyListener(adb=str(fake_adb))
            self.assertTrue(listener.start())
            actions: list[str] = []
            deadline = time.monotonic() + 3.0
            while len(actions) < 2 and time.monotonic() < deadline:
                action = listener.poll()
                if action is None:
                    time.sleep(0.02)
                else:
                    actions.append(action)
            listener.close()
            self.assertEqual(actions[:2], ["next", "prev"])
            self.assertIsNone(listener.error)

    def test_main_switches_profile_from_phone_volume_action(self):
        frame = cv2.imread(str(BASE_DIR / "test_monkey1.jpg"))
        self.assertIsNotNone(frame)

        class FakeSource:
            def read(self):
                return True, frame.copy()

            def release(self):
                pass

        fake_listener = mock.Mock()
        fake_listener.error = None
        fake_listener.actions = deque(["next", "next", "prev"])
        fake_listener.start.return_value = True
        fake_listener.poll.side_effect = lambda: (
            fake_listener.actions.popleft() if fake_listener.actions else None
        )

        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            args = [
                "--source", "phone",
                "--no-display",
                "--no-sound",
                "--max-frames", "6",
                "--log-dir", str(Path(tmp) / "logs"),
                "--snapshot-dir", str(Path(tmp) / "snaps"),
            ]
            with mock.patch.object(wildlife_alert, "open_source", return_value=FakeSource()), \
                 mock.patch.object(wildlife_alert, "PhoneKeyListener", return_value=fake_listener), \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(args)
        self.assertEqual(rc, 0, err.getvalue())
        # VOL UP: monkey -> animals -> combined; VOL DOWN: combined -> animals
        self.assertEqual(out.getvalue().count("Switched to Animal Watch"), 2)
        self.assertEqual(out.getvalue().count("Switched to Monkey + Animals"), 1)
        self.assertIn("Loading Monkey + Animals: monkey_yolov8n_416.onnx", out.getvalue())
        self.assertIn("Loading Monkey + Animals: yolov8n.onnx", out.getvalue())
        self.assertTrue(fake_listener.start.called)
        self.assertTrue(fake_listener.close.called)

    def test_parse_default_gateway(self):
        route = "default via 192.168.43.1 dev wlan0 proto dhcp src 192.168.43.22 metric 600\n"
        self.assertEqual(parse_default_gateway(route), "192.168.43.1")
        multi = (
            "default via 100.64.0.1 dev tailscale0 metric 50\n"
            "default via 172.20.10.1 dev wlan0 proto dhcp metric 600\n"
        )
        self.assertEqual(parse_default_gateway(multi), "172.20.10.1")
        self.assertIsNone(parse_default_gateway("default dev wlan0 scope link\n"))

    def test_connect_hotspot_with_fake_adb(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = root / "calls.txt"
            marker = root / "connected"
            fake_adb = root / "adb"
            fake_adb.write_text(
                "#!/bin/sh\n"
                f'echo "$@" >> "{calls}"\n'
                'case "$1" in\n'
                f'  connect) touch "{marker}"; echo "connected to $2"; exit 0;;\n'
                f'  disconnect) rm -f "{marker}"; echo "disconnected $2"; exit 0;;\n'
                '  -s)\n'
                f'    if [ -f "{marker}" ]; then echo device; exit 0; fi\n'
                '    echo "error: device not found" >&2; exit 1;;\n'
                'esac\n'
                'exit 1\n'
            )
            fake_adb.chmod(0o755)
            link = connect_hotspot(
                gateway="192.168.43.1", adb=str(fake_adb), settle_timeout=0.3
            )
            self.assertEqual(link.serial, "192.168.43.1:5555")
            self.assertFalse(link.already_connected)
            log = calls.read_text()
            self.assertIn("connect 192.168.43.1:5555", log)
            self.assertIn("-s 192.168.43.1:5555 get-state", log)

            # A second call detects the already-connected device.
            again = connect_hotspot(
                gateway="192.168.43.1", adb=str(fake_adb), settle_timeout=0.3
            )
            self.assertTrue(again.already_connected)

    def test_connect_hotspot_failure_has_actionable_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_adb = Path(tmp) / "adb"
            fake_adb.write_text(
                "#!/bin/sh\n"
                'if [ "$1" = "connect" ]; then echo "failed to connect to $2" >&2; exit 1; fi\n'
                'echo "error: device not found" >&2; exit 1\n'
            )
            fake_adb.chmod(0o755)
            with self.assertRaises(RuntimeError) as ctx:
                connect_hotspot(
                    gateway="192.168.43.1",
                    adb=str(fake_adb),
                    settle_timeout=0.05,
                )
            msg = str(ctx.exception)
            self.assertIn("192.168.43.1:5555", msg)
            self.assertIn("adb tcpip 5555", msg)
            self.assertIn("--serial IP:5555", msg)

    def test_main_hotspot_sets_serial_for_camera_and_phone_keys(self):
        frame = cv2.imread(str(BASE_DIR / "test_monkey1.jpg"))
        self.assertIsNotNone(frame)

        class FakeSource:
            def read(self):
                return True, frame.copy()

            def release(self):
                pass

        captured = {}
        fake_listener = mock.Mock()
        fake_listener.error = None
        fake_listener.actions = deque()
        fake_listener.start.return_value = True
        fake_listener.poll.return_value = None

        def fake_open(args):
            captured["serial"] = args.serial
            return FakeSource()

        def fake_connect_hotspot(port=5555):
            captured["port"] = port
            return HotspotLink(
                gateway="192.168.43.1",
                port=5555,
                serial="192.168.43.1:5555",
            )

        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            args = [
                "--source", "phone",
                "--hotspot",
                "--no-display",
                "--no-sound",
                "--max-frames", "2",
                "--log-dir", str(Path(tmp) / "logs"),
                "--snapshot-dir", str(Path(tmp) / "snaps"),
            ]
            with mock.patch.object(wildlife_alert, "connect_hotspot", side_effect=fake_connect_hotspot), \
                 mock.patch.object(wildlife_alert, "open_source", side_effect=fake_open), \
                 mock.patch.object(wildlife_alert, "PhoneKeyListener", return_value=fake_listener) as listener_cls, \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(args)
        self.assertEqual(rc, 0, err.getvalue())
        self.assertEqual(captured["serial"], "192.168.43.1:5555")
        self.assertEqual(captured["port"], 5555)
        listener_cls.assert_called_once_with(serial="192.168.43.1:5555")
        self.assertIn("Phone hotspot: ADB connected at 192.168.43.1:5555", out.getvalue())
        self.assertIn("Phone keys: VOLUME UP", out.getvalue())
        self.assertTrue(fake_listener.close.called)

    def test_main_hotspot_failure_is_logged_and_closes_session(self):
        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = [
                "--source", "phone",
                "--hotspot",
                "--no-display",
                "--no-sound",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]
            with mock.patch.object(
                wildlife_alert,
                "connect_hotspot",
                side_effect=RuntimeError("adb connect 192.168.43.1:5555 failed"),
            ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(args)
            self.assertEqual(rc, 1)
            self.assertIn("Phone hotspot ADB connection failed", err.getvalue())
            events = [
                json.loads(line)
                for line in (root / "logs" / "events.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertEqual(
                [e["event"] for e in events],
                ["session_start", "error", "session_end"],
            )
            self.assertEqual(events[1]["stage"], "hotspot")
            self.assertIn("adb connect 192.168.43.1:5555 failed", events[1]["error"])
            self.assertEqual(events[2]["exit_code"], 1)
            self.assertEqual(events[2]["frames"], 0)
            self.assertIn("hotspot:", events[2]["error"])
            self.assertTrue((root / "logs" / "frames.jsonl").exists())



class DashboardStateTests(unittest.TestCase):
    def test_state_tracks_frame_snapshot_and_multi_species_alert(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            profiles = dashboard_profile_info()
            self.assertEqual([p["key"] for p in profiles], ["monkey", "animals", "combined"])
            by_key = {p["key"]: p for p in profiles}
            self.assertEqual(len(by_key["combined"]["targets"]), 11)
            self.assertEqual(set(by_key["combined"]["ignored"]), {"Human", "person"})
            self.assertTrue(all(p["description"] for p in profiles))

            state = DashboardState(profiles, root / "snaps", source="phone", max_recent=2)
            state.set_current_profile("combined")
            self.assertIsNone(state.latest_jpeg())
            jpeg = b"\xff\xd8preview\xff\xd9"
            state.update_frame(
                profile_key="combined",
                fps=9.46,
                latency_ms=98.24,
                frame_index=3,
                targets={"Monkey": 0.618, "bear": 0.59},
                ignored={"person": 0.91},
                banner={"Monkey": 0.618, "bear": 0.59},
                confirmed={"Monkey", "bear"},
                alerts_total=2,
                jpeg=jpeg,
            )
            self.assertEqual(state.latest_jpeg(), jpeg)
            self.assertEqual(state.wait_for_frame(0, timeout=0.01), (jpeg, 1))
            self.assertEqual(state.wait_for_frame(1, timeout=0.01), (None, 1))

            status = state.as_dict()
            self.assertEqual(status["profile"], "combined")
            self.assertEqual(status["profile_label"], "Monkey + Animals")
            self.assertEqual(status["fps"], 9.5)
            self.assertEqual(status["latency_ms"], 98.2)
            self.assertEqual(status["targets"], {"Monkey": 0.618, "bear": 0.59})
            self.assertEqual(status["ignored"], {"person": 0.91})
            self.assertEqual(status["confirmed"], ["Monkey", "bear"])
            self.assertEqual(status["alerts_total"], 2)
            self.assertEqual([p["key"] for p in status["profiles"] if p["active"]], ["combined"])
            self.assertEqual(status["stream_url"], "/api/stream.mjpg")
            self.assertIn("/api/latest.jpg?seq=", status["latest_frame_url"])

            alert_snap = root / "snaps" / "20261225_082757_001_combined_Monkey+bear.jpg"
            state.record_alert(
                {
                    "timestamp": "2026-12-25T08:27:57+05:45",
                    "event_id": "20261225_082757_001",
                    "profile": "combined",
                    "profile_label": "Monkey + Animals",
                    "species": {"Monkey": 0.6178, "bear": 0.5896},
                    "latency_ms": 89.84,
                    "frame_index": 3,
                    "snapshot": alert_snap,
                    "alerts_total": 2,
                }
            )
            status = state.as_dict()
            # The authoritative total from the app loop is not double-counted.
            self.assertEqual(status["alerts_total"], 2)
            self.assertEqual(status["last_snapshot_kind"], "alert")
            self.assertEqual(status["last_snapshot"], alert_snap.name)
            self.assertEqual(
                status["snapshot_url"],
                "/api/snapshot/20261225_082757_001_combined_Monkey%2Bbear.jpg",
            )
            self.assertEqual(status["last_alert"]["species"], {"Monkey": 0.618, "bear": 0.59})
            self.assertEqual(len(status["recent_alerts"]), 1)

            state.record_snapshot(
                root / "snaps" / "manual_x_combined.jpg",
                kind="manual",
                timestamp="2026-12-25T08:28:05+05:45",
            )
            status = state.as_dict()
            self.assertEqual(status["last_snapshot_kind"], "manual")
            self.assertEqual(status["snapshot_url"], "/api/snapshot/manual_x_combined.jpg")
            # The previous alert remains available in recent alerts.
            self.assertEqual(status["last_alert"]["event_id"], "20261225_082757_001")

            # Standalone record_alert calls without an absolute total add up,
            # and the recent-alert deque stays bounded.
            state.record_alert({"event_id": "e2", "species": {"Monkey": 0.7}, "snapshot": "b.jpg"})
            state.record_alert({"event_id": "e3", "species": {"dog": 0.6}, "snapshot": "c.jpg"})
            status = state.as_dict()
            self.assertEqual(status["alerts_total"], 4)
            self.assertEqual([a["event_id"] for a in status["recent_alerts"]], ["e3", "e2"])

    def test_encode_dashboard_jpeg_downscales(self):
        frame = np.full((480, 640, 3), 128, dtype=np.uint8)
        data = encode_dashboard_jpeg(frame, max_width=320, quality=70)
        self.assertIsNotNone(data)
        decoded = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(decoded.shape[:2], (240, 320))


class DashboardServerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.state = DashboardState(
            dashboard_profile_info(),
            self.root / "snaps",
            source="image",
        )
        self.actions: queue.Queue[tuple[str, str]] = queue.Queue()
        self.server = DashboardServer(
            self.state,
            self.actions,
            host="127.0.0.1",
            port=0,
        ).start()
        self.base = f"http://127.0.0.1:{self.server.port}"

    def tearDown(self):
        self.server.stop()
        self._tmp.cleanup()

    def test_html_status_latest_frame_and_json_controls(self):
        status, headers, body = _http_get(self.base + "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        page = body.decode()
        for needle in (
            "Wildlife Watch",
            "viewport",
            "snapshotBtn",
            "Take Snapshot",
            "/api/profile",
            "/api/stream.mjpg",
            "/api/status",
        ):
            self.assertIn(needle, page)
        self.assertNotIn("<script src=", page)
        self.assertNotIn("https://", page)

        status, headers, body = _http_get(self.base + "/api/status")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("Content-Type", ""))
        data = json.loads(body)
        self.assertTrue(data["ok"])
        self.assertEqual(data["profile"], "monkey")
        self.assertEqual(data["source"], "image")
        self.assertEqual(
            [p["key"] for p in data["profiles"]],
            ["monkey", "animals", "combined"],
        )
        self.assertTrue(data["profiles"][0]["active"])

        status, _, _ = _http_get(self.base + "/api/latest.jpg")
        self.assertEqual(status, 503)

        jpeg = b"\xff\xd8test-frame\xff\xd9"
        self.state.update_frame(
            profile_key="monkey",
            fps=15.2,
            latency_ms=29.1,
            frame_index=3,
            targets={"Monkey": 0.94},
            ignored={"Human": 0.55},
            banner={"Monkey": 0.94},
            confirmed={"Monkey"},
            alerts_total=1,
            jpeg=jpeg,
        )
        status, headers, body = _http_get(self.base + "/api/latest.jpg")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Content-Type"), "image/jpeg")
        self.assertEqual(body, jpeg)
        data = json.loads(_http_get(self.base + "/api/status")[2])
        self.assertEqual(data["targets"], {"Monkey": 0.94})
        self.assertEqual(data["ignored"], {"Human": 0.55})
        self.assertEqual(data["banner"], {"Monkey": 0.94})

        status, _, body = _http_post(self.base + "/api/profile", {"profile": "combined"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["queued"], "profile")
        self.assertEqual(self.actions.get_nowait(), ("profile", "combined"))

        status, _, body = _http_post(self.base + "/api/profile", {"profile": "dragon"})
        self.assertEqual(status, 400)
        self.assertEqual(
            json.loads(body)["allowed"], ["monkey", "animals", "combined"]
        )
        self.assertTrue(self.actions.empty())

        status, _, body = _http_post(self.base + "/api/snapshot", {})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["queued"], "snapshot")
        self.assertEqual(self.actions.get_nowait(), ("snapshot", ""))

        # Cross-origin HTML forms use these content types; JSON is required.
        status, _, _ = _http_post(
            self.base + "/api/profile",
            content_type="application/x-www-form-urlencoded",
            raw=b"profile=combined",
        )
        self.assertEqual(status, 400)
        self.assertTrue(self.actions.empty())

        status, _, _ = _http_post(
            self.base + "/api/snapshot",
            content_type="text/plain",
            raw=b'{"x": 1}',
        )
        self.assertEqual(status, 400)
        self.assertTrue(self.actions.empty())

        status, _, _ = _http_post(self.base + "/api/snapshot", raw=b"{bad json")
        self.assertEqual(status, 400)
        status, _, _ = _http_get(self.base + "/api/unknown")
        self.assertEqual(status, 404)

    def test_snapshot_serving_and_path_traversal_blocked(self):
        snaps = self.root / "snaps"
        snaps.mkdir(parents=True, exist_ok=True)
        (snaps / "alert.jpg").write_bytes(b"\xff\xd8alert\xff\xd9")
        (snaps / "notes.txt").write_text("not an image")
        (self.root / "secret.jpg").write_bytes(b"\xff\xd8secret\xff\xd9")

        status, headers, body = _http_get(self.base + "/api/snapshot/alert.jpg")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Content-Type"), "image/jpeg")
        self.assertEqual(body, b"\xff\xd8alert\xff\xd9")

        status, _, _ = _http_get(self.base + "/api/snapshot/notes.txt")
        self.assertEqual(status, 404)
        status, _, _ = _http_get(self.base + "/api/snapshot/missing.jpg")
        self.assertEqual(status, 404)
        for traversal in (
            "/api/snapshot/..%2Fsecret.jpg",
            "/api/snapshot/%2e%2e%2fsecret.jpg",
            "/api/snapshot/..%5Csecret.jpg",
        ):
            status, _, _ = _http_get(self.base + traversal)
            self.assertIn(status, (400, 404), traversal)

    def test_mjpeg_stream_sends_current_frame(self):
        jpeg = b"\xff\xd8stream-frame\xff\xd9"
        self.state.update_frame(
            profile_key="monkey",
            fps=15.0,
            latency_ms=28.0,
            frame_index=1,
            targets={},
            ignored={},
            banner={},
            confirmed=set(),
            alerts_total=0,
            jpeg=jpeg,
        )
        with urllib.request.urlopen(self.base + "/api/stream.mjpg", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn(
                "multipart/x-mixed-replace",
                resp.headers.get("Content-Type", ""),
            )
            self.assertIn(b"--frame", resp.readline())
            length = None
            while True:
                line = resp.readline()
                if line in (b"\r\n", b"\n", b""):
                    break
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":", 1)[1].strip())
            self.assertEqual(resp.read(length), jpeg)

    def test_parse_global_ipv4_addresses_and_dashboard_urls(self):
        ip_output = (
            "1: lo    inet 127.0.0.1/8 scope host lo\\       valid_lft forever\\\n"
            "2: wlan0    inet 192.168.43.22/24 brd 192.168.43.255 scope global wlan0\\\n"
            "3: eth0    inet 169.254.3.4/16 scope global eth0\\\n"
            "4: eth0    inet 10.0.0.5/24 scope global eth0\\\n"
            "5: usb0    inet 192.168.42.10/24 scope global usb0\\\n"
            "6: docker0    inet 172.17.0.1/16 scope global docker0\\\n"
            "7: tailscale0    inet 100.64.0.10/32 scope global tailscale0\\\n"
            "8: wlan1    inet 192.168.43.22/24 scope global wlan1\\\n"
        )
        self.assertEqual(
            parse_global_ipv4_addresses(ip_output),
            ["192.168.43.22", "10.0.0.5", "192.168.42.10"],
        )
        with mock.patch.object(
            dashboard, "detect_local_ipv4_addresses", return_value=[]
        ):
            self.assertEqual(dashboard_urls(8080), ["http://127.0.0.1:8080"])
        with mock.patch.object(
            dashboard,
            "detect_local_ipv4_addresses",
            return_value=["192.168.43.22", "10.0.0.5"],
        ):
            self.assertEqual(
                dashboard_urls(8080),
                ["http://192.168.43.22:8080", "http://10.0.0.5:8080"],
            )
            self.assertEqual(dashboard_urls(9000, "10.0.0.5"), ["http://10.0.0.5:9000"])

    def test_setup_and_remove_adb_reverse_with_fake_adb(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = root / "calls.txt"
            fake_adb = root / "adb"
            fake_adb.write_text(
                "#!/bin/sh\n"
                f'echo "$@" >> "{calls}"\n'
                "exit 0\n"
            )
            fake_adb.chmod(0o755)
            self.assertTrue(
                setup_adb_reverse("192.168.43.1:5555", 8080, adb=str(fake_adb))
            )
            self.assertTrue(
                remove_adb_reverse("192.168.43.1:5555", 8080, adb=str(fake_adb))
            )
            log = calls.read_text().splitlines()
            self.assertEqual(
                log,
                [
                    "-s 192.168.43.1:5555 reverse tcp:8080 tcp:8080",
                    "-s 192.168.43.1:5555 reverse --remove tcp:8080",
                ],
            )
            self.assertFalse(setup_adb_reverse(None, 8080, adb=str(root / "missing")))
            fake_adb.write_text("#!/bin/sh\nexit 1\n")
            self.assertFalse(setup_adb_reverse(None, 8080, adb=str(fake_adb)))
            self.assertFalse(remove_adb_reverse(None, 8080, adb=str(fake_adb)))


class DashboardIntegrationTests(unittest.TestCase):
    def test_main_dashboard_serves_status_and_reacts_to_controls(self):
        frame = cv2.imread(str(BASE_DIR / "test_monkey2.jpg"))
        self.assertIsNotNone(frame)

        class FakeSource:
            def __init__(self):
                self.stop_event = threading.Event()
                self.released = False
                self.reads = 0

            def read(self):
                if self.stop_event.is_set():
                    raise KeyboardInterrupt
                self.reads += 1
                return True, frame.copy()

            def release(self):
                self.released = True

        fake_source = FakeSource()
        out = io.StringIO()
        err = io.StringIO()
        result: dict[str, int] = {}

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = [
                "--source", "webcam",
                "--profile", "monkey",
                "--conf", "0.40",
                "--no-display",
                "--no-sound",
                "--dashboard",
                "--dashboard-host", "127.0.0.1",
                "--dashboard-port", "0",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]

            def run_main():
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    result["rc"] = wildlife_alert.main(args)

            with mock.patch.object(wildlife_alert, "open_source", return_value=fake_source):
                worker = threading.Thread(target=run_main, daemon=True)
                worker.start()
                try:
                    port = None
                    pattern = re.compile(
                        r"Dashboard \(this laptop\): http://127\.0\.0\.1:(\d+)"
                    )
                    deadline = time.monotonic() + 15.0
                    while time.monotonic() < deadline and worker.is_alive():
                        match = pattern.search(out.getvalue())
                        if match:
                            port = int(match.group(1))
                            break
                        time.sleep(0.05)
                    self.assertIsNotNone(port, err.getvalue())
                    base = f"http://127.0.0.1:{port}"

                    def get_status():
                        code, _, body = _http_get(base + "/api/status")
                        self.assertEqual(code, 200)
                        return json.loads(body)

                    def wait_status(predicate, description):
                        deadline = time.monotonic() + 15.0
                        last = None
                        while time.monotonic() < deadline and worker.is_alive():
                            last = get_status()
                            if predicate(last):
                                return last
                            time.sleep(0.05)
                        self.fail(
                            f"timed out waiting for {description}; last={last}; "
                            f"stderr={err.getvalue()}"
                        )

                    status = wait_status(
                        lambda d: (
                            d["status"] == "running"
                            and d["frame_index"] >= 13
                            and d["alerts_total"] >= 1
                            and bool(d["recent_alerts"])
                        ),
                        "initial Monkey alert",
                    )
                    self.assertEqual(status["profile"], "monkey")
                    self.assertEqual(status["profile_label"], "Monkey Watch")
                    self.assertIn("Monkey", status["targets"])
                    self.assertGreater(status["fps"], 0.0)
                    alert = status["recent_alerts"][0]
                    self.assertEqual(alert["profile"], "monkey")
                    self.assertIn("Monkey", alert["species"])
                    code, headers, snap = _http_get(base + alert["snapshot_url"])
                    self.assertEqual(code, 200)
                    self.assertEqual(headers.get("Content-Type"), "image/jpeg")
                    self.assertIsNotNone(
                        cv2.imdecode(np.frombuffer(snap, np.uint8), cv2.IMREAD_COLOR)
                    )

                    code, _, _ = _http_post(base + "/api/profile", {"profile": "combined"})
                    self.assertEqual(code, 200)
                    status = wait_status(
                        lambda d: (
                            d["profile"] == "combined"
                            and "Monkey" in d["targets"]
                            and "bear" in d["targets"]
                            and d["alerts_total"] >= 3
                            and d["recent_alerts"][0]["profile"] == "combined"
                        ),
                        "combined profile alert after dashboard switch",
                    )
                    self.assertTrue(
                        any(p["key"] == "combined" and p["active"] for p in status["profiles"])
                    )
                    latest = status["recent_alerts"][0]
                    self.assertEqual(set(latest["species"]), {"Monkey", "bear"})
                    self.assertIn("_combined_Monkey+bear.jpg", latest["snapshot"])
                    code, _, snap = _http_get(base + latest["snapshot_url"])
                    self.assertEqual(code, 200)
                    self.assertIsNotNone(
                        cv2.imdecode(np.frombuffer(snap, np.uint8), cv2.IMREAD_COLOR)
                    )

                    code, _, _ = _http_post(base + "/api/snapshot", {})
                    self.assertEqual(code, 200)
                    status = wait_status(
                        lambda d: (
                            d["last_snapshot_kind"] == "manual"
                            and str(d["last_snapshot"]).startswith("manual_")
                            and "_combined.jpg" in d["last_snapshot"]
                        ),
                        "manual snapshot from dashboard request",
                    )
                    self.assertFalse(status["last_snapshot_kind"] == "alert")
                    code, headers, snap = _http_get(base + status["snapshot_url"])
                    self.assertEqual(code, 200)
                    self.assertEqual(headers.get("Content-Type"), "image/jpeg")
                    self.assertIsNotNone(
                        cv2.imdecode(np.frombuffer(snap, np.uint8), cv2.IMREAD_COLOR)
                    )
                finally:
                    fake_source.stop_event.set()
                    worker.join(timeout=15.0)
                    self.assertFalse(worker.is_alive(), "main thread did not stop")

            self.assertEqual(result.get("rc"), 0, err.getvalue())
            self.assertTrue(fake_source.released)
            with open(root / "logs" / "alerts.csv", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual([r["profile"] for r in rows].count("monkey"), 1)
            self.assertEqual([r["profile"] for r in rows].count("combined"), 2)
            self.assertIn("Interrupted by user.", out.getvalue())
            self.assertIn("Dashboard (this laptop): http://127.0.0.1:", out.getvalue())
            self.assertIn("Dashboard controls: live view, profile buttons", out.getvalue())
            events = [
                json.loads(line)
                for line in (root / "logs" / "events.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertTrue(
                any(
                    e["event"] == "profile_switch"
                    and e["source"] == "dashboard"
                    and e["from_profile"] == "monkey"
                    and e["to_profile"] == "combined"
                    for e in events
                )
            )
            self.assertTrue(
                any(
                    e["event"] == "manual_snapshot"
                    and e["source"] == "dashboard"
                    and "_combined.jpg" in e["snapshot_name"]
                    for e in events
                )
            )
            self.assertEqual(events[0]["event"], "session_start")
            self.assertEqual(events[-1]["event"], "session_end")
            frames = [
                json.loads(line)
                for line in (root / "logs" / "frames.jsonl").read_text().splitlines()
                if line.strip()
            ]
            self.assertGreater(len(frames), 0)
            self.assertTrue(any(f["manual_snapshots"] for f in frames))
            self.assertTrue(any(f["alert_event_id"] for f in frames))

    def test_main_dashboard_phone_source_sets_and_removes_adb_reverse(self):
        frame = cv2.imread(str(BASE_DIR / "test_monkey2.jpg"))
        self.assertIsNotNone(frame)

        class FakeSource:
            def read(self):
                return True, frame.copy()

            def release(self):
                pass

        captured: dict[str, tuple] = {}

        def fake_setup(serial, port):
            captured["setup"] = (serial, port)
            return True

        def fake_remove(serial, port):
            captured["remove"] = (serial, port)
            return True

        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = [
                "--source", "phone",
                "--no-phone-keys",
                "--max-frames", "2",
                "--no-display",
                "--no-sound",
                "--dashboard",
                "--dashboard-host", "127.0.0.1",
                "--dashboard-port", "0",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]
            with mock.patch.object(wildlife_alert, "open_source", return_value=FakeSource()), \
                 mock.patch.object(wildlife_alert, "setup_adb_reverse", side_effect=fake_setup), \
                 mock.patch.object(wildlife_alert, "remove_adb_reverse", side_effect=fake_remove), \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(args)
        self.assertEqual(rc, 0, err.getvalue())
        self.assertIn("setup", captured)
        self.assertIn("remove", captured)
        serial, port = captured["setup"]
        self.assertIsNone(serial)
        self.assertGreater(port, 0)
        self.assertEqual(captured["remove"], (None, port))
        self.assertIn(
            f"Dashboard on phone via ADB reverse: http://127.0.0.1:{port}",
            out.getvalue(),
        )
        self.assertIn("Summary: 2 frames", out.getvalue())

    def test_main_dashboard_bind_failure_returns_error(self):
        out = io.StringIO()
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = [
                "--source", "webcam",
                "--max-frames", "1",
                "--no-display",
                "--no-sound",
                "--dashboard",
                "--dashboard-host", "127.0.0.1",
                "--dashboard-port", "0",
                "--log-dir", str(root / "logs"),
                "--snapshot-dir", str(root / "snaps"),
            ]
            with mock.patch.object(
                wildlife_alert.DashboardServer,
                "start",
                side_effect=OSError("address already in use"),
            ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = wildlife_alert.main(args)
        self.assertEqual(rc, 1)
        self.assertIn("Could not start dashboard", err.getvalue())
        self.assertIn("address already in use", err.getvalue())

    def test_dashboard_port_validation(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                wildlife_alert.main(["--dashboard", "--dashboard-port", "70000"])
        self.assertIn("--dashboard-port", str(ctx.exception))


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.stub = self.root / "stub_app.py"
        self.stub.write_text(
            "import signal, sys, time\n"
            "def handle(signum, frame):\n"
            "    print('STUB SIGINT', flush=True)\n"
            "    raise SystemExit(0)\n"
            "signal.signal(signal.SIGINT, handle)\n"
            "print('Loading stub app...', flush=True)\n"
            "print('Dashboard (this laptop): http://127.0.0.1:54321', flush=True)\n"
            "print('Dashboard (phone on same Wi-Fi/hotspot): http://192.168.1.50:54321', flush=True)\n"
            "print('args=' + ' '.join(sys.argv[1:]), flush=True)\n"
            "while True:\n"
            "    time.sleep(0.05)\n"
        )
        self.controller = launcher.LauncherController(
            app_python=launcher.find_app_python(BASE_DIR),
            app_script=self.stub,
            cwd=BASE_DIR,
        )
        self.server = launcher.LauncherServer(
            self.controller, host="127.0.0.1", port=0
        ).start()
        self.base = f"http://127.0.0.1:{self.server.port}"

    def tearDown(self):
        self.server.stop()
        self._tmp.cleanup()

    def _wait_status(self, predicate, timeout=6.0):
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            code, _, body = _http_get(self.base + "/api/status")
            self.assertEqual(code, 200)
            last = json.loads(body)
            if predicate(last):
                return last
            time.sleep(0.05)
        self.fail(f"timed out waiting for launcher status; last={last}")

    def test_launcher_choices_commands_and_page(self):
        self.assertEqual(
            [e["id"] for e in launcher.EXPERIMENT_CHOICES],
            list(EXPERIMENT_PROFILES),
        )
        for exp in launcher.EXPERIMENT_CHOICES:
            meta = EXPERIMENT_PROFILES[exp["id"]]
            self.assertEqual(exp["label"], meta.label)
            self.assertEqual(exp["description"], meta.description)
            self.assertEqual(exp["condition"], meta.condition)
        live_ids = [m["id"] for m in launcher.LIVE_MODES]
        self.assertEqual(len(live_ids), len(set(live_ids)))
        self.assertEqual(len(live_ids), 6)
        for mode in launcher.LIVE_MODES:
            self.assertIn("--source", mode["args"])
            self.assertIn("--profile", mode["args"])
            profile = mode["args"][mode["args"].index("--profile") + 1]
            self.assertIn(profile, PROFILES)
            self.assertTrue(mode["title"] and mode["subtitle"] and mode["description"])

        self.assertEqual(
            launcher.parse_dashboard_line(
                "Dashboard (this laptop): http://127.0.0.1:1234"
            ),
            ("Laptop", "http://127.0.0.1:1234"),
        )
        self.assertEqual(
            launcher.parse_dashboard_line(
                "Dashboard (phone on same Wi-Fi/hotspot): http://192.168.1.50:1234"
            ),
            ("Phone / LAN", "http://192.168.1.50:1234"),
        )
        self.assertEqual(
            launcher.parse_dashboard_line(
                "Dashboard on phone via ADB reverse: http://127.0.0.1:1234"
            ),
            ("Phone via ADB reverse", "http://127.0.0.1:1234"),
        )
        self.assertIsNone(
            launcher.parse_dashboard_line(
                "Dashboard controls: live view, profile buttons, Snapshot, recent alerts."
            )
        )

        ctrl = launcher.LauncherController(
            app_python="/venv/python", app_script=launcher.APP_SCRIPT
        )
        live = ctrl.build_command(
            {
                "kind": "live",
                "id": "combined_phone",
                "dashboard": True,
                "display": True,
                "sound": True,
            }
        )
        self.assertEqual(
            live["argv"][:2], ["/venv/python", str(launcher.APP_SCRIPT)]
        )
        self.assertEqual(
            live["argv"][live["argv"].index("--profile") + 1], "combined"
        )
        self.assertEqual(
            live["argv"][live["argv"].index("--dashboard-port") + 1], "0"
        )
        self.assertNotIn("--no-display", live["argv"])
        self.assertNotIn("--no-sound", live["argv"])
        self.assertIn("wildlife_alert.py", live["display_command"])
        exp = ctrl.build_command(
            {
                "kind": "experiment",
                "id": "exp_monkey_416",
                "trial_condition": "  positive_0.5m_bright_r1  ",
                "dashboard": False,
                "display": False,
                "sound": False,
            }
        )
        self.assertEqual(
            exp["argv"][exp["argv"].index("--experiment") + 1], "exp_monkey_416"
        )
        self.assertEqual(
            exp["argv"][exp["argv"].index("--trial-condition") + 1],
            "positive_0.5m_bright_r1",
        )
        self.assertNotIn("--profile", exp["argv"])
        self.assertIn("--no-display", exp["argv"])
        self.assertIn("--no-sound", exp["argv"])
        self.assertNotIn("--dashboard", exp["argv"])
        self.assertNotIn("--dashboard-port", exp["argv"])
        self.assertEqual(exp["trial_condition"], "positive_0.5m_bright_r1")

        bad_payloads = [
            {"kind": "other", "id": "monkey_phone"},
            {"kind": "live", "id": "missing"},
            {"kind": "experiment", "id": "missing"},
            {"kind": "live", "id": "monkey_phone", "dashboard": "yes"},
            {"kind": "live", "id": "monkey_phone", "trial_condition": "x"},
            {"kind": "experiment", "id": "exp_monkey_416", "trial_condition": "a\nb"},
            {
                "kind": "experiment",
                "id": "exp_monkey_416",
                "trial_condition": "x" * (launcher.MAX_TRIAL_CONDITION + 1),
            },
            {"kind": "live", "id": "monkey_phone", "display": 0},
            {"kind": "live", "id": "monkey_phone", "sound": None},
        ]
        for payload in bad_payloads:
            with self.assertRaises(launcher.LauncherValidationError):
                ctrl.build_command(payload)

        status, headers, body = _http_get(self.base + "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        page = body.decode()
        for needle in (
            "Wildlife Alert Launcher",
            "optDashboard",
            "optDisplay",
            "optSound",
            "startExpBtn",
            "stopBtn",
            "quitBtn",
            "/api/start",
            "/api/status",
            "/api/options",
            "/api/quit",
            "textContent",
        ):
            self.assertIn(needle, page)
        self.assertNotIn("<script src=", page)
        self.assertNotIn("https://", page)

        status, headers, body = _http_get(self.base + "/api/options")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("Content-Type", ""))
        opts = json.loads(body)
        self.assertTrue(opts["ok"])
        self.assertEqual(
            [m["id"] for m in opts["live_modes"]],
            [m["id"] for m in launcher.LIVE_MODES],
        )
        self.assertNotIn("args", opts["live_modes"][0])
        self.assertEqual(
            [e["id"] for e in opts["experiments"]],
            list(EXPERIMENT_PROFILES),
        )
        self.assertEqual(
            opts["defaults"], {"dashboard": True, "display": True, "sound": True}
        )
        self.assertEqual(
            opts["limits"]["trial_condition"], launcher.MAX_TRIAL_CONDITION
        )

        status = json.loads(_http_get(self.base + "/api/status")[2])
        self.assertFalse(status["running"])
        self.assertIsNone(status["active"])
        self.assertIsNone(status["dashboard_url"])

    def test_invalid_requests_rejected(self):
        code, _, body = _http_post(
            self.base + "/api/start", {"kind": "live", "id": "missing"}
        )
        self.assertEqual(code, 400)
        self.assertIn("unknown live mode", json.loads(body)["error"])
        code, _, body = _http_post(
            self.base + "/api/start", {"kind": "experiment", "id": "missing"}
        )
        self.assertEqual(code, 400)
        self.assertIn("unknown experiment", json.loads(body)["error"])
        code, _, _ = _http_post(
            self.base + "/api/start",
            content_type="application/x-www-form-urlencoded",
            raw=b"kind=live&id=monkey_phone",
        )
        self.assertEqual(code, 400)
        code, _, _ = _http_post(
            self.base + "/api/start",
            content_type="text/plain",
            raw=b'{"kind":"live","id":"monkey_phone"}',
        )
        self.assertEqual(code, 400)
        code, _, _ = _http_post(self.base + "/api/start", raw=b"{bad json")
        self.assertEqual(code, 400)
        code, _, _ = _http_get(self.base + "/api/unknown")
        self.assertEqual(code, 404)
        code, _, _ = _http_get(self.base + "/favicon.ico")
        self.assertEqual(code, 204)
        status = json.loads(_http_get(self.base + "/api/status")[2])
        self.assertFalse(status["running"])

    def test_live_start_urls_busy_guard_and_sigint_stop(self):
        payload = {
            "kind": "live",
            "id": "monkey_phone",
            "dashboard": True,
            "display": True,
            "sound": True,
        }
        code, _, body = _http_post(self.base + "/api/start", payload)
        self.assertEqual(code, 200)
        started = json.loads(body)
        self.assertTrue(started["running"])
        self.assertGreater(started["pid"], 0)
        self.assertEqual(started["active"]["id"], "monkey_phone")
        self.assertEqual(started["active"]["title"], "Monkey Watch")

        status = self._wait_status(lambda s: s["dashboard_url"] is not None)
        self.assertEqual(status["dashboard_url"], "http://127.0.0.1:54321")
        self.assertEqual(
            [u["label"] for u in status["urls"]], ["Laptop", "Phone / LAN"]
        )
        self.assertTrue(
            any(
                "args=--source phone --profile monkey --dashboard --dashboard-port 0"
                in line
                for line in status["output"]
            )
        )

        code, _, body = _http_post(self.base + "/api/start", payload)
        self.assertEqual(code, 409)
        self.assertFalse(json.loads(body)["ok"])

        code, _, body = _http_post(self.base + "/api/stop", {})
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["stopping"])
        status = self._wait_status(lambda s: not s["running"])
        self.assertEqual(status["exit_code"], 0)
        self.assertIsNotNone(status["active"])
        self.assertTrue(any("STUB SIGINT" in line for line in status["output"]))

    def test_experiment_payload_uses_trial_condition_and_flags(self):
        code, _, body = _http_post(
            self.base + "/api/start",
            {
                "kind": "experiment",
                "id": "exp_animals_640",
                "trial_condition": " animal_pilot_dog_r1 ",
                "dashboard": False,
                "display": False,
                "sound": False,
            },
        )
        self.assertEqual(code, 200)
        started = json.loads(body)
        self.assertEqual(started["active"]["id"], "exp_animals_640")
        self.assertEqual(started["active"]["trial_condition"], "animal_pilot_dog_r1")
        status = self._wait_status(
            lambda s: any(line.startswith("args=") for line in s["output"])
        )
        arg_lines = [line for line in status["output"] if line.startswith("args=")]
        self.assertEqual(len(arg_lines), 1)
        self.assertEqual(
            arg_lines[0],
            "args=--experiment exp_animals_640 "
            "--trial-condition animal_pilot_dog_r1 --no-display --no-sound",
        )
        code, _, _ = _http_post(self.base + "/api/stop", {})
        self.assertEqual(code, 200)
        self._wait_status(lambda s: not s["running"])

    def test_quit_endpoint_stops_running_app_and_server(self):
        code, _, _ = _http_post(
            self.base + "/api/start",
            {"kind": "live", "id": "webcam_monkey"},
        )
        self.assertEqual(code, 200)
        self._wait_status(
            lambda s: any("Loading stub app" in line for line in s["output"])
        )
        server_thread = self.server.thread
        self.assertIsNotNone(server_thread)
        code, _, body = _http_post(self.base + "/api/quit", {})
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["quitting"])
        server_thread.join(timeout=5.0)
        self.assertFalse(server_thread.is_alive())
        status = self.controller.status()
        self.assertFalse(status["running"])
        self.assertEqual(status["exit_code"], 0)

    def test_second_launch_reuses_existing_launcher(self):
        import contextlib
        import io

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = launcher.main(["--no-open", "--port", str(self.server.port)])
        self.assertEqual(code, 0)
        self.assertIn("already running", out.getvalue())
        self.assertIn(f"http://127.0.0.1:{self.server.port}/", out.getvalue())
        self.assertEqual(
            launcher._existing_launcher_url("127.0.0.1", self.server.port),
            f"http://127.0.0.1:{self.server.port}/",
        )

    def test_real_app_launch_with_temp_logs(self):
        mode_args = (
            "--source",
            "image",
            "--image",
            str(BASE_DIR / "test_monkey1.jpg"),
            "--max-frames",
            "8",
            "--no-display",
            "--no-sound",
            "--log-dir",
            str(self.root / "logs"),
            "--snapshot-dir",
            str(self.root / "snaps"),
        )
        real_controller = launcher.LauncherController(
            cwd=BASE_DIR,
            live_modes=[
                {
                    "id": "smoke",
                    "title": "Smoke",
                    "subtitle": "",
                    "description": "",
                    "args": mode_args,
                }
            ],
        )
        real_server = launcher.LauncherServer(
            real_controller, host="127.0.0.1", port=0
        ).start()
        try:
            base = f"http://127.0.0.1:{real_server.port}"
            code, _, body = _http_post(
                base + "/api/start",
                {
                    "kind": "live",
                    "id": "smoke",
                    "dashboard": True,
                    "display": True,
                    "sound": True,
                },
            )
            self.assertEqual(code, 200)
            deadline = time.monotonic() + 15.0
            status = None
            while time.monotonic() < deadline:
                _, _, body = _http_get(base + "/api/status")
                status = json.loads(body)
                if not status["running"] and status["active"] is not None:
                    break
                time.sleep(0.1)
            self.assertIsNotNone(status)
            self.assertFalse(status["running"])
            self.assertEqual(status["exit_code"], 0, "\n".join(status["output"]))
            self.assertIsNotNone(status["dashboard_url"])
            self.assertTrue(status["dashboard_url"].startswith("http://127.0.0.1:"))
            self.assertTrue(
                any("Summary: 8 frames" in line for line in status["output"])
            )
            self.assertTrue((self.root / "logs" / "frames.jsonl").is_file())
            self.assertTrue((self.root / "logs" / "events.jsonl").is_file())
            self.assertTrue((self.root / "snaps").is_dir())
        finally:
            real_server.stop()


if __name__ == "__main__":
    unittest.main()
