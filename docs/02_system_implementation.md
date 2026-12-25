# 02 — System Implementation

## 1. Final runtime architecture

```
┌──────────────────────────┐
│ Android phone            │
│ Android phone A (A16)    │
│ camera id 0, 640×480@15  │
└─────────────┬────────────┘
              │ ADB (USB, wireless debugging, or phone-hotspot TCP 5555)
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
    ├─ UI: cv2.imshow / waitKey (M/A/B/S/Q), or headless console
    ├─ BeepPlayer (paplay / pw-play / aplay / terminal bell)
    ├─ EventLogger → append-only logs/alerts.csv + logs/frames.jsonl + logs/events.jsonl + snapshots/*.jpg
    │                 (JSONL queued to background writer thread; snapshots exclusive-created)
    └─ DashboardServer (optional --dashboard, Python stdlib HTTP)
         DashboardState ← per-frame JPEG/status; actions queue → main loop
         phone browser: live MJPEG preview, profile buttons, Snapshot, alerts
```

Everything runs locally on the laptop. The phone only captures and encodes camera video (or views the optional local dashboard in its browser); there is no cloud connection and no phone-side inference in the final app.

## 2. Hardware and software environment

### Laptop

- CPU: Intel Core laptop CPU (4 physical cores / 8 logical threads; `nproc` = 8)
- RAM: 15 GB
- GPU: Intel integrated graphics integrated only; no discrete GPU
- Display session: Wayland + XWayland (`XDG_SESSION_TYPE=wayland`, `DISPLAY=:0`, `QT_QPA_PLATFORM=wayland;xcb`)
- The app sets `QT_QPA_PLATFORM=xcb` before importing OpenCV when `DISPLAY` is set and Wayland is detected, so OpenCV's bundled Qt uses XWayland and the window opens correctly.

### Phone

- Model: Android phone A, Android 16
- ADB device serials observed during development: `adb-<serial>._adb-tls-connect._tcp` (wireless debugging over local network) and `<phone-ip>:5555` / `<phone-ip>:5555` (after `adb tcpip 5555`; earlier IPs observed). USB ADB gives the lowest jitter; for cable-free field use the app supports the phone's own **Wi-Fi hotspot**: `adb tcpip 5555` once, join the laptop to the phone hotspot, then `--hotspot` auto-detects the gateway and connects `<gateway>:5555`. `--serial <serial>` selects a specific device when multiple entries are attached; `--hotspot` passes the resolved serial explicitly to both `PhoneCamera` and `PhoneKeyListener`. Note: `adb tcpip 5555` does not persist across phone reboot; re-run once after a reboot.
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
| `scrcpy --video-source=camera` writing to FIFO, decoded by `ffmpeg` | **Chosen.** Works live at 640×480 @ 15 fps, no root, no phone app. Verified with camera 0 and others; ADB transport can be USB, wireless debugging, or phone-hotspot TCP (`--hotspot`). |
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
| `wildlife_alert.py` | Main application: CLI, sources, Detector, profiles, confirmation tracker, drawing/UI, beep, append-only EventLogger (CSV + background JSONL frame/event logs), snapshots, headless mode, hotkeys, touch/phone field controls, clean signal handling |
| `field_controls.py` | Touch button layout/hit testing + phone volume-key listener (`adb shell getevent -l`) for keyboard-free field profile switching |
| `wireless_adb.py` | Hotspot gateway detection (`ip -4 route`), `adb connect <gateway>:5555` with stale-offline retry/state checks, reusable CLI (`--gateway` override) |
| `dashboard.py` | Optional phone-accessible web dashboard: `DashboardState` (locked frame/status/alert state), `DashboardServer`/`DashboardRequestHandler` (`ThreadingHTTPServer`), inline responsive HTML/CSS/JS, LAN URL detection, `adb reverse` helpers |
| `launcher.py` | Standard-library local launcher server (`http://127.0.0.1:8090/` by default): one active `wildlife_alert.py` subprocess, command builder/validation, live mode + experiment preset lists, stdout capture, dashboard URL parsing, SIGINT stop/quit with escalation, JSON-only POSTs |
| `launcher.html` | Local launcher page UI: six live-mode cards, dashboard/window/sound options, experiment preset dropdown + trial condition, Open dashboard links, Stop app, Quit launcher, last 200 output lines; no external assets |
| `start_launcher.sh` | Executable one-command launcher entry point (uses `.venv/bin/python`, `--no-open`/`--host`/`--port` pass through) |
| `wildlife-alert-launcher.desktop` | Desktop application entry (same file installed at `~/.local/share/applications/wildlife-alert-launcher.desktop`) to open the launcher from the app menu without typing commands |
| `phone_camera.py` | `PhoneCamera` class: starts scrcpy camera + ffmpeg via FIFOs, background reader thread with 2-frame bounded buffer, `read()`/`release()`/`dropped_frames`/`diagnostics()` |
| `test_wildlife_alert.py` | Unit/integration tests (46 tests): confirmation, cooldown, human/empty suppression, CSV/snapshot, profile rules, initial model inference, combined profile union/real two-model merge/main alert, experiment presets (config/metadata/listing, CLI validation, real `main` trial logging, overrides, locked dashboard run), launcher (live-mode/preset metadata sync, command building/validation, JSON-only endpoints, start/URL capture/busy guard/SIGINT stop, trial-condition flags, quit cleanup, existing-launcher reuse, real `main` launch into temp logs/snapshots), touch layout/cycling (3 profiles), phone-key parsing/listener, main-loop phone-key switching, hotspot gateway parsing, fake-ADB hotspot connect/errors, main `--hotspot` serial wiring, main hotspot failure logged as session error; dashboard state/JPEG encoding, live HTTP endpoints/stream/snapshot security/JSON-only POSTs, IP/URL parsing, fake-ADB `adb reverse`, real-`main` dashboard control test, phone-source reverse wiring, bind-failure/port checks; append-only preservation of existing CSV/JSONL logs + trailing newline, async frame/event JSONL completeness including ignored detections/boxes, snapshot collision suffixing without overwriting, and two-run real `main` check that all frames/sessions/alerts are saved and appended |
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
| `logs/alerts.csv`, `snapshots/*.jpg` | Evidence from the 20 Dec 2026 live phone run (old latency build; 9 Monkey alerts). New runs append to `logs/alerts.csv` and write `logs/frames.jsonl` + `logs/events.jsonl` without altering these files. |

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

