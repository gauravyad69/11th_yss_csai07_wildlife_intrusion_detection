# 01 — Project Overview and YSS-2026 Context

## 1. Project identity

**Final title:**

> **WILDLIFE INTRUSION DETECTION AND ALERT SYSTEM: SMARTPHONE-AS-CAMERA AND LAPTOP-BASED YOLOv8 INFERENCE FOR LOW-COST EARLY WARNING OF MONKEYS AND SELECTED ANIMALS IN NEPAL**

Short name used in code/docs: **Wildlife Intrusion Detection and Alert System**.

The earlier “Phone-Eye” branding was removed everywhere from the abstract; the abstract file was renamed and old Phone-Eye file removed.

### Team and submission details

| Field | Value |
|---|---|
| Students | Gaurav Kumar Yadav and Shishir Poudel |
| School | St. Lawrence SS/College, Chabahil, Kathmandu |
| Email | gauravyad2077@gmail.com |
| Mentor | Numkant Parajuli |
| Event | 11th Young Scientists Summit (YSS-2026) |
| Category | Computer Science and Artificial Intelligence |
| Abstract status | Completed, final file saved; no personal placeholders/highlights remain; header/logo preserved from template |
| Abstract file | `YSS_2026_Extended_Abstract_Wildlife_Intrusion_Detection_and_Alert_System.docx` |
| Abstract template | `Extended Abstract format_11th_YSS_2026.docx` |
| Abstract figures | `figures/fig1_architecture.png`, `figures/fig2_preliminary_detection.png` |

### Event dates noted during planning (as of 20 Dec 2026)

These were the dates tracked while preparing the submission; verify against the official YSS communication before acting on them:

- Abstract deadline: 19 Dec 2026 (passed)
- Acceptance notification: 20 Dec 2026
- Registration: 22 Dec 2026
- PPT PDF submission: 24 Dec 2026
- YSS event: 26–27 Dec 2026

## 2. Problem, motivation and novelty

Human–wildlife conflict is a growing challenge for rural livelihoods in Nepal. From the abstract:

- In community forests in Kaski and Tanahun, rhesus monkeys (*Macaca mulatta*) were the most common crop raiders, accounting for **74% of crop damage**; crop losses averaged **17% of household income** (Baral et al., 2021).
- In Kavrepalanchok, macaque damage to maize and rice cost affected households an average of **US$14.9**, or **4.2% of annual income from those crops** (Koirala et al., 2021).
- Traditional responses (chasing, stones, scarecrows, guarding) are labour-intensive, reactive, and only partially effective.
- Commercial camera traps and cloud surveillance need dedicated hardware, reliable internet, and recurring costs that many smallholder farmers and schools cannot afford.
- Many households/schools already own unused smartphones and ordinary laptops. YOLOv8 can run in real time on consumer CPUs without a discrete GPU.

**Core idea:** a spare Android smartphone acts only as the camera node; the laptop performs all YOLOv8n inference, alert confirmation, and logging locally. No cloud, no dedicated camera hardware, and no phone-side neural network installation are required.

**Novelty / contribution (as stated in the abstract):**

1. Repurposing an idle smartphone as a reconfigurable camera node.
2. Combining switchable detection profiles (Monkey Watch and Animal Watch).
3. Multi-frame confirmation (3 of last 5 frames) to reduce false alarms.
4. Measuring the effects of distance, lighting, and input size on detection and alert latency.
5. Low-cost, offline, privacy-preserving, non-harmful early warning.

## 3. Final abstract contents (extracted structure)

The final `.docx` contains:

1. Title and author block (students, mentor, school, email, YSS-2026, category)
2. **1. INTRODUCTION** — Nepal human–wildlife conflict statistics, limitations of current methods, opportunity of reusing phones/laptops, project outline and novelty
3. **2. MATERIALS AND METHODS**
   - 2.1 Materials Required (phone, laptop, ONNX models, ONNX Runtime + OpenCV + NumPy, streaming app, hotspot/USB, stand, speaker, craft materials for tabletop farm, printed animal/human photos)
   - 2.2 System Architecture and Model Design (phone streams 640×480; two profiles; Human never alerts; only one profile active at a time; models pre-exported, contribution is integration/alert logic/evaluation)
   - 2.3 Working Principle and Alert Logic (letterbox, inference, NMS, profile filtering, confidence threshold, 3-of-5 confirmation, on-screen warning + beep + timestamp/profile/class/confidence/snapshot logging, 10 s cooldown, humans filtered out)
   - 2.4 Experimental Design and Testing (planned tabletop farm trials; 20 positive trials = 2 distances × 2 lighting × 5 repeats; 15 negative trials = 5 empty, 5 human-only, 5 non-target; secondary pilot on printed dog/cat/bird/cow/elephant; record success/confidence/FPS/latency; compare 416 vs 640 px)
   - Figure 1: architecture diagram (`fig1_architecture.png`)
