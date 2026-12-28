# 05 — Demo, PPT and Pre-Summit Checklist

## 1. Before the demo / YSS

### Hardware and connection

- [ ] Phone charged (power bank optional); keep screen awake / plugged in.
- [ ] Phone connected via **USB ADB cable** (chosen for final demo; use a data-capable cable, not charge-only). Check:
  ```bash
  adb devices
  ```
  Expected line ends with `device`, e.g. `<serial> device` (USB serial differs from the wireless TLS serial `adb-<serial>._adb-tls-connect._tcp`).
- [ ] First USB connection: enable Developer options → USB debugging and accept the **Allow USB debugging** RSA prompt on the phone.
- [ ] If both USB and wireless entries appear in `adb devices`, remove the wireless one with `adb disconnect` or pass `--serial <usb-serial>` to `wildlife_alert.py` (ADB fails with multiple devices when no serial is given).
- [ ] Backup if cable/port fails: wireless ADB (`adb pair` / `adb connect <phone-ip>:<port>`) or run the image fallback below.
- [ ] Phone unlocked/awake (app sends `KEYCODE_WAKEUP`; unlock PIN if lock screen blocks camera).
- [ ] Close/force-stop other camera apps; only one camera process at a time (app auto-force-stops common camera packages before opening).
- [ ] No other `wildlife_alert.py` / `scrcpy --video-source=camera` process running:
  ```bash
  ps -ef | grep -E 'wildlife_alert|scrcpy --video-source=camera' | grep -v grep
  adb shell dumpsys media.camera | grep -E 'Device [0-9] is'   # should show closed
  ```
- [ ] Laptop speaker/audio works; test an animal sound clip and keep `paplay` available (no beep or terminal-bell fallback on `expo-mode`).
- [ ] Person boxes are hidden by default so a crowded expo hall stays uncluttered; add `--show-ignored` only if demonstrating ignored grey boxes.
- [ ] Demo props: printed monkey/cow/elephant/human photos (and/or monkey plush), phone stand, tabletop farm model if presenting trials; good lighting; plain background behind target.
- [ ] Confirm Python environment:
  ```bash
  cd runtime
  .venv/bin/python -m unittest test_wildlife_alert.py    # 10 tests OK on expo-mode (6 on main)
  ```

### Optional smoke tests without phone

```bash
# Still image, no display/sound, fast check + CSV/snapshot
rm -rf /tmp/demo_check
.venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
  --profile monkey --max-frames 8 --no-display --no-sound \
  --log-dir /tmp/demo_check/logs --snapshot-dir /tmp/demo_check/snapshots
cat /tmp/demo_check/logs/alerts.csv
cat /tmp/demo_check/snapshots/*.jpg >/dev/null && echo snapshot-ok

# Human suppression check (should produce 0 alerts, header-only CSV)
rm -rf /tmp/demo_human
.venv/bin/python wildlife_alert.py --source image --image /path/to/human_test.jpg \
  --profile animals --max-frames 8 --no-display --no-sound \
  --log-dir /tmp/demo_human/logs --snapshot-dir /tmp/demo_human/snapshots
cat /tmp/demo_human/logs/alerts.csv
```

## 2. Exact run commands

```bash
cd runtime

# Main live demo: phone camera over ADB, Monkey Watch (default)
.venv/bin/python wildlife_alert.py

# Start in Animal Watch
.venv/bin/python wildlife_alert.py --profile animals

# Expo Mode (expo-mode branch): Monkey/Cow/Elephant + animal sound alerts
.venv/bin/python wildlife_alert.py --expo
.venv/bin/python wildlife_alert.py --expo --cooldown 5

# Optional: draw ignored Human/person boxes grey (crowded halls: omit this)
.venv/bin/python wildlife_alert.py --expo --show-ignored

# Small web dashboard (second terminal; open http://127.0.0.1:8080/)
.venv/bin/python web_dashboard.py

# Detect phone camera IDs / alternatives if default camera fails
scrcpy --list-cameras
.venv/bin/python wildlife_alert.py --camera-id 0      # 0 default/back, 1 front, 2/3 back

# Tune if needed
.venv/bin/python wildlife_alert.py --conf 0.5 --threads 3
.venv/bin/python wildlife_alert.py --no-sound
.venv/bin/python wildlife_alert.py --display-scale 1.25
.venv/bin/python wildlife_alert.py --cooldown 10 --hits 3 --window 5
```

Window hotkeys: `M` Monkey profile, `A` Animal profile, `E` Expo profile, `S` manual snapshot, `Q`/`Esc` quit. See [`06_expo_mode.md`](06_expo_mode.md) for Expo Mode details and ideas.

Expected startup: `Opening source: phone ...` then after ~5–7 s `Phone camera ready (640x480 @ 15 fps, camera 0)`; then live window. Initial warm-up burst is discarded automatically; end-to-end latency ~0.5 s.