| Key | Label | Model(s) | Img size(s) | Target classes (alert) | Ignored classes |
|---|---|---|---|---|---|
| `monkey` (default) | Monkey Watch | `monkey_yolov8n_416.onnx` | 416 | `Monkey` | `Human` |
| `animals` | Animal Watch | `yolov8n.onnx` (COCO) | 640 | `dog`, `cat`, `bird`, `cow`, `elephant`, `sheep`, `horse`, `bear`, `zebra`, `giraffe` | `person` |
| `combined` | Monkey + Animals | `monkey_yolov8n_416.onnx` (primary) + `yolov8n.onnx` (extra) | 416 + 640 | `Monkey` + the ten animal classes above | `Human`, `person` |

Rules:

- Single profiles (`monkey`, `animals`) run one model per frame. `combined` runs **both** models sequentially on every frame through `CombinedDetector.detect()` and concatenates their detections; each model uses the combined profile's union target/ignored sets, so the monkey model contributes `Monkey`/`Human` and COCO contributes selected animals/`person`.
- The combined profile uses one shared 3-of-5 `ConfirmationTracker` across all 11 target species and the same `--conf`/`--iou` for both models. If Monkey and an animal are confirmed in the same frame, both appear in banner/alert text, both get CSV rows with profile `combined`, and one snapshot is written named `..._combined_Monkey+bear.jpg`.
- Combined inference is slower (~95–105 ms/frame, ~9–10 processed FPS in headless still-image smoke on this laptop) because both ONNX sessions run per frame; both sessions stay cached after the first use.
- `--model`/`--imgsz` override the primary model of the initial profile (for `combined`, that is the monkey component); COCO remains `yolov8n.onnx` at 640 px.
- Detections whose class is in neither target nor ignored are discarded by `Detector.detect`.
- Ignored classes are still returned as `Detection(..., ignored=True)` so they can be drawn grey as `<class> (ignored)` in the UI, but they are excluded from `best_conf` passed to the tracker.
- Confidence defaults: `--conf 0.40`, NMS `--iou 0.45`.
- Model names come from `<model>.onnx.names` if present; otherwise inferred from output shape (COCO 80 classes or generic `class_N`).

### Experiment presets (`EXPERIMENT_PROFILES`, `--experiment`)

Separate from the live `PROFILES` dict, `EXPERIMENT_PROFILES` in `wildlife_alert.py` defines locked trial presets. `_make_experiment(...)` builds each one as an `ExperimentProfile(key, label, description, condition, base_profile, profile, conf=0.40, iou=0.45, hits=3, window=5, cooldown=10.0)`; `profile` reuses the base profile's target/ignored classes with its own model(s)/input size.

| Key | Base | Model(s) @ input | Targets (ignored) | Purpose |
|---|---|---|---|---|
| `exp_monkey_416` | `monkey` | `monkey_yolov8n_416.onnx` @ 416 | `Monkey` (`Human`) | Baseline tabletop trials + 416 vs 640 baseline |
| `exp_monkey_640` | `monkey` | `monkey_yolov8n.onnx` @ 640 | `Monkey` (`Human`) | 416 vs 640 higher-resolution comparison |
| `exp_monkey_320` | `monkey` | `monkey_yolov8n_320.onnx` @ 320 | `Monkey` (`Human`) | Optional fastest-model reference |
| `exp_animals_640` | `animals` | `yolov8n.onnx` @ 640 | 10 COCO animals (`person`) | Secondary animal pilot + human suppression |
| `exp_combined_416_640` | `combined` | `monkey_yolov8n_416.onnx` @ 416 + `yolov8n.onnx` @ 640 | `Monkey` + 10 animals (`Human`, `person`) | Combined multi-species/latency check |
| `exp_combined_640_640` | `combined` | `monkey_yolov8n.onnx` @ 640 + `yolov8n.onnx` @ 640 | `Monkey` + 10 animals (`Human`, `person`) | Combined 640-vs-416 monkey comparison |

