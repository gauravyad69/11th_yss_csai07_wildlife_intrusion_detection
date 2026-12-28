"""Network camera sources for ESP32-CAM (AI-Thinker / CameraWebServer firmware).

The ESP32-CAM serves two useful endpoints:
  http://<ip>/          control page
  http://<ip>/capture   single JPEG still
  http://<ip>:81/stream endless multipart MJPEG stream

Both sources expose the same read()/release() interface as cv2.VideoCapture.
Uses only the standard library + numpy + OpenCV.
"""

import time
import urllib.request

import cv2
import numpy as np


def _decode(data):
    return cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)


class MJPEGSource:
    """Reads JPEG frames from a multipart/x-mixed-replace HTTP stream."""

    def __init__(self, url, timeout=10, retries=3):
        self.url = url
        self.timeout = timeout
        self.retries = retries
        self.stream = None
        self.buf = b""
        self._open()

    def _open(self):
        if self.stream is not None:
            try:
                self.stream.close()
            except Exception:
                pass
        self.stream = urllib.request.urlopen(self.url, timeout=self.timeout)
        self.buf = b""

    def read(self):
        """Return (True, BGR frame) or (False, None) if reconnect keeps failing."""
        for attempt in range(self.retries):
            try:
                while True:
                    chunk = self.stream.read(4096)
                    if not chunk:
                        self._open()
                        continue
                    self.buf += chunk
                    while True:
                        start = self.buf.find(b"\xff\xd8")  # SOI
                        if start < 0:
                            self.buf = self.buf[-1:] if self.buf else b""
                            break
                        end = self.buf.find(b"\xff\xd9", start + 2)  # EOI
                        if end < 0:
                            break
                        jpeg = self.buf[start:end + 2]
                        self.buf = self.buf[end + 2:]
                        frame = _decode(jpeg)
                        if frame is not None:
                            return True, frame
            except Exception:
                if attempt + 1 < self.retries:
                    time.sleep(0.5)
                    self._open()
        return False, None

    def release(self):
        if self.stream is not None:
            try:
                self.stream.close()
            except Exception:
                pass
            self.stream = None


class SnapshotSource:
    """Polls a single-JPEG endpoint (e.g. /capture) on every read()."""

    def __init__(self, url, timeout=5):
        self.url = url
        self.timeout = timeout

    def read(self):
        try:
            data = urllib.request.urlopen(self.url, timeout=self.timeout).read()
            frame = _decode(data)
            return (True, frame) if frame is not None else (False, None)
        except Exception:
            return False, None

    def release(self):
        pass
