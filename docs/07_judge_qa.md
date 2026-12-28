# 07 — Judge Q&A Preparation

Use this as a rehearsal sheet for YSS-2026. Answer in **20–30 seconds**, then point to evidence (live demo, `logs/alerts.csv`, snapshot, dashboard, or tests). Do not overclaim: the controlled tabletop trials and real-field testing are **not completed yet**.

## 1. 30-second project pitch

> We built a low-cost wildlife early-warning system that reuses a spare Android phone as the camera and an ordinary laptop for local YOLOv8n inference. The phone sends 640×480 video over USB ADB; the laptop detects animals with ONNX Runtime, confirms a target in 3 of the last 5 frames, and raises a local visual + animal-sound alert with a CSV log and annotated snapshot. Humans never trigger alerts. On our test laptop, Monkey Watch runs around 15 FPS with about 0.4–0.6 s end-to-end latency. We have preliminary image and live-camera validation; controlled tabletop trials and real-field testing are the next step.

## 2. Numbers to memorize

| Item | Honest value |
|---|---|
| Phone / laptop | Android phone A, Android 16 / Intel laptop CPU, standard laptop RAM, no discrete GPU |
| Camera stream | 640×480 @ 15 FPS over USB ADB (`scrcpy --video-source=camera` + `ffmpeg`) |
| Startup | ~5–7 s camera warm-up; initial burst discarded |
| End-to-end latency | ~0.4–0.6 s measured against a live millisecond clock |
| Monkey inference | ~22–34 ms/frame at 416 px (3 threads, spinning off) |
| COCO inference | ~63–97 ms/frame at 640 px depending on threads/load |
| Monkey Watch throughput | ~15.2 processed FPS in the post-fix live test |
| Expo Mode throughput | ~5–9 FPS (two models per frame; depends on laptop load) |
| CPU after latency fix | ~0.9 core total (before fix: ~470%, all cores saturated) |
| Still-image accuracy | `test_monkey1.jpg`: 94% @416, 92% @640; `test_monkey2.jpg`: 62% @416, 69% @640 |
| Live phone detection | `Monkey 76%`, 30 ms processing latency (phone aimed at a laptop screen, not a field test) |
| Human suppression | COCO `person 90%` / `person 38%` ignored; 0 alerts; empty CSV |
| Expo checks | Monkey 94%, cow 88%, elephant 87%; human photo 0 alerts |
| Model size | YOLOv8n, ~3.2 M parameters, ~12 MB ONNX, ~8 GFLOPs |
| Alert rule | Target in ≥3 of last 5 processed frames; per-species 10 s cooldown (5 s optional) |
| Tests | 10/10 on `expo-mode`; 6/6 on `main` |

## 3. Questions by category

### A. Problem and motivation

1. **What problem are you solving?**
   Human–wildlife conflict, especially crop raiding by monkeys in Nepal. Smallholder farmers lose income and resort to labour-intensive guarding; commercial camera traps/cloud systems are expensive and need dedicated hardware or internet. We provide low-cost, local early warning using devices people already own.

2. **Why monkeys?**
   In the Kaski/Tanahun community-forest study, rhesus monkeys were the most common crop raiders and accounted for **74% of crop damage**, with losses averaging **17% of household income**. Monkeys are also a familiar, visible target for a school prototype.

3. **Why Nepal?**
   Rural livelihoods depend on crops, and human–wildlife conflict is a documented problem. Many households and schools already have a spare smartphone and a laptop, so the incremental hardware cost can be near zero.

4. **Who is the user?**
   Smallholder farmers, schools, and community forest groups. The system is an **early-warning aid**, not a barrier or deterrent. It tells users when a target animal is present so they can respond.

5. **Why not just use scarecrows, guards, or stones?**
   Those are labour-intensive, reactive, and only partially effective. Our system watches continuously and alerts when a target species is actually detected, so guarding effort can be targeted.

6. **Why not use commercial camera traps?**
   Camera traps mostly record footage for later review; they do not give a real-time species-specific alert. Commercial AI/cloud systems add hardware, connectivity, and subscription costs. We reuse a phone and laptop and process everything locally.

