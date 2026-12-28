# 05 — Demo, PPT and Pre-Summit Checklist

## 1. Before the demo / YSS

### Hardware and connection

- [ ] Phone charged (power bank optional); keep screen awake / plugged in.
- [ ] Choose connection: **USB ADB cable** (data-capable, not charge-only) for lowest jitter, or **phone Wi-Fi hotspot** (no cable; see below). Check:
  ```bash
  adb devices
  ```
  Expected line ends with `device`, e.g. `<serial> device` (USB serial), `adb-<serial>._adb-tls-connect._tcp` (wireless debugging), or `<hotspot-gateway>:5555` (hotspot TCP).
- [ ] First USB connection: enable Developer options → USB debugging and accept the **Allow USB debugging** RSA prompt on the phone.
- [ ] If both USB and wireless entries appear in `adb devices`, pass the intended serial explicitly (`--serial <serial>`) or remove the unwanted wireless entry with `adb disconnect` (ADB fails with multiple devices when no serial is given). For hotspot mode use `--hotspot` or `--serial <gateway>:5555`.
- [ ] **Hotspot wireless checklist (if going cable-free):**
  - [ ] One-time per phone boot, with USB or existing wireless debugging connected: `adb tcpip 5555` (or `adb -s <serial> tcpip 5555`). Re-run after any phone reboot (`persist.adb.tcp.port` is empty by default).
  - [ ] On phone: Settings → Hotspot & tethering → Wi-Fi hotspot → ON; keep phone awake. On laptop: join the phone hotspot.
  - [ ] Check route/connect: `ip route | grep default` shows the phone gateway; `.venv/bin/python wireless_adb.py` connects `<gateway>:5555`; or just run `.venv/bin/python wildlife_alert.py --hotspot`.
  - [ ] If gateway auto-detect is blocked (VPN/unusual route), connect manually `adb connect <gateway>:5555` and pass `--serial <gateway>:5555`.
  - [ ] Field-check once on the venue hotspot: live camera starts, ~FPS/drops are acceptable, phone VOL keys still switch profiles; keep the USB cable as backup.
- [ ] Backup if cable/port fails: hotspot TCP ADB above, existing wireless debugging (`adb pair` / `adb connect <phone-ip>:<port>`), or run the image fallback below.
- [ ] Phone unlocked/awake (app sends `KEYCODE_WAKEUP`; unlock PIN if lock screen blocks camera).
- [ ] Close/force-stop other camera apps; only one camera process at a time (app auto-force-stops common camera packages before opening).
- [ ] No other `wildlife_alert.py` / `scrcpy --video-source=camera` process running:
  ```bash
  ps -ef | grep -E 'wildlife_alert|scrcpy --video-source=camera' | grep -v grep
  adb shell dumpsys media.camera | grep -E 'Device [0-9] is'   # should show closed
  ```
- [ ] Laptop speaker/audio works; test beep or keep `paplay` available (fallback terminal bell).
- [ ] Demo props: printed monkey/dog/cat/bird/cow/elephant/human photos (and/or monkey plush), phone stand, tabletop farm model if presenting trials; good lighting; plain background behind target.
- [ ] Field controls checked on the actual laptop/phone: tap each of the three profile buttons (Monkey Watch / Animal Watch / Monkey + Animals) + Snapshot on the touchscreen; press phone VOL UP/DOWN and confirm `adb shell getevent -l` shows `KEY_VOLUMEUP`/`KEY_VOLUMEDOWN` lines and cycles `monkey → animals → combined → monkey`. Keep `M`/`A`/`B` keys and `--no-phone-keys` fallback ready.
- [ ] Optional phone dashboard checked once on venue Wi-Fi/hotspot: start `.venv/bin/python wildlife_alert.py --dashboard` (or `--hotspot --dashboard`, or start from the browser launcher with **Phone dashboard** ticked), open the printed `Dashboard (phone on same Wi-Fi/hotspot): http://<laptop-ip>:<port>` in the phone browser; if `--source phone`, also test the printed `Dashboard on phone via ADB reverse: http://127.0.0.1:<port>`. Confirm live preview, **Monkey Watch / Animal Watch / Monkey + Animals** buttons, **Take Snapshot** (new `manual_*.jpg` link) and recent-alert snapshot link. Use only the trusted hotspot (dashboard has no login); if port 8080 is busy pass `--dashboard-port 8090`. `adb devices` should show the phone as `device` for ADB reverse.
- [ ] Browser launcher checked once: run `./start_launcher.sh`, confirm the page opens at `http://127.0.0.1:8090/`, each live-mode card starts the intended mode, experiment presets pass the optional trial condition, **Open dashboard** appears, **Stop app** exits cleanly (output ends with `Summary:` and `[app exited with code 0]`), and **Quit launcher** stops both the app and page server.
- [ ] Confirm Python environment:
  ```bash
  cd runtime
  .venv/bin/python -m unittest test_wildlife_alert.py    # 46 tests OK
  ```

