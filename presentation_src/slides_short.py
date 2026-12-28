"""Condensed YSS-2026 presentation slides 2-7 (the 8-slide short deck).

Each slide keeps one idea, large visuals and minimal text. Notes are written
for a ~4.5-5 minute talk; the references slide is a backup slide.
"""

from __future__ import annotations

from components import (
    add_arrow_right, add_content_slide, add_line_h, add_picture_fit, add_rect,
    add_round_rect, add_text,
)
from theme import (
    AMBER, AMBER_SOFT, BORDER, BORDER_SOFT, CYAN, DIM, FIG2, FONT_BODY,
    FONT_TITLE, GREEN, MUTED, PANEL, PANEL_2, PANEL_DEEP, RED, TEXT, WHITE,
)


def slide_problem(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Problem & question: affordable early warning", page, total, notes)

    stats = [
        ("74%", "of crop damage from rhesus monkeys",
         "Most common raiders, Kaski & Tanahun (Baral et al., 2021)."),
        ("17%", "of household income lost to raiding",
         "Average loss for affected households in the same study."),
        ("US$14.9", "mean macaque damage per household",
         "Kavrepalanchok; 4.2% of maize & rice income (≈ NPR 1,750; Koirala et al., 2021)."),
    ]
    xs = [0.45, 3.5367, 6.6233]
    for (value, label, detail), x in zip(stats, xs):
        add_round_rect(s, x, 1.24, 2.9267, 1.32, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Stat card {value}")
        add_rect(s, x + 0.15, 1.37, 0.34, 0.035, fill=AMBER,
                 name=f"Stat accent {value}")
        add_text(s, x + 0.15, 1.44, 2.62, 0.38,
                 [{"text": value, "font": FONT_TITLE, "size": 24, "bold": True,
                   "color": AMBER}], check=True, check_name=f"Stat value {value}")
        add_text(s, x + 0.15, 1.82, 2.62, 0.30,
                 [{"text": label, "font": FONT_BODY, "size": 8.8, "bold": True,
                   "color": WHITE, "line_spacing": 1.0}], check=True,
                 check_name=f"Stat label {value}")
        add_text(s, x + 0.15, 2.12, 2.62, 0.38,
                 [{"text": detail, "font": FONT_BODY, "size": 7.9, "color": MUTED,
                   "line_spacing": 1.02}], check=True, check_name=f"Stat detail {value}")

    # Research question banner
    add_round_rect(s, 0.45, 2.68, 9.10, 0.72, fill=PANEL_2, line=BORDER,
                   radius=0.07, name="Research question panel")
    add_rect(s, 0.47, 2.78, 0.05, 0.52, fill=AMBER, name="RQ accent")
    add_text(s, 0.62, 2.78, 0.98, 0.52,
             [{"text": "RESEARCH\nQUESTION", "font": FONT_BODY, "size": 7.4,
               "bold": True, "color": AMBER, "line_spacing": 1.05}],
             anchor="middle", check=False)
    add_text(s, 1.64, 2.75, 7.74, 0.58,
             [{"text": "Can an idle smartphone + ordinary laptop deliver offline, local early "
                       "warning of monkeys and selected animals — with humans never triggering alerts?",
               "font": FONT_TITLE, "size": 11.4, "italic": True, "color": WHITE,
               "line_spacing": 1.02}],
             anchor="middle", check=True, check_name="Research question")

    # Gap and approach cards
    add_round_rect(s, 0.45, 3.52, 4.46, 1.38, fill=PANEL, line=BORDER,
                   radius=0.06, name="Gap card")
    add_text(s, 0.61, 3.63, 4.10, 0.16,
             [{"text": "THE GAP", "font": FONT_BODY, "size": 7.4, "bold": True,
               "color": RED}], check=False)
    add_text(s, 0.61, 3.82, 4.14, 0.27,
             [{"text": "Current options fall short", "font": FONT_TITLE, "size": 12.5,
               "bold": True, "color": WHITE}], check=True, check_name="Gap heading")
    add_text(s, 0.61, 4.14, 4.14, 0.64,
             [{"text": "Chasing, stones and guarding are reactive and labour-heavy.",
               "font": FONT_BODY, "size": 8.8, "bullet": True, "bullet_indent": 0.14,
               "bullet_color": RED, "color": TEXT, "line_spacing": 1.03, "space_after": 2.0},
              {"text": "Camera traps and cloud systems need dedicated hardware and internet.",
               "font": FONT_BODY, "size": 8.8, "bullet": True, "bullet_indent": 0.14,
               "bullet_color": RED, "color": TEXT, "line_spacing": 1.03}],
             check=True, check_name="Gap bullets")

    add_round_rect(s, 5.09, 3.52, 4.46, 1.38, fill=PANEL, line=BORDER,
                   radius=0.06, name="Approach card")
    add_text(s, 5.25, 3.63, 4.10, 0.16,
             [{"text": "OUR APPROACH", "font": FONT_BODY, "size": 7.4, "bold": True,
               "color": GREEN}], check=False)
    add_text(s, 5.25, 3.82, 4.14, 0.27,
             [{"text": "Reuse devices people already own", "font": FONT_TITLE,
               "size": 12.5, "bold": True, "color": WHITE}], check=True,
             check_name="Approach heading")
    add_text(s, 5.25, 4.14, 4.14, 0.64,
             [{"text": "Smartphone = camera only; laptop = local YOLOv8n CPU inference.",
               "font": FONT_BODY, "size": 8.8, "bullet": True, "bullet_indent": 0.14,
               "bullet_color": GREEN, "color": TEXT, "line_spacing": 1.03, "space_after": 2.0},
              {"text": "Offline, privacy-preserving, alert-only — no cloud or dedicated camera.",
               "font": FONT_BODY, "size": 8.8, "bullet": True, "bullet_indent": 0.14,
               "bullet_color": GREEN, "color": TEXT, "line_spacing": 1.03}],
             check=True, check_name="Approach bullets")

    add_text(s, 0.45, 4.99, 9.10, 0.20,
             [{"text": "Goal: low-cost early warning that households and schools can actually deploy.",
               "font": FONT_BODY, "size": 8.8, "bold": True, "color": AMBER_SOFT,
               "align": "center"}], check=True, check_name="Goal line")
    return s


def slide_system(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "System architecture: offline by design", page, total, notes)

    cards = [
        ("1 · CAPTURE", "Phone camera", AMBER,
         "640 × 480 @ 15 fps; no phone app — USB ADB + scrcpy (wireless backup)."),
        ("2 · INFER", "Laptop CPU", CYAN,
         "YOLOv8n ONNX on CPU; OpenCV + ONNX Runtime. No cloud, no GPU."),
        ("3 · CONFIRM", "Alert logic", GREEN,
         "Profile filter → 3 of last 5 frames → 10 s cooldown; humans excluded."),
        ("4 · ACT", "Warning + log", AMBER_SOFT,
         "On-screen banner, two-tone beep, CSV row and annotated JPEG snapshot."),
    ]
    xs = [0.45, 2.77, 5.09, 7.41]
    for i, ((kicker, head, accent, body), x) in enumerate(zip(cards, xs)):
        add_round_rect(s, x, 1.24, 2.14, 1.32, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Stage {i+1}")
        add_text(s, x + 0.13, 1.35, 1.88, 0.16,
                 [{"text": kicker, "font": FONT_BODY, "size": 7.0, "bold": True,
                   "color": accent}], check=False)
        add_text(s, x + 0.13, 1.53, 1.88, 0.25,
                 [{"text": head, "font": FONT_TITLE, "size": 12.2, "bold": True,
                   "color": WHITE}], check=True, check_name=f"Stage heading {i+1}")
        add_text(s, x + 0.13, 1.80, 1.88, 0.66,
                 [{"text": body, "font": FONT_BODY, "size": 8.0, "color": TEXT,
                   "line_spacing": 1.02}], check=True, check_name=f"Stage body {i+1}")
        if i < 3:
            add_arrow_right(s, x + 2.16, 1.84, 0.14, 0.13, fill=AMBER,
                            name=f"Pipeline arrow {i+1}")

    # Actual phone-to-laptop carrier path
    add_round_rect(s, 0.45, 2.68, 9.10, 0.35, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.04, name="Pipeline strip")
    add_text(s, 0.59, 2.70, 8.82, 0.31,
             [{"runs": [
                 ("ACTUAL PIPELINE   ", {"bold": True, "color": AMBER, "size": 7.0}),
                 ("ADB + scrcpy → ffmpeg → bounded 2-frame queue (drops stale frames)  ·  "
                  "fallbacks: MJPEG, snapshot, webcam, still image", {}),
             ], "font": FONT_BODY, "size": 8.1, "color": TEXT}],
             anchor="middle", check=True, check_name="Pipeline strip text")

    # Profiles
    add_round_rect(s, 0.45, 3.14, 4.46, 1.74, fill=PANEL, line=BORDER,
                   radius=0.06, name="Monkey Watch card")
    add_text(s, 0.60, 3.25, 4.16, 0.16,
             [{"text": "PRIMARY · DEFAULT · 416 px", "font": FONT_BODY, "size": 7.2,
               "bold": True, "color": AMBER}], check=False)
    add_text(s, 0.60, 3.43, 4.16, 0.30,
             [{"text": "Monkey Watch", "font": FONT_TITLE, "size": 16, "bold": True,
               "color": WHITE}], check=True, check_name="Monkey Watch heading")
    add_text(s, 0.60, 3.74, 4.16, 0.22,
             [{"text": "Pre-exported third-party YOLOv8n · classes Monkey / Human",
               "font": FONT_BODY, "size": 8.5, "bold": True, "color": AMBER_SOFT}],
             check=True, check_name="Monkey Watch subtitle")
    add_text(s, 0.60, 4.02, 4.16, 0.78,
             [{"text": "Alerts on Monkey only; Human boxes are shown grey and ignored.",
               "font": FONT_BODY, "size": 8.5, "bullet": True, "bullet_indent": 0.14,
               "bullet_color": AMBER, "color": TEXT, "line_spacing": 1.03, "space_after": 2.0},
              {"text": "Two sample photos: 94% and 62% confidence at 416 px.",
               "font": FONT_BODY, "size": 8.5, "bullet": True, "bullet_indent": 0.14,
               "bullet_color": AMBER, "color": TEXT, "line_spacing": 1.03}],
             check=True, check_name="Monkey Watch bullets")

    add_round_rect(s, 5.09, 3.14, 4.46, 1.74, fill=PANEL, line=BORDER,
                   radius=0.06, name="Animal Watch card")
    add_text(s, 5.24, 3.25, 4.16, 0.16,
             [{"text": "SECONDARY · RECONFIGURABLE · 640 px", "font": FONT_BODY,
               "size": 7.2, "bold": True, "color": CYAN}], check=False)
    add_text(s, 5.24, 3.43, 4.16, 0.30,
             [{"text": "Animal Watch", "font": FONT_TITLE, "size": 16, "bold": True,
               "color": WHITE}], check=True, check_name="Animal Watch heading")
    add_text(s, 5.24, 3.74, 4.16, 0.22,
             [{"text": "COCO YOLOv8n filtered to 10 animals · person ignored",
               "font": FONT_BODY, "size": 8.5, "bold": True, "color": CYAN}],
             check=True, check_name="Animal Watch subtitle")
    add_text(s, 5.24, 4.02, 4.16, 0.78,
             [{"text": "dog · cat · bird · cow · elephant · sheep · horse · bear · zebra · giraffe",
               "font": FONT_BODY, "size": 8.4, "bullet": True, "bullet_indent": 0.14,
               "bullet_color": CYAN, "color": TEXT, "line_spacing": 1.03, "space_after": 2.0},
              {"text": "Class filtering, not a Nepal wildlife detector; COCO lacks monkeys, "
                       "wild boars, leopards, deer and rhinos.",
               "font": FONT_BODY, "size": 8.3, "bullet": True, "bullet_indent": 0.14,
               "bullet_color": CYAN, "color": TEXT, "line_spacing": 1.03}],
             check=True, check_name="Animal Watch bullets")

    add_text(s, 0.45, 4.96, 9.10, 0.19,
             [{"text": "Pre-exported third-party models — not team-trained. Our contribution: "
                       "integration, profiles, alert logic, latency engineering and evaluation.",
               "font": FONT_BODY, "size": 7.7, "italic": True, "color": MUTED,
               "align": "center"}], check=True, check_name="Provenance line")
    return s


def slide_alert_logic(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Alert logic: confirmed & human-excluding", page, total, notes)

    steps = [
        ("STEP 1 · DETECT", "Profile filter", AMBER,
         "Confidence ≥ 0.40. Human / person never enter the alert tracker."),
        ("STEP 2 · CONFIRM", "3 of last 5", CYAN,
         "A target must appear in at least 3 of the last 5 processed frames."),
        ("STEP 3 · COOLDOWN", "10 s / species", GREEN,
         "Prevents repeated alerts from the same visiting target."),
        ("STEP 4 · RESPOND", "Warn + log", AMBER_SOFT,
         "On-screen banner, two-tone beep, CSV row and annotated JPEG snapshot."),
    ]
    xs = [0.45, 2.77, 5.09, 7.41]
    for i, ((kicker, head, accent, body), x) in enumerate(zip(steps, xs)):
        add_round_rect(s, x, 1.24, 2.14, 1.62, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Alert step {i+1}")
        add_text(s, x + 0.13, 1.36, 1.88, 0.16,
                 [{"text": kicker, "font": FONT_BODY, "size": 7.0, "bold": True,
                   "color": accent}], check=False)
        add_text(s, x + 0.13, 1.56, 1.88, 0.28,
                 [{"text": head, "font": FONT_TITLE, "size": 13.2, "bold": True,
                   "color": WHITE}], check=True, check_name=f"Alert step heading {i+1}")
        add_text(s, x + 0.13, 1.90, 1.88, 0.84,
                 [{"text": body, "font": FONT_BODY, "size": 8.1, "color": TEXT,
                   "line_spacing": 1.02}], check=True, check_name=f"Alert step body {i+1}")
        if i < 3:
            add_arrow_right(s, x + 2.16, 1.99, 0.14, 0.13, fill=AMBER,
                            name=f"Alert arrow {i+1}")

    # Why confirmation?
    add_round_rect(s, 0.45, 3.02, 4.46, 1.38, fill=PANEL, line=BORDER,
                   radius=0.06, name="Why 3 of 5 card")
    add_text(s, 0.61, 3.13, 4.10, 0.16,
             [{"text": "WHY 3 OF 5?", "font": FONT_BODY, "size": 7.4, "bold": True,
               "color": CYAN}], check=False)
    add_text(s, 0.61, 3.32, 4.14, 0.27,
             [{"text": "Rejects single-frame noise", "font": FONT_TITLE, "size": 12.5,
               "bold": True, "color": WHITE}], check=True, check_name="Why 3 of 5 heading")
    add_text(s, 0.61, 3.64, 4.14, 0.66,
             [{"text": "Glare, motion or occlusion can cause one-frame false hits. At 15 fps, "
                       "3 hits occur in about 0.13–0.2 s — still well under a second.",
               "font": FONT_BODY, "size": 8.5, "color": TEXT, "line_spacing": 1.03}],
             check=True, check_name="Why 3 of 5 body")

    # Tested / bounded
    add_round_rect(s, 5.09, 3.02, 4.46, 1.38, fill=PANEL, line=BORDER,
                   radius=0.06, name="Tested card")
    add_text(s, 5.25, 3.13, 4.10, 0.16,
             [{"text": "BOUNDED & TESTED", "font": FONT_BODY, "size": 7.4, "bold": True,
               "color": GREEN}], check=False)
    add_text(s, 5.25, 3.32, 4.14, 0.27,
             [{"text": "6 / 6 unit tests pass", "font": FONT_TITLE, "size": 12.5,
               "bold": True, "color": WHITE}], check=True, check_name="Tested heading")
    add_text(s, 5.25, 3.64, 4.14, 0.66,
             [{"text": "Human-only photo: person 90% & 38% ignored → 0 alerts, header-only CSV.",
               "font": FONT_BODY, "size": 8.1, "bullet": True, "bullet_indent": 0.13,
               "bullet_color": GREEN, "color": TEXT, "line_spacing": 1.02, "space_after": 1.5},
              {"text": "Tests cover tracker, cooldown, human/empty suppression, profiles, "
                       "CSV/snapshot and inference.",
               "font": FONT_BODY, "size": 8.1, "bullet": True, "bullet_indent": 0.13,
               "bullet_color": GREEN, "color": TEXT, "line_spacing": 1.02}],
             check=True, check_name="Tested bullets")

    add_round_rect(s, 0.45, 4.54, 9.10, 0.46, fill=PANEL_2, line=BORDER,
                   radius=0.05, name="Safeguard banner")
    add_text(s, 0.61, 4.54, 8.78, 0.46,
             [{"runs": [
                 ("Safeguard:  ", {"bold": True, "color": AMBER, "size": 8.5}),
                 ("Human / person detections are displayed grey as ignored — never counted "
                  "in confirmation history or alerts.", {"color": WHITE, "size": 8.5}),
             ], "font": FONT_BODY}], anchor="middle", check=True,
             check_name="Safeguard banner text")
    return s


def slide_results(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Preliminary results: fast on a laptop CPU", page, total, notes)

    fig = add_picture_fit(s, FIG2, 0.45, 1.24, 4.20, 1.68, panel_fill=WHITE,
                          panel_line=BORDER, pad=0.07, radius=0.04,
                          name="Preliminary detection figure")
    fig._element.nvPicPr.cNvPr.set(
        "descr",
        "Preliminary pre-exported YOLOv8n Monkey/Human detections on two monkey "
        "photographs: Monkey 92% and Monkey 69% confidence.")
    add_text(s, 0.45, 2.96, 4.20, 0.44,
             [{"text": "Figure 1. Preliminary single-image detections: 640 px 92% / 69%; "
                       "416 px 94% / 62%. Feasibility only — not trial accuracy.",
               "font": FONT_BODY, "size": 7.3, "italic": True, "color": MUTED,
               "align": "center", "line_spacing": 1.02}], check=True,
             check_name="Results figure caption")

    stats = [
        ("94% · 62%", "Monkey Watch @ 416 px — both sample photos", AMBER),
        ("92% · 69%", "same photos @ 640 px", AMBER),
        ("0 alerts", "human-only photo: person 90% & 38% ignored", GREEN),
        ("15.2 FPS", "zero steady drops at ~0.9 CPU core", GREEN),
    ]
    pos = [(4.82, 1.24), (7.24, 1.24), (4.82, 2.34), (7.24, 2.34)]
    for (value, label, accent), (x, y) in zip(stats, pos):
        add_round_rect(s, x, y, 2.31, 1.00, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Result stat {value}")
        add_text(s, x + 0.13, y + 0.09, 2.05, 0.34,
                 [{"text": value, "font": FONT_TITLE, "size": 18.5, "bold": True,
                   "color": accent}], check=True, check_name=f"Result value {value}")
        add_text(s, x + 0.13, y + 0.47, 2.05, 0.46,
                 [{"text": label, "font": FONT_BODY, "size": 7.7, "color": TEXT,
                   "line_spacing": 1.02}], check=True, check_name=f"Result label {value}")

    # Live validation card
    add_round_rect(s, 0.45, 3.54, 4.46, 1.42, fill=PANEL, line=BORDER,
                   radius=0.06, name="Live validation card")
    add_text(s, 0.61, 3.65, 4.10, 0.16,
             [{"text": "LIVE VALIDATION", "font": FONT_BODY, "size": 7.4, "bold": True,
               "color": GREEN}], check=False)
    add_text(s, 0.61, 3.84, 4.14, 0.27,
             [{"text": "Feasibility, not accuracy yet", "font": FONT_TITLE, "size": 12.5,
               "bold": True, "color": WHITE}], check=True, check_name="Live validation heading")
    add_text(s, 0.61, 4.16, 4.14, 0.72,
             [{"text": "Live phone test: Monkey 76%, 30 ms processing latency, annotated alert "
                       "snapshot saved.",
               "font": FONT_BODY, "size": 8.2, "bullet": True, "bullet_indent": 0.13,
               "bullet_color": GREEN, "color": TEXT, "line_spacing": 1.02, "space_after": 1.5},
              {"text": "Human-only test: zero alerts, header-only CSV. All 6 unit tests pass.",
               "font": FONT_BODY, "size": 8.2, "bullet": True, "bullet_indent": 0.13,
               "bullet_color": GREEN, "color": TEXT, "line_spacing": 1.02}],
             check=True, check_name="Live validation bullets")

    # Latency fix card
    add_round_rect(s, 5.09, 3.54, 4.46, 1.42, fill=PANEL, line=BORDER,
                   radius=0.06, name="Latency fix card")
    add_text(s, 5.25, 3.65, 4.10, 0.16,
             [{"text": "LATENCY FIX", "font": FONT_BODY, "size": 7.4, "bold": True,
               "color": AMBER}], check=False)
    add_text(s, 5.25, 3.84, 4.14, 0.27,
             [{"text": "2–3 min → ~0.5 s", "font": FONT_TITLE, "size": 12.5,
               "bold": True, "color": WHITE}], check=True, check_name="Latency heading")
    add_text(s, 5.25, 4.16, 4.14, 0.72,
             [{"text": "Before: ~470% CPU, ONNX Runtime spin-waiting + unbounded frame queue.",
               "font": FONT_BODY, "size": 8.0, "bullet": True, "bullet_indent": 0.13,
               "bullet_color": RED, "color": TEXT, "line_spacing": 1.02, "space_after": 1.5},
              {"text": "After: 15.2 FPS, zero steady drops, ~0.9 CPU core; 0.44–0.68 s "
                       "camera-only, 0.44–0.53 s with 416 px inference (live clock).",
               "font": FONT_BODY, "size": 8.0, "bullet": True, "bullet_indent": 0.13,
               "bullet_color": GREEN, "color": TEXT, "line_spacing": 1.02}],
             check=True, check_name="Latency bullets")
    return s


def slide_limits(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Limits & next step: what we can't claim yet", page, total, notes)

    # Not yet proven
    add_round_rect(s, 0.45, 1.24, 4.46, 2.86, fill=PANEL, line=BORDER,
                   radius=0.06, name="Not yet proven card")
    add_text(s, 0.61, 1.36, 4.10, 0.16,
             [{"text": "NOT YET PROVEN", "font": FONT_BODY, "size": 7.4, "bold": True,
               "color": RED}], check=False)
    add_text(s, 0.61, 1.56, 4.14, 0.28,
             [{"text": "Be explicit about scope", "font": FONT_TITLE, "size": 13,
               "bold": True, "color": WHITE}], check=True, check_name="Limits heading")
    limits = [
        "No real-monkey, farm or controlled tabletop trial yet — live tests were indoors, "
        "aimed at a laptop screen.",
        "Third-party Monkey/Human model can false-positive: human photo → Monkey 65% at "
        "confidence 0.25; use 0.5 for demos.",
        "COCO is not a Nepal wildlife detector: it misclassified a monkey photo as bear 59% "
        "and lacks monkeys, wild boars, leopards, deer and rhinos.",
        "Alert-only indoor prototype — not weatherproof or night-rated.",
    ]
    add_text(s, 0.61, 1.93, 4.16, 2.06,
             [{"text": t, "font": FONT_BODY, "size": 9.0, "bullet": True,
               "bullet_indent": 0.14, "bullet_color": RED, "color": TEXT,
               "line_spacing": 1.04, "space_after": 5.0} for t in limits],
             check=True, check_name="Limits bullets")

    # Planned trials
    add_round_rect(s, 5.09, 1.24, 4.46, 2.86, fill=PANEL, line=BORDER,
                   radius=0.06, name="Planned trials card")
    add_text(s, 5.25, 1.36, 4.10, 0.16,
             [{"text": "NEXT: CONTROLLED TABLETOP TRIALS", "font": FONT_BODY, "size": 7.4,
               "bold": True, "color": AMBER}], check=False)
    add_text(s, 5.25, 1.56, 4.14, 0.28,
             [{"text": "Planned, not yet run", "font": FONT_TITLE, "size": 13,
               "bold": True, "color": WHITE}], check=True, check_name="Trials heading")
    trials = [
        "20 positive: 0.5 vs 2.0 m × bright / dim light × 5 repeats.",
        "15 negative: 5 empty · 5 human-only · 5 non-target.",
        "Pilot: printed dog, cat, bird, cow and elephant photos; 416 vs 640 px subset.",
        "Measure: detection rate, false alerts, confidence, FPS, end-to-end latency.",
        "Then: ethical, non-invasive farm / forest-edge validation.",
    ]
    add_text(s, 5.25, 1.93, 4.16, 2.06,
             [{"text": t, "font": FONT_BODY, "size": 9.0, "bullet": True,
               "bullet_indent": 0.14, "bullet_color": AMBER, "color": TEXT,
               "line_spacing": 1.04, "space_after": 5.0} for t in trials],
             check=True, check_name="Trials bullets")

    add_round_rect(s, 0.45, 4.26, 9.10, 0.68, fill=PANEL_2, line=BORDER,
                   radius=0.05, name="Future work banner")
    add_text(s, 0.61, 4.30, 8.78, 0.60,
             [{"runs": [
                 ("Future work:  ", {"bold": True, "color": AMBER, "size": 8.6}),
                 ("local-species dataset · night & low-light trials · lower-latency link · "
                  "non-harmful deterrent research. Near-term priority: run the trials and "
                  "report failures with successes.", {"color": WHITE, "size": 8.6}),
             ], "font": FONT_BODY, "line_spacing": 1.03}],
             anchor="middle", check=True, check_name="Future work banner text")
    return s

def slide_conclusion(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Conclusion", page, total, notes)

    add_round_rect(s, 0.45, 1.24, 9.10, 0.82, fill=PANEL_2, line=BORDER,
                   radius=0.06, name="Conclusion statement panel")
    add_text(s, 0.61, 1.24, 8.78, 0.82,
             [{"text": "A working, offline, alert-only prototype built from an idle smartphone "
                       "and an ordinary laptop.",
               "font": FONT_TITLE, "size": 15.5, "bold": True, "color": WHITE,
               "align": "center", "line_spacing": 1.02}],
             anchor="middle", check=True, check_name="Conclusion statement")

    cards = [
        ("WHAT WORKS", "Built & measured", AMBER,
         "Phone camera + laptop CPU: 15.2 FPS; 0.44–0.53 s latency with 416 px inference; "
         "two switchable profiles."),
        ("WHAT WE VERIFIED", "Humans excluded", GREEN,
         "6/6 unit tests pass; 0 alerts on human-only input; preliminary single-image and "
         "live-screen evidence only."),
        ("WHAT'S NEXT", "Trials next", CYAN,
         "Run 20 positive + 15 negative tabletop trials, then field validation; report "
         "failures alongside successes."),
    ]
    xs = [0.45, 3.5367, 6.6233]
    for (kicker, head, accent, body), x in zip(cards, xs):
        add_round_rect(s, x, 2.24, 2.9267, 1.82, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Conclusion card {kicker}")
        add_rect(s, x + 0.15, 2.37, 0.34, 0.035, fill=accent,
                 name=f"Conclusion accent {kicker}")
        add_text(s, x + 0.15, 2.45, 2.62, 0.16,
                 [{"text": kicker, "font": FONT_BODY, "size": 7.2, "bold": True,
                   "color": accent}], check=False)
        add_text(s, x + 0.15, 2.63, 2.62, 0.27,
                 [{"text": head, "font": FONT_TITLE, "size": 12.5, "bold": True,
                   "color": WHITE}], check=True, check_name=f"Conclusion heading {kicker}")
        add_text(s, x + 0.15, 2.96, 2.64, 1.02,
                 [{"text": body, "font": FONT_BODY, "size": 8.4, "color": TEXT,
                   "line_spacing": 1.04}], check=True, check_name=f"Conclusion body {kicker}")

    add_round_rect(s, 0.45, 4.24, 9.10, 0.82, fill=PANEL_DEEP, line=AMBER,
                   radius=0.06, line_w=1.1, name="Thank-you panel")
    add_text(s, 0.61, 4.29, 8.78, 0.32,
             [{"text": "Thank you — questions & live demo welcome", "font": FONT_TITLE,
               "size": 15.5, "bold": True, "color": WHITE, "align": "center"}],
             anchor="middle", check=True, check_name="Thank-you heading")
    add_text(s, 0.61, 4.63, 8.78, 0.32,
             [{"text": "Gaurav Kumar Yadav  ·  Shishir Poudel  ·  Mentor: Numkant Parajuli  ·  "
                       "St. Lawrence SS/College, Chabahil, Kathmandu  ·  gauravyad2077@gmail.com",
               "font": FONT_BODY, "size": 7.9, "color": MUTED, "align": "center",
               "line_spacing": 1.0}], check=True, check_name="Thank-you contact")
    return s