7. **What is your measurable goal?**
   Planned controlled trials: detect a target within 2 m in bright indoor light with ≥90% success, median alert latency below 1 s, and few false alerts after 3-of-5 confirmation. We have preliminary engineering validation; the full controlled trial is still to be completed.

8. **Why is this important now?**
   Human–wildlife conflict is ongoing, and small YOLO models now run fast enough on ordinary CPUs. That makes a local, offline, low-cost warning system feasible without cloud AI.

### B. Novelty and comparison

9. **Isn’t this just YOLO?**
   We use an off-the-shelf YOLOv8n detector; we did **not** invent a new network. Our contribution is the complete low-cost system: phone-as-camera over ADB, switchable profiles, 3-of-5 confirmation, human suppression, local alerts/logging, latency engineering, and an honest evaluation. Be upfront about that distinction.

10. **What is new compared with a phone camera app?**
    The phone is only a camera; no app is installed and no inference runs on it. The laptop does all detection locally, with no cloud, and produces a species-specific alert, CSV row, and annotated snapshot.

11. **What is new compared with a normal camera trap?**
    Real-time species-specific alerting rather than post-hoc footage. The trade-off is that our prototype is not weatherproof, not night-rated, and not a replacement for a rugged commercial camera trap.

12. **What is new compared with commercial AI cameras?**
    Offline operation, no subscription, and reuse of existing hardware. Commercial products are more polished and rugged; we are a low-cost research prototype.

13. **Why two profiles?**
    Monkey Watch is the primary custom model (`Monkey`/`Human`). Animal Watch uses COCO YOLOv8n restricted to `cow` and `elephant`. This shows the same pipeline can be reconfigured for different target species while keeping humans out of alerts.

14. **Why Expo Mode?**
    It is a simplified expo demo limited to Monkey, Cow, and Elephant, with recorded animal sounds and a small local dashboard. It is not the core research claim; it makes the system understandable and engaging for visitors.

15. **What is the scientific contribution?**
    An empirical evaluation of a phone-as-camera + laptop YOLOv8n pipeline under distance, lighting, and input-size changes, plus the engineering of a bounded-latency local alert system. Current results are preliminary; the controlled trials are planned.

16. **What is the engineering contribution?**
    The ADB/scrcpy camera pipeline, a two-frame bounded buffer that drops stale frames, disabling ONNX Runtime spin-waiting, the 3-of-5 confirmation logic, human suppression, local logging/snapshots, and the optional dashboard.

17. **Why should judges care?**
    It is a working, reproducible, low-cost prototype for a real problem, with honest limitations. It shows how existing devices plus small local models can provide useful early warning without cloud infrastructure.

### C. System and technical choices

18. **Walk us through the pipeline.**
    Phone camera → `scrcpy --video-source=camera` → `ffmpeg` → bounded two-frame buffer → YOLOv8n ONNX Runtime on the laptop → profile target/ignored filtering → 3-of-5 tracker → alert (banner + animal sound), CSV row, and annotated JPEG snapshot.

19. **Why use a phone as the camera?**
    A phone is already owned, has a good camera, and needs no dedicated camera hardware. The laptop supplies the compute, display, and storage.

20. **Can the phone do both camera and inference? If so, why is it slow and what are the effects?**
    Yes, technically. A native Android app could capture with CameraX and run a small YOLOv8n model locally. We explored phone-side inference earlier, but **not** as a same-phone camera+inference app: in that test, frames came from the laptop webcam over ADB to the phone. On our Android phone A, 416 px CPU inference was ~128 ms/frame and only ~5 FPS end-to-end; 320 px was ~94 ms/~4.7 FPS; 640 px was ~282 ms/~2.5–3 FPS. A Android phone B was much faster (416 px ~28 ms, ~11–13 FPS), but it is not our target device. The phone is slower because the CPU, memory bandwidth, camera/ISP pipeline, display, and Android runtime all compete; there is no active cooling, so sustained runs heat up and throttle; the battery drains; and these FP32 ONNX models on CPU are not as efficient as the laptop. NNAPI was actually slower for these models (~543 ms at 640 px). Effects: lower FPS and higher latency, so 3-of-5 confirmation takes longer and brief animal appearances can be missed; thermal throttling can make performance drop further; long runs are less stable; and logging/display/dashboard are harder without a laptop. That is why the final design keeps the phone as the camera and puts inference on the laptop (~15 FPS, ~0.5 s end-to-end, easier logging). A phone-only version would need a native app, a 320 px or quantized model, and GPU/NPU delegates — future work.

