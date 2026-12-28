# 03 — Models, Benchmarks, Tests and Evidence

## 1. Models and provenance

All models are pre-exported; the project contribution is system integration, alert logic, and empirical evaluation rather than training a new network. Models are nano-sized YOLOv8n (~12 MB ONNX, ~3.2 M parameters, ~8 GFLOPs).

| File | Classes | Input | Role |
|---|---|---|---|
| `monkey_yolov8n_416.onnx` + `.names` | `Monkey`, `Human` | 416×416 | **Primary / recommended** Monkey Watch model |
| `monkey_yolov8n.onnx` + `.names` | `Monkey`, `Human` | 640×640 | Higher-resolution variant (slower) |
| `monkey_yolov8n_320.onnx` + `.names` | `Monkey`, `Human` | 320×320 | Fastest variant |
| `monkey_yolov8n.pt` | `Monkey`, `Human` | PyTorch source | Source weights for ONNX exports |
| `yolov8n.onnx` | 80 COCO classes | 640×640 | Animal Watch (filtered to 10 animals; `person` ignored) |

Experiment presets (`EXPERIMENT_PROFILES`) select from these same files without changing the live profiles: `exp_monkey_416` (Monkey 416 baseline), `exp_monkey_640` / `exp_monkey_320` (Monkey comparison variants), `exp_animals_640` (COCO Animal Watch), `exp_combined_416_640` (Monkey 416 + COCO 640), and `exp_combined_640_640` (Monkey 640 + COCO 640, slower). `--list-experiments` prints the authoritative mapping with models, target/ignored classes, thresholds and planned trial conditions.

### Provenance and hashes (from project README)

- **`yolov8n.onnx`** — YOLOv8n trained on COCO, pre-exported ONNX from <https://huggingface.co/SpotLab/YOLOv8Detection>
  - SHA256: `dd48a79dd7fec8ca25fde4eca742ff7bca23b27e2e903eb23bc1d9f83a459bd2`
  - Notes: this export emits pre-sigmoided scores and normalized boxes; `detect_webcam.py` auto-detects both raw-logit and activated-score / pixel-vs-normalized layouts.
- **`monkey_yolov8n.pt`** — downloaded from <https://huggingface.co/priencelucifer/MONKEY_DETECTION_YOLOV8>
  - SHA256: `162595c9706b289b4978fbc17c5bdad4d0214882c4bf6d02f919689a31a107e0`
  - Exported locally with **Ultralytics 8.4.220 / ONNX opset 17** at 640, 416, and 320 px (`monkey_yolov8n.onnx`, `monkey_yolov8n_416.onnx`, `monkey_yolov8n_320.onnx`). Class names in `.names` files: `Monkey,Human`.
- No PyTorch needed at runtime — only NumPy, OpenCV, and ONNX Runtime.

### COCO 80 classes — Animal Watch target subset

From `yolov8n.onnx.names`:

`person, bicycle, car, motorcycle, airplane, bus, train, truck, boat, traffic light, fire hydrant, stop sign, parking meter, bench, bird, cat, dog, horse, sheep, cow, elephant, bear, zebra, giraffe, backpack, umbrella, handbag, tie, suitcase, frisbee, skis, snowboard, sports ball, kite, baseball bat, baseball glove, skateboard, surfboard, tennis racket, bottle, wine glass, cup, fork, knife, spoon, bowl, banana, apple, sandwich, orange, broccoli, carrot, hot dog, pizza, donut, cake, chair, couch, potted plant, bed, dining table, toilet, tv, laptop, mouse, remote, keyboard, cell phone, microwave, oven, toaster, sink, refrigerator, book, clock, vase, scissors, teddy bear, hair drier, toothbrush`

Animal profile alerts on: `dog, cat, bird, cow, elephant, sheep, horse, bear, zebra, giraffe`; `person` is shown ignored. All other classes are discarded.

## 2. CPU inference benchmarks (laptop)

Environment: laptop CPU, standard laptop RAM, no dGPU, ONNX Runtime 1.32.0 CPU. Measurements vary with CPU contention, thread count, and whether ORT spin-waiting is enabled.

### Single-image / `infer` benchmarks (earlier run, idle CPU, 4 threads)

Test image `test_monkey1.jpg`:

| Model | Input | Detected | Mean latency | Median | Notes |
|---|---|---|---|---|---|
| `monkey_yolov8n_320.onnx` | 320 | `Monkey 94.5%` | 16.4 ms | 16.0 ms | fastest |
| `monkey_yolov8n_416.onnx` | 416 | `Monkey 93.8%` | 22.1 ms | 22.0 ms | recommended |
| `monkey_yolov8n.onnx` | 640 | `Monkey 92.0%` | 75.1 ms | 68.4 ms | slower |
| `yolov8n.onnx` | 640 | none | 96.6 ms | 88.8 ms | COCO on monkey photo detects nothing |

