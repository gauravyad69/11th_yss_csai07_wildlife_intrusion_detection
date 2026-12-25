# Wildlife Intrusion Detection and Alert System

Smartphone-as-camera and laptop-based YOLOv8 inference for low-cost early
warning of monkeys and selected animals (YSS-2026 project). The phone only
supplies camera frames over ADB; the laptop does all inference locally, with no
cloud service and no dedicated camera hardware.

## Simple browser launcher (start from one HTML page)

Open **Wildlife Alert Launcher** from the desktop application menu (the entry is
installed at `~/.local/share/applications/wildlife-alert-launcher.desktop`),
or run the single script:

```bash
cd runtime
./start_launcher.sh
```

It starts a local-only page at **http://127.0.0.1:8090/** and opens it in the
browser. No CLI flags are needed.

- **Live demo cards:** Monkey Watch (phone), Animal Watch (phone), Monkey +
  Animals (phone), Wireless hotspot, Laptop webcam, Still-image test.
- **Options:** phone dashboard, on-screen video window, sound (all on by
  default).
- **Experiment trials:** dropdown of the six locked presets plus an optional
  trial-condition field and Start button.
- **Run controls:** `Open dashboard` links (laptop, phone/LAN, ADB reverse),
  the exact command being run, last 200 lines of app output, `Stop app`, and
  `Quit launcher`.

The launcher only manages `wildlife_alert.py` as a subprocess; it does not
change profiles, confirmation logic, Human/person suppression, append-only
logs/snapshots, or experiment locking. It passes `--dashboard --dashboard-port
0` when the phone dashboard is enabled so every run picks a free port. Stop
sends SIGINT so the app exits cleanly and writes `session_end`. Only one run
can be active at a time. If the launcher is already running, running
`./start_launcher.sh` (or the app-menu entry) again reopens the existing page
instead of failing on the busy port. Use `./start_launcher.sh --no-open` to
skip opening the browser, or `--host 0.0.0.0` only on a trusted network if you
want to reach the launcher page from another device (there is no login).
`launcher.py` uses only the Python standard library; `launcher.html` has no
external assets.

## Main app: `wildlife_alert.py`

```bash
cd runtime

# Live demo: phone camera over ADB, Monkey Watch profile (default)
.venv/bin/python wildlife_alert.py

# Wireless demo over the phone's own Wi-Fi hotspot (no USB cable)
.venv/bin/python wildlife_alert.py --hotspot

# Other live demo modes
.venv/bin/python wildlife_alert.py --profile animals
.venv/bin/python wildlife_alert.py --profile combined  # Monkey + selected animals together
.venv/bin/python wildlife_alert.py --serial <phone-ip>:5555   # explicit ADB serial

# Experiment trial presets (locked run configs; separate from live profiles)
.venv/bin/python wildlife_alert.py --list-experiments
.venv/bin/python wildlife_alert.py --experiment exp_monkey_416 \
    --trial-condition positive_0.5m_bright

# Test without the phone using a still image (headless, silent)
.venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
    --max-frames 8 --no-display --no-sound

# Optional other sources
.venv/bin/python wildlife_alert.py --source webcam
.venv/bin/python wildlife_alert.py --source url --url http://192.168.1.50:81/stream

# Useful options
.venv/bin/python wildlife_alert.py --camera-id 2          # try another phone camera
.venv/bin/python wildlife_alert.py --hotspot --hotspot-port 5555   # auto-connect via phone hotspot
.venv/bin/python wildlife_alert.py --dashboard            # phone web dashboard (port 8080)
.venv/bin/python wildlife_alert.py --hotspot --dashboard  # wireless camera + phone dashboard
.venv/bin/python wildlife_alert.py --conf 0.5 --hits 3 --window 5 --cooldown 10
.venv/bin/python wildlife_alert.py --no-display            # terminal only
.venv/bin/python wildlife_alert.py --no-sound              # disable beep
.venv/bin/python wildlife_alert.py --no-touch-controls     # hide touch buttons
.venv/bin/python wildlife_alert.py --no-phone-keys         # disable phone-volume switching
```