21. **Why ADB and scrcpy instead of an IP-camera app?**
    No phone app installation, stable USB connection, and low latency. MJPEG URL, webcam, and still-image sources remain supported as fallbacks. The abstract mentioned an MJPEG app; this is an implementation refinement.

22. **Why USB instead of Wi-Fi?**
    USB avoids Wi-Fi jitter, dropouts, and phone-sleep issues at the expo. Wireless ADB remains the backup.

23. **What hardware are you using?**
    Android phone A (Android 16) and an Intel laptop CPU laptop with standard laptop RAM and no discrete GPU.

24. **Why 640×480 at 15 FPS?**
    It is enough resolution for tabletop-distance detection while keeping bandwidth and latency low. Higher resolution would increase accuracy potential but also processing and transport cost.

25. **How does the alert work?**
    A red on-screen banner and bounding box, an animal sound clip (no beep on the expo branch), one CSV row, and one annotated JPEG snapshot. The optional local dashboard shows FPS, latency, counts, alerts, and the latest snapshot.

26. **What is 3-of-5 confirmation?**
    A species must appear in at least three of the last five processed frames before alerting. This tolerates a missed frame and reduces single-frame false positives; it adds roughly 0.2–0.3 s at 15 FPS and is configurable.

27. **What is the cooldown?**
    A per-species 10-second cooldown prevents alert spam while the animal stays in view. It can be reduced to 5 s for a busy expo.

28. **How do you handle humans?**
    `Human`/`person` are excluded from the tracker and never trigger alerts. Their boxes are hidden by default so a crowded hall stays clean; `--show-ignored` draws them grey for the human-challenge demo. Internally, Expo Mode still uses person detections to suppress overlapping monkey false positives.

29. **What if multiple animals appear?**
    The tracker and cooldown are per species, so multiple target species can alert. We do not identify individual animals or count unique individuals; session counts are alert events, not a census.

30. **What happens if the laptop cannot keep up?**
    The camera reader uses a bounded two-frame buffer and drops stale frames, so latency stays bounded instead of growing. FPS falls, but the view remains current.

31. **What about camera startup?**
    The phone camera takes about 5–7 s to start; the app discards the initial warm-up burst. The demo waits for “Phone camera ready” before presenting.

32. **What happens if the camera or ADB fails?**
    The app reports the error; the demo fallback is the still-image source or a pre-recorded video. Wireless ADB is the backup connection.

### D. Models and data

33. **What models do you use?**
    YOLOv8n. The custom monkey model has classes `Monkey` and `Human` and is exported at 320, 416, and 640 px. Animal Watch uses COCO YOLOv8n at 640 px, restricted to `cow` and `elephant`.

34. **Did you train the model? Who built it?**
    No, we did not train either model. The YOLOv8 architecture/framework is from Ultralytics (Jocher, Chaurasia & Qiu, 2023). The COCO model is a pre-exported YOLOv8n ONNX from the public HuggingFace repo `SpotLab/YOLOv8Detection`, trained on COCO. The monkey model weights come from the public HuggingFace repo `priencelucifer/MONKEY_DETECTION_YOLOV8`; we do not have the uploader's training details and did not verify their dataset. We exported that monkey `.pt` locally to ONNX at 320/416/640 px using Ultralytics. Our contribution is the system integration, alert logic, latency engineering, and evaluation; training/fine-tuning on local Nepali data is future work.