- `--list-experiments` prints every preset with its models, targets, ignored classes, thresholds and planned trial condition (`format_experiment_list()`), then exits 0.
- `--experiment KEY` selects a preset and locks the run: `runtime_profiles` contains only `{experiment.key: experiment.profile}`, `initial_profile_key` is the experiment key, and `--profile` is rejected (exit 2). `--trial-condition LABEL` is free-form trial metadata and requires `--experiment`.
- `--model`/`--imgsz` still override the primary model of the selected experiment (for example a 320 model under `exp_monkey_640`), and `--conf`/`--iou`/`--hits`/`--window`/`--cooldown` override preset defaults; `experiment_info.preset` records the preset defaults while `session_start.config` records effective values.
- `experiment_metadata(experiment, trial_condition)` supplies the JSON-safe `experiment_info` dict in `session_start`; every event and frame from a preset run also carries top-level `experiment` and (when given) `trial_condition`.
- In a locked experiment run the dashboard exposes only the single preset profile (`POST /api/profile` with any live profile returns 400), keyboard `M`/`A`/`B` or an unavailable profile logs `profile_switch_unavailable` without changing detector/tracker, and the on-screen help line says `Experiment profile locked`. Snapshot controls (`S`, touch **Snapshot**, dashboard **Take Snapshot**) still work. Live runs (`--profile`) are completely unchanged.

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

### Log layout (default `logs/`, `--log-dir`)

All logs are **append-only**: existing files are never truncated or overwritten, and rows/records from earlier runs stay at the top. `EventLogger` creates `logs/` and `snapshots/` if missing.

**`logs/alerts.csv`** — alert summary (backwards-compatible schema). Header:

```
timestamp,event_id,profile,species,confidence,latency_ms,frame_index,snapshot
```

- `timestamp`: local ISO timestamp with timezone, e.g. `2026-12-20T20:33:36+05:45`
- `event_id`: `YYYYMMDD_HHMMSS_<run_token>_NNN` (`run_token` is 6 random hex chars per `EventLogger` run, `NNN` increments per alert event), so repeated runs in the same second cannot collide
- `profile`: `monkey`, `animals`, or `combined` for live runs; the selected `exp_*` key for experiment runs (original CSV schema unchanged; trial label is in JSONL events/frames and linked by `event_id`)
- `species`: class name (`Monkey`, `bear`, ...); one CSV row per species per event
- `confidence`: 3 decimal places (e.g. `0.938`)
- `latency_ms`: processing latency for that frame (detection + decision; after the timing fix it starts after the frame is read)
- `frame_index`: 1-based processed frame counter
- `snapshot`: path to annotated JPEG

The header is created only if the file does not exist (or is empty); an existing file gets a newline first if its last line lacks one, then new rows are appended via `O_APPEND` (`log_alert`). Alerts are rare, so this small append happens synchronously and CSV rows are immediately visible.

**`logs/frames.jsonl`** — one JSON object per processed frame, written through a background writer thread (`wildlife-log-writer`) fed by a `queue.Queue`; the main loop only enqueues a dict (no disk I/O). Fields per frame:

- `type: "frame"`, `timestamp` (local ISO with milliseconds), `session_id` (`YYYYMMDD_HHMMSS_<run_token>`)
- `frame_index`, `source`, `profile`, `profile_label`; experiment runs also add `experiment` and (when given) `trial_condition`
- `fps`, `latency_ms`, `frame_width`, `frame_height`, `dropped_frames`
- `detections`: array of **every detection** returned by the profile model(s), each with `species`, `confidence`, `ignored` (true for Human/person), and pixel `box: [x1, y1, x2, y2]` in the input frame
- `targets` and `ignored`: species → max confidence maps
- `confirmed`: sorted confirmed species list; `banner`: species → confidence currently shown
- `triggered`: triggered species this frame; `alert_event_id` / `alert_snapshot`: links if this frame raised an alert; `manual_snapshots`: links to manual snapshots saved on this frame; `alerts_total`: running alert species total

**`logs/events.jsonl`** — JSONL lifecycle/event stream (same background writer, append-only), with `type: "event"`, `timestamp`, `session_id`, `event` and event-specific fields:

- `session_start`: `config` (all CLI args), initial profile, log/snapshot paths; experiment runs add `experiment_info` (preset key/label/description/condition, `base_profile`, `models`, target/ignored classes, preset thresholds, `trial_condition`) and top-level `experiment` / `trial_condition` (the latter is also added to every event of that run); `hotspot_connected` records the resolved gateway/port/serial when `--hotspot` succeeds
- `session_end`: `frames`, `elapsed_s`, `avg_fps`, `alerts_total`, `exit_code`, `interrupted`, `error` (logged on normal exit, Ctrl+C/SIGTERM, early failures such as hotspot/model-load/dashboard-bind errors and runtime exceptions)
- `alert`: `event_id`, profile/label, `species` + targets/ignored maps, `latency_ms`, `fps`, `frame_index`, `snapshot`, `alerts_total`
- `manual_snapshot`: `snapshot`, `snapshot_name`, profile/label, `source` (`dashboard`, `touch`, `keyboard`) and `frame_index`
- `profile_switch` / `profile_select` / `profile_switch_failed`: old/new profile, label, `source` (`dashboard`, `touch`, `phone_keys`, `keyboard`), `frame_index`, error if failed; in a locked experiment run, selecting the preset logs `profile_select` with `changed: false` and requests for live profiles log `profile_switch_unavailable`
- `error` / `phone_keys_unavailable`: stage, error/details