### Optional smoke tests without phone

```bash
# Still image, no display/sound, fast check + CSV/snapshot + frame/event JSONL
rm -rf /tmp/demo_check
.venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
  --profile monkey --max-frames 8 --no-display --no-sound \
  --log-dir /tmp/demo_check/logs --snapshot-dir /tmp/demo_check/snapshots
cat /tmp/demo_check/logs/alerts.csv
head -1 /tmp/demo_check/logs/frames.jsonl
cat /tmp/demo_check/logs/events.jsonl
cat /tmp/demo_check/snapshots/*.jpg >/dev/null && echo snapshot-ok

# Human suppression check (should produce 0 alerts, header-only CSV)
rm -rf /tmp/demo_human
.venv/bin/python wildlife_alert.py --source image --image /path/to/human_test.jpg \
  --profile animals --max-frames 8 --no-display --no-sound \
  --log-dir /tmp/demo_human/logs --snapshot-dir /tmp/demo_human/snapshots
cat /tmp/demo_human/logs/alerts.csv

# Combined profile check: detects Monkey + bear (COCO) on test_monkey2.jpg
rm -rf /tmp/demo_combined
.venv/bin/python wildlife_alert.py --source image --image test_monkey2.jpg \
  --profile combined --max-frames 16 --no-display --no-sound \
  --log-dir /tmp/demo_combined/logs --snapshot-dir /tmp/demo_combined/snapshots
cat /tmp/demo_combined/logs/alerts.csv

# Experiment preset list + locked baseline smoke run
.venv/bin/python wildlife_alert.py --list-experiments
rm -rf /tmp/demo_exp
.venv/bin/python wildlife_alert.py --source image --image test_monkey1.jpg \
  --experiment exp_monkey_416 --trial-condition smoke_positive \
  --max-frames 8 --no-display --no-sound \
  --log-dir /tmp/demo_exp/logs --snapshot-dir /tmp/demo_exp/snapshots
cat /tmp/demo_exp/logs/alerts.csv
head -1 /tmp/demo_exp/logs/events.jsonl   # session_start includes experiment_info
```

## 2. Exact run commands

```bash
cd runtime

# Easiest for demos: open the local browser launcher (http://127.0.0.1:8090/)
./start_launcher.sh
# or launch "Wildlife Alert Launcher" from the desktop application menu.
# The page starts/stops every live mode and locked experiment preset below.

# Main live demo: phone camera over USB/local ADB, Monkey Watch (default)
.venv/bin/python wildlife_alert.py

# Fully wireless over the phone's Wi-Fi hotspot (after `adb tcpip 5555` + laptop joined to hotspot)
.venv/bin/python wildlife_alert.py --hotspot

# Start in Animal Watch
.venv/bin/python wildlife_alert.py --profile animals

# Start in Combined profile (both Monkey and COCO animal models per frame)
.venv/bin/python wildlife_alert.py --profile combined

# Experiment trial presets (separate from live profiles; run is locked to preset)
.venv/bin/python wildlife_alert.py --list-experiments
.venv/bin/python wildlife_alert.py --experiment exp_monkey_416 --trial-condition positive_0.5m_bright_r1
.venv/bin/python wildlife_alert.py --experiment exp_monkey_640 --trial-condition positive_0.5m_bright_r1
.venv/bin/python wildlife_alert.py --experiment exp_animals_640 --trial-condition animal_pilot_dog_r1
.venv/bin/python wildlife_alert.py --experiment exp_combined_416_640 --trial-condition combined_check

# Phone dashboard (open the printed phone URL; ADB reverse URL printed when --source phone)
.venv/bin/python wildlife_alert.py --dashboard
.venv/bin/python wildlife_alert.py --hotspot --dashboard
.venv/bin/python wildlife_alert.py --dashboard --dashboard-port 8090

# Detect phone camera IDs / alternatives if default camera fails
scrcpy --list-cameras
.venv/bin/python wildlife_alert.py --camera-id 0      # 0 default/back, 1 front, 2/3 back

# Tune if needed
.venv/bin/python wildlife_alert.py --conf 0.5 --threads 3
.venv/bin/python wildlife_alert.py --no-sound
.venv/bin/python wildlife_alert.py --display-scale 1.25
.venv/bin/python wildlife_alert.py --cooldown 10 --hits 3 --window 5
```