### Thread-count benchmarks (`detect_webcam.infer` directly, 12–15 runs each)

| Model | Threads | Spin setting | Mean | Median |
|---|---|---|---|---|
| monkey 416 | 2 | default (on) | 29.3 ms | 29.8 ms |
| monkey 416 | 3 | default | 25.9 ms | 25.8 ms |
| monkey 416 | 4 | default | 22.8 ms | 23.4 ms |
| monkey 416 | 2 | spinning off | 37.8 ms | 37.9 ms |
| monkey 416 | 3 | spinning off | 34.4 ms | 31.6 ms |
| monkey 416 | 4 | spinning off | 34.4 ms | 34.1 ms |
| COCO 640 | 2 | default | 82.9 ms | 82.7 ms |
| COCO 640 | 3 | default | 69.4 ms | 69.5 ms |
| COCO 640 | 4 | default | 62.7 ms | 61.5 ms |

`Detector` class (3 threads, spinning off, as used by app) measured ~27.2 ms mean/median for 416 monkey model on `test_monkey1.jpg` in an idle offline run. Live app processing latency during tests was typically 25–50 ms with occasional ~100–200 ms jitter when the system is busy; CPU/backend scheduling affects exact numbers.

**Earlier README benchmark:** ~56 ms/frame for COCO YOLOv8n on idle laptop CPU (~18 FPS ceiling); abstract quoted this as preliminary estimate for a shared YOLOv8n architecture.

### Why spinning is disabled

ORT worker threads spin-wait at 100% CPU between inferences by default when intra-op threads > 1. Even when only running at ~15–20 fps, that burned every CPU core and starved the camera pipeline, causing video lag. With `session.intra_op.allow_spinning=0` and `session.inter_op.allow_spinning=0`, between-frame worker CPU usage drops near zero. This costs ~5–10 ms per inference when measured in isolation but massively improves end-to-end latency and system responsiveness. See `04_latency_reduction.md`.

## 3. Earlier phone-side inference benchmarks (reference only, reverse architecture)

Before the final architecture, `adb_phone_detect.py` + `mobile/phone_infer.cpp` pushed frames from laptop webcam to the phone for inference over ADB. This is **not** used by `wildlife_alert.py`, but the numbers may be useful for comparing architectures or answering questions.

| Phone | Model | Phone inference | End-to-end over ADB |
|---|---|---|---|
| Android phone B | 640 px CPU | ~117–147 ms | ~4–5 FPS |
| Android phone B | 416 px CPU | ~28 ms | **~11–13 FPS** |
| Android phone B | 320 px CPU | ~19 ms | **~9–12 FPS** |
| Android phone B | 640 px NNAPI | ~543 ms | ~1.6 FPS |
| Android phone A | 640 px CPU | ~282 ms | ~2.5–3 FPS |
| Android phone A | 416 px CPU | ~128 ms | ~5 FPS |
| Android phone A | 320 px CPU | ~94 ms | ~4.7 FPS |

Findings: smaller models are limited mostly by ADB transfer overhead; NNAPI slower than CPU on both phones for these FP32 models; `--provider cpu` default. Verified on both phones: `Monkey 92%` (640 px), `94%` (416 px), `95%` (320 px) on test photo.

Phone-side setup files pushed to `/data/local/tmp/ort/`: `phone_infer`, `libonnxruntime.so` (ORT Android 1.32.0), `libc++_shared.so`, three monkey models; build command uses `/opt/android-ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang++ ... phone_infer.cpp -Llib -lonnxruntime -o phone_infer -Wl,-rpath,/data/local/tmp/ort`.

## 4. Still-image verification results