**Writer behavior:** the background thread drains queued records in batches (up to 512), writes complete lines to files opened in append (`"ab"`) mode and flushes after each batch; `EventLogger.flush()` waits for queued records, and `EventLogger.close()` (called on every exit path, including early failures) drains, flushes and stops the writer. JSON parsing/serialization happens on the writer thread, so per-frame logging adds negligible main-loop overhead (~0.0–0.1 ms; a 150-frame combined run with logging averaged 9.4 FPS). If the writer has an error it is recorded in `EventLogger.write_error`. At initialization any existing JSONL file without a trailing newline gets one newline appended (never truncated).

### Snapshots

Default directory `snapshots/` (`--snapshot-dir`).

- Alert snapshot: `snapshots/<event_id>_<profile>_<species>+....jpg` (event_id includes the run token), JPEG quality 92, annotated with boxes, status bar, red `ALERT: ...` banner, touch buttons and help bar.
- Manual snapshot (`S` key, touch **Snapshot** button, or dashboard **Take Snapshot**): `snapshots/manual_<YYYYMMDD_HHMMSS_mmm>_<run_token>_<profile>.jpg`.
- Snapshot writes use `cv2.imencode` + `os.open(..., O_CREAT | O_EXCL)`: if a filename already exists (same event ID or manual millisecond), `_2`, `_3`, ... is appended to the stem and the existing file is never overwritten. The actual returned path is what gets logged in CSV/JSONL and linked from the dashboard.

### UI (`annotate_frame`)

- Frame copy with rectangles:
  - Alert/confirmed target while alert active: red `(20,20,230)`; normal target: green `(20,170,20)`; ignored class: grey `(150,150,150)` with label `Human (ignored)` / `person (ignored)`.
  - Label text uses confidence percentage for targets.
- Top status bar: profile label, smoothed FPS, processing latency in ms.
- Alert banner: red bar `ALERT: MONKEY 94%` (or multiple species sorted by confidence), placed above the touch buttons when shown.
- Touch buttons (`field_controls.py`): large **Monkey Watch** / **Animal Watch** / **Monkey + Animals** profile buttons (active profile highlighted) plus **Snapshot**, drawn in native frame coordinates before `--display-scale`; mouse/touch callback maps the displayed image coordinates back to buttons. Labels auto-shrink to fit. A short toast (`Profile: ...` / `Snapshot saved`) confirms actions.
- Bottom help bar: context-aware (`Tap profile or phone VOL +/- | M/A/B keys | S: snapshot | Q: quit`, or the default `M: Monkey ... A: Animal ... B: Combined ...` hotkey list when touch is disabled). In a locked experiment run it shows `Experiment profile locked | Tap Snapshot | S: snapshot | Q: quit`.
- Displayed image resized by `--display-scale` (default 1.5 → 960×720 for 640×480 input). Window uses `WINDOW_NORMAL | WINDOW_GUI_NORMAL` (no OpenCV toolbar) and opens at the scaled frame size so touch targets stay large.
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
| `--profile {monkey,animals,combined}` | `monkey` | Initial live detection profile; `M`/`A`/`B` hotkeys switch live; cannot combine with `--experiment` |
| `--experiment KEY` | none | Locked experiment preset (`exp_monkey_416`, `exp_monkey_640`, `exp_monkey_320`, `exp_animals_640`, `exp_combined_416_640`, `exp_combined_640_640`); see `--list-experiments` |
| `--list-experiments` | off | Print experiment presets with models, thresholds and trial conditions, then exit |
| `--trial-condition LABEL` | none | Free-form trial condition label attached to logs; requires `--experiment` (e.g. `positive_0.5m_bright_r1`) |
| `--image PATH` | none | Required for `--source image` |
| `--url URL` | none | Required for `--source url` |
| `--snapshot-url` | off | Treat URL as single-JPEG endpoint |
| `--webcam-index` | `0` | Laptop camera index |
| `--serial` | auto | ADB serial (explicit `IP:5555` bypasses auto-detect) |
| `--hotspot` | off | Auto-connect ADB over the phone's Wi-Fi hotspot via gateway TCP port 5555; sets serial for camera + phone keys; only with `--source phone`, mutually exclusive with `--serial` |
| `--hotspot-port` | `5555` | TCP port used by `--hotspot` |
| `--camera-id` | `0` | Phone camera ID |
| `--width` / `--height` | `640` / `480` | Phone capture dimensions |
| `--camera-fps` | `15` | Phone capture FPS |
| `--bit-rate` | `2M` | scrcpy video bitrate |
| `--keep-camera-apps` | off | Do not force-stop camera packages before opening |
| `--model PATH` | none | Override primary model path of initial profile (monkey component for `combined`) or selected experiment preset |
| `--imgsz N` | none | Override primary model input size of initial profile (monkey component for `combined`) or selected experiment preset |
| `--conf` | `0.40` (or experiment preset) | Confidence threshold |
| `--iou` | `0.45` (or experiment preset) | NMS IoU threshold |
| `--threads` | `3` | ONNX Runtime CPU threads (starts at 4 before latency fix; 3 leaves CPU headroom) |
| `--window` | `5` (or experiment preset) | Confirmation window |
| `--hits` | `3` (or experiment preset) | Hits required in window (must be ≤ window) |
| `--cooldown` | `10.0` (or experiment preset) | Per-species cooldown seconds |
| `--no-display` | off | Headless console output only |
| `--no-sound` | off | Disable beep |
| `--no-touch-controls` | off | Hide on-screen touch profile/Snapshot buttons |
| `--no-phone-keys` | off | Disable phone volume-key profile switching over ADB (auto-enabled for `--source phone`) |
| `--display-scale` | `1.5` | On-screen overlay scaling and initial window size |
| `--dashboard` | off | Serve the phone-accessible local web dashboard (live preview, profile buttons, Snapshot, detections, recent alerts); works with any source and `--no-display` |
| `--dashboard-port` | `8080` | TCP port for `--dashboard` (`0` chooses a free port and prints it) |
| `--dashboard-host` | `0.0.0.0` | Bind address for `--dashboard`; `0.0.0.0` allows phone access on same Wi-Fi/hotspot, `127.0.0.1` restricts to laptop/ADB reverse |
| `--log-dir` | `<repo>/logs` | Log directory (`alerts.csv`, `frames.jsonl`, `events.jsonl`; append-only) |
| `--snapshot-dir` | `<repo>/snapshots` | Snapshot directory |
| `--max-frames` | `0` | Stop after N processed frames (0 = unlimited) |

