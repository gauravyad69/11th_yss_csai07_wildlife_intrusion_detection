#!/usr/bin/env python3
"""Hands-free field controls for the Wildlife Intrusion Detection app.

Two ways to switch detection profiles without a keyboard or mouse:

* **Laptop touchscreen** -- large on-screen profile buttons and a Snapshot
  button drawn on the video frame (``build_touch_layout`` / ``hit_test_touch``).
  OpenCV's Qt window converts touchscreen taps into left-button mouse events;
  ``wildlife_alert.py`` maps those image coordinates back to the buttons.
* **Phone only** -- while the Android phone is the camera over ADB, its
  hardware volume keys are read with ``adb shell getevent -l``.  VOLUME UP
  selects the next profile and VOLUME DOWN the previous one; no app is
  installed on the phone.  ``PhoneKeyListener`` runs the listener in a
  background thread and puts ``"next"`` / ``"prev"`` actions in a queue.
"""

from __future__ import annotations

import dataclasses
import queue
import re
import shutil
import subprocess
import threading

Rect = tuple[int, int, int, int]

HELP_BAR_HEIGHT = 24
TOUCH_BUTTON_HEIGHT = 46
TOUCH_MARGIN = 6
TOUCH_GAP = 4


@dataclasses.dataclass(frozen=True)
class TouchLayout:
    """Button rectangles in the video frame's native pixel coordinates."""

    profiles: dict[str, Rect]
    snapshot: Rect
    bar_top: int


def build_touch_layout(width: int, height: int, profile_keys: list[str] | tuple[str, ...]) -> TouchLayout:
    """Lay out large (>= 46 px native) profile and Snapshot buttons."""
    keys = list(profile_keys)
    if not keys:
        raise ValueError("profile_keys must not be empty")
    if width < 320 or height < 200:
        raise ValueError("frame too small for touch controls")

    y1 = height - HELP_BAR_HEIGHT - 4
    y0 = max(0, y1 - TOUCH_BUTTON_HEIGHT)
    snap_w = max(78, int(round(width * 0.15)))
    snap_x1 = width - TOUCH_MARGIN
    snap_x0 = snap_x1 - snap_w
    profiles_right = snap_x0 - TOUCH_GAP
    total_w = profiles_right - TOUCH_MARGIN
    btn_w = (total_w - TOUCH_GAP * (len(keys) - 1)) // len(keys)

    profiles: dict[str, Rect] = {}
    x = TOUCH_MARGIN
    for key in keys:
        profiles[key] = (x, y0, x + btn_w, y1)
        x += btn_w + TOUCH_GAP
    snapshot = (snap_x0, y0, snap_x1, y1)
    return TouchLayout(profiles=profiles, snapshot=snapshot, bar_top=y0)


def hit_test_touch(layout: TouchLayout, x: int, y: int) -> tuple[str, str] | None:
    """Return ``("profile", key)`` / ``("snapshot", "")`` for a tap, else None."""
    for key, (x1, y1, x2, y2) in layout.profiles.items():
        if x1 <= x < x2 and y1 <= y < y2:
            return ("profile", key)
    x1, y1, x2, y2 = layout.snapshot
    if x1 <= x < x2 and y1 <= y < y2:
        return ("snapshot", "")
    return None


def cycle_profile(current: str, keys: list[str] | tuple[str, ...], step: int = 1) -> str:
    """Return the next/previous profile key, wrapping around."""
    ordered = list(keys)
    if not ordered:
        raise ValueError("profile list must not be empty")
    if current not in ordered:
        return ordered[0] if step >= 0 else ordered[-1]
    return ordered[(ordered.index(current) + step) % len(ordered)]


_VOLUME_KEY_RE = re.compile(r"\bKEY_VOLUME_?(UP|DOWN)\s+(DOWN|UP|REPEAT)\b")


def parse_volume_key_line(line: str) -> str | None:
    """Parse one ``getevent -l`` line.

    Returns ``"next"`` on a fresh VOLUMEUP press (value DOWN/1), ``"prev"`` on
    VOLUMEDOWN, and None for key releases, repeats or unrelated events.
    """
    if "EV_KEY" not in line:
        return None
    match = _VOLUME_KEY_RE.search(line)
    if not match or match.group(2) != "DOWN":
        return None
    return "next" if match.group(1) == "UP" else "prev"


class PhoneKeyListener:
    """Read the phone's volume keys over the existing ADB connection.

    Runs ``adb [-s serial] shell getevent -l`` in a daemon thread and enqueues
    ``"next"`` / ``"prev"`` actions.  Any error (no adb, getevent blocked,
    phone disconnected) is stored in ``error`` without raising to the caller.
    """

    def __init__(self, serial: str | None = None, adb: str | None = None):
        self.serial = serial
        self.adb = adb if adb is not None else shutil.which("adb")
        self.actions: queue.Queue[str] = queue.Queue()
        self.error: str | None = None
        self._stop = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None

    def command(self) -> list[str] | None:
        if not self.adb:
            return None
        cmd = [self.adb]
        if self.serial:
            cmd += ["-s", self.serial]
        cmd += ["shell", "getevent", "-l"]
        return cmd

    def start(self) -> bool:
        if self._thread is not None:
            return True
        cmd = self.command()
        if cmd is None:
            self.error = "adb not found"
            return False
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except OSError as exc:
            self.error = f"could not start adb: {exc}"
            return False
        self._thread = threading.Thread(
            target=self._reader, name="phone-volume-keys", daemon=True
        )
        self._thread.start()
        return True

    def _reader(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        messages: list[str] = []
        try:
            for line in proc.stdout:
                if self._stop.is_set():
                    break
                text = line.strip()
                if text and not text.startswith("/dev/input/") and not text.startswith("add device"):
                    messages.append(text)
                action = parse_volume_key_line(line)
                if action:
                    self.actions.put(action)
            rc = proc.poll()
            if rc is None:
                rc = proc.wait(timeout=1)
            if not self._stop.is_set() and rc != 0 and not self.error:
                tail = " | ".join(messages[-2:]) if messages else f"exit code {rc}"
                self.error = f"getevent unavailable ({tail})"
        except Exception as exc:  # pragma: no cover - defensive for shutdown
            if not self._stop.is_set():
                self.error = str(exc)

    def poll(self) -> str | None:
        try:
            return self.actions.get_nowait()
        except queue.Empty:
            return None

    def close(self) -> None:
        self._stop.set()
        proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
        if proc is not None and proc.stdout is not None:
            try:
                proc.stdout.close()
            except Exception:
                pass
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)
        self._thread = None
        self._proc = None