| Test image | Profile/model | Settings | Result |
|---|---|---|---|
| `test_monkey1.jpg` | Monkey Watch, 416 (`monkey_yolov8n_416.onnx`) | conf 0.40, iou 0.45 | `Monkey 93.8%` (reported as 94%); alert on frame 3; snapshot/CSV written |
| `test_monkey1.jpg` | Monkey Watch, 640 (`monkey_yolov8n.onnx`) | earlier test | `Monkey 92%` |
| `test_monkey2.jpg` | Monkey Watch, 416 | conf 0.40 | `Monkey 62%` (0.62) |
| `test_monkey2.jpg` | Monkey Watch, 640 | earlier test | `Monkey 69%` |
| `test_monkey1.jpg` | Monkey Watch, 320 | benchmark | `Monkey 94.5%` |
| `test_monkey2.jpg` | Animal Watch (COCO 640) | conf 0.40 | `bear 59%` (COCO misclassification of monkey photo; used to exercise secondary profile end-to-end: alert fired, CSV + snapshot written) |
| `test_monkey1.jpg` | Animal Watch (COCO 640) | conf 0.40 | no detections |
| `human-only test photo` | Animal Watch (COCO 640) | conf 0.40 | `person 90%` and `person 38%`, both ignored; 0 alerts; empty CSV (header only) |
| `human-only test photo` | Monkey Watch (custom 416) | conf 0.25 exploratory | false positive `Monkey 65%` — caveat: small model out-of-domain misclassification |
| `test_monkey1.jpg` | Combined (Monkey 416 + COCO 640) | conf 0.40, 16 frames headless | `Monkey 94%`, alert on frame 3, profile column `combined`, snapshot `..._combined_Monkey.jpg`; ~9.4 FPS avg (~95–105 ms/frame) |
| `test_monkey2.jpg` | Combined (Monkey 416 + COCO 640) | conf 0.40, 16 frames headless | `Monkey 62%` **and** `bear 59%` in same frame; banner lists both; snapshot `..._combined_Monkey+bear.jpg`; 2 CSV rows, one per species; ~9.5 FPS avg |
| `human-only test photo` | Combined (Monkey 416 + COCO 640) | conf 0.40, 6 frames headless | `person` ignored by COCO, but custom monkey model still false-positives `Monkey 65%` (same caveat as Monkey Watch) |

Experiment preset smoke runs (25 Dec 2026, headless `--source image --max-frames 4 --no-display --no-sound`, separate temp log/snapshot dirs, each with `--trial-condition smoke_<key>`):

| Preset | Image | Result (conf 0.40, 3-of-5) | Logging check |
|---|---|---|---|
| `exp_monkey_416` | `test_monkey1.jpg` | `Monkey 93.8%`, alert on frame 3 | CSV profile `exp_monkey_416`; snapshot `..._exp_monkey_416_Monkey.jpg`; all 4 frames + all events carry `experiment` and `trial_condition` |
| `exp_monkey_640` | `test_monkey1.jpg` | `Monkey 92.0%`, alert on frame 3 | same, `..._exp_monkey_640_Monkey.jpg` |
| `exp_monkey_320` | `test_monkey1.jpg` | `Monkey 94.5%`, alert on frame 3 | same, `..._exp_monkey_320_Monkey.jpg` |
| `exp_animals_640` | `test_monkey1.jpg` | no detections/alerts (expected: COCO sees nothing in this photo) | header-only CSV; 4 frame/3 event records still logged with preset/trial fields |
| `exp_combined_416_640` | `test_monkey2.jpg` | `Monkey 61.8%` + `bear 59.0%` same frame (frame 3), both species rows/one snapshot | CSV profile `exp_combined_416_640`, snapshot `..._exp_combined_416_640_Monkey+bear.jpg` |
| `exp_combined_640_640` | `test_monkey2.jpg` | `Monkey 69.2%` + `bear 59.0%` same frame (frame 3) | CSV profile `exp_combined_640_640`, snapshot `..._exp_combined_640_640_Monkey+bear.jpg` |

`session_start.experiment_info` recorded the preset's model(s)/input sizes, target and ignored classes, base profile, preset default thresholds and trial condition; `session_start.config` recorded effective CLI values. No preset run touched repository `logs/` or `snapshots/` (all used `/tmp/opencode/exp_*`).

Example still-image smoke test (verified after final changes):

```
$ .venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
    --profile monkey --max-frames 8 --no-display --no-sound
...
Monkey Watch | 33.8 FPS |   29 ms | targets: Monkey 94%

[ALERT] 20:59:25 | Monkey Watch | Monkey 94% | latency 25 ms | snapshot .../20261220_205925_001_monkey_Monkey.jpg

Summary: 8 frames in 0.3s (30.4 FPS avg) | 1 alert event(s) | log: .../logs/alerts.csv
```

CSV row:

```
timestamp,event_id,profile,species,confidence,latency_ms,frame_index,snapshot
2026-12-20T20:59:25+05:45,20261220_205925_001,monkey,Monkey,0.938,25.0,3,/tmp/wildlife_final_img/snapshots/20261220_205925_001_monkey_Monkey.jpg
```

Animal profile test on `test_monkey2.jpg`:

```
Animal Watch | 10.0 FPS |  100 ms | targets: bear 59%
[ALERT] 20:34:04 | Animal Watch | bear 59% | latency 85 ms | snapshot .../20261220_203404_001_animals_bear.jpg
```