35. **Why YOLOv8n?**
    It is small, fast on CPU, easy to export to ONNX, and gives a good speed/accuracy trade-off for a laptop-only system. It is not necessarily the best possible detector.

36. **How big is the model?**
    About 3.2 M parameters, ~12 MB ONNX, ~8 GFLOPs. No PyTorch is needed at runtime; we use ONNX Runtime, OpenCV, and NumPy.

37. **What data was used?**
    The custom monkey model comes from a public HuggingFace model; Animal Watch uses COCO. We have **not** collected a Nepali field dataset yet, which is a limitation and a domain-shift risk.

38. **Why 416 px?**
    It is the recommended speed/accuracy point: ~22–34 ms/frame on our CPU. 320 px is faster but less accurate; 640 px is slower (~63–97 ms for COCO) but can help on harder images.

39. **Why COCO?**
    It is readily available and covers many common animals (dog, cat, bird, cow, elephant, sheep, horse, bear, zebra, giraffe), but our Animal Watch profile deliberately filters it to `cow` and `elephant`. It does **not** cover local wildlife such as leopard, wild boar, deer, or rhino; those need a custom dataset.

40. **Can it detect Nepali wildlife?**
    Monkeys use the custom model; cows and elephants are in COCO. Leopards, wild boars, deer, and rhinos are not supported yet. We should not claim broad wildlife coverage.

41. **How accurate is it?**
    Preliminary only: 94% and 62% on two monkey photos at 416 px; 92% and 69% at 640 px; live phone test 76%. These are not field accuracy numbers, and the sample is tiny.

42. **What about false positives?**
    The small monkey model can misclassify out-of-domain images: a COCO person photo scored `Monkey 65%` at low confidence, and COCO scored a monkey photo as `bear 59%`. Expo Mode raises the monkey threshold to 0.70 and suppresses overlapping monkey boxes when COCO sees cow/elephant/person. It is mitigation, not a guarantee.

43. **Did you compare other models?**
    We compared monkey input sizes (320/416/640) and COCO at 640, but not other architectures such as YOLOv8s or YOLO11. That is future work.

44. **Are the confidence scores calibrated?**
    No. They are model scores, not guaranteed probabilities. We choose thresholds empirically (`--conf 0.40` default, 0.50 for demos, 0.70 for Expo monkey).

45. **What about quantization or pruning?**
    Not used yet. INT8 quantization and pruning are possible future optimizations for lower-power edge devices.

46. **What about model licensing?**
    We use open-source tools and public model exports. Before releasing code publicly, we should verify the Ultralytics/HuggingFace licenses. For the school prototype, we are using them for evaluation.

### E. Experiments, results, and validation

47. **What experiments have you actually run?**
    Unit tests; still-image detection on monkey, cow, elephant, and human photos; human-suppression checks; live phone clock-latency tests; a live Monkey 76% detection; and Expo smoke tests. The controlled tabletop trials are **not completed**.

48. **What are your headline results?**
    94%/62% on two monkey photos at 416 px; ~0.4–0.6 s end-to-end latency; ~15.2 processed FPS for Monkey Watch; ~0.9 core CPU; human photo 0 alerts; Expo monkey/cow/elephant alerts at 94%/88%/87%; 10/10 tests on the expo branch.

49. **Did you run the planned 20 positive and 15 negative trials?**
    Not yet. The abstract planned 20 positive trials (0.5 m/2.0 m × bright/dim × 5 repeats) and 15 negative trials (5 empty, 5 human-only, 5 non-target), plus a 416 vs 640 comparison and a secondary-animal pilot. We should present current work as preliminary engineering validation and list the trials as the next step.

50. **What metrics will those trials produce?**
    Detection success rate, false-alert rate, confidence, processed FPS, and median end-to-end alert latency, with distance, lighting, and input size as variables.

51. **How did you measure end-to-end latency?**
    The phone camera pointed at a laptop screen showing a live millisecond clock. We compared the saved phone frame's clock reading with the host timestamp: about 0.44 s, 0.53 s, and 0.68 s in three checks, i.e. roughly 0.4–0.6 s. This is a practical prototype measurement, not lab-grade instrumentation.

