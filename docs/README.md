# Project Documentation — Wildlife Intrusion Detection and Alert System

Documentation for the YSS-2026 project **Wildlife Intrusion Detection and Alert System: Smartphone-as-Camera and Laptop-Based YOLOv8 Inference for Low-Cost Early Warning of Monkeys and Selected Animals in Nepal**.

These docs record what was built, tested, measured, learned, and still needs to be done for the Young Scientists Summit (YSS-2026). Everything is written from the state of the project as of **25 December 2026**.

## Document map

| File | What it contains |
|---|---|
| [`01_project_and_yss_context.md`](01_project_and_yss_context.md) | Title, team, school, mentor, event dates, abstract contents/assets, motivation and references, contributions, abstract vs. implemented differences, planned vs. completed work |
| [`02_system_implementation.md`](02_system_implementation.md) | Final system architecture, hardware and software environment, phone details, ADB camera pipeline, all source files, profiles, alert logic, output formats, UI, CLI options, run commands, phone dashboard (`--dashboard`), troubleshooting |
| [`03_models_benchmarks_tests.md`](03_models_benchmarks_tests.md) | Model provenance and hashes, experiment-preset model mapping, CPU inference benchmarks, earlier phone-side benchmarks, image test results, unit tests, live tests, beep test, caveats and limitations |
| [`04_latency_reduction.md`](04_latency_reduction.md) | **Separate detailed report** on the 2–3 minute latency bug, root-cause analysis, experiments, rejected fixes, code changes, verification with a live clock, and final measured latency |
| [`05_demo_and_ppt_checklist.md`](05_demo_and_ppt_checklist.md) | Demo checklist, exact commands, hotkeys, troubleshooting, suggested PPT/report content, remaining work before the summit |

## Quick project snapshot