Combined profile test on `test_monkey2.jpg` (25 Dec 2026):

```
Loading Monkey + Animals: monkey_yolov8n_416.onnx at 416px ...
Loading Monkey + Animals: yolov8n.onnx at 640px ...
Profile: Monkey + Animals | conf=0.4 | confirm 3/5 | cooldown=10.0s | ...
Monkey + Animals | 10.2 FPS |   98 ms | targets: Monkey 62%, bear 59%

[ALERT] 01:23:26 | Monkey + Animals | Monkey 62%, bear 59% | latency 103 ms | snapshot .../20261225_012326_001_combined_Monkey+bear.jpg

Summary: 16 frames in 1.7s (9.5 FPS avg) | 2 alert event(s) | log: .../logs/alerts.csv
```

GUI field-control check under Xvfb (25 Dec 2026, 1.0 and 1.5 display scales): on `test_monkey2.jpg`, simulated taps switched Monkey Watch → Animal Watch → Monkey + Animals → Snapshot (manual snapshot written) → Monkey Watch, and keyboard `B` switched to Combined. Each profile alerted correctly (`Monkey 62%`; `bear 59%`; Combined `Monkey 62%, bear 59%` with two CSV rows and `_combined_Monkey+bear.jpg`). The windowed run averaged ~12–16 FPS overall across profile switches; measured frame processing latency was ~25–35 ms (Monkey), ~69 ms (Animal), and ~95–160 ms (Combined).

Phone dashboard check (25 Dec 2026): ran the real app headless on `test_monkey2.jpg` with `--profile combined --dashboard --dashboard-host 127.0.0.1 --dashboard-port 8765`. `/api/status` returned `status=running`, `profile=combined`, `fps≈9.3`, latency ~95–113 ms, `targets={'Monkey': 0.618, 'bear': 0.590}`, `banner` both species, `alerts_total=2` and a recent alert with `snapshot_url=/api/snapshot/..._combined_Monkey%2Bbear.jpg`; `/` (11.8 KB inline HTML), `/api/latest.jpg` (57 KB JPEG) and `/api/stream.mjpg` (`multipart/x-mixed-replace` first frame) all returned 200. `POST /api/snapshot` produced `manual_20261225_082805_885_combined.jpg`; `POST /api/profile` switched Combined → Monkey (targets became `Monkey` only) → Combined (both targets and a new 2-species alert, CSV rows `_combined_`), while `application/x-www-form-urlencoded` POSTs and unknown profiles were rejected with 400. The page was rendered in headless Chromium at a 390×844 phone viewport; the screenshot showed the LIVE pill, `Monkey + Animals • image • 2 alerts`, annotated preview with `ALERT: MONKEY 62%, BEAR 59%`, active amber **Monkey + Animals** button, **Take Snapshot**, and last alert snapshot link. The separate threaded integration test runs the same flow through the real `main()` loop with a fake camera source, switches to Combined and takes a manual snapshot via HTTP. No physical phone/adb-reverse tunnel was available for this check (`adb devices` empty), so test the printed LAN/ADB-reverse URL once on the venue phone.

Complete append-only logging check (25 Dec 2026): headless dashboard run on `test_monkey2.jpg` with `--profile combined --dashboard` processed 150 frames while switching Combined → Animals → Combined and taking a manual snapshot via HTTP. It wrote 150 records to `logs/frames.jsonl` (every detection with pixel box and ignored flag, per-frame FPS/latency/targets/ignored/banner/alert/manual-snapshot links), 8 events to `logs/events.jsonl` (`session_start`, alerts, manual snapshot, two dashboard profile switches, `session_end`) and appended 5 species rows to `alerts.csv`; repository `logs/` and `snapshots/` hashes before/after were identical and average throughput stayed ~9.4 FPS. Unit tests additionally verify existing logs with CRLF/no trailing newline are preserved, snapshot collisions get `_2`/`_3` suffixes, and two consecutive real `main()` runs append without duplicating headers or overwriting snapshots.

## 5. Unit tests

Command:

```bash
cd runtime
.venv/bin/python -m unittest -v test_wildlife_alert.py
```

Current result: **46 tests, 45 OK** (~9.0 s; 25 Dec 2026).