Validation in `main`: `display_scale > 0`, `1 <= hits <= window`, `cooldown >= 0`, `0 <= dashboard_port <= 65535` when `--dashboard` is set; `--hotspot` requires `--source phone` and cannot be combined with `--serial`; `--profile` cannot be combined with `--experiment`; `--trial-condition` requires `--experiment`. A dashboard bind failure prints an error and returns code 1 before opening the camera.

### UI controls (keyboard, touchscreen-only, phone-only)

| Input | Action |
|---|---|
| `M` | Switch to Monkey Watch (loads model if not cached, resets tracker) |
| `A` | Switch to Animal Watch (loads model if not cached, resets tracker) |
| `B` | Switch to Combined: Monkey + Animals (loads both models if not cached, resets tracker) |
| `S` | Save manual annotated snapshot |
| `Q` or `Esc` | Quit |
| Tap **Monkey Watch** / **Animal Watch** / **Monkey + Animals** | Same profile switch via touchscreen/mouse on the video window (button labels auto-shrink to fit; 3 profile buttons + Snapshot still fit 640 px wide frames) |
| Tap **Snapshot** | Save manual annotated snapshot via touchscreen/mouse |
| Phone **VOLUME UP** | Next profile in order `monkey → animals → combined → monkey` (via `adb shell getevent -l`, no phone app) — works over USB or hotspot ADB |
| Phone **VOLUME DOWN** | Previous profile (reverse order, wrapping; same ADB listener) |
| Phone dashboard profile buttons (`--dashboard`) | Tap **Monkey Watch** / **Animal Watch** / **Monkey + Animals**; page POSTs JSON to `/api/profile`, main loop switches profile/resets tracker exactly like other controls. In `--experiment` runs only the locked preset is listed (other keys return 400); Snapshot still works |
| Phone dashboard **Take Snapshot** (`--dashboard`) | POST `/api/snapshot`; main loop saves the same annotated manual JPEG as `S`/touch Snapshot and links it in status |
| Ctrl+C / SIGTERM / SIGHUP | Clean shutdown (closes phone listener, releases camera, removes ADB reverse, stops dashboard, prints summary) |

Detector sessions are cached in `detector_cache`, so switching back to a previously loaded profile is fast. `--model`/`--imgsz` overrides apply only to the primary model of the initial profile. The phone key listener is a background thread reading `adb [-s serial] shell getevent -l`; if `getevent` is unavailable or permission-denied, it records an error, the app prints one warning, and keyboard/touch controls continue. Key repeats (`REPEAT`) and releases (`UP`) are ignored; only fresh `DOWN` events switch profiles. With `--hotspot` (or `--serial IP:5555`) the same serial is used by `PhoneCamera` and `PhoneKeyListener`.

### Wireless ADB over the phone's hotspot (`--hotspot`)

1. One-time per phone boot while USB or wireless debugging is connected: `adb tcpip 5555` (or `adb -s <serial> tcpip 5555`).
2. Turn on the phone's Wi-Fi hotspot and join the laptop Wi-Fi to it. The phone is now the laptop's IPv4 default gateway (private address, e.g. `192.168.43.1`).
3. `wildlife_alert.py --hotspot`:
   - `wireless_adb.detect_hotspot_gateway()` runs `ip -4 route show default`, prefers a wireless `dev wl*` route, lowest metric, parses the `via` IPv4 gateway and validates it is private/non-loopback.
   - `wireless_adb.connect_hotspot()` probes `<gateway>:5555` with `adb -s <serial> get-state`; if not already `device`, runs `adb connect <serial>`, polls state (handles `unauthorized` with a prompt hint), disconnects/retries once if a stale/offline entry existed, and raises an actionable error mentioning `adb tcpip 5555` and `--serial IP:5555` if it fails.
   - The resolved `<gateway>:5555` is stored in `args.serial`; `open_source()` passes it to `PhoneCamera` (`scrcpy --serial ...`) and `PhoneKeyListener` (`adb -s ... shell getevent -l`). Stale old serials in `adb devices` do not matter because every command specifies the serial.
   - `wireless_adb.py` can also be run standalone to connect/print the serial; `--gateway IP` overrides gateway detection (useful with VPNs or unusual routes). Manual fallback: `adb connect IP:5555` + `wildlife_alert.py --serial IP:5555`.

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

