# 04 — How the Video Latency Was Reduced (2–3 minutes → ~0.5 s)

Separate postmortem / engineering report. This documents the original latency problem on the live phone-camera app, the root-cause analysis, experiments, rejected fixes, final code changes, and measured results. Useful for YSS questions about system performance and iterative debugging.

## 1. Executive summary

- **Symptom:** live phone video in `wildlife_alert.py` lagged real time by **2–3 minutes**.
- **Main causes:**
  1. ONNX Runtime worker threads were **spin-waiting at ~100% CPU** between frames, saturating all four cores and starving `scrcpy`/`ffmpeg`/display.
  2. The app processed every decoded frame synchronously with no dropping, so whenever processing/display was momentarily slower than the camera, queued frames accumulated into unbounded lag.
  3. `ffmpeg` was multi-threaded and running default CFR mode, duplicating frames (“More than 1000 frames duplicated”).
  4. Frame timing included the wait for the next frame, obscuring whether latency was inference or source wait.
- **Fix:**
  - Disable ORT spin-waiting (`allow_spinning=0`) and default to 3 threads; limit OpenCV to 1 thread.
  - Continuous reader thread with a tiny bounded **2-frame deque** that drops stale frames; never blocks the FIFO pipeline; log drops.
  - `ffmpeg`: single decode thread, `-analyzeduration 100000`, `-fps_mode vfr`.
  - Clean SIGTERM/SIGHUP handling and accurate processing timing/summary.
- **Result:** measured against a live on-screen millisecond clock, the decoded phone image is **~0.4–0.6 s behind real time**, constant over an 8–9 s run, including with YOLOv8n inference running on every frame. Process CPU dropped from **~470% (all four cores)** to **~92% of one core**. Processing throughput reached **15.2 FPS** with **0 steady drops** after the startup burst.

## 2. Original symptom and incident evidence

The user reported: *“the video is way too slow like 2-3 minutes slow (latency)”*.

A running `wildlife_alert.py` process from an earlier live test was inspected:

- PID 28059 running `.venv/bin/python wildlife_alert.py` since 20:35, still running minutes later.
- `/proc` thread stats showed:
  - main Python thread ~92% CPU
  - three ONNX Runtime worker threads ~97.5% CPU each
  - OpenCV worker threads ~4–7% each
  - ffmpeg ~3%, scrcpy ~1–2%
  - total process CPU ~470% → all four physical cores saturated.
- `logs/alerts.csv` showed frame indices growing ~18–20 frames per second (e.g. frame 169 at 20:35:39, frame 1768 at 20:36:58, frame 6641 at 20:40:56), partly inflated by ffmpeg frame duplication. Even when the app appeared to process ~20 fps, rendering/display and camera pipeline were starved and stale frames accumulated.
- `/tmp/wildlife_phone_.../ffmpeg.log` contained:
  `[vf#0:0] More than 1000 frames duplicated`
- `snapshots/` from that run showed the phone pointed at a laptop screen showing a monkey image; 9 live alerts were logged with Monkey confidences 42–69%.
- The app had a `PhoneCamera.read()` that synchronously read one frame from a FIFO per loop, with ffmpeg output blocking when the app wasn't reading, and no stale-frame discard logic.

Note: during diagnosis a separate camera probe was run concurrently with the old app; this caused Android Camera2 disconnection errors in the old process (`CameraDeviceImpl.createCaptureSessionInternal ... camera device has been disconnected (code 4)`). Lesson: only one process can hold the phone camera at a time.

## 3. Root-cause analysis

### 3.1 ONNX Runtime spin-wait saturated all CPU cores

ONNX Runtime's CPU thread pool busy-spins between `session.run()` calls by default when `intra_op_num_threads > 1`. Even at 15–20 fps, with 4 threads it kept 4 threads near 100% CPU continuously, leaving little CPU for:

- `scrcpy` H.264 encoding/writing,
- `ffmpeg` decoding,
- Python drawing / OpenCV `imshow` / XWayland compositor,
- system scheduler / phone ADB transfer.