4. **3. RESULTS AND DISCUSSION**
   - 3.1 Preliminary Single-Image Validation: custom model detected monkeys at **92%** and **69%** on two sample photos; earlier YOLOv8n benchmark ~**56 ms/frame** on idle CPU (~18 FPS ceiling); live phone-to-laptop pipeline and alert logic listed as still to be evaluated
   - Figure 2: preliminary detections (`fig2_preliminary_detection.png`)
   - 3.2 Expected Outcomes and Discussion: expected ≥90% detection within 2 m in bright indoor lighting, median end-to-end alert latency below 1 s, few false alerts after multi-frame confirmation; performance expected to drop with distance/dim light; 640 px expected more accurate/slower; COCO profile cannot detect monkeys or local wildlife not in COCO (wild boar, leopard, deer, rhino); future work broader species coverage
5. **4. CONCLUSION** — proposes/evaluates low-cost phone-camera + laptop inference system, preliminary feasibility, future farm trials
6. **5. ACKNOWLEDGEMENT** — thanks St. Lawrence SS/College, mentor Numkant Parajuli, science teachers, administration, classmates, supporters
7. **6. REFERENCES** — 4 references (listed below)
8. Two embedded figures and preserved header/logo; no Phone-Eye/placeholders remain

### References in the abstract

1. Baral, K., Sharma, H. P., Kunwar, R., Morley, C., Aryal, A., Rimal, B., & Ji, W. (2021). Human wildlife conflict and impacts on livelihood: A study in community forestry system in mid-hills of Nepal. *Sustainability, 13*(23), 13170. https://doi.org/10.3390/su132313170
2. Koirala, S., Garber, P. A., Somasundaram, D., Katuwal, H. B., Ren, B., Huang, C., & Li, M. (2021). Factors affecting the crop raiding behavior of wild rhesus macaques in Nepal: Implications for wildlife management. *Journal of Environmental Management, 297*, 113331. https://doi.org/10.1016/j.jenvman.2021.113331
3. Jocher, G., Chaurasia, A., & Qiu, J. (2023). Ultralytics YOLOv8 (Version 8.0) [Computer software]. https://github.com/ultralytics/ultralytics
4. Lin, T.-Y., Maire, M., Belongie, S., Hays, J., Perona, P., Ramanan, D., Dollár, P., & Zitnick, C. L. (2014). Microsoft COCO: Common objects in context. In *Computer Vision – ECCV 2014* (pp. 740–755). Springer. https://doi.org/10.1007/978-3-319-10602-1_48

## 4. Abstract vs. what was actually built (important for report/PPT)

The abstract was written before hands-on implementation. The actual system is more complete in some places and uses a different camera transport. Be transparent about this in the presentation and report.