`CombinedDetector`:

- Holds a tuple of `Detector` objects built from the combined profile's primary model + `extra_models`.
- `detect(frame)` calls each component detector in order on the same frame and returns the concatenated detection list; `self.imgsz` is a tuple of component input sizes (416, 640).
- `get_detector(profile_key)` builds/caches either a single `Detector` or a `CombinedDetector` in `detector_cache`; prints one `Loading ...` line per component model.

Global OpenCV setting: `cv2.setNumThreads(1)` after imports to avoid OpenCV worker threads competing with inference/camera.

## 12. Main loop behavior

- Validates flags; if `--hotspot`, resolves/connects the hotspot ADB link and stores the serial before loading the detector. For `--experiment`, resolves the preset (filling preset threshold defaults unless overridden), locks `runtime_profiles` to that preset and logs `experiment`/`trial_condition` on every event and frame; `--list-experiments` prints the presets and exits early.
- If `--dashboard`, starts `DashboardServer` before opening the source, prints the laptop/phone LAN URLs, and (for `--source phone`) tries `adb reverse tcp:<port> tcp:<port>` to print `http://127.0.0.1:<port>` for the phone.
- Loads initial detector before opening source; prints profile/conf/confirm/cooldown/log path and quit hint.
- Resets `start_time`, `last_fps_time`, `last_console` after source open (excludes camera/model startup from processing FPS).
- Each iteration:
  1. Check `max_frames`.
  2. `ok, frame = source.read()`; on failure mark dashboard error, print diagnostics and exit code 2.
  3. Merge dashboard action queue into touch actions; drain touch actions, dashboard profile requests and phone volume-key actions; profile switches load/cache the detector, reset tracker/banner, update dashboard current profile before inference.
  4. `frames += 1`, `t_frame = perf_counter()` (timing starts after read; see latency doc).
  5. On first displayed frame, resize window to scaled frame size and build touch layout; `detections = detector.detect(frame)`; build `best_conf` (targets) and `ignored_conf` (Human/person) separately.
  6. `tracker.update(best_conf, monotonic())` → triggered species.
  7. Compute latency, exponential-smoothed FPS (`0.9*old + 0.1*inst`).
  8. Build banner state: triggered alert banner persists at least `max(1.5, cooldown/5)` s; confirmed banner persists 0.5 s while target confirmed; last banner may linger until `banner_until`.
  9. Save alert snapshot + log CSV row on trigger, print `[ALERT] ...`, play beep, and record the alert event (species/snapshot/latency/absolute total) in `DashboardState` when dashboard is enabled.
  10. `annotated = annotate_frame(...)` (includes touch buttons, active-profile highlight and toast); save a requested touch/dashboard Snapshot (updating dashboard last-snapshot link).
  11. When dashboard is enabled, downscale `annotated` to 640 px wide, encode JPEG quality 75, and call `DashboardState.update_frame(...)` with FPS/latency/targets/ignored/banner/confirmed/total + preview bytes.
  12. If `--no-display`: print status line when >=1 s since last console line, on trigger, or frame 1; includes target summary and dropped count when >0.
       Else: `imshow`, `waitKey(1)`; handle hotkeys; touch actions arrive via `setMouseCallback`.
- On `KeyboardInterrupt` (including SIGTERM/SIGHUP handler) prints “Interrupted by user.”; other exceptions mark dashboard error, print error and code 1.
- `finally`: record `end_time`, mark dashboard stopped/error, close phone key listener, release source, remove ADB reverse (if set up), stop dashboard server, destroy windows if any.
- Summary: `Summary: N frames in X s (Y FPS avg) | Z alert event(s) | log: ...`; elapsed excludes camera release cleanup.

## 13. Run commands