The app was effectively CPU-starved. Setting session options:

```python
options.add_session_config_entry("session.intra_op.allow_spinning", "0")
options.add_session_config_entry("session.inter_op.allow_spinning", "0")
```

stopped idle worker spinning (worker threads dropped from ~97% to ~0.8% each in live test). Using default `--threads 3` instead of 4 also leaves headroom on the 4-core CPU (at the cost of a few ms per inference; still far faster than the 15 fps source).

### 3.2 Frame backlog / no dropping

Original app loop:

```python
ok, frame = source.read()     # read next raw frame from FIFO
detections = detector.detect(frame)
annotated = annotate_frame(...)
cv2.imshow(...)
```

The reader consumed frames strictly in order at processing speed. If the consumer was slower than the camera even slightly, Frames queued in ffmpeg/scrcpy/Android buffers and never caught up; at 15 fps, a modest 2–5 fps deficit accumulates minutes of lag over a long run. Also during startup, `ffmpeg`/scrcpy emit a burst of buffered frames that the app processed one by one, starting with stale frames. Switching profiles also pauses the loop to load a model while frames pile up.

### 3.3 ffmpeg duplication and buffering

- Default `ffmpeg` output frame sync (`cfr`/auto) duplicated frames to fill timestamp gaps → extra CPU and frame indices advanced faster than real time.
- Default probe buffer (`-probesize`/`-analyzeduration`) delayed first output; `-analyzeduration 100000` reduced startup to ~5 s, though a burst of buffered camera frames still arrives at first output (latest-frame/small-queue dropping discards it).
- Multi-threaded H.264 decode was unnecessary for 640×480 and added CPU contention.

### 3.4 Misleading timing metric

`t_frame = time.perf_counter()` was recorded **before** `source.read()`, so `latency_ms` included waiting for the next frame (often 60–200 ms, occasionally seconds during camera hiccups) rather than showing inference time. Moved `t_frame` after `read()` so displayed/logged latency reflects processing time (detection + alert decision). Also the final summary elapsed time included `PhoneCamera.release()` cleanup; fixed by recording `end_time` before release.

## 4. Diagnostic experiments and findings

### 4.1 FIFO/scrcpy capture experiments

- `scrcpy --video-source=camera --camera-id=2 --camera-size=640x480 --camera-fps=15 --no-audio --no-window --record=<fifo> --record-format=mkv` with `ffmpeg -i <fifo> -f rawvideo -pix_fmt bgr24 <out>` produced 30 raw frames = 27,648,000 bytes (640×480×3×30) in ~6 s. Confirmed H.264 stream and raw pipeline work.
- Direct Python `Popen` reading ffmpeg **stdout pipe** gave no frames in initial probe; using two FIFOs (`camera.mkv`, `frames.raw`) with ffmpeg logging to files worked reliably. (Pipe-buffer/startup probing issues.)
- Python probe output-to-FIFO showed initial burst then steady stream:
  - e.g. 100 frames read with first at 0.05 s, first intervals 0.001–0.003 s, then real-time; ~19.5 fps over a short window.
  - Live probe with 202 frames over 12.0 s → 16.83 fps including startup burst; steady intervals ~0.06–0.15 s.
- Camera-only clock test before fixes already showed ~0.44–0.68 s latency once frames are read continuously. The huge lag was in the app pipeline/CPU starvation, not the raw scrcpy camera itself.

### 4.2 ffmpeg output-mode tests

Each test ran scrcpy camera 0 at 640×480/15 through FFmpeg to a raw FIFO, measuring startup, burst, steady rate, errors:

