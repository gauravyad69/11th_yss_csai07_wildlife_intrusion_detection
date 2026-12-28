#!/usr/bin/env python3
"""Live smartphone camera source over ADB (USB or wireless debugging).

The phone is used only as the camera.  ``scrcpy`` captures the phone's camera
with Android's Camera2 API and writes a Matroska/H.264 stream over ADB to a
local FIFO.  ``ffmpeg`` decodes that stream to raw BGR frames in a second FIFO.

A background reader thread drains the decoded frames continuously into a tiny
bounded (two-frame) buffer.  If inference or display is slower than the camera
for a moment, older frames are discarded immediately instead of accumulating
into a multi-second or multi-minute lag.  This keeps end-to-end latency around
half a second, which is essential for low-latency alerting.

Requirements on the laptop: ``adb``, ``scrcpy`` (>= 2.0, for camera mirroring),
and ``ffmpeg``.  Requires Android 12+ on the phone.  No app needs to be
installed on the phone.
"""

from __future__ import annotations

import os
import select
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque

import numpy as np


# Camera apps that may hold the camera sensor and make scrcpy fail to open it.
CAMERA_PACKAGES = (
    "com.google.android.GoogleCameraEng",
    "org.lineageos.aperture",
    "co.aospa.sense",
    "com.oplus.camera",
)


def _find_tool(name: str) -> str | None:
    return shutil.which(name)


def adb_devices(adb: str = "adb") -> list[str]:
    """Return serials of ADB devices in the 'device' state."""
    try:
        out = subprocess.run([adb, "devices"], capture_output=True, text=True, check=True).stdout
    except Exception:
        return []
    return [line.split()[0] for line in out.splitlines()[1:] if line.strip().endswith("device")]


