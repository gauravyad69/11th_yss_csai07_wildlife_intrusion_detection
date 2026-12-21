# 06 — Expo Mode (branch `expo-mode`)

Created **22 December 2026** on git branch **`expo-mode`** (baseline branch: `main`).
This branch adds a simplified, spoken-alert demo mode for the school expo.

## What Expo Mode does

- **Exactly three animals:** `Monkey`, `cow`, `elephant`.
  - `Monkey` comes from the custom `monkey_yolov8n_416.onnx` model.
  - `cow` and `elephant` come from COCO `yolov8n.onnx` (640 px).
- **Human/person never alerts:** `Human` (custom model) and `person` (COCO) are
  drawn grey as ignored and excluded from alert tracking.
- **Spoken alerts instead of beep:** on a confirmed detection the app plays a
  **recorded clip** for the species (`monkey.mp3`, `cow.mp3`, `elephant.mp3`,
  copied from `/path/to/animals/` into `assets/expo_sounds/`). Non-WAV
  clips are converted once with `ffmpeg` to cached WAV files in
  `/tmp/wildlife_alert_speech/` and played through `paplay` / `pw-play` /
  `aplay`. If no recorded clip exists for a species, it falls back to offline
  `espeak-ng` TTS (`"<Animal> detected"`). Speech runs on a background worker
  so it does not block inference or the camera loop; terminal bell is the
  final fallback if audio tools are missing. Use `--sound-dir DIR` to point to
  another folder of `<animal>.mp3`/`.wav` clips (for example
  `--sound-dir /path/to/animals`).
- **False-positive guard for Expo:** the small monkey model can mistake
  out-of-domain images for `Monkey` (e.g. the elephant cutout was scored
  `Monkey 92%` and the COCO person photo `Monkey 65%`). In Expo Mode:
  - `Monkey` must reach **≥ 0.70** confidence (`primary_min_conf=0.70`).
  - A `Monkey` box is dropped if it overlaps (IoU ≥ 0.35) a COCO `cow`,
    `elephant`, or ignored `person` box with confidence ≥ 0.50.
- **Profile and hotkey:** profile key `expo`, label `Expo Mode`; press **E**
  in the video window to switch to it (`M` Monkey, `A` Animal, `E` Expo,
  `S` snapshot, `Q`/`Esc` quit).
- **Flags:** `--expo` selects Expo Mode; `--voice` enables spoken alerts on any
  profile; `--voice-rate` sets espeak speed (default 150); `--sound-dir`
  selects recorded clip folder (default `assets/expo_sounds`); `--no-sound`
  disables all audio.

## Run commands

```bash
cd runtime

# Live expo demo (phone camera over USB ADB, spoken alerts)
.venv/bin/python wildlife_alert.py --expo

# Faster re-alerting during a busy expo booth
.venv/bin/python wildlife_alert.py --expo --cooldown 5

# Offline / no-phone smoke test (Monkey)
.venv/bin/python wildlife_alert.py --expo --source image --image test_monkey1.jpg \
  --max-frames 8 --no-display

# Cow and Elephant cutouts
.venv/bin/python wildlife_alert.py --expo --source image --image /path/to/animals/cow_nobg.png \
  --max-frames 8 --no-display
.venv/bin/python wildlife_alert.py --expo --source image --image /path/to/animals/elephant_nobg.png \
  --max-frames 8 --no-display

# Human suppression check (0 alerts)
.venv/bin/python wildlife_alert.py --expo --source image --image /path/to/human_test.jpg \
  --max-frames 8 --no-display --log-dir /tmp/expo_human/logs --snapshot-dir /tmp/expo_human/snapshots
```

## Verified results on this laptop (22 Dec 2026)

| Test | Result |
|---|---|
| `test_monkey1.jpg` | `Monkey 94%`, alert on frame 3, CSV + snapshot, spoken alert |
| `/path/to/animals/cow_nobg.png` | `cow 88%`, alert, CSV + snapshot |
| `/path/to/animals/elephant_nobg.png` | `elephant 87%`, alert, CSV + snapshot; monkey false positive suppressed |
| `human-only test photo` | `person 90%` ignored, 0 alerts, header-only CSV |
| Recorded clips | `monkey.mp3` (1.20 s), `cow.mp3` (1.12 s), `elephant.mp3` (1.36 s) in `assets/expo_sounds/`; converted to cached WAV and played with `paplay` |
| Unit tests | 8/8 passing (Expo profile target/ignored class + ensemble human-suppression + recorded clip asset checks included) |