```bash
cd runtime

# Easiest: start the local browser launcher (page opens at http://127.0.0.1:8090/)
./start_launcher.sh
./start_launcher.sh --no-open        # start without opening a browser automatically

# Live demo (default: phone camera id 0, Monkey Watch)
.venv/bin/python wildlife_alert.py

# Fully wireless over the phone's Wi-Fi hotspot (run `adb tcpip 5555` once first)
.venv/bin/python wildlife_alert.py --hotspot
.venv/bin/python wireless_adb.py                 # optional connect/check, prints serial
.venv/bin/python wildlife_alert.py --serial 192.168.43.1:5555   # manual gateway/serial

# Animal Watch profile
.venv/bin/python wildlife_alert.py --profile animals

# Combined profile: both Monkey and animal models on every frame
.venv/bin/python wildlife_alert.py --profile combined

# Experiment trial presets (locked runs; list with --list-experiments)
.venv/bin/python wildlife_alert.py --list-experiments
.venv/bin/python wildlife_alert.py --experiment exp_monkey_416 --trial-condition positive_0.5m_bright_r1
.venv/bin/python wildlife_alert.py --experiment exp_monkey_640 --trial-condition positive_0.5m_bright_r1
.venv/bin/python wildlife_alert.py --experiment exp_animals_640 --trial-condition animal_pilot_dog_r1

# Phone dashboard (open printed LAN URL on phone, or use ADB-reverse localhost URL)
.venv/bin/python wildlife_alert.py --dashboard
.venv/bin/python wildlife_alert.py --hotspot --dashboard
.venv/bin/python wildlife_alert.py --dashboard --dashboard-port 8090 --dashboard-host 127.0.0.1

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

## 14. Phone dashboard (`--dashboard`)

`dashboard.py` adds a simple local web page served by the laptop using only Python's standard library (`http.server.ThreadingHTTPServer`, `threading`, `queue`, `json`, `ipaddress`). It is optional (`--dashboard`) and works with any source and with `--no-display`.

### Architecture / threading

- **`DashboardState`** (in `dashboard.py`) holds the profiles metadata, snapshot directory, source, status (`starting`/`running`/`stopped`/`error`), FPS, latency, frame index, current targets, ignored classes, banner, confirmed set, alert total, last alert/snapshot, and a `deque(maxlen=10)` of recent alerts. One `RLock`/`Condition` protects all fields.
- **Main loop owns all inference/file work.** Each frame it calls `DashboardState.update_frame(...)` with targets, ignored detections, banner, confirmed list, absolute alert total, and a preview JPEG (annotated frame downscaled to ≤640 px wide, quality 75). HTTP threads never run inference or write files; they only read `as_dict()` / `latest_jpeg()` or put `("profile", key)` / `("snapshot", "")` tuples into a `queue.Queue`.
- **Main loop consumes dashboard actions** alongside touch/phone-key actions before inference, so profile switches reset tracker/banner and load/cache detectors exactly like keyboard/touch/phone controls; Snapshot requests go through `save_manual_snapshot` and update the last-snapshot link.
- Alerts: on trigger, after saving/logging/printing, the loop calls `DashboardState.record_alert(...)` with species confidences, event id, profile label, latency, frame index, snapshot path and absolute `alerts_total` (prevents multi-species alerts from double-counting).
- **Shutdown/cleanup:** on exit/error/SIGTERM, state status is set, `adb reverse` (if configured) is removed, and `DashboardServer.stop()` wakes streaming handlers, shuts down the HTTP server and joins its thread.

### HTTP endpoints

| Method/path | Purpose |
|---|---|
| `GET /` or `/index.html` | Inline responsive HTML/CSS/JS dashboard (dark theme, phone viewport, no external/CDN assets) |
| `GET /api/status` | JSON state from `DashboardState.as_dict()`: status/error, source, profiles (with `active`), current profile/label, FPS, latency, frame index, targets, ignored, banner, confirmed, `alerts_total`, `last_alert`, `recent_alerts` (with `snapshot_url`), last snapshot/kind/url, stream/latest URLs |
| `GET /api/latest.jpg` | Latest annotated preview JPEG (`503` before first frame) |
| `GET /api/stream.mjpg` | `multipart/x-mixed-replace; boundary=frame` MJPEG stream of latest preview frames; waits on a condition for new frames and throttles to ~10 preview FPS |
| `GET /api/snapshot/<name>.jpg` | Serves JPEG snapshot from `--snapshot-dir`; rejects separators/`.`/`..`/non-JPEG names and verifies resolved path stays inside the snapshot directory (`400`/`404`) |
| `POST /api/profile` | JSON body `{"profile": "monkey"|"animals"|"combined"}`; validates against the active run's profile keys (`PROFILES` for live runs, or only the locked preset for `--experiment` runs), queues action (`400` with `allowed` for unknown) |
| `POST /api/snapshot` | JSON body `{}` (or empty with JSON content type); queues manual snapshot action |
| `GET /favicon.ico` | `204` (no external asset) |

POST requests **must** use `Content-Type: application/json`; form-encoded/text bodies are rejected (`400`), and there are no CORS headers, blocking simple cross-origin form/fetch control from another web page. The server itself has no login — use only on a trusted hotspot/LAN, or bind `--dashboard-host 127.0.0.1` and rely on ADB reverse. Request bodies are capped at `MAX_POST_BYTES = 4096`. Dynamic text in the page is inserted via `textContent`.

### Opening it from the phone

1. Start with `--dashboard` (optionally `--hotspot --dashboard`).
2. `dashboard_urls()` runs `ip -4 -o addr show scope global` and prioritizes wireless (`wl*`), wired (`en*`/`eth*`), then USB/RNDIS (`usb*`, `rndis*`) interfaces; loopback, link-local, Docker/veth/bridge, Tailscale, WireGuard, TUN/TAP and VM interfaces are excluded. Startup prints `Dashboard (phone on same Wi-Fi/hotspot): http://<laptop-ip>:8080`. The phone opens that URL on the shared hotspot/Wi-Fi.
3. If `--source phone`, the app calls `setup_adb_reverse(args.serial, port)` (`adb reverse tcp:<port> tcp:<port>` over the selected USB/wireless/hotspot ADB serial) and, on success, prints `Dashboard on phone via ADB reverse: http://127.0.0.1:8080`. Opening that URL on the phone goes through the existing ADB connection even if LAN URLs are blocked.
4. `--dashboard-port` changes the port (`0` picks a free one); `--dashboard-host` changes the bind address (default `0.0.0.0` for phone access; `127.0.0.1` for loopback-only + ADB reverse).
5. Browser page polls `/api/status` every 700 ms, shows an MJPEG preview (`<img>` retries on error), and renders:
   - header status pill (`LIVE`/`STARTING`/`OFFLINE`) + subtitle (profile, source label, alert count, error),
   - preview FPS / latency / frame index,
   - one large button per active profile (three in live runs: Monkey Watch / Animal Watch / Monkey + Animals; one locked preset in `--experiment` runs; active highlighted amber, target count, description) and **Take Snapshot** + last snapshot link,
   - live target chips, ignored note, red `ALERT: ...` box and idle note,
   - recent alerts (newest first) with time, profile, species/confidences, latency, frame index and snapshot links.