class PhoneCamera:
    """Low-latency camera stream from an Android phone connected over ADB.

    Parameters mirror the useful scrcpy camera options.  ``camera_id=0`` is the
    main back camera on the tested Android phone; use ``--camera-id`` to try another
    camera (scrcpy lists them with ``scrcpy --list-cameras``).

    ``read(timeout)`` returns ``(True, bgr_frame)`` or ``(False, None)`` if no
    frame arrived within ``timeout``.  At most two frames are buffered; older
    frames are dropped so the image never becomes stale by more than about two
    frame intervals even if the consumer is slower than the camera.
    """

    def __init__(
        self,
        serial: str | None = None,
        camera_id: int = 0,
        width: int = 640,
        height: int = 480,
        fps: int = 15,
        bit_rate: str = "2M",
        close_camera_apps: bool = True,
        wake: bool = True,
        startup_timeout: float = 25.0,
    ):
        self.adb = _find_tool("adb")
        self.scrcpy = _find_tool("scrcpy")
        self.ffmpeg = _find_tool("ffmpeg")
        missing = [
            n
            for n, p in (("adb", self.adb), ("scrcpy", self.scrcpy), ("ffmpeg", self.ffmpeg))
            if p is None
        ]
        if missing:
            raise RuntimeError("Missing required tool(s): " + ", ".join(missing))

        self.serial = serial
        self.camera_id = camera_id
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self.bit_rate = bit_rate
        self.frame_size = self.width * self.height * 3
        self.startup_timeout = startup_timeout

        self._tmpdir: str | None = None
        self._fifo_in: str | None = None
        self._fifo_out: str | None = None
        self._fd: int | None = None
        self._ffmpeg_proc: subprocess.Popen | None = None
        self._scrcpy_proc: subprocess.Popen | None = None
        self._log_files: list = []

        # Tiny bounded frame queue shared with the reader thread.  Keeping at
        # most two frames preserves back-to-back frames from camera bursts
        # while bounding latency to roughly two frame intervals (~0.13 s);
        # anything older is dropped immediately.
        self._cond = threading.Condition()
        self._queue: deque[np.ndarray] = deque(maxlen=2)
        self._frame_seq = 0
        self._closed = False
        self._error: str | None = None
        self._started_event = threading.Event()
        self._stop_event = threading.Event()
        self._reader_thread: threading.Thread | None = None
        self._started = False
        self._dropped = 0

        if close_camera_apps:
            self._stop_camera_apps()
        if wake:
            self._wake_device()

        self._start()

    # ------------------------------------------------------------------ helpers
    @property
    def dropped_frames(self) -> int:
        """Number of frames overwritten before being read (dropped stale frames)."""
        with self._cond:
            return self._dropped

    def _adb_args(self) -> list[str]:
        return [self.adb] + (["-s", self.serial] if self.serial else [])

    def _stop_camera_apps(self) -> None:
        for pkg in CAMERA_PACKAGES:
            try:
                subprocess.run(
                    self._adb_args() + ["shell", "am", "force-stop", pkg],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
            except Exception:
                pass

    def _wake_device(self) -> None:
        try:
            subprocess.run(
                self._adb_args() + ["shell", "input", "keyevent", "KEYCODE_WAKEUP"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
        except Exception:
            pass

    def _cleanup_processes(self) -> None:
        self._stop_event.set()
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
        for proc in (self._scrcpy_proc, self._ffmpeg_proc):
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
        for proc in (self._scrcpy_proc, self._ffmpeg_proc):
            if proc is not None:
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                    except OSError:
                        pass
        self._scrcpy_proc = None
        self._ffmpeg_proc = None
        reader = self._reader_thread
        if reader is not None and reader.is_alive():
            reader.join(timeout=1.0)
        self._reader_thread = None
        for fh in self._log_files:
            try:
                fh.close()
            except Exception:
                pass
        self._log_files = []
        if self._tmpdir:
            shutil.rmtree(self._tmpdir, ignore_errors=True)
            self._tmpdir = None

    def _log_tail(self, name: str, limit: int = 1200) -> str:
        if not self._tmpdir:
            return ""
        path = os.path.join(self._tmpdir, name)
        try:
            with open(path, errors="replace") as fh:
                return fh.read()[-limit:].strip()
        except OSError:
            return ""

    # -------------------------------------------------------------------- start
    def _start(self) -> None:
        self._tmpdir = tempfile.mkdtemp(prefix="wildlife_phone_")
        self._fifo_in = os.path.join(self._tmpdir, "camera.mkv")
        self._fifo_out = os.path.join(self._tmpdir, "frames.raw")
        os.mkfifo(self._fifo_in)
        os.mkfifo(self._fifo_out)

        scrcpy_log = open(os.path.join(self._tmpdir, "scrcpy.log"), "wb")
        ffmpeg_log = open(os.path.join(self._tmpdir, "ffmpeg.log"), "wb")
        self._log_files = [scrcpy_log, ffmpeg_log]

        ffmpeg_cmd = [
            self.ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-nostats",
            "-analyzeduration",
            "100000",
            # Single-threaded H.264 decode is plenty for 640x480 and leaves
            # CPU cores free for inference and the display.
            "-threads",
            "1",
            "-i",
            self._fifo_in,
            # Variable frame rate: pass camera frames through without
            # duplicating/dropping for timestamp gaps, and without the rawvideo
            # muxer rejecting non-monotonic camera timestamps.
            "-fps_mode",
            "vfr",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-an",
            "-sn",
            "-dn",
            self._fifo_out,
        ]
        scrcpy_cmd = [
            self.scrcpy,
            "--video-source=camera",
            f"--camera-id={self.camera_id}",
            f"--camera-size={self.width}x{self.height}",
            f"--camera-fps={self.fps}",
            "--no-audio",
            "--no-window",
            f"--record={self._fifo_in}",
            "--record-format=mkv",
            f"--video-bit-rate={self.bit_rate}",
            "--stay-awake",
        ]
        if self.serial:
            scrcpy_cmd[1:1] = ["--serial", self.serial]

        # ffmpeg waits for the scrcpy input FIFO; scrcpy waits for ffmpeg to
        # open it.  Both write diagnostics to files (never block on pipes).
        self._ffmpeg_proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.DEVNULL,
            stdout=ffmpeg_log,
            stderr=ffmpeg_log,
            bufsize=0,
        )
        self._scrcpy_proc = subprocess.Popen(
            scrcpy_cmd,
            stdin=subprocess.DEVNULL,
            stdout=scrcpy_log,
            stderr=scrcpy_log,
            bufsize=0,
        )

        self._reader_thread = threading.Thread(
            target=self._reader_loop, name="phone-camera-reader", daemon=True
        )
        self._reader_thread.start()

        # Wait for the first complete frame (phone camera warm-up takes ~4-7 s)
        # or for a startup failure, with a bounded timeout.
        deadline = time.monotonic() + self.startup_timeout
        while True:
            if self._started_event.wait(timeout=0.1):
                self._started = True
                return
            with self._cond:
                closed = self._closed
                err = self._error
            if closed:
                break
            if time.monotonic() >= deadline:
                break

        sc_log = self._log_tail("scrcpy.log")
        ff_log = self._log_tail("ffmpeg.log")
        self._cleanup_processes()
        detail = "\n".join(x for x in (err, sc_log, ff_log) if x)
        raise RuntimeError(
            "Phone camera did not start within "
            f"{self.startup_timeout:.0f} s. Check that the phone is connected "
            "(`adb devices`), unlocked/awake, and no other camera app is open."
            + (f"\n{detail}" if detail else "")
        )

    # ------------------------------------------------------------------- reader
    def _reader_loop(self) -> None:
        """Drain ffmpeg output continuously, keeping only the newest frame."""
        fd = None
        frame_size = self.frame_size
        buf = bytearray()
        got_any_data = False
        error: str | None = None
        try:
            # Non-blocking open succeeds immediately even before ffmpeg opens
            # the write end, so shutdown stays responsive during startup.
            fd = os.open(self._fifo_out, os.O_RDONLY | os.O_NONBLOCK)
            self._fd = fd
            no_writer_polls = 0
            while not self._stop_event.is_set():
                try:
                    ready, _, _ = select.select([fd], [], [], 0.2)
                except (OSError, ValueError):
                    break
                if not ready:
                    continue
                try:
                    chunk = os.read(fd, min(262144, frame_size - len(buf) if buf else frame_size))
                except BlockingIOError:
                    continue
                except OSError:
                    break

                if not chunk:
                    # EOF on a FIFO means no writer is connected (yet, during
                    # startup) or ffmpeg has closed its output (shutdown).
                    if got_any_data:
                        break
                    ff_exited = self._ffmpeg_proc is not None and self._ffmpeg_proc.poll() is not None
                    if ff_exited:
                        no_writer_polls += 1
                        if no_writer_polls >= 3:
                            error = "ffmpeg exited before producing video frames"
                            break
                    time.sleep(0.01)
                    continue

                got_any_data = True
                buf.extend(chunk)
                while len(buf) >= frame_size:
                    raw = bytes(buf[:frame_size])
                    del buf[:frame_size]
                    frame = np.frombuffer(raw, dtype=np.uint8).reshape(
                        self.height, self.width, 3
                    ).copy()
                    with self._cond:
                        if len(self._queue) == self._queue.maxlen:
                            self._dropped += 1
                        self._queue.append(frame)
                        self._frame_seq += 1
                        self._cond.notify_all()
                    if not self._started_event.is_set():
                        self._started_event.set()
        except Exception as exc:  # pragma: no cover - defensive
            error = f"camera reader error: {exc}"
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if self._fd == fd:
                self._fd = None
            with self._cond:
                self._closed = True
                if error and not self._error:
                    self._error = error
                self._cond.notify_all()

    # --------------------------------------------------------------------- read
    def read(self, timeout: float = 5.0):
        """Return ``(True, BGR frame)`` or ``(False, None)`` on timeout/EOF.

        Frames are returned in order from a tiny two-frame buffer; frames older
        than that are dropped by the reader thread so latency stays bounded
        at about two frame intervals even if inference cannot keep up.
        """
        if not self._started:
            return False, None
        deadline = time.monotonic() + timeout
        with self._cond:
            while not self._queue and not self._closed:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False, None
                self._cond.wait(timeout=remaining)
            if self._queue:
                return True, self._queue.popleft()
            return False, None

    def diagnostics(self) -> str:
        sc = self._log_tail("scrcpy.log", 400)
        ff = self._log_tail("ffmpeg.log", 400)
        return "\n".join(x for x in (sc, ff) if x)

    def release(self) -> None:
        self._started = False
        self._cleanup_processes()

    def __del__(self):  # pragma: no cover - best effort cleanup
        try:
            self.release()
        except Exception:
            pass
