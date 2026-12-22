# 02 — System Implementation

## 1. Final runtime architecture

```
┌──────────────────────────┐
│ Android phone            │
│ Android phone A (A16)    │
│ camera id 0, 640×480@15  │
└─────────────┬────────────┘
              │ ADB (USB or wireless TCP/IP)
              │ scrcpy 5.1: --video-source=camera --record=camera.mkv
              ▼
       FIFO camera.mkv  (H.264 / Matroska stream)
              │
              ▼
         ffmpeg -threads 1 -analyzeduration 100000 -fps_mode vfr
              │ rawvideo, bgr24, 640×480
              ▼
       FIFO frames.raw
              │
              ▼
  PhoneCamera reader thread (continuously drains stream)
  bounded deque(maxlen=2) — drops stale frames, counts drops
              │  read(timeout)
              ▼
  wildlife_alert.py main loop
    ├─ Detector (ONNX Runtime CPU, 3 threads, spinning disabled)
    ├─ Confidence + profile target/ignored filtering
    ├─ ConfirmationTracker (3 of last 5 frames, cooldown 10 s)
    ├─ annotate_frame (boxes, status bar, alert banner, hotkeys)
    ├─ UI: cv2.imshow / waitKey (M/A/S/Q), or headless console
    ├─ BeepPlayer (paplay / pw-play / aplay / terminal bell)
    └─ EventLogger → logs/alerts.csv + snapshots/*.jpg
```

Everything runs locally on the laptop. The phone only captures and encodes camera video; there is no cloud connection and no phone-side inference in the final app.

## 2. Hardware and software environment

### Laptop

- CPU: Intel Core laptop CPU (4 physical cores / 8 logical threads; `nproc` = 8)
- RAM: 15 GB
- GPU: Intel integrated graphics integrated only; no discrete GPU
- Display session: Wayland + XWayland (`XDG_SESSION_TYPE=wayland`, `DISPLAY=:0`, `QT_QPA_PLATFORM=wayland;xcb`)
- The app sets `QT_QPA_PLATFORM=xcb` before importing OpenCV when `DISPLAY` is set and Wayland is detected, so OpenCV's bundled Qt uses XWayland and the window opens correctly.

### Phone

- Model: Android phone A, Android 16
- ADB device serial observed during development: `adb-<serial>._adb-tls-connect._tcp` (wireless debugging over local network; earlier IPs observed `<phone-ip>` / `<phone-ip>`). Final demo decision: use a **USB ADB cable** for lowest jitter and no Wi-Fi dependency; wireless ADB (including over phone hotspot) remains a backup, and `--serial <serial>` selects a specific device when multiple are attached.
- Screen size: 1080 × 2412
- Wake command used by app: `adb shell input keyevent KEYCODE_WAKEUP`
- Camera IDs from `scrcpy --list-cameras`:
  - `0`: back camera, 4624×3468 (selected as default; reliable in tests)
  - `1`: front camera, 2304×1728 (tested OK; used to inspect surroundings)
  - `2`: back camera, 1600×1200 (worked in early tests at 640×480; later one test returned black frames — prefer camera 0)
  - `3`: back camera
- Camera apps force-stopped before opening the camera so the sensor is free:
  - `com.google.android.GoogleCameraEng`
  - `org.lineageos.aperture`
  - `co.aospa.sense`
  - `com.oplus.camera`
- Phone has no custom app installed for the final system.

### Laptop tools / Python environment

| Tool / package | Version / notes |
|---|---|
| Python venv | `runtime/.venv` |
| `onnxruntime` | 1.32.0 (CPUExecutionProvider) |
| `opencv-python` | 5.1.0 |
| `numpy` | present in venv |
| `python-docx` | present in venv (used to build abstract/report) |
| `adb` | system tool |
| `scrcpy` | 5.1 |
| `ffmpeg` / `ffprobe` | system tools |
| Audio players | `paplay` (`/usr/bin/paplay`) preferred; `pw-play`, `aplay`, terminal bell fallbacks |
| Other | `ffplay`, `xdotool` available; system Python has PIL; no `mss` |
| Unavailable | No `v4l2loopback` kernel module; no passwordless `sudo`; hence scrcpy `--v4l2-sink` is not usable |

`requirements.txt` contains:

```
numpy
opencv-python
onnxruntime
```