| Test class / test | What it verifies |
|---|---|
| `ConfirmationTrackerTests.test_requires_three_of_last_five` | Hits on frames 1,2,4 (miss 3) triggers on frame 4; no retrigger while confirmed |
| `test_human_or_empty_never_triggers` | Passing `{"Human": 0.99}` / empty/`Empty` for 10 frames produces no triggers and `confirmed == set()` |
| `test_cooldown_blocks_quick_reentry_and_rearms_after_cooldown` | Alert triggers once; target leaves clears confirmed; re-entry within 10 s cooldown does not alert; re-entry after cooldown alerts again |
| `EventLoggerTests.test_csv_and_snapshot` | Snapshot JPEG exists and is readable; CSV has 1 row with correct species/profile/event_id/snapshot path |
| `EventLoggerTests.test_existing_logs_are_preserved_and_appended` | Pre-existing CSV/JSONL bytes and rows stay intact across two logger sessions; missing final newline is added before appending; headers are never duplicated; new session/event IDs differ |
| `EventLoggerTests.test_frame_and_event_logging_async_records_every_detection` | 50 frames queued to the background writer flush completely; each JSONL frame has session/profile/FPS/latency/maps/confirmed/banner/dropped counts and every detection including ignored `Human` with confidence and pixel box; session event JSON round-trips config |
| `EventLoggerTests.test_snapshot_names_never_overwrite_existing_files` | Colliding alert event IDs and same-millisecond manual snapshot names get `_2`/`_3` suffix via `O_EXCL`; pre-existing bytes survive and new JPEGs remain readable |
| `EventLoggerTests.test_main_saves_every_frame_and_appends_across_runs` | Two real headless `main()` runs write 5 frame records each with all detection/telemetry keys, session start/end, alerts linked to frames/snapshots, unique alert IDs; second run preserves first CSV bytes, never duplicates header, keeps first snapshots and adds 5 more frames |
| `ModelAndProfileTests.test_profiles_keep_humans_out_of_alerts` | `Monkey` target/Human ignored in monkey profile; `person` ignored and not target in animal profile; selected animal classes present |
| `ModelAndProfileTests.test_preliminary_monkey_image_detection` | `Detector` on `test_monkey1.jpg` at 416 finds `Monkey` with conf > 0.8 |
| `ModelAndProfileTests.test_combined_profile_includes_monkey_and_animals_ignores_humans` | Combined target set is `Monkey` + all 10 animal classes; `Human`/`person` are ignored only; extra model spec is COCO 640 |
| `ModelAndProfileTests.test_combined_detector_merges_monkey_and_animal_models` | Real `CombinedDetector` on `test_monkey2.jpg` returns both `Monkey` and `bear` targets from the two models; ignored sets excluded |
| `ModelAndProfileTests.test_main_combined_profile_alerts` | Headless `main --profile combined` loads both models, alerts, writes `profile=combined` CSV row and `_combined_` snapshot |
| `ExperimentProfileTests.test_live_profiles_unchanged_and_presets_configured` | `PROFILES` stays exactly `monkey`/`animals`/`combined`; all six experiment keys, base profiles, model/input mappings, target/ignored class sets, threshold defaults and existing model files are correct (no Human/person in any target set) |
| `ExperimentProfileTests.test_experiment_metadata_and_listing` | `experiment_metadata` is JSON-safe with combined models/classes/preset/trial field; `format_experiment_list` includes every key/model/threshold; `dashboard_profile_info` accepts a single-preset runtime map |
| `ExperimentProfileTests.test_experiment_list_and_cli_validation` | `--list-experiments` exits 0 and lists presets; `--profile` + `--experiment` and `--trial-condition` without `--experiment` exit 2 before creating logs |
| `ExperimentProfileTests.test_main_experiment_logs_preset_trial_and_alerts` | Real headless `main --experiment exp_monkey_416 --trial-condition ...`: CSV `profile=exp_monkey_416`, preset-named snapshot, 5 frames + all events carry experiment/trial metadata, `session_start.experiment_info` matches preset, alert event links CSV event_id, session_end totals |
| `ExperimentProfileTests.test_main_experiment_allows_explicit_threshold_and_model_overrides` | Real `main --experiment exp_monkey_640` with `--model` 320 model, `--imgsz 320`, `--conf 0.8 --hits 1 --window 1 --cooldown 0`: loads override model, alerts on frame 1 under preset key, `config` records effective overrides while `experiment_info` keeps preset defaults |
| `ExperimentProfileTests.test_main_experiment_dashboard_is_locked_to_preset` | Threaded real `main --experiment exp_monkey_416 --dashboard`: status exposes only the active preset profile, POST live profile returns 400, selecting preset logs `profile_select` (`changed=false`), no `profile_switch` occurs, dashboard Snapshot still writes manual preset JPEG, CSV/frames/events all carry preset + trial fields |
| `FieldControlTests.test_touch_layout_hit_test_and_cycle` | Buttons fit frame, are ≥40 px tall, non-overlapping; hit test maps centers; 2- and 3-profile cycling wraps (`monkey→animals→combined→monkey`); 3 buttons still >120 px wide |
| `FieldControlTests.test_parse_volume_key_lines` | `KEY_VOLUMEUP`/`DOWN` fresh presses map to next/prev; releases/repeats/SYN ignored |
| `FieldControlTests.test_phone_key_listener_reads_events_via_adb` | Real `PhoneKeyListener` subprocess reads fake ADB `getevent -l` output into queue and closes cleanly |
| `FieldControlTests.test_main_switches_profile_from_phone_volume_action` | Headless `main()` consumes a simulated phone key action and switches profile |
| `FieldControlTests.test_parse_default_gateway` | `ip -4 route show default` parsing prefers wireless/default route and rejects routes without `via` |
| `FieldControlTests.test_connect_hotspot_with_fake_adb` | Fake ADB: not-connected → `connect <gateway>:5555` → state `device`; second call detects already connected |
| `FieldControlTests.test_connect_hotspot_failure_has_actionable_error` | Failure message names the serial, `adb tcpip 5555`, and `--serial IP:5555` |
| `FieldControlTests.test_main_hotspot_sets_serial_for_camera_and_phone_keys` | `main --hotspot` passes resolved serial to both `open_source` (`PhoneCamera`) and `PhoneKeyListener` |
| `FieldControlTests.test_main_hotspot_failure_is_logged_and_closes_session` | Failed `connect_hotspot` returns 1 and logs `session_start` → `error` (stage `hotspot`) → `session_end` (exit_code 1, 0 frames) to `events.jsonl` |
| `DashboardStateTests.test_state_tracks_frame_snapshot_and_multi_species_alert` | Profile metadata order/target counts; frame update + JPEG/condition wake; multi-species combined alert keeps absolute total (no double-count), snapshot URL encodes `+`, manual snapshot overrides last snapshot, recent deque bounded |
| `DashboardStateTests.test_encode_dashboard_jpeg_downscales` | Dashboard preview encoder downscales 640×480 to 320×240 JPEG |
| `DashboardServerTests.test_html_status_latest_frame_and_json_controls` | Live HTTP server (port 0): inline page has controls/no external assets; `/api/status` JSON; latest JPEG 503 → 200; JSON profile/snapshot queue valid actions; unknown profile, form/text POST, invalid JSON and unknown path rejected |
| `DashboardServerTests.test_snapshot_serving_and_path_traversal_blocked` | Serves existing JPEG from snapshot dir; rejects `.txt`, missing files and `%2F`/`%5C`/`..` traversal |
| `DashboardServerTests.test_mjpeg_stream_sends_current_frame` | `/api/stream.mjpg` returns multipart MJPEG boundary/headers and current JPEG bytes |
| `DashboardServerTests.test_parse_global_ipv4_addresses_and_dashboard_urls` | Prioritizes wlan → eth → usb, skips loopback/link-local/docker/tailscale/duplicates; `dashboard_urls` fallback and explicit host |
| `DashboardServerTests.test_setup_and_remove_adb_reverse_with_fake_adb` | Fake ADB records `-s <serial> reverse tcp:8080 tcp:8080` and `reverse --remove tcp:8080`; missing/failing adb returns False |
| `DashboardIntegrationTests.test_main_dashboard_serves_status_and_reacts_to_controls` | Threaded real `main --dashboard` with fake camera source: page served; Monkey alert appears with snapshot; HTTP profile switch → Combined alert with Monkey+bear + snapshot; HTTP snapshot writes manual combined JPEG; clean shutdown/CSV; server cleanup; `events.jsonl` records dashboard-sourced profile switch + manual snapshot and `frames.jsonl` links alerts/manual snapshots |
| `DashboardIntegrationTests.test_main_dashboard_phone_source_sets_and_removes_adb_reverse` | Phone source calls `setup_adb_reverse(None, port)`, prints localhost phone URL and removes reverse on exit |
| `DashboardIntegrationTests.test_main_dashboard_bind_failure_returns_error` | Dashboard bind `OSError` returns 1 with `Could not start dashboard` before camera use |
| `DashboardIntegrationTests.test_dashboard_port_validation` | `--dashboard-port 70000` rejected with `SystemExit` message |
| `LauncherTests.test_launcher_choices_commands_and_page` | Live mode cards cover all three app profiles plus hotspot/webcam/image; experiment choices' id/label/description/condition match `EXPERIMENT_PROFILES`; command builder emits correct profile/experiment/threshold flags; invalid payloads rejected; dashboard-line URL labels parsed; page/options API has no external scripts/assets |
| `LauncherTests.test_invalid_requests_rejected` | Unknown live/experiment ids, form/text POSTs and malformed JSON rejected (`400`); unknown GET path `404`; favicon `204`; nothing starts |
| `LauncherTests.test_live_start_urls_busy_guard_and_sigint_stop` | Stub app started with exact expected args; status captures Laptop + Phone/LAN dashboard URLs and output; second start while running returns `409`; stop sends SIGINT, stub exits 0, last run metadata kept for display |
| `LauncherTests.test_experiment_payload_uses_trial_condition_and_flags` | Experiment start passes `--experiment`, trimmed `--trial-condition`, `--no-display`, `--no-sound`; no dashboard flags when disabled |
| `LauncherTests.test_quit_endpoint_stops_running_app_and_server` | `POST /api/quit` stops running stub app cleanly (exit 0) and shuts down launcher server thread |
| `LauncherTests.test_second_launch_reuses_existing_launcher` | Calling `launcher.main` on a port already served by a launcher returns 0, prints the existing URL and reuses it instead of erroring |
| `LauncherTests.test_real_app_launch_with_temp_logs` | Launcher starts real `wildlife_alert.py --source image ... --max-frames 8` with `--dashboard --dashboard-port 0`; captures a real localhost dashboard URL, exits 0, writes `Summary: 8 frames`, `frames.jsonl`, `events.jsonl` and snapshot dir only under temp paths |