| Mode/options | Startup | Result |
|---|---|---|
| Baseline (no fps_mode, no probe tuning) | 6.2 s | 167 frames / 8 s; bins after burst ~14–16/s; startup burst ~62 frames delivered at once |
| `-fps_mode vfr` | 6.4 s | similar steady ~15/s; no errors; chosen |
| `-fps_mode drop` | — | ffmpeg rejected: `Invalid value drop specified for fps_mode` |
| `-use_wallclock_as_timestamps 1 -fps_mode passthrough` | 9.6 s | repeated muxer errors: `Application provided invalid, non monotonically increasing dts ...` |
| `-fps_mode passthrough` alone | 7.7 s | In actual raw FIFO app run, ffmpeg **stalled/exited** after ~3 s with `[rawvideo] Application provided invalid, non monotonically increasing dts to muxer in stream 0: 2 >= 2`; app starved during clock test → rejected |
| `-fflags nobuffer -analyzeduration 100000` | 25 s timeout | **No frames**; ffmpeg log `Missing reference picture, default is 0` → rejected |
| `-fflags nobuffer -probesize 65536 -flags low_delay` | timeout | No frames → rejected |
| `-analyzeduration 100000 -fps_mode vfr` | ~5.0 s | startup burst ~45 frames, steady ~15/s, no errors; **final choice** |
| `-analyzeduration 0` | 5.8 s | burst ~60 frames; not better |
| `-probesize 1000000 -analyzeduration 100000` | 4.6 s | burst ~47 frames; similar |

Key finding: `-fps_mode passthrough` crashes/stalls on this phone's non-monotonic camera timestamps when writing `rawvideo` to FIFO. `-fps_mode vfr` passes frames without muxer errors and without frame duplication.

### 4.3 Startup burst behavior

At camera startup, after ~5 s of scrcpy/camera warm-up, ffmpeg delivers **~30–60 buffered frames at once** (roughly 1–4 s of camera content), then continues at real-time ~15 fps. This is normal for the scrcpy camera pipeline + ffmpeg probing. It can be handled by discarding old burst frames, so the user sees the newest frame immediately; no need to wait for catch-up. With the bounded buffer, almost the entire startup burst is dropped and the live view starts at the fresh end (clock test confirmed ~0.4–0.6 s total latency 2 s after start).

### 4.4 Live clock measurement methodology

To measure true end-to-end latency (not just internal timers):

1. A small OpenCV window (`clock_window.py`) displayed a live `HH:MM:SS.mmm` clock (large white text on black, colored bar changing each second) on the laptop screen via `QT_QPA_PLATFORM=xcb DISPLAY=:0`.
2. The phone's back camera (id 0) was aimed at the laptop screen (as in the user's live test setup).
3. A capture script opened `PhoneCamera` (or camera + `Detector`), read frames continuously, saved JPEG snapshots at 2 s / 5 s / 8 s, and printed the host timestamp at each save.
4. The clock reading visible in each saved snapshot was compared with the host timestamp at save; difference = camera-to-application end-to-end latency (bounded by snapshot/time print overhead ~ms), with manual reading precision ~±0.05 s.

Clock test results:

| Test | Host time at save | Clock shown in camera frame | Approx. latency |
|---|---|---|---|
| Raw camera (before fix) | 20:48:09.307 | 20:48:08.863 | 0.44 s |
| Raw camera | 20:48:12.476 | 20:48:11.947 | 0.53 s |
| Raw camera | 20:48:15.269 | 20:48:14.593 | 0.68 s |
| Camera + 416 inference (first fixed attempt, queue=1) | 20:53:01.605 | 20:53:01.103 | ~0.50 s |
| Camera + inference | 20:53:04.589 | 20:53:04.026 | ~0.56 s |
| Camera + inference | 20:53:07.687 | 20:53:07.143 | ~0.54 s |
| **Final (queue=2) camera + inference** | 20:57:25.865 | 20:57:25.33 | ~0.53 s |
| **Final camera + inference** | 20:57:28.886 | 20:57:28.43 | ~0.45 s |
| **Final camera + inference** | 20:57:31.867 | 20:57:31.43 | ~0.44 s |

(Also observed an earlier failing `passthrough` inference run: save at host 20:48:28.006 showed clock 20:48:25.659 → 2.35 s because ffmpeg stalled/crashed; that led to replacing passthrough with vfr.)