## 3. How the phone camera transport was chosen

Options evaluated during development:

| Option | Result |
|---|---|
| `scrcpy --video-source=camera` writing to FIFO, decoded by `ffmpeg` | **Chosen.** Works live at 640×480 @ 15 fps, no root, no phone app. Verified with camera 0 and others. |
| `adb exec-out screenrecord --output-format=h264` | Technically captures H.264 from phone screen, but the Google Camera preview renders **black** in the recording → rejected. |
| `scrcpy --v4l2-sink=/dev/videoN` | Not possible: no `v4l2loopback` module and no passwordless sudo. |
| MJPEG / IP-camera stream URL | Supported by app (`--source url` with `MJPEGSource` / `SnapshotSource` from `esp32_feed.py`), useful if phone runs an IP-camera app or ESP32-CAM is used. Not used for the primary phone demo. |
| Laptop webcam | Supported via `--source webcam` (`CvVideoSource` / OpenCV `CAP_V4L2`). |
| Still image | Supported via `--source image --image PATH` for deterministic tests/headless runs. |
| Phone-side inference over ADB (`adb_phone_detect.py` + `mobile/`) | Earlier reverse architecture; kept in repo for reference/benchmarks, not used by final app. |

## 4. Repository files

Path root: `runtime/`

### Current app files

| File | Purpose |
|---|---|
| `wildlife_alert.py` | Main application: CLI, sources, Detector, profiles, confirmation tracker, drawing/UI, beep, EventLogger, headless mode, hotkeys, clean signal handling |
| `phone_camera.py` | `PhoneCamera` class: starts scrcpy camera + ffmpeg via FIFOs, background reader thread with 2-frame bounded buffer, `read()`/`release()`/`dropped_frames`/`diagnostics()` |
| `test_wildlife_alert.py` | Unit tests (6 tests): confirmation, cooldown, human/empty suppression, CSV/snapshot, profile rules, initial model inference |
| `requirements.txt` | Python package list |
| `README.md` | Project usage documentation (main app + legacy scripts) |
| `docs/` | This detailed YSS documentation set |

### Models and assets

| File | Purpose |
|---|---|
| `monkey_yolov8n_416.onnx` + `.names` | Primary Monkey Watch model at 416 px (recommended) |
| `monkey_yolov8n.onnx` + `.names` | Custom monkey model at 640 px (slower, alternate accuracy) |
| `monkey_yolov8n_320.onnx` + `.names` | Fastest custom monkey model at 320 px |
| `monkey_yolov8n.pt` | Original PyTorch weight downloaded from Hugging Face |
| `yolov8n.onnx` | COCO YOLOv8n 80-class model for Animal Watch |
| `test_monkey1.jpg`, `test_monkey2.jpg` | Verified monkey test photos |
| `human-only test photo` | COCO test image with two people (human suppression test) |
| `result_monkey_yolov8n_test_monkey1.jpg`, `result_monkey_yolov8n_test_monkey2.jpg` | Legacy annotated outputs from `test_image.py` |
| `mobile/` | Earlier NDK/ONNX Runtime Android phone-side inference worker, headers, libs (`phone_infer.cpp`, `phone_infer`, `libonnxruntime.so`, AAR) |
| `logs/alerts.csv`, `snapshots/*.jpg` | Evidence from the 20 Dec 2026 live phone run (old latency build; 9 Monkey alerts) |

### Legacy/helper scripts (not the final app)

| File | Purpose |
|---|---|
| `detect_webcam.py` | Earlier webcam detector; provides reusable `COCO_NAMES`, `infer()` (auto-detects YOLO export layout), and was benchmarked for preprocessing/inference. |
| `esp32_feed.py` | `MJPEGSource`, `SnapshotSource` for URL streams; reused by `wildlife_alert.py` for `--source url`. |
| `adb_phone_detect.py` | Earlier reverse-direction ADB phone-inference app; supports multiple Android, phone models, benchmarks. |
| `test_image.py` | Earlier still-image test script (uses 640/onnx models; outputs `result_*.jpg`). |
| `setup_phone.sh` | Pushes phone-side inference files/models to `/data/local/tmp/ort/` (legacy). |
| `make_project_doc.py` | Builds the older Word project doc (`Wildlife_Intrusion_Detection_and_Alert_System.docx`). |
| `Wildlife_Intrusion_Detection_and_Alert_System.docx/.pdf` | Older project report (pre-final app; update/replace for final submission as needed). |

