# Wildlife Intrusion Detection and Alert System

Smartphone-as-camera and laptop-based YOLOv8 inference for low-cost early
warning of monkeys and selected animals (YSS-2026 project). The phone only
supplies camera frames over ADB; the laptop does all inference locally, with no
cloud service and no dedicated camera hardware.

## Main app: `wildlife_alert.py`

```bash
cd runtime

# Live demo: phone camera over ADB, Monkey Watch profile (default)
.venv/bin/python wildlife_alert.py

# Show the Animal Watch profile first (COCO animals: dog, cat, bird, cow,
# elephant, sheep, horse, bear, zebra, giraffe; person is ignored and hidden)
.venv/bin/python wildlife_alert.py --profile animals

# Expo Mode (expo-mode branch): Monkey + Cow + Elephant with animal sound alerts
.venv/bin/python wildlife_alert.py --expo
.venv/bin/python wildlife_alert.py --expo --cooldown 5   # faster re-alerts for demos
.venv/bin/python wildlife_alert.py --sound-dir /path/to/animals  # other clip folder

# Small local web dashboard (run in a second terminal)
.venv/bin/python web_dashboard.py
# open http://127.0.0.1:8080/ ; use --host 0.0.0.0 to view from a phone on same LAN

# Test without the phone using a still image (headless, silent)
.venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
    --max-frames 8 --no-display --no-sound

# Optional other sources
.venv/bin/python wildlife_alert.py --source webcam
.venv/bin/python wildlife_alert.py --source url --url http://192.168.1.50:81/stream

# Useful options
.venv/bin/python wildlife_alert.py --camera-id 2          # try another phone camera
.venv/bin/python wildlife_alert.py --conf 0.5 --hits 3 --window 5 --cooldown 10
.venv/bin/python wildlife_alert.py --no-display            # terminal only
.venv/bin/python wildlife_alert.py --no-sound              # disable all alert sounds
.venv/bin/python wildlife_alert.py --show-ignored          # draw ignored Human/person boxes (grey)
```

**What it does**

- **Phone camera over ADB (low latency):** `phone_camera.py` runs
  `scrcpy --video-source=camera` and decodes its H.264 stream with `ffmpeg`
  (variable frame rate, single decoder thread) through two FIFOs. A background
  reader thread drains the stream into a bounded two-frame buffer, dropping
  stale frames so latency never builds up; `ffmpeg`/`scrcpy` diagnostics go to
  log files rather than blocking pipes. Requirements on the laptop: `adb`,
  `scrcpy` 5.x and `ffmpeg`; the phone (Android 12+, tested on Android phone A /
  Android 16) needs no app installed. On startup the app wakes the phone,
  force-stops common camera apps so the sensor is available, and drops the
  initial camera warm-up burst. Phone startup takes about 5–7 s; after that the
  live view stays about **0.4–0.6 s** behind real time (measured against a
  live on-screen clock).
- **CPU-friendly inference:** ONNX Runtime is set to 3 threads by default with
  worker-thread spinning disabled, and OpenCV is limited to one thread. This
  leaves CPU headroom for the camera/decoder/display pipeline (the app uses
  roughly one core instead of saturating all four). Use `--threads` to adjust.
- **Monkey Watch (primary):** custom `monkey_yolov8n_416.onnx` with classes
  `Monkey` and `Human`; only `Monkey` can alert. `Human` never alerts and its
  box is hidden by default (`--show-ignored` draws it grey as `Human (ignored)`).
- **Animal Watch (secondary):** `yolov8n.onnx` (COCO) restricted to the ten
  selected animal classes; `person` is ignored, never alerts, and is not drawn
  by default (`--show-ignored` shows grey `person (ignored)` boxes).
