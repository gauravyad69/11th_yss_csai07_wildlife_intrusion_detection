#!/usr/bin/env python3
"""Unit tests for the Wildlife Intrusion Detection and Alert System."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from wildlife_alert import (
    BASE_DIR,
    PROFILES,
    ConfirmationTracker,
    Detector,
    EnsembleDetector,
    EventLogger,
    SpeechAnnouncer,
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
        self.assertIn("dog", animals.target_classes)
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
        announcer = SpeechAnnouncer(
            enabled=False,
            sound_dir=BASE_DIR / "assets" / "expo_sounds",
        )
        self.assertEqual(set(announcer.recorded), {"monkey", "cow", "elephant"})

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

        human_image = cv2.imread(str(BASE_DIR / "human-only test photo"))
        self.assertIsNotNone(human_image)
        human_dets = detector.detect(human_image)
        self.assertFalse(any(d.species == "Monkey" for d in human_dets), human_dets)
        self.assertTrue(any(d.species == "person" and d.ignored for d in human_dets), human_dets)


if __name__ == "__main__":
    unittest.main()