## 5. Detection profiles

Defined in `PROFILES` in `wildlife_alert.py`:

| Key | Label | Model | Img size | Target classes (alert) | Ignored classes |
|---|---|---|---|---|---|
| `monkey` (default) | Monkey Watch | `monkey_yolov8n_416.onnx` | 416 | `Monkey` | `Human` |
| `animals` | Animal Watch | `yolov8n.onnx` (COCO) | 640 | `dog`, `cat`, `bird`, `cow`, `elephant`, `sheep`, `horse`, `bear`, `zebra`, `giraffe` | `person` |

Rules:

- Only one profile runs at a time (avoids doubling inference time).
- Detections whose class is in neither target nor ignored are discarded by `Detector.detect`.
- Ignored classes are still returned as `Detection(..., ignored=True)` so Expo's overlap guard can use them, but they are excluded from `best_conf` passed to the tracker. Their boxes are hidden by default; `--show-ignored` draws them grey as `<class> (ignored)`.
- Confidence defaults: `--conf 0.40`, NMS `--iou 0.45`.
- Model names come from `<model>.onnx.names` if present; otherwise inferred from output shape (COCO 80 classes or generic `class_N`).

## 6. Alert confirmation and cooldown logic

`ConfirmationTracker`:

- Maintains a `deque(maxlen=window)` per target class, default `window=5`, `hits=3`, `cooldown=10.0` s.
- Each processed frame calls `update(present_classes, now_monotonic)`, appending `True` for each target class present in that frame and `False` otherwise.
- A species becomes `confirmed` when `sum(history) >= hits`.
- An alert triggers only on the transition from not-confirmed to confirmed, and only if `last_alert` for that species is `None` or `now - last_alert >= cooldown`.
- While confirmed, no repeated alert on every frame.
- When the target leaves enough frames to drop below hits, `confirmed` clears; re-entry triggers again only if cooldown elapsed.
- `reset()` clears histories, confirmed set, and last-alert times.
- With latest/fixed pipeline, processed frames arrive at ~15 fps; 3-of-5 corresponds to target present for ~0.13–0.2 s before alerting, reducing single-frame false alarms.
- Example from tests: present on frames 1, 2, 4 (with miss at 3) → alert triggers on frame 4 once 3 hits are in last 5.

## 7. Outputs

### CSV log

Default directory `logs/` (`--log-dir`), file `alerts.csv`. Header:

```
timestamp,event_id,profile,species,confidence,latency_ms,frame_index,snapshot
```

- `timestamp`: local ISO timestamp with timezone, e.g. `2026-12-20T20:33:36+05:45`
- `event_id`: `YYYYMMDD_HHMMSS_NNN` (counter increments per alert event)
- `profile`: `monkey` or `animals`
- `species`: class name (`Monkey`, `bear`, ...); one CSV row per species per event
- `confidence`: 3 decimal places (e.g. `0.938`)
- `latency_ms`: processing latency for that frame (detection + decision; after the timing fix it starts after the frame is read)
- `frame_index`: 1-based processed frame counter
- `snapshot`: path to annotated JPEG

`EventLogger` creates `logs/` and `snapshots/` if missing and writes header if CSV does not exist. It appends rows; existing logs are not overwritten.

### Snapshots

Default directory `snapshots/` (`--snapshot-dir`).

- Alert snapshot: `snapshots/<event_id>_<profile>_<species>+....jpg`, JPEG quality 92, annotated with boxes, status bar, red `ALERT: ...` banner at bottom, and hotkey help bar.
- Manual snapshot (`S` key): `snapshots/manual_<YYYYMMDD_HHMMSS_mmm>_<profile>.jpg`.

### UI (`annotate_frame`)

- Frame copy with rectangles:
  - Alert/confirmed target while alert active: red `(20,20,230)`; normal target: green `(20,170,20)`; ignored class (only with `--show-ignored`): grey `(150,150,150)` with label `Human (ignored)` / `person (ignored)`.
  - Label text uses confidence percentage for targets.