52. **How do you measure FPS?**
    Processed frames divided by elapsed time, smoothed for display. Monkey Watch reached 15.2 processed FPS in the post-fix live test. Expo Mode is slower because it runs two models per frame.

53. **Why is Expo Mode slower?**
    It runs the monkey model and the COCO model on every frame. Under browser/CPU load we saw ~4–6 FPS; in later smoke tests ~8.7–9.4 FPS. Closing heavy apps helps. It is a demo mode, not the performance headline.

54. **What is your baseline?**
    Manual guarding/scarecrows and commercial camera traps/cloud systems, compared qualitatively. We have not run a formal head-to-head benchmark; that is future work.

55. **Did you ablate 3-of-5 confirmation?**
    Not yet. A useful future experiment is 1-of-1 vs 3-of-5 to quantify the false-alert/latency trade-off.

56. **Is your result statistically significant?**
    We cannot claim that yet. Current results are single images and short live runs; the controlled trials with repeats are needed.

57. **Have you tested real monkeys?**
    No. Live tests used a phone aimed at a laptop screen showing a monkey image, plus printed/cutout images. Real-monkey field testing is future work, and we should say so clearly.

58. **What about distance and lighting?**
    Planned variables: 0.5 m and 2.0 m, bright and dim indoor lighting. They are not yet completed, so we should not quote field range or night accuracy.

59. **What about 416 vs 640?**
    On our two photos, 640 was slightly better on the harder image (69% vs 62%) and slightly worse on the easier one (92% vs 94%), but the sample is too small to generalize. 416 is the recommended default for speed.

60. **What about the live phone test?**
    The phone detected `Monkey 76%` with 30 ms processing latency, but it was aimed at a laptop screen, not a real monkey. It validates the pipeline, not field accuracy.

61. **Can someone reproduce your work?**
    Yes, the repo has requirements, run commands, tests, model hashes, and docs. The models are pre-exported ONNX files; the main app is `wildlife_alert.py`. We should make the final evidence folders clean before the summit.

62. **What do the logs contain?**
    `alerts.csv` has timestamp, event ID, profile, species, confidence, latency, frame index, and snapshot path. `snapshots/` has annotated JPEGs. The optional dashboard reads these locally.

63. **What do the unit tests cover?**
    3-of-5 confirmation, cooldown/re-arm, human/empty never triggering, CSV + snapshot, profile class rules, monkey inference, Expo ensemble + human suppression, recorded sound assets, dashboard state, and hidden ignored boxes. 10/10 pass on `expo-mode`.

64. **What failure cases have you seen?**
    Out-of-domain false positives, COCO misclassifying a monkey photo as `bear`, low-light/distance not yet evaluated, camera startup delay, and ADB/phone-sleep issues. We document these rather than hiding them.

### F. False alarms, limitations, and ethics

65. **What is your biggest limitation?**
    No real-field or completed controlled tabletop trial, and the small custom model has domain-shift false positives. The system is a promising prototype, not a validated deployment.

66. **Is it accurate enough to deploy?**
    Not yet. We have preliminary image/live-camera validation. Deployment needs controlled trials, local data, night/weather testing, and user feedback.

67. **What about false negatives?**
    They are possible, especially with occlusion, distance, low light, or unusual poses. 3-of-5 adds a small delay and can miss brief appearances; threshold tuning is a trade-off.

68. **What about alert fatigue?**
    3-of-5 confirmation, per-species cooldown, and confidence thresholds reduce spam. We have not done a user study; that is future work.

69. **What about privacy?**
    All processing and storage are local; there is no cloud service and no facial recognition. Snapshots can still contain people, so a real deployment needs signage, consent, and a data-retention policy.

70. **What about ethics and animal welfare?**
    The system is alert-only and non-harmful; it does not trap, scare, or deter animals. Any future deterrent would need supervision, legal review, and animal-welfare consideration.

