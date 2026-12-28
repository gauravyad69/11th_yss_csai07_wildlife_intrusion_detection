#!/usr/bin/env python3
"""Build the condensed 8-slide YSS-2026 Wildlife Intrusion Detection deck.

Seven spoken slides (title + 6 content slides) plus a references backup slide.
Notes are timed for the YSS 5-minute oral presentation (~600 words, ~4.5 min).
"""

from __future__ import annotations

import sys
from pathlib import Path

from pptx import Presentation

sys.path.insert(0, str(Path(__file__).resolve().parent))

from layout_check import WARNINGS, reset_warnings  # noqa: E402
from theme import OUTPUT_PPTX, TEMPLATE  # noqa: E402
import slides_part1 as p1  # noqa: E402
import slides_part3 as p3  # noqa: E402
import slides_short as ss  # noqa: E402

TOTAL = 8

NOTES = {
    1: (
        "Good morning. We are Gaurav Kumar Yadav and Shishir Poudel, mentored by Numkant "
        "Parajuli at St. Lawrence SS/College, Chabahil. We ask whether an idle phone and "
        "ordinary laptop can give affordable, offline early warning of wildlife intrusion "
        "in Nepal."
    ),
    2: (
        "Human–wildlife conflict costs rural livelihoods. In Kaski and Tanahun, rhesus monkeys "
        "caused 74% of crop damage, and affected households lost about 17% of income. In "
        "Kavrepalanchok, macaque damage averaged US$14.9 (about NPR 1,750 at the paper's "
        "exchange rate) per household, or 4.2% of crop income. "
        "Chasing and guarding are reactive; camera traps and cloud systems need dedicated "
        "hardware and internet. Our question: can a spare smartphone as camera and an ordinary "
        "laptop running YOLOv8n give offline, local early warning — with humans never "
        "triggering alerts?"
    ),
    3: (
        "Everything runs locally. A stock Android phone captures 640 by 480 video at 15 FPS "
        "over USB ADB with scrcpy — no phone app installed; wireless ADB is our backup. ffmpeg "
        "decodes frames into a bounded two-frame queue that drops stale frames, with MJPEG, "
        "snapshot, webcam and still-image fallbacks. On the laptop CPU, two pre-exported "
        "third-party YOLOv8n models drive two profiles. Monkey Watch at 416 pixels alerts on "
        "Monkey only and ignores Human. Animal Watch at 640 pixels uses COCO filtered to ten "
        "animals — dog, cat, bird, cow, elephant, sheep, horse, bear, zebra and giraffe — and "
        "ignores person. Only one profile runs at a time. We did not train these models; our "
        "contribution is integration, alert logic, latency engineering and evaluation."
    ),
    4: (
        "Each frame is filtered by profile and a default confidence threshold of 0.40. Human "
        "and person detections never enter the alert tracker. A target must appear in at least "
        "3 of the last 5 processed frames, rejecting single-frame noise from glare, motion or "
        "occlusion; at 15 FPS that takes about 0.13 to 0.2 seconds. A 10-second per-species "
        "cooldown stops repeats. On confirmation we show a banner, play a two-tone beep, "
        "append one CSV row and save an annotated JPEG. All six unit tests pass."
    ),
    5: (
        "These are preliminary feasibility checks, not accuracy. On two photos, Monkey Watch "
        "scored 94% and 62% at 416 px, and 92% and 69% at 640 px. A live phone test detected "
        "Monkey at 76% with 30 ms processing latency and saved a snapshot. A human-only photo "
        "gave person detections at 90% and 38% — both ignored, zero alerts, header-only CSV. "
        "Our biggest finding was latency: live video initially lagged 2–3 minutes and used "
        "~470% CPU because ONNX Runtime threads spin-waited and frames queued without bound. "
        "Disabling spin-waiting and bounding the queue brought it to 15.2 FPS, zero steady "
        "drops, ~0.9 CPU core, and 0.44–0.68 s camera-only, or 0.44–0.53 s with 416 px "
        "inference."
    ),
    6: (
        "Limits first. No real-monkey, farm or controlled tabletop trial has been completed; "
        "live tests were indoors, aimed at a laptop screen. The third-party Monkey/Human model "
        "false-positived on a human photo as Monkey 65% at confidence 0.25 — use 0.5 for demos. "
        "COCO lacks monkeys, wild boars, leopards, deer and rhinos, and misclassified a monkey "
        "photo as bear 59%. This is an alert-only, non-weatherproof prototype. Next: 20 "
        "positive trials across two distances and two lighting levels with five repeats; 15 "
        "negative trials — empty, human-only, non-target; a printed-animal pilot; and 416 "
        "versus 640 px — measuring detection rate, false alerts, FPS and latency."
    ),
    7: (
        "In conclusion, we built a working offline prototype that reuses an idle smartphone "
        "and ordinary laptop, runs YOLOv8n locally, excludes humans from alerts and delivers "
        "sub-second warnings. Preliminary evidence is encouraging, but controlled tabletop "
        "trials and field validation must come next. Thank you — we welcome questions and a "
        "live demo."
    ),
    8: (
        "Backup references for the four sources cited in the talk; not part of the spoken "
        "presentation."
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
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUTPUT_PPTX
    if not TEMPLATE.exists():
        print(f"Template not found: {TEMPLATE}", file=sys.stderr)
        return 1
    reset_warnings()
    prs = Presentation(str(TEMPLATE))
    remove_all_slides(prs)

    p1.slide_title(prs, TOTAL, NOTES[1])
    ss.slide_problem(prs, 2, TOTAL, NOTES[2])
    ss.slide_system(prs, 3, TOTAL, NOTES[3])
    ss.slide_alert_logic(prs, 4, TOTAL, NOTES[4])
    ss.slide_results(prs, 5, TOTAL, NOTES[5])
    ss.slide_limits(prs, 6, TOTAL, NOTES[6])
    ss.slide_conclusion(prs, 7, TOTAL, NOTES[7])
    p3.slide_references(prs, 8, TOTAL, NOTES[8])

    cp = prs.core_properties
    cp.title = "Wildlife Intrusion Detection and Alert System"
    cp.subject = ("Smartphone-as-Camera and Laptop-Based YOLOv8 Inference for Low-Cost Early "
                  "Warning of Monkeys and Selected Animals in Nepal")
    cp.author = "Gaurav Kumar Yadav; Shishir Poudel"
    cp.last_modified_by = "Gaurav Kumar Yadav; Shishir Poudel"
    cp.keywords = "YSS-2026; YOLOv8n; ONNX Runtime; smartphone camera; wildlife; Nepal"
    cp.comments = ("Condensed 8-slide YSS-2026 deck (7 spoken slides + references backup). "
                   "Mentor: Numkant Parajuli. St. Lawrence SS/College, Chabahil, Kathmandu.")

    assert len(prs.slides) == TOTAL, f"expected {TOTAL} slides, got {len(prs.slides)}"
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    spoken_words = sum(len(NOTES[i].split()) for i in range(1, 8))
    print(f"Saved: {out}")
    print(f"Slides: {len(prs.slides)} (7 spoken + 1 references backup)")
    print(f"Spoken notes: {spoken_words} words (~{spoken_words/130:.1f} min at 130 wpm)")
    if WARNINGS:
        print(f"\nFit warnings ({len(WARNINGS)}):")
        for w in WARNINGS:
            print("  -", w)
    else:
        print("Fit checks: all clear")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
