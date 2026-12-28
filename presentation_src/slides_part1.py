"""Slides 1–5: title, motivation, objectives, architecture, phone pipeline."""

from __future__ import annotations

from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

from components import (
    _style_run, add_arrow_right, add_code_block, add_content_slide,
    add_line_h, add_picture_fit, add_pill, add_rect, add_round_rect, add_text,
)
from layout_check import fit_check
from theme import (
    AMBER, AMBER_SOFT, BASE, BORDER, BORDER_SOFT, CYAN, DIM, FONT_BODY,
    FONT_TITLE, GREEN, MUTED, NAVY, PANEL, PANEL_2, PANEL_DEEP, RED, TEXT,
    WHITE,
)

LOGO = BASE / "presentation_src" / "yss_logo.jpg"
SCHOOL_LOGO = BASE / "presentation_src" / "school_logo_nobg.png"
PALETTE_NAVY = NAVY


def slide_title(prs, total: int, notes: str):
    layout = prs.slide_layouts[0]  # TITLE layout from template
    slide = prs.slides.add_slide(layout)
    for ph in list(slide.placeholders):
        if ph.placeholder_format.idx != 0:
            ph._element.getparent().remove(ph._element)

    # Top-left YSS logo tile
    add_round_rect(slide, 0.32, 0.17, 0.86, 0.86, fill=WHITE, line=None,
                   radius=0.12, name="YSS logo tile")
    if LOGO.exists():
        yss_pic = slide.shapes.add_picture(str(LOGO), Inches(0.37), Inches(0.22),
                                           Inches(0.76), Inches(0.76))
        yss_pic.name = "YSS logo"
        yss_pic._element.nvPicPr.cNvPr.set(
            "descr", "Young Scientists Summit (YSS) logo")
    add_text(slide, 1.20, 0.34, 6.82, 0.40,
             [{"text": "11th Young Scientists Summit (YSS-2026)", "font": FONT_TITLE,
               "size": 20, "color": WHITE, "align": "center"}],
             anchor="middle", check=False, name="Summit header")

    # Official St. Lawrence logo (trimmed transparent PNG) on the template's
    # white school-logo tile.
    add_round_rect(slide, 8.22, 0.12, 1.60, 1.12, fill=WHITE, line=None,
                   radius=0.09, name="School logo tile")
    if SCHOOL_LOGO.exists():
        school_pic = add_picture_fit(slide, SCHOOL_LOGO, 8.22, 0.12, 1.60, 1.12,
                                     pad=0.07, name="St. Lawrence logo")
        school_pic._element.nvPicPr.cNvPr.set(
            "descr", "St. Lawrence College logo: 25 Years of Academic Excellence")
    else:
        add_text(slide, 8.30, 0.28, 1.44, 0.78,
                 [{"text": "St. Lawrence\nSS/College\nChabahil, Kathmandu",
                   "font": FONT_TITLE, "size": 9.5, "bold": True,
                   "color": PALETTE_NAVY, "align": "center",
                   "line_spacing": 0.95}],
                 anchor="middle", check=False, name="School name fallback")

    # Title placeholder — explicit balanced lines to avoid splitting compounds
    # (Smartphone-as-Camera / Low-Cost) across lines.
    title_lines = [
        "Wildlife Intrusion Detection and Alert System:",
        "Smartphone-as-Camera and Laptop-Based YOLOv8 Inference",
        "for Low-Cost Early Warning of Monkeys and",
        "Selected Animals in Nepal",
    ]
    title = " ".join(title_lines)
    title_ph = slide.shapes.title
    title_ph.left = Inches(0.50)
    title_ph.top = Inches(1.26)
    title_ph.width = Inches(9.00)
    title_ph.height = Inches(1.70)
    title_ph.name = "Presentation title"
    tf = title_ph.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.clear()
    for i, line in enumerate(title_lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        p.line_spacing = 1.02
        p.space_before = Pt(0)
        p.space_after = Pt(0)
        r = p.add_run()
        r.text = line
        _style_run(r, font=FONT_TITLE, size=23.5, bold=True, color=WHITE)
    fit_check("Title slide title",
              [{"text": line, "font": FONT_TITLE, "size": 23.5, "bold": True,
                "line_spacing": 1.02} for line in title_lines],
              9.00, 1.70, margins=(0.04, 0.02, 0.04, 0.02))

    # Category pill (centred)
    cat = "COMPUTER SCIENCE AND ARTIFICIAL INTELLIGENCE"
    from layout_check import text_width_in
    pill_w = text_width_in(cat, FONT_BODY, 8.4, True) + 0.34
    add_pill(slide, (10.0 - pill_w) / 2, 3.04, cat, size=8.4, h=0.27,
             fill=AMBER, color=NAVY, w=pill_w, name="Category")
    add_line_h(slide, 2.90, 3.45, 4.20, 0.012, color=BORDER, name="Divider")

    # Author block
    add_text(slide, 0.60, 3.54, 8.80, 0.32,
             [{"text": "Gaurav Kumar Yadav   ·   Shishir Poudel", "font": FONT_TITLE,
               "size": 17, "bold": True, "color": WHITE, "align": "center"}],
             anchor="middle", check=False, name="Researchers")
    add_text(slide, 0.60, 3.90, 8.80, 0.25,
             [{"text": "Mentor: Numkant Parajuli", "font": FONT_BODY, "size": 11.5,
               "bold": True, "color": AMBER_SOFT, "align": "center"}],
             anchor="middle", check=False, name="Mentor")
    add_text(slide, 0.60, 4.18, 8.80, 0.25,
             [{"text": "St. Lawrence SS/College, Chabahil, Kathmandu", "font": FONT_BODY,
               "size": 11.2, "color": MUTED, "align": "center"}],
             anchor="middle", check=False, name="School")
    add_text(slide, 0.60, 4.46, 8.80, 0.22,
             [{"text": "gauravyad2077@gmail.com", "font": FONT_BODY, "size": 10,
               "color": DIM, "align": "center"}],
             anchor="middle", check=False, name="Email")
    add_text(slide, 0.60, 5.04, 8.80, 0.22,
             [{"text": "YSS-2026  ·  Kathmandu, Nepal  ·  26–27 December 2026",
               "font": FONT_BODY, "size": 8.4, "color": DIM, "align": "center"}],
             anchor="middle", check=False, name="Event line")
    slide.notes_slide.notes_text_frame.text = notes
    return slide


def slide_motivation(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Motivation: affordable early warning for Nepal", page, total, notes)
    stats = [
        ("74%", "of crop damage attributed to rhesus monkeys",
         "Most common crop raiders in community forests of Kaski & Tanahun."),
        ("17%", "of household income lost to crop raiding",
         "Average loss reported by affected households in the same mid-hills study."),
        ("US$14.9", "mean household loss from macaque damage",
         "Kavrepalanchok: 4.2% of annual income from maize and rice."),
    ]
    xs = [0.45, 3.5367, 6.6233]
    for (value, label, detail), x in zip(stats, xs):
        add_round_rect(s, x, 1.24, 2.9267, 1.54, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Stat {value}")
        add_rect(s, x + 0.16, 0.0 + 1.37, 0.34, 0.035, fill=AMBER,
                 name=f"Stat accent {value}")
        add_text(s, x + 0.16, 1.33, 2.62, 0.52,
                 [{"text": value, "font": FONT_TITLE, "size": 29, "bold": True,
                   "color": AMBER}], anchor="middle", check=True,
                 check_name=f"Stat number {value}")
        add_text(s, x + 0.16, 1.84, 2.62, 0.36,
                 [{"text": label, "font": FONT_BODY, "size": 9.9, "bold": True,
                   "color": WHITE, "line_spacing": 1.0}], anchor="top",
                 check=True, check_name=f"Stat label {value}")
        add_text(s, x + 0.16, 2.22, 2.62, 0.48,
                 [{"text": detail, "font": FONT_BODY, "size": 8.5, "color": MUTED,
                   "line_spacing": 1.03}], anchor="top",
                 check=True, check_name=f"Stat detail {value}")

    # Gap card
    add_round_rect(s, 0.45, 2.92, 4.46, 1.74, fill=PANEL, line=BORDER,
                   radius=0.06, name="Gap card")
    add_text(s, 0.61, 3.02, 4.10, 0.20,
             [{"text": "THE GAP", "font": FONT_BODY, "size": 7.8, "bold": True,
               "color": RED}], check=False)
    add_text(s, 0.61, 3.24, 4.12, 0.30,
             [{"text": "Current responses fall short", "font": FONT_TITLE, "size": 13,
               "bold": True, "color": WHITE}], check=False)
    gap_bullets = [
        "Chasing, stones, scarecrows, guarding: labour-intensive, reactive, partly effective.",
        "Camera traps / cloud surveillance need dedicated hardware, internet and ongoing cost.",
        "Out of reach for many smallholder farmers and schools.",
    ]
    add_text(s, 0.61, 3.60, 4.14, 0.94,
             [{"runs": [(t, {})], "bullet": True, "bullet_color": RED, "size": 8.9,
               "color": TEXT, "line_spacing": 1.03, "space_after": 2.0}
              for t in gap_bullets],
             check=True, check_name="Motivation gap bullets")

    # Opportunity card
    add_round_rect(s, 5.09, 2.92, 4.46, 1.74, fill=PANEL, line=BORDER,
                   radius=0.06, name="Opportunity card")
    add_text(s, 5.25, 3.02, 4.10, 0.20,
             [{"text": "OUR OPPORTUNITY", "font": FONT_BODY, "size": 7.8,
               "bold": True, "color": CYAN}], check=False)
    add_text(s, 5.25, 3.24, 4.12, 0.30,
             [{"text": "Reuse devices people already own", "font": FONT_TITLE,
               "size": 13, "bold": True, "color": WHITE}], check=False)
    opp_bullets = [
        "Spare Android smartphone → reconfigurable camera node on a stand.",
        "Ordinary laptop CPU → local YOLOv8n inference; no GPU, no cloud.",
        "Offline, privacy-preserving and alert-only — no dedicated camera hardware.",
    ]
    add_text(s, 5.25, 3.60, 4.14, 0.80,
             [{"runs": [(t, {})], "bullet": True, "bullet_color": GREEN, "size": 8.9,
               "color": TEXT, "line_spacing": 1.03, "space_after": 2.0}
              for t in opp_bullets],
             check=True, check_name="Motivation opportunity bullets")
    add_text(s, 5.25, 4.36, 4.14, 0.22,
             [{"text": "No cloud  ·  no dedicated camera  ·  no phone-side model",
               "font": FONT_BODY, "size": 8.2, "bold": True, "color": AMBER}],
             check=True, check_name="Opportunity highlight")

    add_text(s, 0.45, 4.80, 9.10, 0.28,
             [{"text": "Sources: Baral et al. (2021), Sustainability 13(23), 13170 (Kaski & Tanahun); "
                       "Koirala et al. (2021), J. Environ. Manage. 297, 113331 (Kavrepalanchok).",
               "font": FONT_BODY, "size": 7.6, "italic": True, "color": DIM}],
             check=True, check_name="Motivation sources")
    return s


def slide_objectives(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Research question & objectives", page, total, notes)
    add_round_rect(s, 0.45, 1.24, 9.10, 0.86, fill=PANEL_2, line=BORDER,
                   radius=0.07, name="Research question panel")
    add_rect(s, 0.47, 1.35, 0.05, 0.64, fill=AMBER, name="RQ accent")
    add_text(s, 0.64, 1.36, 0.78, 0.62,
             [{"text": "RESEARCH\nQUESTION", "font": FONT_BODY, "size": 7.6,
               "bold": True, "color": AMBER, "line_spacing": 1.05}],
             anchor="middle", check=False)
    add_text(s, 1.52, 1.32, 7.88, 0.70,
             [{"text": "Can an idle smartphone + ordinary laptop deliver low-cost, offline, "
                       "local early warning of monkeys and selected animals — without ever "
                       "alerting on humans?",
               "font": FONT_TITLE, "size": 12.2, "italic": True, "color": WHITE,
               "line_spacing": 1.02}],
             anchor="middle", check=True, check_name="Research question")

    objectives = [
        ("01", "Build a working local pipeline",
         "Smartphone camera → laptop ONNX Runtime CPU inference. Fully offline; no cloud, no dedicated camera and no phone-side model."),
        ("02", "Provide two switchable profiles",
         "Monkey Watch: custom Monkey/Human model at 416 px. Animal Watch: COCO model filtered to 10 selected animals at 640 px."),
        ("03", "Make alerts human-safe",
         "3 hits in the last 5 frames + 10 s species cooldown; banner, beep, CSV and snapshot. Human / person detections never alert."),
        ("04", "Evaluate feasibility honestly",
         "Preliminary still-image and live-screen validation now; controlled tabletop trials (distance, light, input size) are still pending."),
    ]
    positions = [(0.45, 2.24), (5.09, 2.24), (0.45, 3.48), (5.09, 3.48)]
    for (num, head, body), (x, y) in zip(objectives, positions):
        add_round_rect(s, x, y, 4.46, 1.14, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Objective {num}")
        add_round_rect(s, x + 0.14, y + 0.32, 0.50, 0.50, fill=PANEL_2,
                       line=BORDER, radius=0.12, name=f"Objective {num} badge")
        add_text(s, x + 0.14, y + 0.32, 0.50, 0.50,
                 [{"text": num, "font": FONT_TITLE, "size": 13.5, "bold": True,
                   "color": AMBER, "align": "center"}],
                 anchor="middle", check=False)
        add_text(s, x + 0.78, y + 0.12, 3.52, 0.28,
                 [{"text": head, "font": FONT_TITLE, "size": 12, "bold": True,
                   "color": WHITE}], check=True, check_name=f"Objective {num} heading")
        add_text(s, x + 0.78, y + 0.42, 3.54, 0.66,
                 [{"text": body, "font": FONT_BODY, "size": 8.7, "color": TEXT,
                   "line_spacing": 1.03}], check=True,
                 check_name=f"Objective {num} body")

    add_round_rect(s, 0.45, 4.76, 9.10, 0.36, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.04, name="Targets strip")
    add_rect(s, 0.47, 4.81, 0.045, 0.26, fill=AMBER, name="Targets accent")
    add_text(s, 0.62, 4.78, 8.82, 0.32,
             [{"runs": [("TARGETS (not yet measured):  ", {"bold": True, "color": AMBER}),
                        ("≥90% detection within 2 m in bright indoor light  ·  median alert latency "
                         "<1 s  ·  few false alerts after multi-frame confirmation", {})],
               "font": FONT_BODY, "size": 8.1, "color": MUTED}],
             anchor="middle", check=True, check_name="Targets strip text")
    return s


def slide_architecture(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "System architecture: offline by design", page, total, notes)
    stages = [
        dict(num="01", label="PHONE CAMERA", heading="Phone camera node", accent=CYAN,
             bullets=["Android phone on a stand; 640×480 @ 15 fps.",
                      "No phone app — USB ADB + scrcpy camera (H.264).",
                      "Camera 0 on Android phone A."],
             highlight="setup ~5–7 s; burst dropped"),
        dict(num="02", label="LAPTOP — INFERENCE", heading="Local YOLOv8n on CPU", accent=AMBER,
             bullets=["ONNX Runtime CPU, 3 threads; no GPU, no cloud.",
                      "Monkey Watch: custom model at 416 px.",
                      "Animal Watch: COCO model at 640 px.",
                      "Only one profile active at a time."],
             highlight="~22–34 ms / frame at 416 px"),
        dict(num="03", label="FILTER & CONFIRM", heading="Human-safe alert logic", accent=GREEN,
             bullets=["Human / person shown grey and ignored.",
                      "Confidence ≥0.40; profile class filter.",
                      "Target in ≥3 of last 5 frames.",
                      "10 s per-species cooldown."],
             highlight="≈0.13–0.2 s confirmation at 15 fps"),
        dict(num="04", label="ALERT & SIGHTING LOG", heading="Local warning + evidence", accent=RED,
             bullets=["On-screen red alert banner.",
                      "Two-tone audible beep.",
                      "CSV row + annotated JPEG snapshot.",
                      "Console log for headless runs."],
             highlight="saved under logs/ and snapshots/"),
    ]
    cw, gap = 2.00, 0.3667
    for i, st in enumerate(stages):
        x = 0.45 + i * (cw + gap)
        add_round_rect(s, x, 1.24, cw, 2.72, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Stage {st['num']} card")
        add_rect(s, x + 0.14, 1.38, 0.36, 0.045, fill=st["accent"],
                 name=f"Stage {st['num']} accent")
        add_text(s, x + 0.14, 1.48, 1.74, 0.20,
                 [{"text": f"{st['num']}  ·  {st['label']}", "font": FONT_BODY,
                   "size": 7.2, "bold": True, "color": st["accent"]}],
                 check=True, check_name=f"Stage {st['num']} kicker")
        add_text(s, x + 0.14, 1.69, 1.74, 0.50,
                 [{"text": st["heading"], "font": FONT_TITLE, "size": 13.5,
                   "bold": True, "color": WHITE, "line_spacing": 0.98}],
                 check=True, check_name=f"Stage {st['num']} heading")
        add_text(s, x + 0.14, 2.23, 1.74, 1.26,
                 [{"text": b, "bullet": True, "bullet_indent": 0.11,
                   "bullet_color": st["accent"], "font": FONT_BODY, "size": 8.3,
                   "color": TEXT, "line_spacing": 1.02, "space_after": 2.0}
                  for b in st["bullets"]],
                 check=True, check_name=f"Stage {st['num']} bullets")
        add_text(s, x + 0.14, 3.53, 1.74, 0.30,
                 [{"text": st["highlight"], "font": FONT_BODY, "size": 7.7,
                   "bold": True, "color": st["accent"], "line_spacing": 1.0}],
                 anchor="bottom", check=True, check_name=f"Stage {st['num']} highlight")
        if i < 3:
            add_arrow_right(s, x + cw + 0.073, 2.38, 0.22, 0.30, fill=AMBER,
                            name=f"Arrow {st['num']}")

    add_round_rect(s, 0.45, 4.06, 9.10, 0.42, fill=PANEL_2, line=BORDER,
                   radius=0.05, name="Offline banner")
    add_text(s, 0.55, 4.06, 8.90, 0.42,
             [{"text": "OFFLINE BY DESIGN — no internet, no cloud, no dedicated camera hardware.",
               "font": FONT_BODY, "size": 10.3, "bold": True, "color": WHITE,
               "align": "center"}],
             anchor="middle", check=True, check_name="Offline banner text")

    add_round_rect(s, 0.45, 4.58, 9.10, 0.50, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.04, name="Abstract update note")
    add_text(s, 0.60, 4.62, 8.82, 0.42,
             [{"runs": [("Implementation update vs. abstract:  ", {"bold": True, "color": AMBER}),
                        ("phone video uses ADB + scrcpy (USB ADB for final demo), not the planned MJPEG app. "
                         "MJPEG/snapshot URL, webcam and still-image inputs remain supported fallbacks.", {})],
               "font": FONT_BODY, "size": 8.0, "color": MUTED, "line_spacing": 1.02}],
             anchor="middle", check=True, check_name="Abstract update note")
    return s


def slide_phone_pipeline(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Phone-as-camera: the transport we built", page, total, notes)
    stages = [
        ("01 · CAPTURE", "Android camera", CYAN,
         "Android phone A camera 0; 640×480 @ 15 fps; phone awake & unlocked."),
        ("02 · LINK", "USB ADB + scrcpy", AMBER,
         "Stock phone, no app or root; H.264/MKV recorded to a FIFO; wireless ADB backup."),
        ("03 · DECODE", "ffmpeg (1 thread)", GREEN,
         "Two-FIFO bridge; -fps_mode vfr, -analyzeduration 100000; raw BGR24 frames."),
        ("04 · BUFFER", "Reader thread", CYAN,
         "Bounded queue = 2; drops stale frames; logs drop count; no unbounded lag."),
        ("05 · INFER & ALERT", "Laptop detector", GREEN,
         "YOLOv8n on CPU; confirmation, banner, beep, CSV and snapshot."),
    ]
    bw, gap = 1.644, 0.22
    for i, (kicker, head, accent, detail) in enumerate(stages):
        x = 0.45 + i * (bw + gap)
        add_round_rect(s, x, 1.24, bw, 1.28, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Pipeline box {i+1}")
        add_text(s, x + 0.11, 1.32, bw - 0.22, 0.18,
                 [{"text": kicker, "font": FONT_BODY, "size": 6.9, "bold": True,
                   "color": accent}], check=True, check_name=f"Pipeline kicker {i+1}")
        add_text(s, x + 0.11, 1.50, bw - 0.22, 0.24,
                 [{"text": head, "font": FONT_TITLE, "size": 11.2, "bold": True,
                   "color": WHITE}], check=True, check_name=f"Pipeline heading {i+1}")
        add_text(s, x + 0.11, 1.78, bw - 0.22, 0.66,
                 [{"text": detail, "font": FONT_BODY, "size": 7.5, "color": TEXT,
                   "line_spacing": 1.02}], check=True,
                 check_name=f"Pipeline detail {i+1}")
        if i < 4:
            add_arrow_right(s, x + bw + 0.035, 1.75, 0.15, 0.26, fill=AMBER,
                            name=f"Pipeline arrow {i+1}")

    add_round_rect(s, 0.45, 2.68, 4.46, 1.68, fill=PANEL, line=BORDER,
                   radius=0.06, name="Built and verified card")
    add_text(s, 0.61, 2.78, 4.12, 0.18,
             [{"text": "BUILT & VERIFIED ON THE LIVE PHONE", "font": FONT_BODY,
               "size": 7.6, "bold": True, "color": GREEN}], check=False)
    add_text(s, 0.61, 2.98, 4.12, 0.28,
             [{"text": "What we confirmed", "font": FONT_TITLE, "size": 12.5,
               "bold": True, "color": WHITE}], check=False)
    left_bullets = [
        "USB ADB is the final-demo transport; wireless ADB kept as backup.",
        "Camera-only clock test: 0.44–0.68 s end-to-end.",
        "Startup ~5–7 s; initial 30–60-frame burst dropped so view starts current.",
        "Wakes phone, force-stops camera apps, handles SIGTERM cleanly.",
    ]
    add_text(s, 0.61, 3.32, 4.14, 0.94,
             [{"text": t, "bullet": True, "bullet_indent": 0.13, "bullet_color": GREEN,
               "font": FONT_BODY, "size": 8.6, "color": TEXT, "line_spacing": 1.02,
               "space_after": 2.0} for t in left_bullets],
             check=True, check_name="Phone built bullets")

    add_round_rect(s, 5.09, 2.68, 4.46, 1.68, fill=PANEL, line=BORDER,
                   radius=0.06, name="Why route card")
    add_text(s, 5.25, 2.78, 4.12, 0.18,
             [{"text": "WHY THIS ROUTE + FALLBACKS", "font": FONT_BODY, "size": 7.6,
               "bold": True, "color": CYAN}], check=False)
    add_text(s, 5.25, 2.98, 4.12, 0.28,
             [{"text": "Pragmatic and reversible", "font": FONT_TITLE, "size": 12.5,
               "bold": True, "color": WHITE}], check=False)
    right_bullets = [
        "Works with stock Android + USB debugging — nothing installed on the phone.",
        "Rejected: adb screenrecord (black preview), v4l2loopback (not available).",
        "Fallback inputs: MJPEG / snapshot URL, laptop webcam, still image.",
        "Honest update: replaces the abstract's planned MJPEG phone app.",
    ]
    add_text(s, 5.25, 3.32, 4.14, 0.94,
             [{"text": t, "bullet": True, "bullet_indent": 0.13, "bullet_color": CYAN,
               "font": FONT_BODY, "size": 8.4, "color": TEXT, "line_spacing": 1.02,
               "space_after": 2.0} for t in right_bullets],
             check=True, check_name="Phone rationale bullets")

    add_code_block(
        s, 0.45, 4.48, 9.10, 0.62,
        ["scrcpy --video-source=camera --camera-id=0 --camera-size=640x480 --camera-fps=15 "
         "--no-audio --no-window --record=camera.mkv",
         "ffmpeg -threads 1 -analyzeduration 100000 -i camera.mkv -fps_mode vfr -f rawvideo "
         "-pix_fmt bgr24 -an -sn -dn frames.raw"],
        size=6.9, label="Actual final pipeline (simplified)", name="Pipeline command")
    return s
