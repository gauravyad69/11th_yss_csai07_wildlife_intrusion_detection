#!/usr/bin/env python3
"""Build the YSS-2026 Wildlife Intrusion Detection presentation from the template."""

from __future__ import annotations

import sys
from pathlib import Path

from pptx import Presentation

sys.path.insert(0, str(Path(__file__).resolve().parent))

from layout_check import WARNINGS, reset_warnings  # noqa: E402
from theme import OUTPUT_PPTX, TEMPLATE  # noqa: E402
import slides_part1 as p1  # noqa: E402
import slides_part2 as p2  # noqa: E402
import slides_part3 as p3  # noqa: E402

TOTAL = 15

NOTES = {
    1: (
        "Good morning. We are Gaurav Kumar Yadav and Shishir Poudel from St. Lawrence SS/College, "
        "Chabahil, Kathmandu, mentored by Numkant Parajuli. Our project is the Wildlife Intrusion "
        "Detection and Alert System: an idle Android smartphone acts only as the camera, while an "
        "ordinary laptop runs YOLOv8n inference locally to give low-cost, offline early warning of "
        "monkeys and selected animals in Nepal. Everything in this deck is our final YSS build on "
        "the main branch; preliminary results are clearly separated from trials still pending."
    ),
    2: (
        "Why does this matter? In community forests of Kaski and Tanahun, rhesus monkeys were the "
        "most common crop raiders, accounting for 74% of crop damage, and affected households lost "
        "about 17% of income (Baral et al., 2021). In Kavrepalanchok, macaque damage to maize and "
        "rice cost an average of US$14.9, or 4.2% of crop income (Koirala et al., 2021). Chasing, "
        "stones and guarding are reactive and labour-heavy; camera traps and cloud systems need "
        "dedicated hardware and connectivity. Our opportunity is simple: many homes and schools "
        "already own a spare smartphone and a laptop."
    ),
    3: (
        "Our research question: can an idle smartphone plus an ordinary laptop deliver low-cost, "
        "offline, local early warning without ever alerting on humans? The four objectives are: "
        "(1) build the local pipeline, (2) provide two switchable profiles, (3) implement "
        "human-safe multi-frame alert logic, and (4) evaluate feasibility honestly. The targets "
        "at the bottom — 90% detection within 2 m, sub-second alert latency and few false alerts — "
        "are what we plan to test; they are not measured results yet."
    ),
    4: (
        "The system has four local stages: the phone camera captures 640 by 480 video at 15 fps; "
        "the laptop runs YOLOv8n on CPU; human/person detections are ignored and targets must "
        "appear in 3 of the last 5 frames with a 10 second species cooldown; then we show a banner, "
        "beep and save a CSV row plus annotated JPEG. Nothing leaves the laptop. One honest "
        "implementation update: the abstract planned a phone MJPEG app, whereas the built system "
        "uses ADB plus scrcpy camera; MJPEG URL remains a supported fallback."
    ),
    5: (
        "This is the transport we actually built. The phone has no app or root; scrcpy records the "
        "camera over ADB to an H.264 Matroska FIFO, ffmpeg decodes with one thread and VFR mode to "
        "a raw-frame FIFO, and a reader thread keeps only the newest frames in a bounded two-frame "
        "queue. That queue is essential: it drops stale frames instead of letting lag accumulate. "
        "Final demo uses a USB ADB cable; wireless ADB is our backup. Camera-only latency measured "
        "0.44–0.68 s against a live clock."
    ),
    6: (
        "Two pre-exported YOLOv8n models drive two profiles. Monkey Watch uses our custom "
        "Monkey/Human model at 416 px; only Monkey alerts and Human is shown grey as ignored. "
        "Animal Watch uses COCO YOLOv8n at 640 px filtered to 10 animals — dog, cat, bird, cow, "
        "elephant, sheep, horse, bear, zebra and giraffe; person is always ignored. The team did "
        "not train these networks: custom weights came from Hugging Face priencelucifer/"
        "MONKEY_DETECTION_YOLOV8 and were exported locally with Ultralytics 8.4.220; the COCO "
        "model came from SpotLab/YOLOv8Detection. Our contribution is integration, profiles, "
        "alert logic, latency engineering and evaluation."
    ),
    7: (
        "For every frame we detect, filter to the active profile, require confidence of at least "
        "0.40, and confirm a target in 3 of the last 5 processed frames. Human and person never "
        "enter the alert tracker. A 10 second per-species cooldown stops repeated alarms. On alert "
        "we show a red banner, play a two-tone 880/1320 Hz beep, append a CSV row and save an "
        "annotated snapshot. Six unit tests pass, covering the tracker, cooldown, human/empty "
        "suppression, CSV and snapshot output, profile rules and model inference."
    ),
    8: (
        "These are preliminary feasibility numbers, not trial accuracy. On single images, the "
        "custom Monkey model found Monkey at 94% and 62% at 416 px, and at 92% and 69% in earlier "
        "640 px verification. A human photo produced person detections at 90% and 38% which were "
        "ignored, giving zero alerts. The live phone test detected Monkey at 76% with 30 ms "
        "processing latency. Note the failure mode: COCO Animal Watch misclassified the monkey "
        "photo as bear 59%, showing the secondary profile is class filtering, not a wildlife model."
    ),
    9: (
        "Our biggest engineering finding was latency. Initially the live video lagged 2–3 minutes "
        "behind real time. Root causes: ONNX Runtime worker threads busy-spun near 100% CPU, the "
        "process used about 470% CPU, and frames were consumed from an unbounded queue while "
        "ffmpeg duplicated frames. We disabled ORT spinning, used 3 threads, added a bounded "
        "two-frame reader queue, used one-thread ffmpeg in VFR mode, and moved the timer after "
        "frame read. Measured against a live millisecond clock, latency is now 0.44–0.68 s "
        "camera-only and 0.44–0.53 s with 416 px inference, flat over time, at 15.2 FPS and about "
        "0.9 CPU core."
    ),
    10: (
        "This evaluation is planned and not yet run. On a tabletop farm model we will run 20 "
        "positive Monkey Watch trials: two distances (0.5 m and 2.0 m) by two lighting conditions "
        "(bright and dim), five repeats each. Fifteen negative trials cover empty scenes, "
        "human-only scenes and non-target objects. A secondary pilot uses printed animal photos, "
        "and a subset compares 416 vs 640 px. We will record detection success, false alerts, "
        "confidence, FPS and median latency using a visible stopwatch and screen recording. "
        "We will report these honestly once completed."
    ),
    11: (
        "We want to be very clear about limitations. There is no real-monkey or farm field trial "
        "yet; live tests aimed the phone at a laptop screen indoors. The small custom model can "
        "false-positive out of domain — a human photo scored Monkey 65% at confidence 0.25. COCO "
        "has no monkeys, wild boars, leopards, deer or rhinos, and misclassified a monkey photo as "
        "bear. This is an alert-only indoor prototype, not weatherproof or night-rated. Latency "
        "around half a second is fine for early warning but not for safety-critical control under "
        "100 ms. USB ADB, keeping the phone awake and one camera process at a time are demo "
        "dependencies."
    ),
    12: (
        "Next steps: complete the 20 positive and 15 negative trials and move to ethical, "
        "non-invasive farm or forest-edge tests; curate local images and fine-tune models for "
        "Nepal species such as leopard, wild boar, deer and rhino; harden the setup with low-light "
        "and night trials, an enclosure, power and an IR-camera option; and explore faster native "
        "streaming plus supervised, non-harmful deterrent research with ethical and legal review. "
        "Near-term priority is simple: run the trials and report both successes and failures."
    ),
    13: (
        "In conclusion, we built a working offline prototype that reuses an idle smartphone as a "
        "camera and an ordinary laptop as the YOLOv8n inference node. It has two switchable "
        "profiles, human-safe 3-of-5 confirmation, banner/beep/CSV/snapshot outputs, a measured "
        "latency of about half a second and 6 of 6 unit tests passing. Preliminary image evidence "
        "is promising, but controlled tabletop trials and field validation are the honest next "
        "step before making claims about farm performance or conservation impact."
    ),
    14: (
        "These are the four references used in the abstract: Baral et al. (2021) and Koirala et al. "
        "(2021) for the Nepal human–wildlife conflict evidence; Jocher, Chaurasia and Qiu (2023) "
        "for Ultralytics YOLOv8; and Lin et al. (2014) for the COCO dataset. We also thank "
        "St. Lawrence SS/College, mentor Numkant Parajuli, teachers, administration, classmates "
        "and supporters."
    ),
    15: (
        "Thank you for your attention. We are happy to take questions — including about the "
        "MJPEG-versus-ADB implementation change, model provenance, the latency fix, or the "
        "planned tabletop trials. Contact: gauravyad2077@gmail.com."
    ),
}


