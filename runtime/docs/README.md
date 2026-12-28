# Project Documentation — Wildlife Intrusion Detection and Alert System

Documentation for the YSS-2026 project **Wildlife Intrusion Detection and Alert System: Smartphone-as-Camera and Laptop-Based YOLOv8 Inference for Low-Cost Early Warning of Monkeys and Selected Animals in Nepal**.

These docs record what was built, tested, measured, learned, and still needs to be done for the Young Scientists Summit (YSS-2026). Everything is written from the state of the project as of **20 December 2026**, with the Expo Mode addendum added **22 December 2026** (branch `expo-mode`).

## Document map

| File | What it contains |
|---|---|
| [`01_project_and_yss_context.md`](01_project_and_yss_context.md) | Title, team, school, mentor, event dates, abstract contents/assets, motivation and references, contributions, abstract vs. implemented differences, planned vs. completed work |
| [`02_system_implementation.md`](02_system_implementation.md) | Final system architecture, hardware and software environment, phone details, ADB camera pipeline, all source files, profiles, alert logic, output formats, UI, CLI options, run commands, troubleshooting |
| [`03_models_benchmarks_tests.md`](03_models_benchmarks_tests.md) | Model provenance and hashes, CPU inference benchmarks, earlier phone-side benchmarks, image test results, unit tests, live tests, beep test, caveats and limitations |
| [`04_latency_reduction.md`](04_latency_reduction.md) | **Separate detailed report** on the 2–3 minute latency bug, root-cause analysis, experiments, rejected fixes, code changes, verification with a live clock, and final measured latency |
| [`05_demo_and_ppt_checklist.md`](05_demo_and_ppt_checklist.md) | Demo checklist, exact commands, hotkeys, troubleshooting, suggested PPT/report content, remaining work before the summit |
| [`06_expo_mode.md`](06_expo_mode.md) | Expo Mode branch (`expo-mode`): three-animal profile (Monkey/Cow/Elephant), recorded animal sound alerts (no beeps), small local web dashboard (`web_dashboard.py`), run commands, tested results, and expo ideas |
| [`07_judge_qa.md`](07_judge_qa.md) | Judge Q&A rehearsal sheet: 30-second pitch, numbers to memorize, ~100 likely questions with honest short answers, trap questions, and last-minute demo checklist |

## Quick project snapshot

- **Primary target:** monkeys (custom YOLOv8n model, classes `Monkey` and `Human`).
- **Secondary profile:** COCO YOLOv8n restricted to Cow and Elephant only; `person` is always ignored.
- **Human rule:** human/person detections never trigger alerts and their boxes are hidden by default (`--show-ignored` draws them grey).
- **Alert logic:** target must appear in at least **3 of the last 5 processed frames**; per-species cooldown default **10 s**.
- **Alert outputs:** red on-screen banner, bounding box, animal alert sound (recorded clip or TTS fallback; `expo-mode` branch has no beep), CSV log row, annotated JPEG snapshot.
- **Camera:** Android phone A (Android 16) over ADB using `scrcpy --video-source=camera` → `ffmpeg` → Python; no app installed on the phone.
- **Inference location:** entirely on the laptop CPU (Intel laptop CPU, standard laptop RAM, no discrete GPU). No cloud.
- **Main program:** [`../wildlife_alert.py`](../wildlife_alert.py)
- **Phone camera module:** [`../phone_camera.py`](../phone_camera.py)
- **Tests:** [`../test_wildlife_alert.py`](../test_wildlife_alert.py) — 10/10 passing on `expo-mode` (6/6 on `main`).
- **Web dashboard:** [`../web_dashboard.py`](../web_dashboard.py) — stdlib local dashboard (`http://127.0.0.1:8080/`).
- **Main run command:**

```bash
cd runtime
.venv/bin/python wildlife_alert.py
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
| Human suppression | COCO `person 90%` / `person 38%` ignored (boxes hidden by default); 0 alerts, empty CSV |
| Audio (expo-mode) | Recorded `monkey/cow/elephant/dog/horse` clips played via `paplay` (exit 0); no beep |
| Unit tests | 6/6 passing |

## Where the deliverables live

- Final extended abstract (Word): `YSS_2026_Extended_Abstract_Wildlife_Intrusion_Detection_and_Alert_System.docx`
- Abstract template: `Extended Abstract format_11th_YSS_2026.docx`
- Abstract figure 1 (architecture): `figures/fig1_architecture.png`
- Abstract figure 2 (preliminary detection): `figures/fig2_preliminary_detection.png`
- Earlier project report/doc: `runtime/Wildlife_Intrusion_Detection_and_Alert_System.docx` and `.pdf`
- Live test evidence from the 20 Dec 2026 phone run (generated before the latency fix): `runtime/logs/alerts.csv` and `runtime/snapshots/`

> **Note on the existing `logs/` and `snapshots/`:** these came from an earlier live phone run in which the phone was aimed at a laptop screen displaying a monkey image. The system detected `Monkey` repeatedly and wrote 9 snapshots, but that run was made before the latency fix and was left running for several minutes. Generate fresh evidence for the final demo so the CSV/snapshots correspond to the current low-latency build.