### Cost/caveats

- Adds one resized JPEG encode per processed frame when enabled (quality 75 at ≤640 px wide) and preview streaming/HTTP work; inference logic, 3-of-5 confirmation and logging are unchanged. Preview frames are throttled to ~10 FPS independent of processed FPS.
- Verified with 46/46 unit/integration tests (live threaded HTTP server + real `main` switching profile/snapshot via HTTP, plus a locked experiment run where only the preset profile is listed and Snapshot still works), a headless combined smoke run, and headless Chromium at a 390×844 phone viewport. Physical phone browser access over the venue hotspot and the real `adb reverse` path still need one check on the phone (`adb devices` was empty during the dashboard test).

## 14.1 Browser launcher (`./start_launcher.sh`)

The launcher is a separate, standard-library-only local web server (`launcher.py`) serving `launcher.html` at `http://127.0.0.1:8090/` by default; it opens the browser automatically unless `--no-open` is passed. `start_launcher.sh` picks `.venv/bin/python` and execs `launcher.py`; `wildlife-alert-launcher.desktop` is installed at `~/.local/share/applications/wildlife-alert-launcher.desktop` for app-menu launch.

| Endpoint | Purpose |
|---|---|
| `GET /` | Serves `launcher.html` (inline CSS/JS, no external assets) |
| `GET /api/options` | Live mode cards, six experiment presets/descriptions/conditions, default option values, trial-condition length limit (raw CLI args are not exposed) |
| `GET /api/status` | Running flag, active run metadata (`kind`, `id`, `title`, trial condition, display command, PID, timestamps), exit code, elapsed seconds, parsed dashboard URLs (`Laptop`, `Phone / LAN`, `Phone via ADB reverse`), last 200 output lines |
| `POST /api/start` | JSON `{kind: "live"|"experiment", id, trial_condition?, dashboard?, display?, sound?}`; validates everything, refuses a second run (`409`), spawns `wildlife_alert.py` in a new process group with `PYTHONUNBUFFERED=1`. Live cards cover Monkey Watch, Animal Watch, Combined, hotspot, webcam and still-image test; experiments pass `--experiment` + optional `--trial-condition`; dashboard option adds `--dashboard --dashboard-port 0` |
| `POST /api/stop` | Sends SIGINT to the app's process group, waits 6 s then escalates to SIGTERM (2 s) and SIGKILL; the app exits cleanly and logs `session_end` |
| `POST /api/quit` | Stops the running app (waiting for exit) and shuts down the launcher server |

POSTs require `Content-Type: application/json` and are capped at 4096 bytes; the launcher binds loopback only by default (`--host 0.0.0.0` is opt-in for trusted networks, no login). If port 8090 is already served by a running launcher, starting `launcher.py`/`start_launcher.sh` again detects it via `/api/options` and reopens the existing page instead of failing. It never writes into `logs/` or `snapshots/` itself; the child app retains the same append-only logging, snapshot collision handling, profiles, Human/person suppression, experiment locking and dashboard behavior. Focused tests in `LauncherTests` cover metadata sync with `EXPERIMENT_PROFILES`, command building/validation, page/options/status endpoints, JSON-only rejection, URL parsing, busy guard, SIGINT stop, experiment flags, quit cleanup, existing-launcher reuse and a real `main` still-image launch writing only to temporary log/snapshot directories.

## 15. Problems encountered and fixes (setup quirks)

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
| `Could not start dashboard on ...: [Errno 98] Address already in use` | Another app/instance owns the port; choose `--dashboard-port 8090` (or `0` for a free port) and use the printed URL |
| Phone cannot open the dashboard LAN URL | Ensure laptop and phone share the hotspot/Wi-Fi, laptop firewall allows the port, and the printed URL uses the wireless interface IP (not Docker/Tailscale/VPN). With `--source phone`, use the printed `http://127.0.0.1:<port>` ADB-reverse URL instead; `--dashboard-host 0.0.0.0` is required for LAN access |