## 3. Suggested live demo script (5–8 minutes)

1. **Intro (30–60 s):** project title, problem (Nepal human–wildlife conflict stats from abstract), idea: reuse spare smartphone as camera + laptop CPU for local YOLOv8n inference; no cloud/dedicated hardware.
2. **Architecture (1 min):** show `fig1_architecture.png`; explain phone → ADB → laptop ONNX Runtime → alert logic/UI/CSV/snapshot; mention two profiles and human suppression.
3. **Live Monkey Watch (1–2 min):**
   - Start `wildlife_alert.py`.
   - Show empty scene → no alert.
   - Aim phone at monkey photo/plush → green box `Monkey xx%`; after 3 of last 5 frames → red `ALERT: MONKEY xx%` banner + monkey sound.
   - Show speed (latency ~0.5 s, ~15 fps); optionally move target to show live response.
4. **Live Animal Watch (1 min):** press `A`; point at printed cow or elephant photo → detect and alert; point at human photo → hidden by default and **no alert** (use `--show-ignored` if you want the grey `person (ignored)` / `Human (ignored)` box for the human-challenge demo; note caveat if custom model doesn't reliably detect human photos). Press `M`/`A` to switch profiles live.
5. **Evidence output (1 min):** open `logs/alerts.csv` (timestamp, profile, species, confidence, latency, frame index, snapshot path) and show annotated snapshot with banner from `snapshots/`.
6. **Latency story (1 min):** explain found/fixed 2–3 min lag: ORT spin-wait + unbounded frame queue; now reader thread drops stale frames, 2-frame bounded buffer, spinning disabled; measured ~0.4–0.6 s against live clock; CPU dropped from ~470% to ~0.9 core.
7. **Preliminary results & limitations (1 min):** 94%/62% at 416 px on two photos; human suppression test; COCO `bear 59%` misclassification caveat; no real-monkey field trials yet; planned tabletop trials.
8. **Future work + close (30 s):** field trials, broader species datasets (leopards, wild boars, deer, rhinos), night/low-light evaluation, possible actuator/deterrent research with human supervision and legal/ethical care, phone camera alternative protocols for lower latency.

## 4. Troubleshooting during demo

| Symptom | Fix |
|---|---|
| `Phone camera did not start within 25 s` | Check `adb devices`; unlock/awake phone; close camera apps; check scrcpy/ffmpeg logs in error output; try `--camera-id 0`; ensure no other app instance running. |
| Camera image black | Try another `--camera-id` (`0`, `1`, `2`, `3`; camera 0 most reliable); close other camera apps; reconnect ADB; check phone screen is awake. |
| Window does not open / Qt platform error | App auto-sets `QT_QPA_PLATFORM=xcb` on Wayland with `DISPLAY`; if manual: `QT_QPA_PLATFORM=xcb DISPLAY=:0 .venv/bin/python wildlife_alert.py`. |
| No sound | Check system volume / `paplay` / `--sound-dir`; if no audio player is available the app is silent (no terminal bell); use `--no-sound` for silent headless tests. |
| App seems stuck on exit / camera held after kill | Current app handles SIGTERM/SIGHUP cleanly. If a stale process remains: `ps -ef | grep wildlife_alert`, `kill <pid>`; if orphan scrcpy/ffmpeg remain, kill them; verify `adb shell dumpsys media.camera` shows devices closed. |
| Video lag | See `04_latency_reduction.md`. Ensure using current build with `PhoneCamera` reader thread queue=2, `-fps_mode vfr`, ORT spinning disabled, `--threads 3`; close extra CPU-heavy apps (browsers) if needed. Do not run a second camera process. |
| Monkey photo not detected | Increase brightness / reduce glare; fill frame with monkey picture (target occupies enough pixels); try `--conf 0.35`; try `--camera-id`/readjust phone stand; check distance 0.5 m better than 2 m. |
| False alert on human/other | Animal Watch ignores `person` by design; custom monkey model can false-positive (documented caveat) — raise `--conf 0.5` or re-aim; report honestly. |

## 5. Suggested PPT / report content (tie to YSS abstract)

Slides to include:

1. **Title** — exact project title, student names, school, mentor, category (Computer Science and Artificial Intelligence), YSS-2026.
2. **Problem & motivation** — Nepal crop-raiding stats (74% crop damage from rhesus monkeys in study; 17% income loss; Kavrepalanchok US$14.9/4.2%), limits of traditional/commercial solutions, opportunity of reused smartphone + laptop.
3. **Research question / objective** — low-cost, offline, phone-as-camera + laptop YOLOv8n early warning; monkeys primary, selected animals secondary, humans never alert; measure detection/false alarms/latency.
4. **System architecture** — use/update `fig1_architecture.png`; show actual field pipeline (ADB/scrcpy→ffmpeg→PhoneCamera bounded buffer→ONNX Runtime→tracker→UI/animal-sound/CSV/snapshot). Note MJPEG/webcam fallback supported.
5. **Models & profiles** — custom Monkey/Human YOLOv8n (416 default, 320/640 variants) and COCO YOLOv8n restricted to Cow/Elephant; Human/person ignored; pre-exported models, project contribution integration/alert logic/evaluation.
6. **Alert logic & implementation** — 3-of-5 confirmation, 10 s cooldown, confidence threshold, annotated outputs; mention real code files and UI hotkeys.
7. **Preliminary single-image results** — `test_monkey1.jpg` 94% (416) / 92% (640); `test_monkey2.jpg` 62% (416) / 69% (640); human suppression test `person` ignored, 0 alerts; historical raw-COCO `bear 59%` misclassification on the monkey photo (Animal Watch now targets only Cow/Elephant, so bear is filtered out).
8. **Performance & latency engineering** — benchmark table (320 16 ms, 416 22–34 ms, 640 75 ms, COCO 640 63–97 ms depending threads/conditions); latency bug/fix story (470% CPU spin + queue → bounded 2-frame buffer + non-spinning ORT; measured ~0.4–0.6 s against live clock, ~15 FPS processed, ~0.9 core); startup ~5–7 s.
9. **Planned controlled evaluation** (or actual results if completed before summit) — 20 positive trials (0.5 m / 2.0 m × bright/dim × 5), 15 negative (empty/human-only/non-target ×5), 416 vs 640 comparison, secondary animal pilot; metrics detection rate, false-alert rate, confidence, FPS, median end-to-end alert latency. Be explicit about what data is preliminary vs. actual trial results.
10. **Limitations & future work** — no real-monkey field trial yet; small custom model domain shift/false positives; COCO lacks local wildlife species; night/distance/lighting; ADB dependency; future broader dataset, field trials, lower-latency transport, supervised non-harmful deterrents.
11. **Conclusion & acknowledgement** — accessible, offline, privacy-preserving, non-harmful reuse of existing devices; thank school/mentor; references (4 in abstract).

### Things to update in PPT/report relative to abstract

- Abstract mentions MJPEG streaming app over hotspot/USB; actual final implementation uses ADB + `scrcpy --video-source=camera` (no phone app). State this clearly as an implementation refinement; MJPEG URL source remains supported as fallback.
- Abstract lists 5 animal classes; Animal Watch is now deliberately restricted to Cow and Elephant only.
- Abstract says “live phone-to-laptop pipeline and alert logic remain to be evaluated experimentally” — now implemented and preliminarily validated live (clock latency, live Monkey 76% detection, human suppression, CSV/snapshot, audio); controlled tabletop trials still to complete.

## 6. Before-summit work items

- [ ] Run controlled tabletop trials from abstract §2.4 (or clearly labeled subset) and save results/CSV/photos; compute detection rate, false alert rate, median latency, FPS; compare 416 vs 640 px.
- [ ] Generate fresh demo evidence in repo `logs/alerts.csv` + `snapshots/` with current low-latency build (existing repo logs/snapshots are from pre-fix run).
- [ ] Prepare/print real test photos (monkey, human, cow, elephant) and tabletop farm model if using in trials/demo.
- [ ] Make final PPT (PDF due 24 Dec per planning notes) and registration (22 Dec per planning notes); confirm acceptance (20 Dec).
- [ ] Rehearse live demo with venue lighting/table height; test phone stand/angle and ADB connection; have fallback still-image command ready (`--source image --image test_monkey1.jpg ...`) in case phone camera fails on stage.
- [ ] Review `docs/03_models_benchmarks_tests.md` for honest numbers/caveats; decide how to present abstract's 92%/69% vs 416px 94%/62% values.

## 7. Key files quick reference

| Item | Path |
|---|---|
| Main app | `runtime/wildlife_alert.py` |
| Phone camera | `runtime/phone_camera.py` |
| Unit tests | `runtime/test_wildlife_alert.py` |
| Repo README | `runtime/README.md` |
| Docs index | `runtime/docs/README.md` |
| Latency report | `runtime/docs/04_latency_reduction.md` |
| Final abstract `.docx` | `YSS_2026_Extended_Abstract_Wildlife_Intrusion_Detection_and_Alert_System.docx` |
| Abstract figures | `figures/fig1_architecture.png`, `fig2_preliminary_detection.png` |
| Live evidence (pre-fix run) | `runtime/logs/alerts.csv`, `runtime/snapshots/` |
| Monkey test images | `runtime/test_monkey1.jpg`, `test_monkey2.jpg` |
| Human test image | `a human-only test photo (not included)` |