| Topic | Abstract wording | Actual implementation (updated 25 Dec 2026) |
|---|---|---|
| Phone→laptop video transport | “Smartphone streams 640 × 480 MJPEG video over a local hotspot or USB”; materials list a “Free IP-camera/MJPEG streaming application on the phone” | Live phone camera uses **ADB + `scrcpy --video-source=camera` + `ffmpeg`** (no phone app installed, no MJPEG app needed). MJPEG URL, single-JPEG, webcam, and still-image sources are still supported by `wildlife_alert.py` as fallbacks. ADB was tested over wireless TCP to the Android phone A; fully cable-free operation over the phone's own hotspot is supported with `--hotspot` (after `adb tcpip 5555` once). USB remains the lowest-jitter fallback. |
| Detection profiles | Two switchable profiles: Monkey Watch and Animal Watch | Three live profiles: Monkey Watch, Animal Watch, and **Combined (Monkey + Animals)** (`--profile combined`), which runs both models on every frame and alerts on `Monkey` or any of the 10 selected animals while ignoring `Human`/`person`. Separately, six locked experiment presets (`--experiment exp_monkey_416` etc., listed by `--list-experiments`) cover baseline vs. 640/320 Monkey comparisons, Animal Watch pilot, and Combined variants without changing the live profiles. Live profiles switch via keyboard (`M`/`A`/`B`), laptop touchscreen buttons, or phone volume keys. |
| Animal Watch class list | Abstract lists dog, cat, bird, cow, elephant | Implementation supports 10 COCO animal classes: dog, cat, bird, cow, elephant, sheep, horse, bear, zebra, giraffe. `person` is always ignored. |
| Model input size | 416 px recommended for Monkey Watch, with 640/320 variants for comparison | Confirmed: Monkey Watch defaults to `monkey_yolov8n_416.onnx` (416 px); 320/640 variants exist and were benchmarked. Animal Watch uses COCO at 640 px. |
| Human handling | Human never triggers alerts | Implemented: `Human` in monkey profile and `person` in animal profile are shown grey as “ignored” and excluded from tracker/history/alerts. |
| Alert logic | 3 of last 5 frames, beep, on-screen warning, CSV, snapshot, 10 s cooldown | Implemented exactly; extra details: annotated snapshot, per-species cooldown, two-tone WAV beep, manual snapshot hotkey, hotkeys to switch profiles live. |
| Preliminary results in abstract | 92% and 69% on two sample photos; ~56 ms/frame older benchmark; live pipeline to be evaluated | Live pipeline now built and validated: single-image 416 px results 94% and 62%; 640 px 92% and 69%; live phone camera measured ~0.4–0.6 s end-to-end latency after fix; live phone test detected `Monkey 76%` with 30 ms processing latency. |
| Planned controlled trials | 20 positive + 15 negative tabletop trials | **Not yet completed.** These remain the main experimental work to do before YSS (or clearly present current results as preliminary engineering validation). |
| Android/phone side code | Earlier plans/scripts included phone-side inference over ADB (`adb_phone_detect.py`) | Final architecture runs inference on the laptop only. `adb_phone_detect.py` and `mobile/` remain as earlier/reference work and are not used by `wildlife_alert.py`. |
| Field controls / remote view | Not specified in abstract; keyboard/mouse demo assumed | Keyboard (`M`/`A`/`B`/`S`/`Q`), large laptop touchscreen buttons, phone hardware volume keys over ADB, and an optional phone web dashboard (`--dashboard`: live annotated preview, profile switch, Snapshot, detections, recent alerts). The phone still runs no custom app. |

## 5. What has been completed vs. what remains

### Completed

- YSS extended abstract finalized and saved with template header/logo, 2 figures, 4 references, no placeholders.
- Abstract figure assets created and embedded.
- Final runtime built:
  - `wildlife_alert.py` (three live profiles including combined, six locked experiment presets, alert logic, UI, complete append-only background logging in `logs/frames.jsonl` + `logs/events.jsonl` + `logs/alerts.csv`, snapshots, audio, CLI)
  - `phone_camera.py` (ADB phone camera, low-latency bounded buffer)
  - `field_controls.py` (touchscreen buttons + phone volume-key listener)
  - `wireless_adb.py` (phone hotspot ADB auto-connect)
  - `dashboard.py` (optional phone-accessible web dashboard: live MJPEG preview, profile switching, Snapshot, live detections/ignored, alert banner, recent alerts/snapshot links, LAN URL + ADB reverse)
  - `launcher.py` + `launcher.html` + `start_launcher.sh` + `wildlife-alert-launcher.desktop` (local one-page browser launcher to start/stop live modes and locked experiment presets without typing CLI flags; installed in `~/.local/share/applications/`)
  - `test_wildlife_alert.py` (46 unit/integration tests passing)
  - `requirements.txt`, updated `README.md`, and these docs