71. **What about laws and permissions?**
    Field deployment would need community/forest authority permissions and compliance with wildlife law. We have only used images and indoor tests so far.

72. **Is the model biased?**
    Yes, potentially: it is trained on a public dataset, not Nepali field images. Local species, coats, lighting, and camera angles may differ. A local dataset and fine-tuning are needed.

73. **Could it create a false sense of security?**
    It is an early-warning aid, not a barrier. Users still need vigilance and other coexistence measures. We should state that clearly.

74. **What if a person carries a monkey picture?**
    It could trigger; the system detects visual patterns, not intent. The demo uses cards and explains this limitation. Human faces/people themselves are ignored.

75. **What if there are many people at the expo?**
    Person boxes are hidden by default, and people never alert. Internally, Expo Mode still uses person detections to suppress overlapping monkey false positives.

76. **What about data retention?**
    Logs and snapshots stay on the laptop. A deployment should define who can access them and when to delete them; we have not built an automatic retention policy.

77. **What about cybersecurity?**
    The demo is local over USB ADB, with no cloud connection. ADB debugging is powerful, so a deployment should use a dedicated device and restrict physical/network access.

### G. Deployment, cost, and future work

78. **What does it cost?**
    If a phone and laptop are already owned, the incremental hardware cost is near zero. We have not completed a formal BOM or cost comparison; commercial camera traps/cloud systems need dedicated hardware, connectivity, and subscriptions. We should present this as a low-cost design goal, not a precise price claim.

79. **Who pays for it?**
    Potentially the farmer, school, or community group. Because it reuses existing devices, the barrier is lower than dedicated systems. A future study should examine affordability and shared ownership.

80. **What about power?**
    The laptop and phone need charging. A power bank or solar setup is possible future work; we have not measured long-duration power consumption.

81. **Does it need internet?**
    No. Inference, alerts, logs, and snapshots are local. Only the optional dashboard is a local web page; it does not require cloud access.

82. **What about rain, dust, and heat?**
    The prototype is indoor/tabletop. A field version needs a weatherproof enclosure, lens protection, and thermal testing.

83. **What about night?**
    Not evaluated. The current camera needs light; future work includes low-light models, IR illumination, or a different sensor.

84. **What about range?**
    The planned trials use 0.5 m and 2.0 m. We have not established a field range; it depends on resolution, lighting, animal size, and camera placement.

85. **Can it run on a Raspberry Pi or Jetson?**
    Possibly, but we have not tested it. The current system uses a laptop because it is already owned and provides display/storage. A low-power edge version is future work.

86. **Can it handle multiple cameras?**
    Not currently. One laptop processes one stream; multiple cameras would need more compute or a scheduler. That is a scaling question for future work.

87. **What about maintenance and updates?**
    The phone stand, lens, cable, and software need periodic checks. Model updates would be manual/offline; a future version could support managed updates.

88. **How would a farmer use it?**
    Mount the phone, start the laptop app, and respond to the local banner/sound. A future version needs local-language UI, simple controls, and user training.

89. **Could it alert a remote farmer?**
    Not yet; alerts are local to the laptop. A future local-network or SMS/phone notification could be added, but we have not implemented it.

90. **Is it open source?**
    The project code and docs are available in the local repo; we have not published a public release. Before release, we should check third-party model/library licenses.

91. **What would you do with more time?**
    Complete the controlled trials, collect local Nepali field data, fine-tune the monkey model, test night/weather/range, try a low-power edge device, and run a user/community study.

92. **What is the next milestone?**
    The controlled tabletop evaluation: 20 positive and 15 negative trials, 416 vs 640 comparison, and the secondary-animal pilot, with detection rate, false-alert rate, FPS, and latency.

### H. Demo, team, and meta questions

93. **Why should this project win?**
    It addresses a real Nepal problem with a working, low-cost, offline prototype; it is reproducible and honestly evaluated; and it shows how existing devices plus small local models can provide useful early warning. We are clear about what is not yet validated.