- Top status bar: profile label, smoothed FPS, processing latency in ms.
- Bottom alert banner (above help bar): red bar `ALERT: MONKEY 94%` (or multiple species sorted by confidence).
- Bottom help bar: `M: Monkey profile   A: Animal profile   S: snapshot   Q: quit`.
- Displayed image resized by `--display-scale` (default 1.5 → 960×720 for 640×480 input).
- Window title: `Wildlife Intrusion Detection and Alert System`.

### Beep

`BeepPlayer`:

- If `--no-sound` not set, finds first available of `paplay`, `pw-play`, `aplay`.
- Generates WAV once at `/tmp/wildlife_alert_beep.wav` (system temp dir):
  - 44.1 kHz mono 16-bit
  - tone 1: 880 Hz for 0.14 s at amplitude 0.35
  - gap: 0.045 s
  - tone 2: 1320 Hz for 0.18 s
- Plays non-blocking via `Popen`; reaps finished processes; if no player available prints terminal bell `\a`.
- Verified `paplay` exits 0.

## 8. Sources supported

`open_source(args)` in `wildlife_alert.py`:

| `--source` | Class/implementation | Notes |
|---|---|---|
| `phone` (default) | `PhoneCamera` | ADB scrcpy camera pipeline |
| `webcam` | `CvVideoSource` | OpenCV `VideoCapture(index, CAP_V4L2)`, default index 0, width 640 × height 480 |
| `url` | `SnapshotSource` or `MJPEGSource` from `esp32_feed.py` | `--snapshot-url` or URL containing `/capture` selects single-JPEG polling; otherwise MJPEG |
| `image` | `ImageSource` | `--image PATH`; returns same copy each `read()` (use `--max-frames` in headless mode) |

## 9. Command-line options (`wildlife_alert.py`)

Run `.venv/bin/python wildlife_alert.py --help` for the authoritative list.

| Option | Default | Notes |
|---|---|---|
| `--source {phone,webcam,url,image}` | `phone` | Input source |
| `--profile {monkey,animals}` | `monkey` | Initial detection profile; `M`/`A` hotkeys switch live |
| `--image PATH` | none | Required for `--source image` |
| `--url URL` | none | Required for `--source url` |
| `--snapshot-url` | off | Treat URL as single-JPEG endpoint |
| `--webcam-index` | `0` | Laptop camera index |
| `--serial` | auto | ADB serial |
| `--camera-id` | `0` | Phone camera ID |
| `--width` / `--height` | `640` / `480` | Phone capture dimensions |
| `--camera-fps` | `15` | Phone capture FPS |
| `--bit-rate` | `2M` | scrcpy video bitrate |
| `--keep-camera-apps` | off | Do not force-stop camera packages before opening |
| `--model PATH` | none | Override initial profile model path |
| `--imgsz N` | none | Override initial profile input size |
| `--conf` | `0.40` | Confidence threshold |
| `--iou` | `0.45` | NMS IoU threshold |
| `--threads` | `3` | ONNX Runtime CPU threads (starts at 4 before latency fix; 3 leaves CPU headroom) |
| `--window` | `5` | Confirmation window |
| `--hits` | `3` | Hits required in window (must be ≤ window) |
| `--cooldown` | `10.0` | Per-species cooldown seconds |
| `--no-display` | off | Headless console output only |
| `--no-sound` | off | Disable beep |
| `--display-scale` | `1.5` | On-screen overlay scaling |
| `--log-dir` | `<repo>/logs` | CSV directory |
| `--snapshot-dir` | `<repo>/snapshots` | Snapshot directory |
| `--max-frames` | `0` | Stop after N processed frames (0 = unlimited) |

Validation in `main`: `display_scale > 0`, `1 <= hits <= window`, `cooldown >= 0`.

### UI hotkeys

| Key | Action |
|---|---|
| `M` | Switch to Monkey Watch (loads model if not cached, resets tracker) |
| `A` | Switch to Animal Watch (loads model if not cached, resets tracker) |
| `S` | Save manual annotated snapshot |
| `Q` or `Esc` | Quit |
| Ctrl+C / SIGTERM / SIGHUP | Clean shutdown (releases camera, prints summary) |

Detector sessions are cached in `detector_cache`, so switching back to a previously loaded profile is fast. `--model`/`--imgsz` overrides apply only to the initial profile.

## 10. `PhoneCamera` implementation details

Constructor parameters:

```python
PhoneCamera(
    serial=None,
    camera_id=0,
    width=640,
    height=480,
    fps=15,
    bit_rate="2M",
    close_camera_apps=True,
    wake=True,
    startup_timeout=25.0,
)
```

Startup sequence:

1. Check required tools (`adb`, `scrcpy`, `ffmpeg`) with `shutil.which`; raise `RuntimeError` listing missing.
2. Force-stop camera packages via `adb shell am force-stop` (exceptions ignored, timeout 5 s each).
3. Wake phone via `adb shell input keyevent KEYCODE_WAKEUP` (exceptions ignored).
4. Create temp dir with `camera.mkv` and `frames.raw` FIFOs and log files `scrcpy.log` / `ffmpeg.log` (file logging avoids pipe-buffer blocking).
5. Start `ffmpeg`:

```
ffmpeg -y -hide_banner -loglevel warning -nostats \
  -analyzeduration 100000 -threads 1 -i camera.mkv \
  -fps_mode vfr -f rawvideo -pix_fmt bgr24 -an -sn -dn frames.raw
```

6. Start `scrcpy`:

```
scrcpy --video-source=camera --camera-id=<id> \
  --camera-size=<W>x<H> --camera-fps=<fps> \
  --no-audio --no-window \
  --record=<camera.mkv> --record-format=mkv \
  --video-bit-rate=<bitrate> --stay-awake [--serial <serial>]
```

7. Start background daemon thread `phone-camera-reader` which:
   - opens `frames.raw` non-blocking (`O_RDONLY | O_NONBLOCK`),
   - loops `select.select` + `os.read` accumulating bytes into a `bytearray`,
   - emits each complete `W*H*3` frame as `np.frombuffer(raw, uint8).reshape(H, W, 3).copy()`,
   - under `threading.Condition`, appends to `deque(maxlen=2)`; if full before append increments `dropped_frames` and evicts oldest (deque maxlen auto-evicts oldest),
   - sets `started_event` on first complete frame; on EOF/error sets `closed=True` and notifies.
   - Handles FIFO EOF before first data by waiting (no writer yet); if ffmpeg has exited for 3 polls records error `ffmpeg exited before producing video frames`.
8. `_start` waits up to `startup_timeout=25 s` for `started_event` or closed; on failure cleans up processes/temp and raises `RuntimeError` including scrcpy/ffmpeg log tails. Normal startup measured ~4–7 s (camera warm-up + ffmpeg probe).

`read(timeout=5.0)`:

- Returns `(True, frame)` popping from front of the 2-frame deque if available; otherwise waits on condition until a frame arrives, closed, or timeout; returns `(False, None)` on timeout/EOF.
- FIFO order within the 2-frame buffer preserves back-to-back frames while bounding staleness.

`dropped_frames` property returns counter under condition lock. `diagnostics()` returns tail of scrcpy/ffmpeg logs. `release()` sets `_started=False`, stops event, closes fd, terminates then kills processes if needed, joins reader thread (≤1 s), closes logs, removes temp dir. `__del__` best-effort release.

## 11. Detector implementation details

`Detector.__init__`:

- Checks model file exists; creates `ort.SessionOptions`:
  - `intra_op_num_threads = args.threads` (default 3)
  - `inter_op_num_threads = 1`
  - `add_session_config_entry("session.intra_op.allow_spinning", "0")`
  - `add_session_config_entry("session.inter_op.allow_spinning", "0")` — critical latency fix (see `04_latency_reduction.md`)
- Session provider: `["CPUExecutionProvider"]`.
- Loads names from `<model>.names`; fallback output-shape inference for 80-class COCO; else `class_i`; else `COCO_NAMES`.
- `detect(frame)` calls reused `detect_webcam.infer(session, frame, imgsz, conf, iou)` which handles letterbox preprocessing, auto-detection of YOLO export layout, and NMS. Result boxes are `[x1, y1, x2, y2]`.
- Filters raw detections into target `Detection(box, species, conf, ignored=False)` and ignored `Detection(..., ignored=True)`.

Global OpenCV setting: `cv2.setNumThreads(1)` after imports to avoid OpenCV worker threads competing with inference/camera.

## 12. Main loop behavior