Note: tests use temporary directories and do not touch repo `logs/` or `snapshots/`.

## 6. Live phone tests and evidence

### 20 Dec 2026 early live run (before latency fix, evidence in repo)

Phone aimed at laptop screen displaying a monkey image. The run was started ~20:35 and left running; `logs/alerts.csv` has 9 alert rows:

| Event | Time | Species/conf | Frame index | Snapshot count |
|---|---|---|---|---|
| 001 | 20:35:39 | Monkey 49.2% | 169 | snapshot exists |
| 002 | 20:36:58 | Monkey 42.6% | 1768 | snapshot exists |
| 003 | 20:37:38 | Monkey 44.6% | 2504 | snapshot exists |
| 004 | 20:38:09 | Monkey 56.0% | 3080 | snapshot exists |
| 005 | 20:38:40 | Monkey 62.7% | 3656 | snapshot exists |
| 006 | 20:39:02 | Monkey 69.3% | 4057 | snapshot exists |
| 007 | 20:39:13 | Monkey 61.9% | 4258 | snapshot exists |
| 008 | 20:39:25 | Monkey 62.9% | 4474 | snapshot exists |
| 009 | 20:40:56 | Monkey 61.7% | 6641 | snapshot exists |

Snapshots are at `runtime/snapshots/20261220_*.jpg` (9 files). This demonstrated live phone-to-laptop detection and alerting end-to-end, and also provided evidence of the latency bug (process burning ~4 cores, ffmpeg “More than 1000 frames duplicated”, frames running far ahead of real time). See `04_latency_reduction.md` for the postmortem.