**What it does**

- **Phone camera over ADB (low latency):** `phone_camera.py` runs
  `scrcpy --video-source=camera` and decodes its H.264 stream with `ffmpeg`
  (variable frame rate, single decoder thread) through two FIFOs. A background
  reader thread drains the stream into a bounded two-frame buffer, dropping
  stale frames so latency never builds up; `ffmpeg`/`scrcpy` diagnostics go to
  log files rather than blocking pipes. Requirements on the laptop: `adb`,
  `scrcpy` 5.x and `ffmpeg`; the phone (Android 12+, tested on Android phone A /
  Android 16) needs no app installed. ADB can run over **USB**, an existing
  wireless-debugging connection, or the phone's own **Wi-Fi hotspot**
  (`--hotspot`, see below). On startup the app wakes the phone,
  force-stops common camera apps so the sensor is available, and drops the
  initial camera warm-up burst. Phone startup takes about 5–7 s; after that the
  live view stays about **0.4–0.6 s** behind real time (measured against a
  live on-screen clock over USB).
- **CPU-friendly inference:** ONNX Runtime is set to 3 threads by default with
  worker-thread spinning disabled, and OpenCV is limited to one thread. This
  leaves CPU headroom for the camera/decoder/display pipeline (the app uses
  roughly one core instead of saturating all four). Use `--threads` to adjust.
- **Monkey Watch (primary):** custom `monkey_yolov8n_416.onnx` with classes
  `Monkey` and `Human`; only `Monkey` can alert, `Human` is drawn grey as
  `Human (ignored)`.
- **Animal Watch (secondary):** `yolov8n.onnx` (COCO) restricted to the ten
  selected animal classes; `person` is ignored and never alerts.
- **Combined — Monkey + Animals:** `--profile combined` runs **both** models
  on every frame through `CombinedDetector` and merges their detections. It
  alerts on `Monkey` or any of the ten selected animals, while `Human`/`person`
  are still drawn grey as ignored and never alert. Both models keep the same
  `--conf`/`--iou` settings; there is one shared 3-of-5 confirmation tracker
  per species, so if Monkey and e.g. bear appear together, both are shown in
  the banner/CSV and the snapshot is named `..._combined_Monkey+bear.jpg`.
  Because two ONNX models run per frame sequentially, this profile is slower
  (~10 processed FPS / ~95–105 ms per frame on the still-image smoke test;
  single profiles are ~15 FPS live) and uses both cached ONNX sessions after
  the first switch.
- **Alert confirmation:** a species must appear in at least 3 of the last 5
  processed frames (`--hits 3 --window 5`), with a per-species cooldown
  (`--cooldown 10` s by default).
- **Alerts:** red `ALERT: ...` banner, on-screen box, audible beep
  (`paplay`/`pw-play`/`aplay`, with terminal bell fallback), CSV row plus
  annotated JPEG snapshot per event.