- Loads initial detector before opening source; prints profile/conf/confirm/cooldown/log path and quit hint.
- Resets `start_time`, `last_fps_time`, `last_console` after source open (excludes camera/model startup from processing FPS).
- Each iteration:
  1. Check `max_frames`.
  2. `ok, frame = source.read()`; on failure print diagnostics and exit code 2.
  3. `frames += 1`, `t_frame = perf_counter()` (timing starts after read; see latency doc).
  4. `detections = detector.detect(frame)`; build `best_conf` from non-ignored targets only.
  5. `tracker.update(best_conf, monotonic())` → triggered species.
  6. Compute latency, exponential-smoothed FPS (`0.9*old + 0.1*inst`).
  7. Build banner state: triggered alert banner persists at least `max(1.5, cooldown/5)` s; confirmed banner persists 0.5 s while target confirmed; last banner may linger until `banner_until`.
  8. Save alert snapshot + log CSV row on trigger, print `[ALERT] ...` and play beep.
  9. `annotated = annotate_frame(...)`.
  10. If `--no-display`: print status line when >=1 s since last console line, on trigger, or frame 1; includes target summary and dropped count when >0.
      Else: `imshow`, `waitKey(1)`; handle hotkeys; switch profile loads detector, resets tracker/banner.
- On `KeyboardInterrupt` (including SIGTERM/SIGHUP handler) prints “Interrupted by user.”; other exceptions print error and code 1.
- `finally`: record `end_time`, release source, destroy windows if any.
- Summary: `Summary: N frames in X s (Y FPS avg) | Z alert event(s) | log: ...`; elapsed excludes camera release cleanup.

## 13. Run commands

```bash
cd runtime

# Live demo (default: phone camera id 0, Monkey Watch)
.venv/bin/python wildlife_alert.py

# Animal Watch profile
.venv/bin/python wildlife_alert.py --profile animals

# Still-image headless smoke test
.venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
    --max-frames 8 --no-display --no-sound

# Unit tests
.venv/bin/python -m unittest -v test_wildlife_alert.py

# Other sources
.venv/bin/python wildlife_alert.py --source webcam
.venv/bin/python wildlife_alert.py --source url --url http://192.168.1.50:81/stream

# Tuning
.venv/bin/python wildlife_alert.py --camera-id 2
.venv/bin/python wildlife_alert.py --conf 0.5 --hits 3 --window 5 --cooldown 10
.venv/bin/python wildlife_alert.py --threads 2
.venv/bin/python wildlife_alert.py --no-display
.venv/bin/python wildlife_alert.py --no-sound
```

## 14. Problems encountered and fixes (setup quirks)

| Problem | Resolution |
|---|---|
| OpenCV Qt window would not open cleanly on Wayland | Set `QT_QPA_PLATFORM=xcb` when `DISPLAY` is set and session is Wayland (`QT_QPA_PLATFORM=wayland;xcb`); tested with window |
| `scrcpy` camera failed / black when another camera app held sensor | `PhoneCamera` force-stops common camera apps and wakes phone |
| `scrcpy` camera 2 once returned black frames | Use default camera 0 (reliable); check `scrcpy --list-cameras` and try other IDs if needed |
| Two processes opening phone camera concurrently → `CameraDeviceImpl ... createCaptureSessionInternal ... camera device has been disconnected (code 4)` | Never run two live phone-camera instances at once; wait for previous app/process to release camera |
| `adb screenrecord` recorded camera preview as black | Abandoned; use `scrcpy --video-source=camera` |
| Direct Python `Popen` to capture ffmpeg stdout pipe gave no frames / timing issues | Switched to two-FIFO design and file logs; see latency doc |
| `-fps_mode passthrough` crashed ffmpeg rawvideo muxer with non-monotonic DTS | Use `-fps_mode vfr` |
| `-fflags nobuffer` yielded no frames / `Missing reference picture` | Avoid for this live stream; keep `-analyzeduration 100000` |
| App tested via background shell ignored SIGINT (`kill -INT` did nothing) | Background shell jobs inherit SIGINT ignored; added SIGTERM/SIGHUP handlers in app so `kill`/`timeout` shuts down cleanly |
| `pkill -f <path>` sometimes killed the test shell itself (pattern matched command line) | Use explicit PIDs / bracket patterns when cleaning test processes |
| Summary time inflated by camera release cleanup | Record `end_time` before `source.release()` in `finally` |