def remove_all_slides(prs: Presentation) -> None:
    sld_id_lst = prs.slides._sldIdLst
    rns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    for sld_id in list(sld_id_lst):
        r_id = sld_id.get(rns + "id")
        prs.part.drop_rel(r_id)
        sld_id_lst.remove(sld_id)


def main() -> int:
    if not TEMPLATE.exists():
        print(f"Template not found: {TEMPLATE}", file=sys.stderr)
        return 1
    reset_warnings()
    prs = Presentation(str(TEMPLATE))
    remove_all_slides(prs)

    p1.slide_title(prs, TOTAL, NOTES[1])
    p1.slide_motivation(prs, 2, TOTAL, NOTES[2])
    p1.slide_objectives(prs, 3, TOTAL, NOTES[3])
    p1.slide_architecture(prs, 4, TOTAL, NOTES[4])
    p1.slide_phone_pipeline(prs, 5, TOTAL, NOTES[5])
    p2.slide_models(prs, 6, TOTAL, NOTES[6])
    p2.slide_alert_logic(prs, 7, TOTAL, NOTES[7])
    p2.slide_prelim_results(prs, 8, TOTAL, NOTES[8])
    p2.slide_latency(prs, 9, TOTAL, NOTES[9])
    p3.slide_planned_trials(prs, 10, TOTAL, NOTES[10])
    p3.slide_limitations(prs, 11, TOTAL, NOTES[11])
    p3.slide_future_work(prs, 12, TOTAL, NOTES[12])
    p3.slide_conclusion(prs, 13, TOTAL, NOTES[13])
    p3.slide_references(prs, 14, TOTAL, NOTES[14])
    p3.slide_thank_you(prs, 15, TOTAL, NOTES[15])

    cp = prs.core_properties
    cp.title = "Wildlife Intrusion Detection and Alert System"
    cp.subject = ("Smartphone-as-Camera and Laptop-Based YOLOv8 Inference for Low-Cost Early "
                  "Warning of Monkeys and Selected Animals in Nepal")
    cp.author = "Gaurav Kumar Yadav; Shishir Poudel"
    cp.last_modified_by = "Gaurav Kumar Yadav; Shishir Poudel"
    cp.keywords = "YSS-2026; YOLOv8n; ONNX Runtime; smartphone camera; wildlife; Nepal"
    cp.comments = ("Built from the official 11th Young Scientists Summit (YSS-2026) PowerPoint "
                   "template. Mentor: Numkant Parajuli. St. Lawrence SS/College, Chabahil, Kathmandu.")

    assert len(prs.slides) == TOTAL, f"expected {TOTAL} slides, got {len(prs.slides)}"
    prs.save(str(OUTPUT_PPTX))
    print(f"Saved: {OUTPUT_PPTX}")
    print(f"Slides: {len(prs.slides)}")
    if WARNINGS:
        print(f"\nFit warnings ({len(WARNINGS)}):")
        for w in WARNINGS:
            print("  -", w)
    else:
        print("Fit checks: all clear")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