Window hotkeys: `M` Monkey profile, `A` Animal profile, `B` Combined profile, `S` manual snapshot, `Q`/`Esc` quit.

Field controls (no keyboard/mouse needed):
- **Laptop touchscreen:** tap the large **Monkey Watch** / **Animal Watch** / **Monkey + Animals** buttons or **Snapshot** at the bottom of the clean video window (opens at 960×720 for default 640×480 @ 1.5; no OpenCV toolbar). Active profile is highlighted amber; a toast confirms each action. Labels auto-shrink so three profile buttons + Snapshot still fit 640 px frames.
- **Phone only (hardware keys):** while the phone is the camera over ADB (USB or hotspot), press **VOLUME UP** for the next profile / **VOLUME DOWN** for the previous one (cycle `monkey → animals → combined → monkey`, no phone app). Confirm once on the physical phone: `adb shell getevent -l` should show `KEY_VOLUMEUP`/`KEY_VOLUMEDOWN` lines when pressed. If unavailable, the app warns once and touch/keyboard still work.
- **Phone browser dashboard (optional):** start with `--dashboard` (or `--hotspot --dashboard`). Open the printed `http://<laptop-ip>:8080` on the phone (same hotspot/Wi-Fi), or `http://127.0.0.1:8080` when the app prints the ADB-reverse line. Tap the large profile buttons to switch profiles, **Take Snapshot** for a manual JPEG, and watch the live preview, alert banner and recent-alert snapshot links. Local network only, no login (trusted hotspot) and no internet/CDN assets.
- Disable with `--no-touch-controls` / `--no-phone-keys` if a clean demo window is preferred.

Note: the Combined profile runs both ONNX models sequentially on every frame, so expect roughly ~9–10 processed FPS headless (~95–105 ms/frame) versus ~15 FPS live for single-model profiles; both sessions stay cached after the first switch.

Expected startup: `Opening source: phone ...` then after ~5–7 s `Phone camera ready (640x480 @ 15 fps, camera 0)`; then live window. With `--hotspot`, the first line is `Phone hotspot: ADB connected at <gateway>:5555`. Initial warm-up burst is discarded automatically; end-to-end latency ~0.5 s over USB (expect somewhat more Wi-Fi jitter/drops over hotspot).

## 3. Suggested live demo script (5–8 minutes)

1. **Intro (30–60 s):** project title, problem (Nepal human–wildlife conflict stats from abstract), idea: reuse spare smartphone as camera + laptop CPU for local YOLOv8n inference; no cloud/dedicated hardware.
2. **Architecture (1 min):** show `fig1_architecture.png`; explain phone → ADB → laptop ONNX Runtime → alert logic/UI/CSV/snapshot; mention three live profiles (Monkey Watch, Animal Watch, Combined) and human suppression.
3. **Live Monkey Watch (1–2 min):**
   - Start `wildlife_alert.py`.
   - Show empty scene → no alert.
   - Aim phone at monkey photo/plush → green box `Monkey xx%`; after 3 of last 5 frames → red `ALERT: MONKEY xx%` banner + beep.
   - Show speed (latency ~0.5 s, ~15 fps); optionally move target to show live response.