- **Expo Mode (`--expo`, branch `expo-mode`):** exactly three animals —
  **Monkey** (custom model), **Cow** and **Elephant** (COCO model). Both
  models run in one profile; human/person detections are ignored, never alert,
  and are hidden by default so background people don't clutter the view (use
  `--show-ignored` for the human-challenge demo). **There are no beeps on this branch:** every alert plays an animal
  sound instead. Recorded clips in `assets/expo_sounds/` cover `monkey.mp3`,
  `cow.mp3`, `elephant.mp3` (Expo Mode) plus `dog.mp3` and `horse.mp3` (Animal
  Watch); non-WAV clips are converted once with `ffmpeg` to cached WAV files in
  `/tmp/wildlife_alert_sounds/` and played via `paplay`/`pw-play`/`aplay`.
  Species without a recorded clip fall back to offline `espeak-ng` TTS; if no
  audio player is available the alert is silent (no terminal bell).
  `--sound-dir` selects the clip folder; `--voice-rate` sets the TTS fallback
  rate; `--no-sound` disables all audio; `--voice` is a deprecated no-op. The
  `E` hotkey switches to Expo Mode.
- **Small web dashboard (`web_dashboard.py`):** stdlib-only local HTTP server
  reading `logs/live_status.json`, `logs/alerts.csv` and `snapshots/`. Shows
  live FPS/latency, profile, session alert counts for Monkey/Cow/Elephant,
  current confidence bars, recent alerts, and the latest annotated snapshot;
  auto-refreshes every second. No cloud or external JS/CSS. Run in a second
  terminal while `wildlife_alert.py --expo` is running.
- **Alert confirmation:** a species must appear in at least 3 of the last 5
  processed frames (`--hits 3 --window 5`), with a per-species cooldown
  (`--cooldown 10` s by default).
- **Alerts:** red `ALERT: ...` banner, on-screen box, animal alert sound
  (recorded clip or TTS fallback via `paplay`/`pw-play`/`aplay`), and one CSV
  row plus annotated JPEG snapshot per event:
  - `logs/alerts.csv` — timestamp, event_id, profile, species, confidence,
    latency_ms, frame_index, snapshot path
  - `snapshots/` — annotated alert JPEGs
- **Window hotkeys:** `M` Monkey profile, `A` Animal profile, `S` manual
  snapshot, `Q`/`Esc` quit. Switching profiles resets confirmation state.

**Verified on this laptop (20 Dec 2026)**

- Unit tests: `.venv/bin/python -m unittest -v test_wildlife_alert.py` — 10/10 pass
  (3-of-5 confirmation, cooldown/re-arm, human/empty never triggers, CSV +
  snapshot, profile class rules, model inference on `test_monkey1.jpg`, Expo
  ensemble monkey detection + human suppression, recorded animal sound assets,
  dashboard session filtering/state, ignored boxes hidden by default).
- Still-image inference: `test_monkey1.jpg` → `Monkey 94%` at ~21–31 ms/frame
  on CPU (416 px model); `test_monkey2.jpg` → `Monkey 62%`, and COCO Animal
  Watch detects `bear 59%` on the same photo (used to exercise the secondary
  profile end-to-end). Alert fired on frame 3 in both tests, CSV and snapshot
  written as expected.
- Human suppression: `human-only test photo` with Animal Watch yields
  `person 90%` / `person 38%` as ignored (not drawn by default), 0 alerts,
  empty CSV.
- Live phone camera: Android phone A over ADB, 640×480 @ 15 FPS. Verified
  end-to-end against a live on-screen clock: the decoded phone frame is
  ~0.4–0.6 s behind real time, constant over an 8–9 s run, including while
  running YOLOv8n inference on every frame (15.2 processed FPS, 0 steady
  drops after the startup warm-up burst). The full OpenCV app detected
  `Monkey 76%` with 30 ms processing latency and ~92% of one CPU core total.
  The custom monkey model is small and can misclassify out-of-domain images
  (e.g. a person photo from COCO was scored as `Monkey 65%` at low conf);
  raise `--conf` or re-test with representative footage before deployment.
- Audio (expo-mode branch): recorded clips `monkey.mp3`, `cow.mp3`,
  `elephant.mp3`, `dog.mp3`, `horse.mp3` in `assets/expo_sounds/` converted to
  cached WAVs and played with `paplay` (exit 0); Expo smoke tests for Monkey,
  Cow and Elephant each fired an alert with the animal sound. No beep/bell.

## General object recognition scripts

Real-time object detection from the integrated webcam, running fully on CPU.

## Models