- **Complete, append-only logging (fast):** every piece of data the app
  produces is saved to disk, and earlier logs/snapshots are never overwritten:
  - `logs/alerts.csv` — alert summary: timestamp, event_id, profile, species,
    confidence, latency_ms, frame_index, snapshot path (one row per species;
    existing rows are preserved and new rows appended)
  - `logs/frames.jsonl` — one JSON object per processed frame: timestamp,
    session_id, profile, FPS, latency_ms, frame size, source, **every detection**
    (species, confidence, ignored flag, `[x1, y1, x2, y2]` pixel box, including
    ignored `Human`/`person`), target/ignored score maps, confirmed/banner state,
    triggered species, alert event/snapshot links, manual snapshot links, alert
    total and dropped-frame count; experiment runs also include `experiment`
    and `trial_condition`
  - `logs/events.jsonl` — session start/end (exit code, duration, config, logged
    every session including early failures), hotspot connection, alerts, profile
    switches/selections (with source: dashboard / touch / phone_keys / keyboard),
    manual snapshots (with source), phone-key/errors and other failures;
    experiment runs add `experiment` / `trial_condition` to every event and
    `experiment_info` (preset models, classes, defaults, condition) to
    `session_start`
  - `snapshots/` — annotated alert JPEGs and manual snapshots. Snapshot names
    include a random per-run token and are created with `O_EXCL`; if a name
    already exists, `_2`, `_3`, ... is used so no existing file is replaced.
  - **Speed:** per-frame JSONL and event records are queued to a background
    writer thread and flushed in batches, so logging adds almost no latency to
    the inference loop; `alerts.csv` rows are appended immediately (alerts are
    rare) and all queues are drained on exit. JSONL files are opened in append
    mode and missing trailing newlines are preserved with a newline before new
    records — existing files are never truncated. `event_id` values include the
    run token (`YYYYMMDD_HHMMSS_<token>_NNN`), so repeated runs in the same
    second cannot collide.
- **Field controls — touchscreen or phone only:** the video window opens at
  `display-scale` × frame size with no OpenCV toolbar and shows large touch
  buttons along the bottom: **Monkey Watch**, **Animal Watch**,
  **Monkey + Animals**, and **Snapshot**. The active profile is highlighted; a
  short toast confirms each switch/snapshot. On the phone (when
  `--source phone`, the default), the existing ADB connection reads the
  hardware volume keys with `adb shell getevent -l`: **VOLUME UP = next
  profile**, **VOLUME DOWN = previous profile** (wraps through monkey →
  animals → combined → monkey). This works the same over USB,
  wireless-debugging ADB, or hotspot TCP ADB because it reuses the selected
  serial. No app is installed on the phone and the camera stream is
  unaffected. If `getevent` is blocked on a device, the app prints a warning
  and touch/keyboard controls still work. Disable with `--no-touch-controls` /
  `--no-phone-keys`. Any new entry added to `PROFILES` in `wildlife_alert.py`
  automatically gets a touch button and a place in the phone volume-key cycle.
- **Window hotkeys:** `M` Monkey profile, `A` Animal profile, `B` Combined
  (Monkey + Animals) profile, `S` manual snapshot, `Q`/`Esc` quit. Switching
  profiles resets confirmation state and reuses cached ONNX sessions, so
  switching back is immediate.
