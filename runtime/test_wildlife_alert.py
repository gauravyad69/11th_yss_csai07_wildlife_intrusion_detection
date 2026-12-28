#!/usr/bin/env python3
"""Unit tests for the Wildlife Intrusion Detection and Alert System."""

from __future__ import annotations

import csv
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from web_dashboard import DashboardData
from wildlife_alert import (
    BASE_DIR,
    PROFILES,
    AlertSoundPlayer,
    ConfirmationTracker,
    Detection,
    Detector,
    EnsembleDetector,
    EventLogger,
    annotate_frame,
)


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
            logger = EventLogger(root / "logs", root / "snaps")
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


class DrawingTests(unittest.TestCase):
    def test_ignored_person_boxes_hidden_by_default(self):
        frame = np.full((120, 160, 3), 90, dtype=np.uint8)
        person = Detection(
            box=np.array([20, 20, 90, 100]),
            species="person",
            conf=0.9,
            ignored=True,
        )
        base = annotate_frame(frame, [], "Expo Mode", 10.0, 50.0, None)
        hidden = annotate_frame(frame, [person], "Expo Mode", 10.0, 50.0, None)
        shown = annotate_frame(
            frame, [person], "Expo Mode", 10.0, 50.0, None, show_ignored=True
        )
        self.assertTrue(np.array_equal(base, hidden))
        self.assertFalse(np.array_equal(base, shown))


class ModelAndProfileTests(unittest.TestCase):
    def test_profiles_keep_humans_out_of_alerts(self):
        monkey = PROFILES["monkey"]
        animals = PROFILES["animals"]
        expo = PROFILES["expo"]
        self.assertIn("Monkey", monkey.target_classes)
        self.assertNotIn("Human", monkey.target_classes)
        self.assertIn("Human", monkey.ignored_classes)
        self.assertNotIn("person", animals.target_classes)
        self.assertIn("person", animals.ignored_classes)
        self.assertEqual(animals.target_classes, ("cow", "elephant"))
        # Expo Mode is limited to exactly three animals and ignores people.
        self.assertEqual(expo.target_classes, ("Monkey", "cow", "elephant"))
        self.assertIn("Human", expo.ignored_classes)
        self.assertIn("person", expo.ignored_classes)
        self.assertEqual(expo.extra_model, "yolov8n.onnx")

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

    def test_expo_recorded_sound_clips_are_present(self):
        announcer = AlertSoundPlayer(
            enabled=False,
            sound_dir=BASE_DIR / "assets" / "expo_sounds",
        )
        self.assertEqual(set(announcer.recorded), {"monkey", "cow", "elephant", "dog", "horse"})

    def test_expo_ensemble_detects_monkey_and_suppresses_human(self):
        expo = PROFILES["expo"]
        detector = EnsembleDetector(
            expo,
            BASE_DIR / "monkey_yolov8n_416.onnx",
            imgsz=416,
            extra_model_path=BASE_DIR / "yolov8n.onnx",
            extra_imgsz=640,
            conf=0.40,
            iou=0.45,
            threads=2,
        )
        monkey_image = cv2.imread(str(BASE_DIR / "test_monkey1.jpg"))
        self.assertIsNotNone(monkey_image)
        dets = detector.detect(monkey_image)
        self.assertTrue(any(d.species == "Monkey" and d.conf > 0.8 for d in dets), dets)

        # Exercise the human-overlap guard without shipping a personal photo:
        # an overlapping high-confidence person detection suppresses Monkey.
        class StaticDetector:
            def __init__(self, detections):
                self.detections = detections

            def detect(self, frame):
                return self.detections

        box = np.array([10.0, 10.0, 110.0, 110.0])
        guarded_detector = EnsembleDetector.__new__(EnsembleDetector)
        guarded_detector.profile = expo
        guarded_detector.detectors = [
            StaticDetector([Detection(box=box, species="Monkey", conf=0.90)]),
            StaticDetector([Detection(box=box, species="person", conf=0.90, ignored=True)]),
        ]
        human_dets = guarded_detector.detect(np.zeros((120, 120, 3), dtype=np.uint8))
        self.assertFalse(any(d.species == "Monkey" for d in human_dets), human_dets)
        self.assertTrue(any(d.species == "person" and d.ignored for d in human_dets), human_dets)


class DashboardTests(unittest.TestCase):
    def test_dashboard_reads_live_status_and_filters_old_alerts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            logs = root / "logs"
            snaps = root / "snaps"
            logs.mkdir()
            snaps.mkdir()
            (snaps / "new.jpg").write_bytes(b"fake-jpeg")
            now = dt.datetime.now().astimezone()
            status = {
                "updated": now.isoformat(timespec="seconds"),
                "started_at": "2026-12-22T10:00:00+05:45",
                "running": True,
                "profile_label": "Expo Mode",
                "fps": 9.5,
                "latency_ms": 101.2,
                "targets": {"Monkey": 0.93},
                "alerts_total": 2,
                "session_counts": {"Monkey": 2, "cow": 1},
            }
            (logs / "live_status.json").write_text(json.dumps(status), encoding="utf-8")
            with open(logs / "alerts.csv", "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["timestamp", "event_id", "profile", "species", "confidence", "latency_ms", "frame_index", "snapshot"])
                writer.writerow(["2026-12-22T09:59:00+05:45", "old", "expo", "Monkey", "0.9", "100", "3", str(snaps / "old.jpg")])
                writer.writerow(["2026-12-22T10:01:00+05:45", "new", "expo", "Monkey", "0.93", "101", "3", str(snaps / "new.jpg")])
            data = DashboardData(logs, snaps).build_state()
            self.assertTrue(data["status"]["online"])
            self.assertEqual(data["counts"], {"Monkey": 2, "cow": 1})
            self.assertEqual(len(data["alerts"]), 1)
            self.assertEqual(data["alerts"][0]["event_id"], "new")
            self.assertEqual(data["alerts"][0]["snapshot_url"], "/snapshot/new.jpg")
            dash = DashboardData(logs, snaps)
            self.assertIsNotNone(dash.snapshot_path("new.jpg"))
            self.assertIsNone(dash.snapshot_path("../live_status.json"))
            self.assertIsNone(dash.snapshot_path("missing.jpg"))


if __name__ == "__main__":
    unittest.main()