| File | Classes | Model | Use |
|---|---|---|---|
| `yolov8n.onnx` | 80 COCO classes (person, car, dog, chair, ...) | YOLOv8n | General-purpose detection |
| `monkey_yolov8n.onnx` (640 px) | **Monkey**, **Human** | YOLOv8n | Highest accuracy, slowest |
| `monkey_yolov8n_416.onnx` | **Monkey**, **Human** | YOLOv8n at 416 px | Balanced (recommended for phones) |
| `monkey_yolov8n_320.onnx` | **Monkey**, **Human** | YOLOv8n at 320 px | Fastest |

Both are nano-sized (~12 MB ONNX, 3.2 M parameters, ~8 GFLOPs) and were chosen
for this machine: laptop CPU (4 cores / 8 threads), standard laptop RAM, Intel integrated graphics iGPU,
**no discrete GPU**. No PyTorch is needed at runtime — only numpy, opencv-python
and onnxruntime.

Measured inference: ~56 ms for the COCO model when the CPU is idle (~18 FPS
ceiling). The monkey model has the same architecture; its benchmark came out at
~111 ms while another detection process was using all four cores, so expect it
to match the COCO model once the CPU is free.

## Run

```bash
cd runtime

# General objects
.venv/bin/python detect_webcam.py

# Monkeys only (hides the Human class)
.venv/bin/python detect_webcam.py --model monkey_yolov8n.onnx --only Monkey

# Monkeys + humans
.venv/bin/python detect_webcam.py --model monkey_yolov8n.onnx

# Other options
.venv/bin/python detect_webcam.py --no-display              # terminal output
.venv/bin/python detect_webcam.py --conf 0.4                # fewer false positives
.venv/bin/python detect_webcam.py --benchmark 50            # speed check
```

Press `q` in the video window to quit. If the default camera is wrong, try
`--camera 1`, `--camera 2`, etc. (`/dev/video0-3` are the integrated webcam).

## ESP32-CAM as a wireless camera (no Raspberry Pi needed)

A ~$10 ESP32-CAM (AI-Thinker, OV2640) can stream video over Wi-Fi to this
laptop; the laptop does **all** the inference, so detection speed is unchanged.

Shopping list: ESP32-CAM ($8–15), ESP32-CAM-MB programmer board or FTDI ($5–8),
a **5 V / 2 A** supply ($8–15, essential — weak supplies cause brownout resets),
optional external Wi-Fi antenna and enclosure (~$8). Total ~$20–45.

Flash the Arduino **CameraWebServer** example (board: "AI Thinker ESP32-CAM"),
enter your Wi-Fi credentials, and read the IP from the Serial Monitor.

```bash
# MJPEG stream (standard firmware serves it on port 81)
.venv/bin/python detect_webcam.py --url http://192.168.1.50:81/stream \
    --model monkey_yolov8n.onnx --only Monkey

# Or poll single JPEGs from /capture (more robust on weak Wi-Fi)
.venv/bin/python detect_webcam.py --url http://192.168.1.50/capture \
    --model monkey_yolov8n.onnx --only Monkey
```

If the ESP32-CAM is in access-point mode instead, use `192.168.4.1:81/stream`.
Use VGA (640×480) or QVGA (320×240) for smoother streaming; the detector
letterboxes any frame size to its 640×640 input internally.

`esp32_feed.py` handles JPEG-boundary parsing and reconnection and needs only
urllib + numpy + OpenCV. For actuation (sprinkler/relay/servos), the laptop can
send commands back over USB serial to an Arduino/ESP32 — it has no GPIO itself.

*Reminder:* any automated deterrent aimed at wildlife raises legal and animal-
welfare issues in many jurisdictions. Prefer non-projectile deterrents, check
local rules, and keep a human supervisor in the loop.

## Laptop camera + phone processor (ADB)

The phone runs **only** the neural network; the laptop captures webcam frames,
encodes them as JPEG, sends them over ADB, and draws the returned boxes.

Two phones were connected: Android phone A and Android phone B.
Select with `--phone phone_a|phone_b` (default phone_a) or an explicit `--serial`.

Setup (already done, reproducible with):

```bash
chmod +x setup_phone.sh && ./setup_phone.sh
```