4. **Live Animal Watch (1 min):** press `A` (or phone VOL keys / touch buttons); point at printed dog/cat/bird/cow/elephant photo → detect and alert; point at human photo → grey `person (ignored)` and **no alert** (press `M` to show `Human (ignored)` if custom model detects human; note caveat if it doesn't reliably detect human photos). Press `M`/`A` to switch profiles live.
5. **Live Combined profile (optional, ~30–45 s):** press `B` (or tap **Monkey + Animals** / cycle with phone VOL keys); point at a monkey and an animal photo → both models run per frame and both species appear in the banner/CSV (`profile=combined`), with snapshot named `..._combined_...`. Be honest that it is slower (~10 processed FPS headless, not yet measured live on the phone) and that humans stay ignored (same monkey-model false-positive caveat on out-of-domain photos as Monkey Watch).
6. **Evidence output (1 min):** open `logs/alerts.csv` (timestamp, profile, species, confidence, latency, frame index, snapshot path), `logs/frames.jsonl` (every detection including ignored/boxes + per-frame FPS/latency) and `logs/events.jsonl` (session start/end, profile switches, snapshots), and show an annotated snapshot with banner from `snapshots/`. If `--dashboard` was started, open the dashboard on the phone to show the same live preview, alert banner, recent alert and snapshot link, and tap a profile button / **Take Snapshot** live.
7. **Latency story (1 min):** explain found/fixed 2–3 min lag: ORT spin-wait + unbounded frame queue; now reader thread drops stale frames, 2-frame bounded buffer, spinning disabled; measured ~0.4–0.6 s against live clock; CPU dropped from ~470% to ~0.9 core.
8. **Preliminary results & limitations (1 min):** 94%/62% at 416 px on two photos; human suppression test; COCO `bear 59%` misclassification caveat; combined profile merges `Monkey` + `bear` on the same photo; no real-monkey field trials yet; planned tabletop trials.
9. **Future work + close (30 s):** field trials, broader species datasets (leopards, wild boars, deer, rhinos), night/low-light evaluation, possible actuator/deterrent research with human supervision and legal/ethical care, phone camera alternative protocols for lower latency.

## 4. Troubleshooting during demo

| Symptom | Fix |
|---|---|
| `Phone camera did not start within 25 s` | Check `adb devices`; unlock/awake phone; close camera apps; check scrcpy/ffmpeg logs in error output; try `--camera-id 0`; ensure no other app instance running. |
| `Phone hotspot ADB connection failed` | Confirm laptop Wi-Fi is joined to the phone hotspot, hotspot is ON, and phone is awake. Run `ip route | grep default` to see the gateway; `.venv/bin/python wireless_adb.py` tests the link. If connect is refused, run `adb tcpip 5555` once while USB/wireless debugging is connected (re-run after phone reboot). If VPN/unusual route hides the gateway, use `adb connect <gateway>:5555` then `--serial <gateway>:5555`. |
| Hotspot video stutters / high drops | Wi-Fi adds jitter vs USB; keep phone and laptop close, avoid congested 2.4 GHz channels, check battery saver isn't throttling, or switch to USB for the live demo. Reader queue bounds latency (drops stale frames rather than lagging). |
| Camera image black | Try another `--camera-id` (`0`, `1`, `2`, `3`; camera 0 most reliable); close other camera apps; reconnect ADB; check phone screen is awake. |
| Window does not open / Qt platform error | App auto-sets `QT_QPA_PLATFORM=xcb` on Wayland with `DISPLAY`; if manual: `QT_QPA_PLATFORM=xcb DISPLAY=:0 .venv/bin/python wildlife_alert.py`. |
| Touch buttons not switching | Tap inside the large bottom buttons (not the tiny help line); check `--no-touch-controls` is not set; keyboard `M`/`A`/`B` still works. If physical touchscreen taps are not registered, update touchscreen/libinput or use phone volume keys. |
| Phone volume keys not switching | Check `adb devices` shows the selected serial as `device` (for hotspot, `<gateway>:5555`), then run `adb -s <serial> shell getevent -l` and press VOL UP/DOWN; some OEM builds restrict `getevent`. Remove `--no-phone-keys`; keyboard/touch controls remain available. |
| Phone cannot open dashboard URL | Ensure laptop and phone share the same Wi-Fi/hotspot, start with `--dashboard --dashboard-host 0.0.0.0`, allow the port through laptop firewall, and use the printed wireless-interface LAN URL (not Docker/Tailscale). With `--source phone`, try the printed `http://127.0.0.1:8080` ADB-reverse URL after confirming `adb devices` shows `device`. |
| `Could not start dashboard ... Address already in use` | Another process owns port 8080; use `--dashboard-port 8090` (or `0` for a free port) and open the newly printed URL. |
| Dashboard buttons do nothing | Wait for status pill `LIVE`; buttons POST JSON to the laptop and main loop applies them within a frame or two. If a profile model is loading after switch, wait for the new description/targets. The dashboard is LAN-only and has no login — do not expose the port to untrusted networks. |
| No sound | Check system volume / `paplay`; app falls back to terminal bell; use `--no-sound` for silent headless tests. |
| App seems stuck on exit / camera held after kill | Current app handles SIGTERM/SIGHUP cleanly. If a stale process remains: `ps -ef | grep wildlife_alert`, `kill <pid>`; if orphan scrcpy/ffmpeg remain, kill them; verify `adb shell dumpsys media.camera` shows devices closed. |
| Video lag | See `04_latency_reduction.md`. Ensure using current build with `PhoneCamera` reader thread queue=2, `-fps_mode vfr`, ORT spinning disabled, `--threads 3`; close extra CPU-heavy apps (browsers) if needed. Do not run a second camera process. |
| Monkey photo not detected | Increase brightness / reduce glare; fill frame with monkey picture (target occupies enough pixels); try `--conf 0.35`; try `--camera-id`/readjust phone stand; check distance 0.5 m better than 2 m. |
| False alert on human/other | Animal Watch ignores `person` by design; custom monkey model can false-positive (documented caveat) — raise `--conf 0.5` or re-aim; report honestly. |

## 5. Suggested PPT / report content (tie to YSS abstract)

Slides to include:

1. **Title** — exact project title, student names, school, mentor, category (Computer Science and Artificial Intelligence), YSS-2026.
2. **Problem & motivation** — Nepal crop-raiding stats (74% crop damage from rhesus monkeys in study; 17% income loss; Kavrepalanchok US$14.9/4.2%), limits of traditional/commercial solutions, opportunity of reused smartphone + laptop.
3. **Research question / objective** — low-cost, offline, phone-as-camera + laptop YOLOv8n early warning; monkeys primary, selected animals secondary, humans never alert; measure detection/false alarms/latency.
4. **System architecture** — use/update `fig1_architecture.png`; show actual field pipeline (ADB/scrcpy→ffmpeg→PhoneCamera bounded buffer→ONNX Runtime→tracker→UI/beep/CSV/snapshot). Note MJPEG/webcam fallback supported.
5. **Models & profiles** — custom Monkey/Human YOLOv8n (416 default, 320/640 variants) and COCO YOLOv8n filtered to 10 animals; third Combined profile runs both models per frame (alerts on Monkey or 10 animals); Human/person ignored; pre-exported models, project contribution integration/alert logic/evaluation.
6. **Alert logic & implementation** — 3-of-5 confirmation, 10 s cooldown, confidence threshold, annotated outputs; mention real code files and UI hotkeys.
7. **Preliminary single-image results** — `test_monkey1.jpg` 94% (416) / 92% (640); `test_monkey2.jpg` 62% (416) / 69% (640); human suppression test `person` ignored, 0 alerts; secondary animal profile tested (bear 59% on monkey photo as COCO misclassification caveat); combined profile reports `Monkey 62%` + `bear 59%` on `test_monkey2.jpg` with two CSV rows and one `_combined_` snapshot.
8. **Performance & latency engineering** — benchmark table (320 16 ms, 416 22–34 ms, 640 75 ms, COCO 640 63–97 ms depending threads/conditions); latency bug/fix story (470% CPU spin + queue → bounded 2-frame buffer + non-spinning ORT; measured ~0.4–0.6 s against live clock, ~15 FPS processed, ~0.9 core); startup ~5–7 s.
9. **Planned controlled evaluation** (or actual results if completed before summit) — 20 positive trials (0.5 m / 2.0 m × bright/dim × 5), 15 negative (empty/human-only/non-target ×5), 416 vs 640 comparison, secondary animal pilot; metrics detection rate, false-alert rate, confidence, FPS, median end-to-end alert latency. Be explicit about what data is preliminary vs. actual trial results.
10. **Limitations & future work** — no real-monkey field trial yet; small custom model domain shift/false positives; COCO lacks local wildlife species; night/distance/lighting; ADB dependency; future broader dataset, field trials, lower-latency transport, supervised non-harmful deterrents.
11. **Conclusion & acknowledgement** — accessible, offline, privacy-preserving, non-harmful reuse of existing devices; thank school/mentor; references (4 in abstract).

### Things to update in PPT/report relative to abstract

- Abstract mentions MJPEG streaming app over hotspot/USB; actual final implementation uses ADB + `scrcpy --video-source=camera` (no phone app). State this clearly as an implementation refinement; MJPEG URL source remains supported as fallback.
- Abstract lists 5 animal classes; implementation supports 10 (added sheep, horse, bear, zebra, giraffe).
- Abstract lists two switchable profiles (Monkey Watch and Animal Watch); implementation adds a third **Combined (Monkey + Animals)** profile (`--profile combined`, `B` key, touch button, phone VOL-key cycle). State this as an added feature; single-model profiles remain unchanged.
- Abstract says “live phone-to-laptop pipeline and alert logic remain to be evaluated experimentally” — now implemented and preliminarily validated live (clock latency, live Monkey 76% detection, human suppression, CSV/snapshot, audio); controlled tabletop trials still to complete.

## 6. Before-summit work items

- [ ] Run controlled tabletop trials from abstract §2.4 (or clearly labeled subset) and save results/CSV/photos; compute detection rate, false alert rate, median latency, FPS; compare 416 vs 640 px. Use `--experiment exp_monkey_416` (baseline) and `--experiment exp_monkey_640` (comparison), plus `--experiment exp_animals_640` for the secondary pilot, with a unique `--trial-condition` per run (e.g. `positive_0.5m_bright_r1`, `positive_2.0m_dim_r1`, `negative_human_only_r1`), and `--experiment exp_combined_416_640` for multi-species. `--list-experiments` shows preset models/thresholds; runs are locked to the chosen preset and all CSV/snapshots/frames/events carry the preset/trial metadata. Optional separate `--log-dir` per batch keeps trial files apart without breaking append-only logging.
- [ ] Check the phone dashboard once on the physical phone/hotspot (`--dashboard` or `--hotspot --dashboard`): open LAN URL + ADB-reverse `http://127.0.0.1:8080`, tap profile buttons and Take Snapshot, and confirm alert snapshot links load; keep a USB cable/CLI hotkeys as fallback.
- [ ] Generate fresh demo evidence in repo `logs/alerts.csv`, `logs/frames.jsonl`, `logs/events.jsonl` + `snapshots/` with current low-latency build (existing repo logs/snapshots are from pre-fix run; new runs append and never overwrite them).
- [ ] Prepare/print real test photos (monkey, human, dog, cat, bird, cow, elephant) and tabletop farm model if using in trials/demo.
- [ ] Make final PPT (PDF due 24 Dec per planning notes) and registration (22 Dec per planning notes); confirm acceptance (20 Dec).
- [ ] Rehearse live demo with venue lighting/table height; test phone stand/angle and ADB connection; have fallback still-image command ready (`--source image --image test_monkey1.jpg ...`) in case phone camera fails on stage.
- [ ] Review `docs/03_models_benchmarks_tests.md` for honest numbers/caveats; decide how to present abstract's 92%/69% vs 416px 94%/62% values.

## 7. Key files quick reference

| Item | Path |
|---|---|
| Main app | `runtime/wildlife_alert.py` |
| Phone camera | `runtime/phone_camera.py` |
| Phone dashboard | `runtime/dashboard.py` |
| Unit tests | `runtime/test_wildlife_alert.py` |
| Repo README | `runtime/README.md` |
| Docs index | `runtime/docs/README.md` |
| Latency report | `runtime/docs/04_latency_reduction.md` |
| Final abstract `.docx` | `YSS_2026_Extended_Abstract_Wildlife_Intrusion_Detection_and_Alert_System.docx` |
| Abstract figures | `figures/fig1_architecture.png`, `fig2_preliminary_detection.png` |
| Live evidence (pre-fix run) | `runtime/logs/alerts.csv`, `runtime/snapshots/` |
| Append-only frame/event logs (new runs) | `runtime/logs/frames.jsonl`, `runtime/logs/events.jsonl` |
| Monkey test images | `runtime/test_monkey1.jpg`, `test_monkey2.jpg` |
| Human test image | `a human-only test photo (not included)` |