- **Phone dashboard (`--dashboard`):** optional local web page served by the
  laptop with Python's standard library only (no cloud/CDN or extra package).
  Open it on the phone to see the live annotated preview, FPS/latency, live
  targets and ignored Human/person detections, and recent alerts with snapshot
  links; tap the large profile buttons to switch Monkey Watch / Animal Watch /
  Monkey + Animals and **Take Snapshot** for a manual JPEG. It works alongside
  the keyboard, touchscreen and volume-key controls. See
  [Phone dashboard](#phone-dashboard---dashboard) below.

## Experiment profiles (locked trial presets)

`EXPERIMENT_PROFILES` in `wildlife_alert.py` defines named presets for the
planned controlled experiments. They are **separate from the three live demo
profiles** (`monkey`, `animals`, `combined`), whose names, models, touch
buttons, hotkeys, phone-volume cycle and dashboard behavior are unchanged.
Select an experiment with `--experiment KEY`; list them with:

```bash
.venv/bin/python wildlife_alert.py --list-experiments
```

| Key | Base | Model(s) @ input | Alerts on (ignored) | Planned experiment / trial condition |
|---|---|---|---|---|
| `exp_monkey_416` | Monkey Watch | `monkey_yolov8n_416.onnx` @ 416 | `Monkey` (`Human` ignored) | Baseline 20 positive + 15 negative tabletop trials; 416-vs-640 baseline |
| `exp_monkey_640` | Monkey Watch | `monkey_yolov8n.onnx` @ 640 | `Monkey` (`Human` ignored) | 416-vs-640 higher-resolution comparison |
| `exp_monkey_320` | Monkey Watch | `monkey_yolov8n_320.onnx` @ 320 | `Monkey` (`Human` ignored) | Optional fastest-model speed/accuracy reference |
| `exp_animals_640` | Animal Watch | `yolov8n.onnx` @ 640 | 10 COCO animals (`person` ignored) | Secondary animal pilot + human/person suppression |
| `exp_combined_416_640` | Combined | `monkey_yolov8n_416.onnx` @ 416 + `yolov8n.onnx` @ 640 | `Monkey` + 10 animals (`Human`/`person` ignored) | Combined multi-species + latency check |
| `exp_combined_640_640` | Combined | `monkey_yolov8n.onnx` @ 640 + `yolov8n.onnx` @ 640 | `Monkey` + 10 animals (`Human`/`person` ignored) | Combined higher-resolution monkey comparison |

All presets default to `--conf 0.40 --iou 0.45 --hits 3 --window 5
--cooldown 10.0`. Explicit CLI values (and `--model`/`--imgsz` for the primary
model) still override them for an ablation; the effective values are saved in
`session_start.config`.

**Locked run:** an experiment run exposes only that preset as its active
profile. Keyboard `M`/`A`/`B`, touch profile buttons, phone volume keys and
dashboard profile POSTs cannot switch to another profile (the dashboard shows
only the preset's single active button). Touch/keyboard/dashboard **Snapshot**
still works. The video help bar shows `Experiment profile locked ...` instead
of profile-switch hints. To run a different preset, start a new run.

```bash
# Baseline tabletop trial (restart per trial with a unique condition label)
.venv/bin/python wildlife_alert.py --experiment exp_monkey_416 \
    --trial-condition positive_0.5m_bright_r1
.venv/bin/python wildlife_alert.py --experiment exp_monkey_640 \
    --trial-condition positive_0.5m_bright_r1
.venv/bin/python wildlife_alert.py --experiment exp_monkey_416 \
    --trial-condition negative_human_only_r1
.venv/bin/python wildlife_alert.py --experiment exp_animals_640 \
    --trial-condition animal_pilot_dog_r1

# Optional overrides (threshold ablation; still logged as the selected preset)
.venv/bin/python wildlife_alert.py --experiment exp_monkey_416 --conf 0.5 --cooldown 5

# Headless smoke test of an experiment preset (no phone)
.venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
    --experiment exp_monkey_416 --trial-condition smoke_positive \
    --max-frames 8 --no-display --no-sound \
    --log-dir /tmp/wildlife_exp_smoke/logs --snapshot-dir /tmp/wildlife_exp_smoke/snaps
```

**What gets recorded:** `alerts.csv` keeps its existing columns; its `profile`
column is the experiment key (e.g. `exp_monkey_416`) and snapshots are named
`<event_id>_<experiment>_<species>.jpg`. Every `frames.jsonl` record and every
`events.jsonl` event from a preset run includes `experiment` and, when given,
`trial_condition`. `session_start` adds `experiment_info` with the preset
key/label/description/condition, `base_profile`, model list with input sizes,
target/ignored classes, preset default thresholds and `trial_condition`;
`session_start.config` holds effective CLI values including overrides. All
writes stay append-only and snapshots remain collision-safe.

`--profile` and `--experiment` are mutually exclusive, and `--trial-condition`
requires `--experiment`. Use a separate `--log-dir` per batch if you want
separate log files; the default append-only `logs/` also works.

## Phone dashboard (`--dashboard`)

```bash
cd runtime

# Phone camera over USB/wireless ADB + dashboard on port 8080
.venv/bin/python wildlife_alert.py --dashboard

# Fully wireless hotspot demo + dashboard
.venv/bin/python wildlife_alert.py --hotspot --dashboard

# Different port / loopback-only bind
.venv/bin/python wildlife_alert.py --dashboard --dashboard-port 8090
.venv/bin/python wildlife_alert.py --dashboard --dashboard-host 127.0.0.1
```

**How to open it from the phone**

1. Start the app with `--dashboard` (keep the laptop and phone on the same
   Wi-Fi or phone hotspot). Startup prints the laptop URL, the phone/LAN URL
   such as `Dashboard (phone on same Wi-Fi/hotspot): http://192.168.x.x:8080`,
   and controls hint. Open that phone/LAN URL in the phone's browser.
2. When `--source phone` (the default), the app also tries
   `adb reverse tcp:<port> tcp:<port>` over the existing ADB connection (USB,
   wireless debugging or hotspot). If that succeeds it prints
   `Dashboard on phone via ADB reverse: http://127.0.0.1:8080`; open that
   address on the phone instead — no need to know the laptop IP. The reverse
   mapping is removed on exit.
3. `--dashboard-port 8080` is the default (`0` picks a free port and prints it);
   `--dashboard-host 0.0.0.0` listens on the LAN, while `127.0.0.1` restricts
   access to the laptop (use with ADB reverse on the phone). `--dashboard`
   works with any source (`phone`, `webcam`, `url`, `image`), including
   `--no-display` headless runs, and does not enable or disable touch/phone-key
   controls.

**What the dashboard shows and controls**

| Area | Details |
|---|---|
| Live preview | MJPEG stream (`/api/stream.mjpg`) of the same annotated frames (at 640 px preview width, JPEG quality 75, ~10 preview fps throttle) including boxes, alert banner and toast; a single current frame is also available at `/api/latest.jpg` |
| Profile controls | Large **Monkey Watch** / **Animal Watch** / **Monkey + Animals** buttons (`POST /api/profile`) with the active profile highlighted amber, target counts and description; server queues the switch for the main loop, which reuses the cached detector and resets the tracker exactly like keyboard/touch/phone keys. In `--experiment` runs only that locked preset is shown (Snapshot still works; switching to live profiles is rejected) |
| Snapshot | **Take Snapshot** (`POST /api/snapshot`) queues the same manual annotated JPEG as touch/Snapshot/`S`; the latest alert or manual snapshot is linked from the page (`/api/snapshot/<name>.jpg`) |
| Status | `GET /api/status` returns JSON: status (`starting`/`running`/`stopped`/`error`), source, current/active profiles, FPS, latency, frame index, targets, ignored classes, alert banner/confirmed list, total alerts, last alert/snapshot, recent alerts (up to 10) and stream URLs |
| Live detections | Target chips with confidence and a separate grey note listing ignored `Human`/`person` detections (never alert) |
| Alerts | Red `ALERT: ...` box matching the on-screen banner (both species for a combined alert), plus newest-first recent alerts with time, profile, species, latency, frame index and snapshot link |

**Implementation and safety notes**

- `dashboard.py` uses only the Python standard library (`http.server`,
  `threading`, `queue`, `json`); the HTML/CSS/JS is inline with no external
  requests. The HTTP thread only updates a locked `DashboardState` and enqueues
  `("profile", key)` / `("snapshot", "")` actions; the main loop owns
  inference, annotation, detector switching and file/log writes.
- The server has **no login**. Anyone who can reach the laptop port on the
  same trusted hotspot/LAN can view the stream and trigger profile/snapshot
  actions. Use it only on a trusted network, or bind `--dashboard-host
  127.0.0.1` and open via ADB reverse on the phone (or use a firewall). POST
  endpoints require `Content-Type: application/json`, which blocks simple
  cross-origin HTML form posts; unknown profiles are rejected, snapshot
  serving only allows `.jpg`/`.jpeg` names resolved inside `--snapshot-dir`
  (no path traversal), and the page inserts all dynamic text with
  `textContent`.
- The dashboard adds a small CPU cost: one downscaled JPEG encode per frame
  plus MJPEG/HTTP handling; the processing loop and 3-of-5 confirmation logic
  are unchanged. If the port cannot bind, the app exits with code 1 and a
  `Could not start dashboard ...` message before opening the camera.

## Wireless over the phone's hotspot (no USB cable)

The phone can be camera, Wi-Fi access point and control keypad at the same
time: the laptop joins the phone's hotspot and reaches ADB at the phone's
gateway address on TCP 5555. No router, internet, USB cable or phone app is
needed (mobile data on the phone is optional; the app is fully local).

**1. One-time setup per phone boot (switch adbd to TCP 5555).** Connect the
phone to the laptop by USB or existing wireless debugging, then run:

```bash
adb devices                 # note the serial if several entries appear
adb tcpip 5555              # or: adb -s <serial> tcpip 5555
```

This restarts the phone's ADB daemon in TCP mode on port 5555. It does not
persist across a phone reboot — repeat it once after rebooting. No root and no
phone app are required.

**2. Join the laptop to the phone's hotspot.**

- On the phone: Settings → Hotspot & tethering → **Wi-Fi hotspot** → ON.
- On the laptop: connect Wi-Fi to that hotspot's SSID/password.
- Keep the phone awake/unlocked for the camera; power bank recommended
  (hotspot + camera + scrcpy drain the battery).

**3. Connect and launch.**

```bash
cd runtime

# Optional: check/establish the wireless ADB link and print the serial
.venv/bin/python wireless_adb.py
# -> Connected ADB over phone hotspot: 192.168.43.1:5555

# Run the app (auto-detects the hotspot gateway, connects <gateway>:5555)
.venv/bin/python wildlife_alert.py --hotspot
```

`--hotspot` determines the laptop's IPv4 default gateway (preferring the
wireless interface), runs `adb connect <gateway>:5555`, and uses that explicit
serial for both `PhoneCamera` and the phone volume-key listener. Old/stale
wireless serials are bypassed; an offline stale connection is disconnected and
retried once. If gateway detection is blocked by a VPN or unusual routing,
connect manually and pass the serial directly:

```bash
adb connect 192.168.43.1:5555
.venv/bin/python wildlife_alert.py --serial 192.168.43.1:5555
```

(`192.168.43.1` is the common Android hotspot gateway; many Android vendors and other
phones may use a different private gateway. `ip route | grep default` on the
laptop shows the actual one while joined to the hotspot.)

**No-cable pairing alternative (Android 11+ Wireless debugging):** with the
laptop already on the phone hotspot, open Developer options → Wireless
debugging → Pair device with pairing code, then on the laptop:
`adb pair <phone-ip>:<pair-port>` (enter the code), `adb connect
<phone-ip>:<debug-port>`, and once connected run `adb -s <serial> tcpip 5555`
to standardize on port 5555 for `--hotspot`.

**Hotspot caveats**

- Wi-Fi adds some jitter/loss compared with USB; the bounded 2-frame buffer
  still drops stale frames rather than accumulating lag. Expect somewhat more
  `dropped` counts and slightly lower FPS than the USB ~15 FPS measurement.
- Some phones stop or deprioritize hotspot/camera when the screen locks or
  battery saver engages; keep the phone awake/charging and test on the venue
  phone before relying on it.
- The same `--no-touch-controls` / `--no-phone-keys` flags and touch buttons
  work unchanged over hotspot ADB.

**Verified on this laptop (20–25 Dec 2026)**

- Unit tests: `.venv/bin/python -m unittest -v test_wildlife_alert.py` —
  **46/46 pass** (~9.0 s; 3-of-5 confirmation, cooldown/re-arm, human/empty never
  triggers, CSV/snapshot, profile class rules, model inference on
  `test_monkey1.jpg`, combined profile target/ignored union, `CombinedDetector`
  merging real Monkey + bear detections from both models on `test_monkey2.jpg`,
  and a headless combined-profile main run with alert/CSV/snapshot; touch
  layout/hit testing/cycling including all three profile buttons, volume-key
  parsing, real `PhoneKeyListener` subprocess/queue test with a fake `adb`,
  headless `main()` profile-switch test triggered by a simulated phone key;
  hotspot default-gateway parsing, `connect_hotspot` against a fake ADB
  (connect/already-connected/error hints), and `main --hotspot` serial wiring
  for both camera and phone keys; dashboard state/JPEG encoding, live
  HTTP endpoints including MJPEG/snapshot-path security/JSON-only POSTs,
  local-IP/dashboard-URL parsing, fake-ADB `adb reverse`, a threaded
  `main --dashboard` run that switches profile and takes a snapshot through
  the HTTP API, dashboard phone-source reverse setup/cleanup, bind-failure
  handling and port validation; plus append-only log preservation across runs,
  async frame/event JSONL completeness including ignored detections/boxes,
  snapshot collision suffixing without overwriting, and a two-run real `main`
  check that every frame/session/alert is saved while alerts.csv keeps old
  rows; plus six experiment-profile tests covering every preset's
  models/input sizes/classes/thresholds, listing/metadata, CLI conflict
  validation, real `main` runs logging `experiment`/`trial_condition`/
  `experiment_info` in CSV/snapshots/frames/events, explicit CLI overrides,
  and a threaded dashboard run confirming the preset is locked while Snapshot
  still works; plus seven launcher tests covering live-mode/preset metadata sync,
  command building/validation, JSON-only local HTTP endpoints, start/URL
  detection/busy guard/SIGINT stop, experiment trial-condition flags, quit
  cleanup, reopening an already-running launcher, and a real `main`
  still-image run launched through the launcher into temporary log/snapshot
  directories).
- Launcher: `launcher.html` rendered in headless Chromium at 1280×900 with all
  six live-mode cards and experiment controls loaded from `/api/options`; the
  desktop entry `wildlife-alert-launcher.desktop` is installed in
  `~/.local/share/applications/`. Lifecycle/API tests verified one-run busy
  guard, dashboard URL capture, SIGINT stop, quit cleanup, reuse of an already
  running launcher, and a real `main` still-image run through the launcher
  into temporary logs/snapshots.
- Experiment presets: `--list-experiments` verified; headless 4-frame still-image
  smoke runs of all six presets through real `main` exited 0 and logged
  `experiment` + `trial_condition` on every frame/event: `exp_monkey_416`
  (`Monkey 93.8%`), `exp_monkey_640` (`Monkey 92.0%`), `exp_monkey_320`
  (`Monkey 94.5%`), `exp_animals_640` (0 alerts on `test_monkey1.jpg`),
  `exp_combined_416_640` on `test_monkey2.jpg` (`Monkey 61.8%` + `bear 59.0%`),
  and `exp_combined_640_640` on `test_monkey2.jpg` (`Monkey 69.2%` + `bear
  59.0%`). Unit tests also verify every referenced model file exists.
- Logging: a headless dashboard smoke run with `--dashboard` on
  `test_monkey2.jpg` (150 frames, combined → animals → combined via HTTP,
  snapshot via HTTP) wrote 150 `frames.jsonl` records, 8 `events.jsonl` events
  (`session_start`, alerts, `manual_snapshot`, dashboard `profile_switch`es,
  `session_end`) and 5 appended alert-species rows in `alerts.csv`; repository
  `logs/` and `snapshots/` hashes were unchanged by the test run. Combined
  processing stayed ~9.4 FPS average with background JSONL logging enabled.
- Dashboard: smoke-run on `test_monkey2.jpg` in Combined profile with
  `--dashboard` verified `/`, `/api/status`, `/api/latest.jpg`,
  `/api/stream.mjpg`, profile switching Monkey ↔ Combined, and dashboard
  Snapshot (manual `_combined.jpg`), while CSV/snapshot/alert logic stayed
  unchanged. The page was rendered in headless Chromium at a 390×844 phone
  viewport: active profile, **ALERT: MONKEY 62%, BEAR 59%**, live preview and
  snapshot link displayed correctly. No physical phone was connected during
  this check (`adb devices` empty); test the printed LAN URL or
  `http://127.0.0.1:8080` ADB-reverse URL once on the venue phone/hotspot.
- Wireless ADB (TCP): the real app ran headless against the Android phone A at
  `<phone-ip>:5555` (over the local Wi-Fi, same TCP ADB path as hotspot)
  for 30 frames: phone camera ready, ~16 FPS average, session ended cleanly.
  `wireless_adb.py --gateway <phone-ip>` also confirmed the real ADB
  already-connected path. The phone's own hotspot was not toggled during this
  test (the phone was in use), so the complete gateway-auto-detect journey
  should be tried once on the venue hotspot/phone: turn on hotspot → join from
  laptop → `.venv/bin/python wildlife_alert.py --hotspot`.
- Field controls: touch buttons were exercised in the real app under Xvfb with
  simulated pointer taps at both 1.0 and 1.5 display scales — the three
  profile buttons (Monkey Watch → Animal Watch → Monkey + Animals), Snapshot
  (`manual_*.jpg`), and return to Monkey Watch all worked; `B` switched to
  Combined and re-armed the alert. In Combined on `test_monkey2.jpg` the
  banner showed `Monkey 62%, bear 59%` and the CSV/snapshot used profile
  `combined` (two rows, `_combined_Monkey+bear.jpg`). The phone listener was
  tested with a fake ADB stream; physical volume-key capture has not been
  confirmed by a key press yet, so check once on the target Android device with
  `adb shell getevent -l` while pressing VOL UP/DOWN (over USB or hotspot).
  Physical touchscreen taps rely on X11/Qt touch-to-pointer mapping and should
  likewise be checked once on the laptop.
- Still-image inference: `test_monkey1.jpg` → `Monkey 94%` at ~21–31 ms/frame
  on CPU (416 px model); `test_monkey2.jpg` → `Monkey 62%`, and COCO Animal
  Watch detects `bear 59%` on the same photo (used to exercise the secondary
  profile end-to-end). Alert fired on frame 3 in both tests, CSV and snapshot
  written as expected.
- Combined profile: headless smoke on `test_monkey1.jpg` → `Monkey 94%`,
  16 frames in 1.7 s (~9.4 FPS avg, ~95–105 ms/frame); on `test_monkey2.jpg`
  → `Monkey 62%, bear 59%` from both models in the same frame, alert banner
  and snapshot `..._combined_Monkey+bear.jpg` written (2 CSV rows, one per
  species; ~9.5 FPS avg). Live phone-camera speed with the combined profile
  was not measured (phone was in use), so expect drops/slower FPS than single
  profiles.
- Human suppression: `human-only test photo` with Animal Watch yields
  `person 90%` / `person 38%` as ignored, 0 alerts, empty CSV. Combined
  profile still ignores `person`/`Human`, but be aware of the custom monkey
  model caveat below: on `human-only test photo` it false-positives
  `Monkey 65%` just as in Monkey Watch; raise `--conf` or re-test with
  representative footage.
- Live phone camera: Android phone A over ADB, 640×480 @ 15 FPS. Verified
  end-to-end against a live on-screen clock: the decoded phone frame is
  ~0.4–0.6 s behind real time, constant over an 8–9 s run, including while
  running YOLOv8n inference on every frame (15.2 processed FPS, 0 steady
  drops after the startup warm-up burst). The full OpenCV app detected
  `Monkey 76%` with 30 ms processing latency and ~92% of one CPU core total.
  The custom monkey model is small and can misclassify out-of-domain images
  (e.g. a person photo from COCO was scored as `Monkey 65%` at low conf);
  raise `--conf` or re-test with representative footage before deployment.
- Audio beep: `paplay` played the generated WAV successfully (exit 0).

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