Throughout the fixed runs, latency stayed **constant** at ~0.45–0.6 s over the 8–9 s window (no growth), whereas the old bug grew into minutes.

## 5. Final implemented changes

### File: `phone_camera.py`

1. **Background reader thread (`_reader_loop`)** started in `_start`:
   - Opens `frames.raw` with `O_RDONLY | O_NONBLOCK` so shutdown/startup stays responsive.
   - Uses `select.select(..., 0.2)` + `os.read` to accumulate raw bytes into complete frames.
   - Converts only complete frames to NumPy `(H, W, 3)` uint8 BGR copies.
   - Pushes into `deque(maxlen=2)` under `threading.Condition`; when full, counts one `dropped_frames` and evicts oldest (deque maxlen auto).
   - Sets `started_event` on first complete frame; handles no-writer startup EOF by waiting (avoids busy spin; checks ffmpeg exit after 3 polls); on shutdown/EOF sets `closed=True` and notifies.
2. **`read(timeout)`**:
   - Waits while queue empty and not closed; returns `queue.popleft()` (FIFO within 2-frame buffer) or `(False, None)` on timeout/EOF.
   - Why 2 frames instead of 1: latest-frame-only caused back-to-back burst frames from the camera/decoder to overwrite each other while the main thread woke; effective processed throughput was ~11.5 FPS with occasional drops even though inference capacity >15 FPS. A 2-frame queue preserves bursts, raised processed rate to **15.2 FPS** and eliminated steady drops, while bounding extra latency to at most ~2 frame intervals (~0.13 s at 15 fps). Tested clock latency remained ~0.45–0.55 s.
3. **FFmpeg command**:
   - Added `-nostats`, `-threads 1`, `-fps_mode vfr`, `-analyzeduration 100000`; kept `-f rawvideo -pix_fmt bgr24 -an -sn -dn`; logs to files.
4. **Startup wait**:
   - Default `startup_timeout=25.0` s; waits for first complete frame; on failure cleans processes and includes scrcpy/ffmpeg log tails. Startup measured ~4–7 s.
5. **Cleanup**:
   - `_cleanup_processes` sets stop event, closes fd, terminates processes (waits 4 s then kills), joins reader thread ≤1 s, closes logs, removes temp dir. `release()` updates `_started`.
6. Error handling for `_stop_camera_apps` and `_wake_device` wrapped in try/except; dropped unused `time` import cleanup earlier; docstrings updated.

### File: `wildlife_alert.py`

1. **ONNX Runtime session options**:
   ```python
   options.intra_op_num_threads = int(threads)   # default 3
   options.inter_op_num_threads = 1
   options.add_session_config_entry("session.intra_op.allow_spinning", "0")
   options.add_session_config_entry("session.inter_op.allow_spinning", "0")
   ```
   Default `--threads` changed from 4 → 3 to leave CPU for camera/display.
2. **OpenCV thread pool disabled for small ops**: `cv2.setNumThreads(1)` after imports (prevents OpenCV worker threads competing).
3. **Timing metric fixed**: `t_frame = time.perf_counter()` moved to immediately after `source.read()` so `latency_ms` measures processing (detection/decision), not waiting for the next camera frame.
4. **Console drop reporting**: headless status lines append `| dropped N` when `PhoneCamera.dropped_frames > 0`, making backlog/low-latency behavior visible.
5. **Clean termination**: install `SIGTERM`/`SIGHUP` handlers raising `KeyboardInterrupt` so `timeout`, `kill`, terminal closure release camera/ffmpeg/scrcpy cleanly (instead of leaving orphan processes holding the camera).
6. **Accurate summary**: record `end_time = time.perf_counter()` at start of `finally` before `source.release()`, so summary FPS/time excludes shutdown cleanup.

### Verification evidence

