"""Slides 10–15: planned trials, limitations, future work, conclusion, refs, thanks."""

from __future__ import annotations

from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches

from components import (
    _style_run, add_content_slide, add_footer, add_line_h, add_pill, add_rect,
    add_round_rect, add_text,
)
from theme import (
    AMBER, AMBER_SOFT, BORDER, BORDER_SOFT, CYAN, DIM, FONT_BODY, FONT_SCRIPT,
    FONT_TITLE, GREEN, MUTED, NAVY, PANEL, PANEL_2, PANEL_DEEP, RED, TEXT,
    WHITE,
)


def slide_planned_trials(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Next: controlled tabletop evaluation (planned)", page, total, notes)
    add_round_rect(s, 0.45, 1.24, 5.38, 2.96, fill=PANEL, line=BORDER,
                   radius=0.06, name="Planned protocol card")
    add_text(s, 0.61, 1.36, 5.06, 0.18,
             [{"text": "PLANNED PROTOCOL  ·  NOT YET RUN", "font": FONT_BODY,
               "size": 7.6, "bold": True, "color": AMBER}], check=False)
    add_text(s, 0.61, 1.57, 5.06, 0.30,
             [{"text": "Controlled tabletop farm trials", "font": FONT_TITLE,
               "size": 14.5, "bold": True, "color": WHITE}],
             check=True, check_name="Trials heading")
    protocol = [
        "Tabletop farm model; phone fixed at constant height, angle and 640×480 resolution.",
        "20 positive Monkey Watch trials: 2 distances (0.5 m, 2.0 m) × 2 lighting levels "
        "(bright, dim) × 5 repeats.",
        "15 negative trials: 5 empty scenes, 5 human-only, 5 non-target objects → false-alert rate.",
        "Secondary animal pilot: printed dog, cat, bird, cow and elephant images.",
        "Subset at 416 px vs 640 px to compare the accuracy–speed trade-off.",
    ]
    add_text(s, 0.61, 1.98, 5.06, 1.38,
             [{"text": t, "bullet": True, "bullet_indent": 0.14, "bullet_color": AMBER,
               "font": FONT_BODY, "size": 8.8, "color": TEXT, "line_spacing": 1.03,
               "space_after": 2.5} for t in protocol],
             check=True, check_name="Planned protocol bullets")
    add_round_rect(s, 0.61, 3.54, 5.06, 0.50, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.04, name="Why tabletop note")
    add_text(s, 0.75, 3.58, 4.78, 0.42,
             [{"text": "Why tabletop first? Repeatable distance, lighting and negative controls "
                       "before real-farm or forest-edge trials.",
               "font": FONT_BODY, "size": 8.0, "italic": True, "color": MUTED,
               "line_spacing": 1.02}], anchor="middle", check=True,
             check_name="Why tabletop text")

    add_round_rect(s, 5.95, 1.24, 3.60, 2.96, fill=PANEL, line=BORDER,
                   radius=0.06, name="Metrics card")
    add_text(s, 6.10, 1.36, 3.30, 0.18,
             [{"text": "WHAT EACH TRIAL RECORDS", "font": FONT_BODY, "size": 7.6,
               "bold": True, "color": CYAN}], check=False)
    add_text(s, 6.10, 1.57, 3.30, 0.30,
             [{"text": "Metrics & targets", "font": FONT_TITLE, "size": 14.5,
               "bold": True, "color": WHITE}], check=True, check_name="Metrics heading")
    metrics = [
        "Detection success rate and confidence.",
        "False-alert rate on empty, human-only and non-target scenes.",
        "Processed frame rate (FPS).",
        "Median end-to-end latency from target entry to alert — visible stopwatch + screen recording.",
    ]
    add_text(s, 6.10, 1.98, 3.30, 1.14,
             [{"text": t, "bullet": True, "bullet_indent": 0.13, "bullet_color": CYAN,
               "font": FONT_BODY, "size": 8.7, "color": TEXT, "line_spacing": 1.03,
               "space_after": 2.5} for t in metrics],
             check=True, check_name="Metrics bullets")
    add_round_rect(s, 6.10, 3.22, 3.30, 0.82, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.04, name="Expectations note")
    add_text(s, 6.22, 3.27, 3.06, 0.16,
             [{"text": "EXPECTATION — TO BE TESTED", "font": FONT_BODY, "size": 6.9,
               "bold": True, "color": AMBER}], check=False)
    add_text(s, 6.22, 3.43, 3.06, 0.56,
             [{"text": "≥90% detection within 2 m in bright light; median latency <1 s; "
                       "lower accuracy expected at 2 m and in dim light.",
               "font": FONT_BODY, "size": 7.9, "color": TEXT, "line_spacing": 1.02}],
             check=True, check_name="Expectation text")

    add_round_rect(s, 0.45, 4.32, 9.10, 0.74, fill=PANEL_2, line=AMBER,
                   line_w=1.0, radius=0.05, name="Pending status banner")
    add_rect(s, 0.47, 4.43, 0.05, 0.52, fill=AMBER, name="Pending accent")
    add_text(s, 0.64, 4.38, 8.76, 0.62,
             [{"runs": [("STATUS — PENDING.  ", {"bold": True, "color": AMBER}),
                        ("The numbers in this deck are preliminary single-image and live-screen checks, "
                         "not controlled-trial results. No real-monkey field test yet.", {})],
               "font": FONT_BODY, "size": 9.2, "color": WHITE, "line_spacing": 1.03}],
             anchor="middle", check=True, check_name="Pending status text")
    return s


def slide_limitations(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Limitations & what is not yet proven", page, total, notes)
    items = [
        ("FIELD EVIDENCE", RED, "No real-monkey trial yet",
         "Live tests aimed the phone at a laptop screen (photos and a live millisecond clock) indoors. "
         "No real monkeys, farms or outdoor lighting yet; controlled tabletop trials are still pending."),
        ("MODEL DOMAIN SHIFT", AMBER, "False positives are possible",
         "The small custom model mis-scored a human photo as Monkey 65% at conf 0.25. "
         "Use --conf 0.5 for demos, report failure modes honestly and test on domain images."),
        ("COCO ≠ NEPAL WILDLIFE", CYAN, "Animal Watch is limited",
         "COCO covers 10 selected common animals, not monkeys, wild boars, leopards, deer or rhinos. "
         "A monkey photo was misclassified as bear 59% by the COCO profile."),
        ("PROTOTYPE, NOT PRODUCT", RED, "Indoor alert-only setup",
         "No deterrent or actuator. Not weatherproof, night-rated or packaged; no enclosure, "
         "power-bank / solar plan or field-maintenance routine yet."),
        ("LATENCY IS BOUNDED", AMBER, "~0.4–0.6 s, not real-time",
         "Good for early warning, not safety-critical control under 100 ms. Camera startup takes "
         "~5–7 s once; the first buffered burst is dropped automatically."),
        ("DEPENDENCIES", CYAN, "Platform-specific today",
         "USB ADB for the final demo (wireless backup); phone must stay awake/unlocked; one camera "
         "process at a time. Numbers are tied to the laptop CPU laptop CPU."),
    ]
    xs = [0.45, 3.5367, 6.6233]
    ys = [1.24, 3.12]
    for i, (kicker, accent, head, body) in enumerate(items):
        x = xs[i % 3]
        y = ys[i // 3]
        add_round_rect(s, x, y, 2.9267, 1.78, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Limitation card {i+1}")
        add_rect(s, x + 0.15, y + 0.15, 0.30, 0.04, fill=accent,
                 name=f"Limitation accent {i+1}")
        add_text(s, x + 0.15, y + 0.24, 2.62, 0.18,
                 [{"text": f"{i+1:02d}  ·  {kicker}", "font": FONT_BODY, "size": 7.2,
                   "bold": True, "color": accent}], check=True,
                 check_name=f"Limitation kicker {i+1}")
        add_text(s, x + 0.15, y + 0.44, 2.64, 0.28,
                 [{"text": head, "font": FONT_TITLE, "size": 11.6, "bold": True,
                   "color": WHITE}], check=True, check_name=f"Limitation heading {i+1}")
        add_text(s, x + 0.15, y + 0.74, 2.64, 0.94,
                 [{"text": body, "font": FONT_BODY, "size": 8.4, "color": TEXT,
                   "line_spacing": 1.03}], check=True,
                 check_name=f"Limitation body {i+1}")

    add_text(s, 0.45, 4.98, 9.10, 0.20,
             [{"text": "We separate verified results from expectations and pending work throughout this deck.",
               "font": FONT_BODY, "size": 8.0, "italic": True, "color": MUTED,
               "align": "center"}], check=True, check_name="Limitations footnote")
    return s


def slide_future_work(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Future work: toward field-ready early warning", page, total, notes)
    cards = [
        ("01", "COMPLETE EVALUATION", AMBER, "Finish rigorous testing",
         "Complete the 20 positive + 15 negative tabletop trials; compare 416 vs 640 px; then trial at "
         "farm / forest edges with non-invasive, ethical observation.",
         "→ measured detection and false-alert rates"),
        ("02", "BROADEN SPECIES COVERAGE", CYAN, "Learn Nepal's wildlife",
         "Curate local images and fine-tune YOLOv8n for leopard, wild boar, deer, rhino and other "
         "species absent from COCO.",
         "→ lower domain shift, fewer false alerts"),
        ("03", "HARDEN HARDWARE & SENSING", GREEN, "From bench to porch",
         "Low-light / night trials, weatherproof enclosure, power bank or solar, IR-camera option and "
         "multi-phone coverage.",
         "→ robust, longer-running deployment"),
        ("04", "LATENCY & RESPONSE", AMBER_SOFT, "Faster link, careful action",
         "Explore lower-latency native phone streaming and lighter models, plus supervised "
         "non-harmful deterrent research with ethical / legal review.",
         "→ lower latency; humane coexistence tools"),
    ]
    positions = [(0.45, 1.24), (5.09, 1.24), (0.45, 2.88), (5.09, 2.88)]
    for (num, kicker, accent, head, body, outcome), (x, y) in zip(cards, positions):
        add_round_rect(s, x, y, 4.46, 1.52, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Future card {num}")
        add_round_rect(s, x + 0.14, y + 0.14, 0.42, 0.42, fill=PANEL_2,
                       line=BORDER, radius=0.10, name=f"Future badge {num}")
        add_text(s, x + 0.14, y + 0.14, 0.42, 0.42,
                 [{"text": num, "font": FONT_TITLE, "size": 11.5, "bold": True,
                   "color": accent, "align": "center"}], anchor="middle", check=False)
        add_text(s, x + 0.68, y + 0.11, 3.62, 0.16,
                 [{"text": kicker, "font": FONT_BODY, "size": 7.1, "bold": True,
                   "color": accent}], check=True, check_name=f"Future kicker {num}")
        add_text(s, x + 0.68, y + 0.28, 3.62, 0.26,
                 [{"text": head, "font": FONT_TITLE, "size": 12.3, "bold": True,
                   "color": WHITE}], check=True, check_name=f"Future heading {num}")
        add_text(s, x + 0.68, y + 0.56, 3.62, 0.56,
                 [{"text": body, "font": FONT_BODY, "size": 8.4, "color": TEXT,
                   "line_spacing": 1.03}], check=True, check_name=f"Future body {num}")
        add_text(s, x + 0.68, y + 1.18, 3.62, 0.22,
                 [{"text": outcome, "font": FONT_BODY, "size": 7.8, "bold": True,
                   "color": accent}], check=True, check_name=f"Future outcome {num}")

    add_round_rect(s, 0.45, 4.54, 9.10, 0.54, fill=PANEL_2, line=BORDER,
                   radius=0.05, name="Near-term priority banner")
    add_text(s, 0.60, 4.54, 8.80, 0.54,
             [{"runs": [("Near-term priority:  ", {"bold": True, "color": AMBER}),
                        ("run the controlled trials, save raw CSV/screenshots, and report failures "
                         "next to successes.", {})],
               "font": FONT_BODY, "size": 9.2, "color": WHITE}],
             anchor="middle", check=True, check_name="Near-term priority")
    return s


def slide_conclusion(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Conclusion", page, total, notes)
    add_round_rect(s, 0.45, 1.24, 3.68, 3.74, fill=PANEL, line=BORDER,
                   radius=0.06, name="Conclusion summary card")
    add_text(s, 0.62, 1.38, 3.34, 0.18,
             [{"text": "THE CONTRIBUTION", "font": FONT_BODY, "size": 7.6,
               "bold": True, "color": AMBER}], check=False)
    add_text(s, 0.62, 1.60, 3.34, 0.62,
             [{"text": "A working, low-cost early-warning prototype", "font": FONT_TITLE,
               "size": 15.2, "bold": True, "color": WHITE, "line_spacing": 1.0}],
             check=True, check_name="Conclusion heading")
    add_text(s, 0.62, 2.30, 3.34, 0.92,
             [{"text": "An idle Android phone becomes a reconfigurable camera node; an ordinary "
                       "laptop runs all YOLOv8n inference locally — offline, privacy-preserving "
                       "and alert-only.",
               "font": FONT_BODY, "size": 8.9, "color": TEXT, "line_spacing": 1.04}],
             check=True, check_name="Conclusion summary body")
    add_line_h(s, 0.62, 3.34, 3.34, 0.008, color=BORDER, name="Conclusion divider")
    contrib = [
        "Two switchable detection profiles",
        "Human-safe multi-frame alert logic",
        "Latency fix: 2–3 min → ~0.5 s",
        "Transparent preliminary evaluation",
    ]
    add_text(s, 0.62, 3.46, 3.34, 1.24,
             [{"text": t, "bullet": True, "bullet_indent": 0.14, "bullet_color": AMBER,
               "font": FONT_BODY, "size": 9.0, "color": WHITE, "line_spacing": 1.03,
               "space_after": 4.0} for t in contrib],
             check=True, check_name="Conclusion contributions")

    points = [
        ("01", "Working end-to-end system",
         "Live phone camera → ADB/scrcpy → CPU inference → 3-of-5 confirmation → banner, beep, "
         "CSV, snapshot. Humans never alert; 6/6 tests pass."),
        ("02", "Promising preliminary evidence",
         "94% / 62% on two monkey photos at 416 px (92% / 69% at 640 px); live phone test 76%; "
         "~0.5 s end-to-end and ~15 FPS."),
        ("03", "The honest next step",
         "Controlled tabletop trials and field validation are still needed before claiming farm "
         "performance, field reliability or conservation impact."),
    ]
    for i, (num, head, body) in enumerate(points):
        y = 1.24 + i * 1.26
        add_round_rect(s, 4.28, y, 5.27, 1.14, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Conclusion point {num}")
        add_round_rect(s, 4.42, y + 0.16, 0.42, 0.42, fill=PANEL_2, line=BORDER,
                       radius=0.10, name=f"Conclusion badge {num}")
        add_text(s, 4.42, y + 0.16, 0.42, 0.42,
                 [{"text": num, "font": FONT_TITLE, "size": 11.5, "bold": True,
                   "color": AMBER, "align": "center"}], anchor="middle", check=False)
        add_text(s, 4.96, y + 0.12, 4.42, 0.26,
                 [{"text": head, "font": FONT_TITLE, "size": 12.0, "bold": True,
                   "color": WHITE}], check=True, check_name=f"Conclusion point {num} heading")
        add_text(s, 4.96, y + 0.40, 4.42, 0.66,
                 [{"text": body, "font": FONT_BODY, "size": 8.8, "color": TEXT,
                   "line_spacing": 1.03}], check=True,
                 check_name=f"Conclusion point {num} body")
    return s


def slide_references(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "References", page, total, notes)
    refs = [
        "Baral, K., Sharma, H. P., Kunwar, R., Morley, C., Aryal, A., Rimal, B., & Ji, W. (2021). "
        "Human wildlife conflict and impacts on livelihood: A study in community forestry system in "
        "mid-hills of Nepal. Sustainability, 13(23), 13170. https://doi.org/10.3390/su132313170",
        "Koirala, S., Garber, P. A., Somasundaram, D., Katuwal, H. B., Ren, B., Huang, C., & Li, M. "
        "(2021). Factors affecting the crop raiding behavior of wild rhesus macaques in Nepal: "
        "Implications for wildlife management. Journal of Environmental Management, 297, 113331. "
        "https://doi.org/10.1016/j.jenvman.2021.113331",
        "Jocher, G., Chaurasia, A., & Qiu, J. (2023). Ultralytics YOLOv8 (Version 8.0) [Computer "
        "software]. https://github.com/ultralytics/ultralytics",
        "Lin, T.-Y., Maire, M., Belongie, S., Hays, J., Perona, P., Ramanan, D., Dollár, P., & "
        "Zitnick, C. L. (2014). Microsoft COCO: Common objects in context. In Computer Vision – "
        "ECCV 2014 (pp. 740–755). Springer. https://doi.org/10.1007/978-3-319-10602-1_48",
    ]
    y = 1.24
    for i, ref in enumerate(refs, 1):
        h = 0.70
        add_round_rect(s, 0.45, y, 9.10, h, fill=PANEL, line=BORDER_SOFT,
                       radius=0.05, name=f"Reference {i}")
        add_text(s, 0.60, y + 0.17, 0.36, 0.34,
                 [{"text": f"{i}.", "font": FONT_TITLE, "size": 14, "bold": True,
                   "color": AMBER}], check=False)
        add_text(s, 0.98, y + 0.06, 8.40, h - 0.12,
                 [{"text": ref, "font": FONT_BODY, "size": 8.3, "color": TEXT,
                   "line_spacing": 1.02}], anchor="middle", check=True,
                 check_name=f"Reference {i} text")
        y += h + 0.10

    add_round_rect(s, 0.45, 4.48, 9.10, 0.58, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.04, name="Acknowledgements card")
    add_text(s, 0.61, 4.54, 8.80, 0.16,
             [{"text": "ACKNOWLEDGEMENTS", "font": FONT_BODY, "size": 7.2,
               "bold": True, "color": AMBER}], check=False)
    add_text(s, 0.61, 4.70, 8.80, 0.30,
             [{"text": "We thank St. Lawrence SS/College, Chabahil, Kathmandu; mentor Numkant Parajuli; "
                       "science teachers; school administration; classmates and everyone who supported this project.",
               "font": FONT_BODY, "size": 8.4, "italic": True, "color": MUTED}],
             check=True, check_name="Acknowledgements text")
    return s


def slide_thank_you(prs, page: int, total: int, notes: str):
    layout = prs.slide_layouts[2]  # includes YSS logo top-right
    s = prs.slides.add_slide(layout)
    for ph in list(s.placeholders):
        if ph.placeholder_format.idx != 0:
            ph._element.getparent().remove(ph._element)
    add_footer(s, page, total)

    # Style the title placeholder as the template's Caveat "Thank-you" heading.
    title_ph = s.shapes.title
    title_ph.left = Inches(0.60)
    title_ph.top = Inches(1.28)
    title_ph.width = Inches(8.80)
    title_ph.height = Inches(0.98)
    title_ph.name = "Thank-you title"
    tf = title_ph.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.clear()
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.line_spacing = 0.95
    r = p.add_run()
    r.text = "Thank-you"
    _style_run(r, font=FONT_SCRIPT, size=54, bold=False, color=WHITE)
    add_text(s, 0.60, 2.24, 8.80, 0.32,
             [{"text": "Questions & discussion", "font": FONT_TITLE, "size": 18,
               "italic": True, "color": AMBER_SOFT, "align": "center"}],
             check=True, check_name="Thank-you subtitle")
    add_line_h(s, 3.90, 2.68, 2.20, 0.012, color=AMBER, name="Thank-you divider")

    add_text(s, 0.70, 2.84, 8.60, 0.52,
             [{"text": "Wildlife Intrusion Detection and Alert System: Smartphone-as-Camera and "
                       "Laptop-Based YOLOv8 Inference for Low-Cost Early Warning of Monkeys and "
                       "Selected Animals in Nepal",
               "font": FONT_BODY, "size": 10.8, "color": WHITE, "align": "center",
               "line_spacing": 1.04}], check=True, check_name="Thank-you project title")
    add_text(s, 0.70, 3.50, 8.60, 0.28,
             [{"text": "Gaurav Kumar Yadav   ·   Shishir Poudel", "font": FONT_TITLE,
               "size": 14, "bold": True, "color": WHITE, "align": "center"}],
             check=True, check_name="Thank-you researchers")
    add_text(s, 0.70, 3.84, 8.60, 0.24,
             [{"text": "Mentor: Numkant Parajuli   ·   St. Lawrence SS/College, Chabahil, Kathmandu",
               "font": FONT_BODY, "size": 10.4, "color": MUTED, "align": "center"}],
             check=True, check_name="Thank-you school")
    add_text(s, 0.70, 4.12, 8.60, 0.22,
             [{"text": "gauravyad2077@gmail.com   ·   YSS-2026   ·   Computer Science and Artificial Intelligence",
               "font": FONT_BODY, "size": 9.2, "color": DIM, "align": "center"}],
             check=True, check_name="Thank-you email")

    add_round_rect(s, 0.95, 4.62, 8.10, 0.46, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.04, name="Thank-you acknowledgements")
    add_text(s, 1.08, 4.62, 7.84, 0.46,
             [{"text": "With thanks to St. Lawrence SS/College, mentor Numkant Parajuli, science "
                       "teachers, administration, classmates and supporters.",
               "font": FONT_BODY, "size": 8.2, "italic": True, "color": MUTED,
               "align": "center"}], anchor="middle", check=True,
             check_name="Thank-you acknowledgement line")
    s.notes_slide.notes_text_frame.text = notes
    return s