What gets pushed to `/data/local/tmp/ort/`: `phone_infer` (NDK-built ARM64
worker), `libonnxruntime.so` (ONNX Runtime Android 1.32.0), `libc++_shared.so`,
and all three monkey models (640/416/320 px).

```bash
# Live: laptop webcam -> phone -> laptop window
.venv/bin/python adb_phone_detect.py --only Monkey

# Terminal-only output
.venv/bin/python adb_phone_detect.py --no-display

# Verify with a still image instead of the camera
.venv/bin/python adb_phone_detect.py --image test_monkey1.jpg --no-display

# Faster 416 px model on the Android phone B
.venv/bin/python adb_phone_detect.py --phone phone_b \
    --phone-model /data/local/tmp/ort/monkey_yolov8n_416.onnx --imgsz 416 \
    --only Monkey

# Fastest 320 px model
.venv/bin/python adb_phone_detect.py --phone phone_b \
    --phone-model /data/local/tmp/ort/monkey_yolov8n_320.onnx --imgsz 320 \
    --only Monkey

# Speed check
.venv/bin/python adb_phone_detect.py --phone phone_b --benchmark 20
```

Verified on **both phones**: `Monkey 92%` (640 px), `94%` (416 px) and `95%`
(320 px) on the test photo — accuracy holds at smaller input sizes.

| Phone | Model | Phone inference | End-to-end over ADB |
|---|---|---|---|
| Android phone B | 640 px, CPU | ~117–147 ms | ~4–5 FPS |
| Android phone B | 416 px, CPU | ~28 ms | **~11–13 FPS** |
| Android phone B | 320 px, CPU | ~19 ms | **~9–12 FPS** |
| Android phone B | 640 px, NNAPI | ~543 ms | ~1.6 FPS |
| Android phone A | 640 px, CPU | ~282 ms | ~2.5–3 FPS |
| Android phone A | 416 px, CPU | ~128 ms | ~5 FPS |
| Android phone A | 320 px, CPU | ~94 ms | ~4.7 FPS |

The smaller models are limited mostly by ADB transfer overhead, not inference.
NNAPI was slower than CPU on both phones for these FP32 models, so `--provider
cpu` is the default.

`mobile/phone_infer.cpp` is the worker source; rebuild with:

```bash
cd mobile
/opt/android-ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang++ \
  -O2 -std=c++17 -I. -Iheaders phone_infer.cpp -Llib -lonnxruntime \
  -o phone_infer -Wl,-rpath,/data/local/tmp/ort
```

## Test on a still image

```bash
.venv/bin/python test_image.py test_monkey1.jpg --model monkey_yolov8n.onnx
```

Verified detections: `Monkey 92%` and `Monkey 69%` on the two sample photos.
Annotated results are saved as `result_*.jpg`.

## Model provenance

- `yolov8n.onnx` — YOLOv8n trained on COCO, pre-exported ONNX from
  https://huggingface.co/SpotLab/YOLOv8Detection
  SHA256 `dd48a79dd7fec8ca25fde4eca742ff7bca23b27e2e903eb23bc1d9f83a459bd2`
  This export emits pre-sigmoided scores and normalized boxes; the script
  detects that automatically.
- `monkey_yolov8n.pt` — downloaded from
  https://huggingface.co/priencelucifer/MONKEY_DETECTION_YOLOV8
  SHA256 `162595c9706b289b4978fbc17c5bdad4d0214882c4bf6d02f919689a31a107e0`
  Exported locally with Ultralytics 8.4.220 / ONNX opset 17 at 640, 416 and
  320 px (`monkey_yolov8n.onnx`, `monkey_yolov8n_416.onnx`,
  `monkey_yolov8n_320.onnx`). Its classes are `Monkey` and `Human` (see the
  matching `.names` files).

## Tuning

- Lower `--imgsz` (e.g. 416) for more FPS, at the cost of small-object accuracy.
- Raise `--conf` to suppress false positives; lower it to catch fainter objects.
- Use `--names cat,dog,...` to override labels for another single-class model.
- ONNX exports vary (raw logits vs activated scores, pixel vs normalized boxes);
  `detect_webcam.py` auto-detects both layouts.