- Live phone camera verified with Android phone A over ADB at 640×480 @ 15 fps; wireless TCP ADB verified; field controls implemented (GUI verified under Xvfb at 1.0/1.5 scales: all three profile buttons, Snapshot, and keyboard `M`/`A`/`B`; phone keys verified with fake ADB; physical key/touch confirmation pending).
- Phone dashboard implemented (`--dashboard`): live HTTP/JSON/MJPEG/snapshot endpoints, inline phone-sized page, profile switching and Snapshot controls through the main loop, ADB reverse helper for `http://127.0.0.1:8080` on the phone, LAN URL detection, JSON-only POSTs and snapshot path checks. Verified by 46/46 tests, a threaded real-`main` HTTP smoke run (including combined alert and manual snapshot) and headless Chromium at a 390×844 viewport; physical phone-browser confirmation over the venue hotspot is still pending.
- Browser launcher implemented (`launcher.py`, `launcher.html`, `start_launcher.sh`, `wildlife-alert-launcher.desktop` installed in `~/.local/share/applications/`): local-only page at `http://127.0.0.1:8090/` starts/stops `wildlife_alert.py` live modes (Monkey, Animals, Combined, hotspot, webcam, still-image test) and locked experiment presets with optional trial condition, options for dashboard/video window/sound, dashboard URL links, and recent output. Verified by seven new launcher tests (46/46 total) and a headless Chromium render; starting the launcher again while it is already running reopens the existing page; all app subprocesses use the same models/logging/safety rules, and stop/quit send SIGINT for clean `session_end`.
- Complete append-only logging implemented: background JSONL writer saves every frame's detections (with pixel boxes, confidences, ignored Human/person flags and target/ignored maps) to `logs/frames.jsonl` and session/profile-switch/manual-snapshot/alert/error events to `logs/events.jsonl`; `logs/alerts.csv` remains backwards-compatible and append-only. Existing logs and snapshots are never truncated or overwritten (run-token event IDs, `O_EXCL` snapshot names with `_2`/`_3` fallback); verified by tests, a 150-frame dashboard smoke run (150 frame records, 8 events, repo logs/snapshots hashes unchanged), and 46/46 passing tests.
- Experiment profiles implemented (`EXPERIMENT_PROFILES`, `--experiment`, `--trial-condition`, `--list-experiments`): six locked presets for the planned tabletop trials/comparisons (`exp_monkey_416`, `exp_monkey_640`, `exp_monkey_320`, `exp_animals_640`, `exp_combined_416_640`, `exp_combined_640_640`). Live `monkey`/`animals`/`combined` profiles and field/dashboard controls are unchanged; experiment runs record `experiment`, `trial_condition` and `experiment_info` in JSONL and use the preset key in CSV/snapshot names. Verified by six experiment-profile tests plus launcher/UI additions (46/46 total) and headless still-image smoke runs of all six presets; controlled physical trials remain to be run.
- Still-image detection, human suppression, animal-profile and combined-profile alerts, CSV/snapshot outputs, beep, and UI verified.
- Latency bug found and fixed; end-to-end ~0.5 s measured against live clock.
- Audio alert is a generated two-tone WAV played via `paplay`/`pw-play`/`aplay` (no text-to-speech/voice).

### Remaining before YSS presentation

1. Complete or explicitly scope the planned controlled trials from abstract §2.4 (20 positive + 15 negative trials; 416 vs 640 comparison; secondary animal pilot) and record real measurements (detection success, confidence, FPS, end-to-end latency using a visible stopwatch). The six `--experiment` presets and `--trial-condition` labels are ready for these runs (`--list-experiments` prints them).
2. Update report/PPT wording to match actual implementation (ADB camera instead of MJPEG app; 10 animal classes; third combined profile; live results now available).
3. Print/pick real target pictures or a monkey plush for live demo; rehearse aiming phone at target in the demo venue lighting.
4. Generate fresh final demo evidence in `logs/` and `snapshots/` using the fixed app.
5. Prepare PPT PDF (24 Dec per tracked dates) and registration (22 Dec) as applicable.

## 6. Honest claims to keep in mind

- The monkey model is a small YOLOv8n model; out-of-domain false positives happen. A COCO `person` photo was scored `Monkey 65%` at low confidence and a monkey photo was scored `bear 59%` by COCO Animal Watch. Use `--conf 0.5` or representative test footage for final claims, and report failures honestly.
- The custom model gives slightly different confidences at different input sizes (e.g. `test_monkey1.jpg`: 94% at 416 px, 92% at 640 px; `test_monkey2.jpg`: 62% at 416 px, 69% at 640 px).
- Current live tests used a phone aimed at a laptop screen displaying a monkey image/live clock; field testing with real monkeys/tabletop farm trials is still pending.
- Latency numbers are measured on this laptop/phone setup with 640×480@15 fps over ADB; startup warm-up takes ~5–7 s before live frames begin.
- System is alert-only (no deterrent/actuator); any future deterrent must respect legal/animal-welfare limits.