94. **What was the hardest part?**
    The latency bug: ONNX Runtime spin-waiting plus an unbounded frame queue caused a 2–3 minute lag and ~470% CPU. Fixing it with a bounded two-frame buffer, disabling spin-waiting, and variable-frame-rate decoding brought latency to ~0.5 s and CPU to ~0.9 core.

95. **What did you learn?**
    System integration matters as much as the model: camera transport, queueing, CPU scheduling, and alert logic determine whether a detector is usable. We also learned to report limitations honestly.

96. **Who did what?**
    Prepare a truthful one-line split before the expo. Example structure: both students shared design, coding, testing, and documentation; one led the model/camera pipeline and the other led alert logic/logging/evaluation. Only claim what you actually did.

97. **What did you build versus use?**
    We used open-source YOLOv8n models, ONNX Runtime, OpenCV, scrcpy, and ffmpeg. We built the integration, camera pipeline, profile/alert logic, confirmation/cooldown, logging/snapshots, dashboard, and evaluation scripts.

98. **Did you use AI tools?**
    Answer according to YSS rules and be honest. If yes, explain what you used them for and how you verified the output. Do not claim AI-generated work as entirely your own.

99. **What if the live demo fails?**
    Fall back to the still-image commands, a pre-recorded demo video, or the dashboard/logs. Reconnect ADB, check the phone is awake, close other camera apps, and restart. We have a checklist for this.

100. **What if you don’t know an answer?**
    Say: “We haven’t tested that yet; it’s a limitation/future work.” Then give the closest evidence you do have. Do not invent numbers.

## 4. Trap questions — answer honestly

- **“Is this just YOLO?”** → “Yes, we use an off-the-shelf YOLOv8n; our work is the low-cost system, alert logic, latency engineering, and evaluation.”
- **“Did you train it?”** → “No, we used pre-trained/exported models. Local fine-tuning is future work.”
- **“Have you tested real monkeys?”** → “Not yet; live tests used images/screens. Field trials are the next step.”
- **“What is your accuracy in the field?”** → “We don’t have a field accuracy number yet; our preliminary image results are 94%/62%, and we clearly label them as preliminary.”
- **“Why does the abstract mention MJPEG/beep/5 animals?”** → “The abstract was written before implementation. We refined the camera transport to ADB/scrcpy, restricted Animal Watch to Cow and Elephant, and the expo branch uses animal sounds instead of a beep. The report/PPT will state these differences.”
- **“What is the actual cost?”** → “The design goal is reuse, so incremental hardware cost is near zero if a phone and laptop are already owned. We have not completed a formal cost analysis.”
- **“Is 0.5 s fast enough?”** → “For early warning, yes; it is not a <100 ms safety-critical control loop.”
- **“What about night/rain?”** → “Not tested; the current prototype is indoor/tabletop. Weatherproofing and low-light sensing are future work.”
- **“Why not use a Raspberry Pi?”** → “A laptop is already owned, faster, and easier for display/logging. A low-power edge version is future work.”
- **“What is the biggest weakness?”** → “No field/controlled trial yet, plus domain shift in the small monkey model. We are not hiding that.”

## 5. If you don’t know

Use one of these, then stop:

- “We haven’t measured that yet; it’s on our future-work list.”
- “That’s a limitation of the current prototype; here’s what we did test.”
- “I don’t want to guess a number; I can show you the evidence we do have.”
- “That’s a good question for our next trial; we’ll add it to the evaluation.”

## 6. Last-minute checklist

- [ ] Rehearse the 30-second pitch and the 2-minute demo.
- [ ] Know the five numbers: **94%/62%**, **~0.5 s**, **~15 FPS**, **3-of-5**, **10 s cooldown**.
- [ ] Be able to explain **why** each number is preliminary or measured.
- [ ] Have the fallback still-image command ready.
- [ ] Keep the phone awake, close other camera apps, and use USB ADB.
- [ ] Open `logs/alerts.csv`, a snapshot, and the dashboard before judging starts.
- [ ] Agree on a truthful team-role answer.
- [ ] Say “we have not completed the controlled trials yet” before a judge asks.