### Post-fix live verification (20–21 Dec 2026)

- **Clock latency test, camera-only:** phone camera pointed at laptop screen showing live millisecond clock; saved frames compared with host timestamp:
  - host `20:48:09.307` vs clock `20:48:08.863` → ~0.44 s
  - host `20:48:12.476` vs clock `20:48:11.947` → ~0.53 s
  - host `20:48:15.269` vs clock `20:48:14.593` → ~0.68 s
- **Clock latency test, camera + 416 monkey inference on every frame (fixed build):**
  - host `20:57:25.865` vs clock `20:57:25.33` → ~0.53 s
  - host `20:57:28.886` vs clock `20:57:28.43` → ~0.45 s
  - host `20:57:31.867` vs clock `20:57:31.43` → ~0.44 s
  - processed **137 frames / 9.03 s = 15.2 FPS**; dropped 29 frames during the initial camera warm-up burst only; zero steady drops.
- **Full app window test (post-fix):** live phone camera with OpenCV UI, detected `Monkey 76%` with **latency 30 ms**, saved annotated alert snapshot; process average CPU ~92% of one core (RSS ~181 MB) with ORT workers ~0.8% each between frames; clean shutdown via SIGTERM handler.
- **Headless 60-frame live test (post-fix):** real-time processing with occasional ~30–56 ms frames and startup burst drop count; console FPS ~21–22 during active loop.

### Audio beep test

`BeepPlayer(enabled=True)` selected `paplay` (`/usr/bin/paplay`), generated `/tmp/wildlife_alert_beep.wav`, spawned `paplay`, process exited 0. No audio library dependency.

## 7. Verified environment checks