- **Primary target:** monkeys (custom YOLOv8n model, classes `Monkey` and `Human`).
- **Secondary profile:** COCO YOLOv8n restricted to 10 animal classes; `person` is always ignored.
- **Combined profile (`combined`):** runs both models on every frame; alerts on `Monkey` or the 10 selected animals, while `Human`/`person` stay ignored and never alert.
- **Human rule:** human/person detections never trigger alerts.
- **Alert logic:** target must appear in at least **3 of the last 5 processed frames**; per-species cooldown default **10 s**.
- **Alert outputs:** red on-screen banner, bounding box, beep, CSV log row, annotated JPEG snapshot, plus every-frame `frames.jsonl` detection/telemetry log and `events.jsonl` lifecycle/control log (append-only, background writer).
- **Camera:** Android phone A (Android 16) over ADB (USB, wireless debugging, or the phone's own Wi-Fi hotspot with `--hotspot`) using `scrcpy --video-source=camera` → `ffmpeg` → Python; no app installed on the phone.
- **Inference location:** entirely on the laptop CPU (Intel laptop CPU, standard laptop RAM, no discrete GPU). No cloud.
- **Main program:** [`../wildlife_alert.py`](../wildlife_alert.py)
- **Phone camera module:** [`../phone_camera.py`](../phone_camera.py)
- **Hotspot ADB helper:** [`../wireless_adb.py`](../wireless_adb.py) (`--hotspot` auto-connect)
- **Phone dashboard module:** [`../dashboard.py`](../dashboard.py) (`--dashboard`; live preview, profile switch, Snapshot, recent alerts)
- **Browser launcher:** [`../launcher.py`](../launcher.py) + [`../launcher.html`](../launcher.html) + [`../start_launcher.sh`](../start_launcher.sh) — local one-page UI to start/stop live modes and experiment presets without typing CLI flags (`http://127.0.0.1:8090/`; desktop entry installed as `wildlife-alert-launcher.desktop`)
- **Experiment presets:** separate from the live profiles, six locked trial presets (`--experiment exp_monkey_416`, `exp_monkey_640`, `exp_monkey_320`, `exp_animals_640`, `exp_combined_416_640`, `exp_combined_640_640`; list with `--list-experiments`) with free-form `--trial-condition` metadata; experiment/trial fields are written to JSONL and preset keys to CSV/snapshots. Live `monkey`/`animals`/`combined` profiles and controls are unchanged.
- **Tests:** [`../test_wildlife_alert.py`](../test_wildlife_alert.py) — 46/46 passing.
- **One-click start (recommended for demos):**

```bash
cd runtime
./start_launcher.sh
```

- **Main run command (alternative to the launcher):**

```bash
cd runtime
.venv/bin/python wildlife_alert.py
```

- **Wireless hotspot run command** (after one-time `adb tcpip 5555`; join laptop to phone hotspot):

```bash
cd runtime
.venv/bin/python wildlife_alert.py --hotspot
```

- **Experiment trial presets** (separate locked runs; list all with `--list-experiments`):

```bash
cd runtime
.venv/bin/python wildlife_alert.py --experiment exp_monkey_416 --trial-condition positive_0.5m_bright_r1
.venv/bin/python wildlife_alert.py --experiment exp_monkey_640 --trial-condition positive_0.5m_bright_r1
.venv/bin/python wildlife_alert.py --experiment exp_animals_640 --trial-condition animal_pilot_dog_r1
```

- **Phone dashboard** (open printed `http://<laptop-ip>:8080` on the phone, or `http://127.0.0.1:8080` via ADB reverse when using the phone camera):

```bash
cd runtime
.venv/bin/python wildlife_alert.py --dashboard
.venv/bin/python wildlife_alert.py --hotspot --dashboard
```

## Headline measured results

| Item | Result |
|---|---|
| Custom monkey model `test_monkey1.jpg` | `Monkey 94%` at 416 px; `Monkey 92%` at 640 px |
| Custom monkey model `test_monkey2.jpg` | `Monkey 62%` at 416 px; `Monkey 69%` at 640 px |
| CPU inference latency | ~21–34 ms/frame for 416 px monkey model (CPU, 3–4 threads; context-dependent) |
| Live phone camera end-to-end latency | **~0.4–0.6 s constant**, measured against a live on-screen millisecond clock |
| Live processed frame rate after latency fix | **~15.2 FPS** with zero steady drops after the startup warm-up burst |
| Process CPU after fix | ~92% of one core (~0.9 core) total; before fix ~470% (all four cores saturated) |
| Human suppression | COCO `person 90%` / `person 38%` shown as ignored; 0 alerts, empty CSV |
| Audio beep | `paplay` played generated WAV, exit code 0 |
| Combined profile smoke test | `test_monkey1.jpg` → `Monkey 94%`; `test_monkey2.jpg` → `Monkey 62%` + `bear 59%` in the same frame (~9–10 FPS headless with both models) |
| Phone dashboard (`--dashboard`) | HTTP/JSON/MJPEG/snapshot smoke run + headless Chromium mobile viewport (390×844): live preview, active profile, `ALERT: MONKEY 62%, BEAR 59%`, Snapshot control and recent alert link; profile switch and manual snapshot verified through the real `main` loop. Physical phone browser/ADB-reverse check pending |
| Browser launcher (`./start_launcher.sh`) | Local-only HTML page at `http://127.0.0.1:8090/`: six live-mode cards, three launch options, six locked experiment presets with optional trial condition, Open dashboard links, Stop app, Quit launcher and last 200 output lines; launching again reopens the existing page. Headless Chromium render + 7 launcher tests (API validation, busy guard, URL capture, SIGINT stop, quit cleanup, existing-launcher reuse, real `main` run into temp logs) |
| Complete append-only logging | 150-frame combined+animals dashboard smoke run: 150 `frames.jsonl` records (every detection/box/ignored flag), 8 `events.jsonl` events (start/alerts/manual snapshot/dashboard switches/end), 5 appended `alerts.csv` rows; existing repo logs/snapshots untouched; ~9.4 FPS avg with async writer. Unit tests cover append-only preservation, snapshot collisions and two-run main logging |
| Experiment presets | `--list-experiments` + headless smoke runs of all six presets OK; each logged preset/trial metadata and ignored Human/person; real-`main` tests cover trial logs, threshold/model overrides and locked dashboard run |
| Unit tests | 46/46 passing |

## Where the deliverables live

- Final extended abstract (Word): `YSS_2026_Extended_Abstract_Wildlife_Intrusion_Detection_and_Alert_System.docx`
- Abstract template: `Extended Abstract format_11th_YSS_2026.docx`
- Abstract figure 1 (architecture): `figures/fig1_architecture.png`
- Abstract figure 2 (preliminary detection): `figures/fig2_preliminary_detection.png`
- Earlier project report/doc: `runtime/Wildlife_Intrusion_Detection_and_Alert_System.docx` and `.pdf`
- Live test evidence from the 20 Dec 2026 phone run (generated before the latency fix): `runtime/logs/alerts.csv` and `runtime/snapshots/`

> **Note on the existing `logs/` and `snapshots/`:** these came from an earlier live phone run in which the phone was aimed at a laptop screen displaying a monkey image. The system detected `Monkey` repeatedly and wrote 9 snapshots, but that run was made before the latency fix and was left running for several minutes. Generate fresh evidence for the final demo so the CSV/snapshots correspond to the current low-latency build.