- **Process/thread CPU before (old run):** main 92%, 3 ORT workers 97.5% each, OpenCV workers ~4–7% → ~470% total; ffmpeg/scrcpy starved.
- **After fix (UI live test):** main ~40.4%, ORT workers 0.8% each, OpenCV workers ~0.5–0.8% each; whole process ~92.4% (≈0.9 core); RSS ~181 MB; detected live `Monkey 76%` at latency 30 ms.
- **Headless live loop diagnostic (10 s):** 116 frames, 66 drops; read mean 44.8 ms (median 0, p95 157 ms, max 234 ms), detect mean 40.2 ms (p95 70 ms, max 91 ms), annotate mean 2.4 ms; CPU ~82% (single core avg). With 2-frame queue, custom clock capture processed 137 frames / 9.03 s = 15.2 FPS with 0 steady drops.
- **Unit tests remained passing at the time of the latency work (6/6 in that baseline; the suite is now 46/46 with field controls, hotspot ADB, combined-profile, phone-dashboard, experiment-preset, browser-launcher, and append-only background logging tests).**
- **Audio beep and image smoke tests unaffected.**

## 6. Latency budget after fix

Approximate breakdown of the measured ~0.45–0.6 s end-to-end latency:

- Phone camera capture + Android MediaCodec H.264 encode + ADB transfer + scrcpy/ffmpeg decode to Python: **~0.35–0.45 s** (measured with camera-only clock test ~0.44–0.68 s, typical ~0.4 s)
- Bounded 2-frame buffer queue: **0 to ~0.13 s** at 15 fps (usually small if app keeps up)
- YOLOv8n 416 inference + tracker: **~25–50 ms** typical
- Annotation/UI display: **~2–5 ms** (OpenCV single-thread); display compositor adds small amount
- **Total measured: ~0.45–0.55 s constant**, no drift.

Startup:

- Camera/scrcpy warm-up: ~5–7 s before first frame.
- Initial burst of ~30–60 buffered frames arrives at once; with bounded queue, only the newest 1–2 are kept and the rest are counted as dropped; live view then starts fresh at ~0.4–0.6 s behind real time.

## 7. Possible further latency reductions (if ever needed)

- Reduce phone capture FPS or resolution (`--camera-fps 10`, 320×240) to cut encode/decode and bandwidth; Monkey model still works on 640×480 recommended framing, or lower `--imgsz`.
- Use wired USB ADB instead of wireless to avoid Wi-Fi jitter.
- Reduce queue maxlen from 2 to 1 if minimal latency is more important than smooth bursty FPS (measured raw queue=1 still ~0.45–0.55 s; queue=2 gives smoother 15 FPS).
- Try `--camera-id 2`/other sizes if a lower-latency camera stream is available on the phone (camera 0 reliable in our tests).
- Lower inference thread count/further tune CPU affinity; use smaller Monkey profile 320 px for faster processing (already benchmarked at 16 ms).
- Replace ADB/scrcpy with a native low-latency phone camera protocol or MJPEG/UDP stream if future work requires <200 ms; for this YSS project ~0.5 s is well below the <1 s target in the abstract.

## 8. Lessons / answers for judges

- **Why was it 2–3 minutes behind?** ONNX Runtime worker threads were busy-spinning all CPU cores, starving the camera/display pipeline, and the app read every queued frame sequentially without dropping; backlog accumulated over time.
- **How do you know it is fixed?** Measured with a live on-screen millisecond clock through the phone camera: clock in saved frame is consistently 0.4–0.6 s behind host save time over multiple samples, including with inference on every frame; not growing with time.
- **Does dropping frames hurt detection?** No: camera is 15 fps, inference capacity is ~25–30+ fps for 416 monkey profile; when Animal Watch (COCO 640, ~10–15 fps capacity) runs slower, dropping stale frames only reduces frame rate to current capacity while preserving real-time alerts. Confirmation is over last 5 processed frames (3 hits needed), still ~0.2 s at 15 fps.
- **What about startup delay?** Camera warm-up takes 5–7 s once at app start; initial buffered burst is discarded so the live view starts current, not minutes behind.