- `adb devices` shows `adb-<serial>._adb-tls-connect._tcp device` (Android phone A).
- `adb shell dumpsys media.camera` confirmed camera device 0 closed after app cleanup; no stuck camera clients left.
- Phone test required waking/unlocking screen; app sends `KEYCODE_WAKEUP`, force-stops camera apps first, and worked with camera 0.
- `scrcpy --list-cameras` IDs: 0 back 4624×3468, 1 front 2304×1728, 2 back 1600×1200, 3 back.
- `ffprobe` on test scrcpy recordings: codec h264, 640×480, avg_frame_rate 15/1 in early run (some later streams measured ~15–18 FPS variable).
- OpenCV window tested with `QT_QPA_PLATFORM=xcb DISPLAY=:0`; display mode exited 0 with `--max-frames`.
- `paplay`, `pw-play`, `ffplay`, `xdotool` available; no `v4l2loopback`; no passwordless `sudo`.

## 8. Limitations and caveats (state clearly in presentation)

1. **No real-monkey live field test yet:** live tests used the phone aimed at a laptop screen showing a monkey image/plush-like presentation; controlled tabletop-farm trials with printed photographs and real distances/lighting remain to be run.
2. **Small custom model:** custom monkey YOLOv8n is trained on a small dataset; out-of-domain false positives observed (`human-only test photo` person scored `Monkey 65%` at low conf). Raise `--conf` to 0.5 for demos/deployment; report failure modes.
3. **COCO is not a wildlife detector:** Animal Watch supports 10 selected common animals only; cannot detect monkeys, wild boars, leopards, deer, rhinos; monkey photo misclassified as `bear 59%` by COCO. Good for demonstrating reconfigurable profile/class filtering, not species-accurate wildlife coverage.
4. **Latency is bounded and ~0.4–0.6 s, not zero:** phone camera/encoder pipeline itself contributes most latency; startup camera warm-up ~5–7 s with initial buffered burst discarded. Not suitable for safety-critical real-time control requiring <100 ms.
5. **ADB transport dependency:** development was tested over wireless ADB; final demo uses a USB ADB cable to avoid Wi-Fi/phone-sleep dropouts and jitter. Wireless remains a backup (`adb pair` / `adb connect <ip>:<port>`). Keep the phone awake/unlocked; on USB, accept the RSA authorization prompt and use `--serial` if multiple devices are attached.
6. **Performance is laptop/phone specific:** Intel laptop CPU 4-core CPU; COCO 640 runs around ~10–15 fps capacity (latest-frame dropping keeps latency bounded when slower than 15 fps source).
7. **No ultra-low-light/night evaluation yet;** expected accuracy drops in dim light/longer distance (planned trials will quantify).
8. **Audio beep uses external player** (`paplay`/`pw-play`/`aplay`); falls back to terminal bell if none present.
9. **Legacy scripts/models** (`adb_phone_detect.py`, `mobile/`, ESP32 notes) are reference only; report should distinguish final architecture from earlier explored architecture.

## 9. Reproducibility checklist

```bash
cd runtime

# 1. Unit tests
.venv/bin/python -m unittest -v test_wildlife_alert.py

# 2. Still image test (no phone, no display, no sound)
rm -rf /tmp/wildlife_check
.venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
  --profile monkey --max-frames 8 --no-display --no-sound \
  --log-dir /tmp/wildlife_check/logs --snapshot-dir /tmp/wildlife_check/snapshots
cat /tmp/wildlife_check/logs/alerts.csv

# 3. Human suppression test
rm -rf /tmp/wildlife_human
.venv/bin/python wildlife_alert.py --source image --image /path/to/human_test.jpg \
  --profile animals --max-frames 8 --no-display --no-sound \
  --log-dir /tmp/wildlife_human/logs --snapshot-dir /tmp/wildlife_human/snapshots
cat /tmp/wildlife_human/logs/alerts.csv   # header only, 0 alerts

# 4. Experiment presets: list, then one locked trial preset smoke run
.venv/bin/python wildlife_alert.py --list-experiments
rm -rf /tmp/wildlife_exp
.venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
  --experiment exp_monkey_416 --trial-condition smoke_positive \
  --max-frames 8 --no-display --no-sound \
  --log-dir /tmp/wildlife_exp/logs --snapshot-dir /tmp/wildlife_exp/snapshots
cat /tmp/wildlife_exp/logs/alerts.csv
head -1 /tmp/wildlife_exp/logs/frames.jsonl   # includes experiment + trial_condition
head -1 /tmp/wildlife_exp/logs/events.jsonl   # session_start has experiment_info

# 5. Live phone camera (phone connected/awake, one camera process at a time)
.venv/bin/python wildlife_alert.py
```