**Performance note:** Expo Mode runs two models sequentially (monkey 416 px +
COCO 640 px), so it is slower than single-model Monkey Watch. In smoke tests
under current background CPU load it ran around **4–6 FPS** (processing latency
~180–280 ms/frame). Close heavy browser tabs before the expo; 3-of-5
confirmation means a held card still alerts in roughly half a second to a
second.

## Expo ideas (ideas only — not implemented)

### Booth and demo flow
1. **Three-card flip demo:** print/lasercut A4 or A5 cards for Monkey, Cow,
   Elephant. Hold each card steady for ~2 seconds, then swap. Keep the card
   large and centered; avoid other animal pictures in the background.
2. **Human challenge:** invite visitors to wave at the camera — show the grey
   `person (ignored)` box and explain that humans never trigger an alert.
3. **"Try to fool it" honesty corner:** show a random object, a human photo, or
   an unusual angle and explain false positives/confidence thresholds. Judges
   appreciate honest limitations.
4. **Guess-before-it-speaks game:** ask the visitor which animal they think the
   laptop will announce; the spoken alert reveals the answer.
5. **30-second pitch script:** phone camera → laptop YOLOv8 → 3-of-5
   confirmation → spoken alert + CSV/snapshot; no cloud, no dedicated camera.
6. **Snapshot wall / mini gallery:** the app saves an annotated JPEG per alert;
   show a folder of visitor snapshots on a second screen or print a few.

### Display and engagement
7. **Fullscreen kiosk look:** launch the video window fullscreen/zoomed with
   `--display-scale 1.8` (or add a kiosk mode later) so passers-by can read the
   FPS/latency bar and alert banner from a distance.
8. **Three-animal legend:** add a simple on-screen strip with icons/names of the
   three supported animals (and a "human = ignored" note). Good code idea for a
   later polish pass.
9. **Live metrics callout:** point at the `FPS` and `ms` display and explain
   the latency fix (2–3 min → ~0.5 s) and why the phone is only a camera.
10. **QR code poster:** link to the project docs/demo video/abstract; put it on
    the poster and a small table stand.
11. **Poster: "No cloud, no extra camera":** three-panel diagram
    Phone → Laptop YOLOv8 → Alert (screen + voice + CSV/snapshot), with cost
    comparison vs. commercial camera systems.
12. **Voice vs. beep comparison:** keep `--voice` and beep mode one keypress
    apart in a demo script; ask visitors which gets their attention faster.
13. **Nepali/English bilingual announcements (future idea):** espeak may have
    limited Nepali support; a recorded Nepali phrase per animal or bilingual
    text banner would be more accessible if checked beforehand.
14. **Animal tally/leaderboard:** count alerts per species from `alerts.csv` and
    show "Monkey: 12 | Cow: 9 | Elephant: 7" — easy audience participation.

### Physical setup
15. **Stand and marks:** phone stand/clamp at fixed height, tape marks on the
    table for near/far card distance, plain dark cloth backdrop.
16. **Lighting:** desk lamp or ring light from the front; avoid strong window
    glare and screen reflections on glossy cards. Matte printouts work better.
17. **Audio:** external speaker if the hall is noisy; test volume before the
    expo; keep `--voice-rate 140–160` for clarity. Have a no-sound fallback.
18. **Power and cable:** USB data cable (already chosen), phone charger/power
    bank, laptop charger, power strip; tape the cable down so nobody trips.
19. **Backup plan:** preloaded images and the `--source image` commands above;
    a short pre-recorded demo video on the laptop; keep the app window and
    terminal ready; close other camera apps and heavy browser tabs.
20. **Crowd control:** a small "please don't touch the laptop" sign; keep the
    phone unlocked/awake; avoid visitors' faces filling the frame if the monkey
    model is sensitive (the overlap/min-confidence guard helps).
21. **Takeaway:** sticker/bookmark or small slip with project name + QR code;
    optional feedback form ("Which animal did you see? Did the alert surprise
    you?").
22. **Volunteer roles:** one person runs cards, one explains the pipeline and
    answers questions, one handles technical recovery if the camera drops.

### Possible future code polish (not done)
23. Kiosk/fullscreen mode and an attract loop ("Show a card to the camera").
24. Per-animal colored borders and big emoji/icon overlay (OpenCV text has no
    color emoji; draw icons or use PIL if needed).
25. Physical status LED / relay or serial trigger for a model "farm gate".
26. Multilingual or pre-recorded natural-voice audio clips instead of espeak.
27. Auto-reset / quick replay button and on-screen event counter.
