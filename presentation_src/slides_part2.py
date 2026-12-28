"""Slides 6–9: models/profiles, alert logic, preliminary results, latency."""

from __future__ import annotations

from components import (
    add_arrow_right, add_code_block, add_content_slide, add_line_h,
    add_picture_fit, add_pill, add_rect, add_round_rect, add_table, add_text,
)
from theme import (
    AMBER, AMBER_SOFT, BORDER, BORDER_SOFT, CYAN, DIM, FIG2, FONT_BODY,
    FONT_TITLE, GREEN, MUTED, NAVY, PANEL, PANEL_2, PANEL_DEEP, RED, TEXT,
    WHITE,
)


def slide_models(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Models & profiles: YOLOv8n on laptop CPU", page, total, notes)
    profiles = [
        dict(x=0.45, kicker="PRIMARY · DEFAULT PROFILE", accent=AMBER, title="Monkey Watch",
             tag="416 px", tag_fill=AMBER, tag_color=NAVY,
             sub="Custom YOLOv8n · classes: Monkey / Human",
             pills=[("Monkey → ALERT", GREEN, NAVY), ("Human → IGNORED", "D7DEEA", NAVY),
                    ("conf ≥ 0.40", PANEL_2, MUTED)],
             bullets=[
                 "Model: monkey_yolov8n_416.onnx (320 / 416 / 640 px variants benchmarked).",
                 "Alerts on Monkey only; Human boxes are drawn grey as “(ignored)” and excluded from alert history.",
                 "~22–34 ms per frame at 416 px on the laptop CPU (no GPU).",
             ]),
        dict(x=5.09, kicker="SECONDARY · RECONFIGURABLE PROFILE", accent=CYAN, title="Animal Watch",
             tag="640 px", tag_fill=CYAN, tag_color=NAVY,
             sub="COCO YOLOv8n (80 classes) · filtered to 10 animals",
             pills=[("10 animals → ALERT", GREEN, NAVY), ("person → IGNORED", "D7DEEA", NAVY),
                    ("COCO 640", PANEL_2, MUTED)],
             bullets=[
                 "Alerts on dog, cat, bird, cow, elephant, sheep, horse, bear, zebra, giraffe.",
                 "Other 70 COCO classes are discarded; person boxes are shown grey and never alert.",
                 "~63–97 ms per frame at 640 px; useful pilot, but not a Nepal wildlife model.",
             ]),
    ]
    for idx, prof in enumerate(profiles, 1):
        x = prof["x"]
        add_round_rect(s, x, 1.24, 4.46, 2.38, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"{prof['title']} card")
        add_text(s, x + 0.16, 1.36, 3.10, 0.18,
                 [{"text": prof["kicker"], "font": FONT_BODY, "size": 7.5,
                   "bold": True, "color": prof["accent"]}],
                 check=True, check_name=f"{prof['title']} kicker")
        add_text(s, x + 0.16, 1.57, 2.90, 0.34,
                 [{"text": prof["title"], "font": FONT_TITLE, "size": 18,
                   "bold": True, "color": WHITE}], check=True,
                 check_name=f"{prof['title']} heading")
        add_pill(s, x + 3.48, 1.63, prof["tag"], size=8.0, h=0.24, w=0.82,
                 fill=prof["tag_fill"], color=prof["tag_color"],
                 name=f"{prof['title']} input pill")
        add_text(s, x + 0.16, 1.94, 4.14, 0.22,
                 [{"text": prof["sub"], "font": FONT_BODY, "size": 9.0,
                   "bold": True, "color": AMBER_SOFT if idx == 1 else CYAN}],
                 check=True, check_name=f"{prof['title']} subtitle")
        px = x + 0.16
        for text, fill, color in prof["pills"]:
            px, _ = add_pill(s, px, 2.22, text, size=7.6, h=0.22, fill=fill,
                             color=color, name=f"{prof['title']} pill {text}")
            px += 0.08
        add_text(s, x + 0.16, 2.54, 4.14, 0.96,
                 [{"text": b, "bullet": True, "bullet_indent": 0.13,
                   "bullet_color": prof["accent"], "font": FONT_BODY, "size": 8.6,
                   "color": TEXT, "line_spacing": 1.02, "space_after": 2.5}
                  for b in prof["bullets"]],
                 check=True, check_name=f"{prof['title']} bullets")

    add_round_rect(s, 0.45, 3.76, 9.10, 1.34, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.05, name="Model provenance card")
    add_text(s, 0.61, 3.86, 6.20, 0.18,
             [{"text": "MODEL PROVENANCE & HONEST SCOPE", "font": FONT_BODY,
               "size": 7.5, "bold": True, "color": AMBER}], check=False)
    add_text(s, 6.75, 3.86, 2.64, 0.18,
             [{"text": "pre-exported · not team-trained", "font": FONT_BODY,
               "size": 7.5, "bold": True, "color": MUTED, "align": "right"}],
             check=False)
    left = ("Pre-exported third-party YOLOv8n models (~12 MB ONNX, ~3.2 M params, "
            "~8 GFLOPs). The team did not train a network. Custom weights: Hugging Face "
            "priencelucifer/MONKEY_DETECTION_YOLOV8, exported with Ultralytics 8.4.220 "
            "(ONNX opset 17); original training data unverified.")
    right = ("COCO export: Hugging Face SpotLab/YOLOv8Detection (Lin et al., 2014). "
             "Architecture / framework: Ultralytics YOLOv8 (Jocher et al., 2023). "
             "Our contribution: integration, switchable profiles, alert logic, latency "
             "engineering and evaluation.")
    add_text(s, 0.61, 4.10, 4.26, 0.88,
             [{"text": left, "font": FONT_BODY, "size": 8.6, "color": MUTED,
               "line_spacing": 1.04}], check=True, check_name="Provenance left")
    add_text(s, 5.14, 4.10, 4.26, 0.88,
             [{"text": right, "font": FONT_BODY, "size": 8.6, "color": MUTED,
               "line_spacing": 1.04}], check=True, check_name="Provenance right")
    return s


def slide_alert_logic(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Alert logic: confirmed, rate-limited, human-safe", page, total, notes)
    steps = [
        ("1 · DETECT", "Letterbox → YOLOv8n → NMS; filter to active profile classes."),
        ("2 · THRESHOLD", "Keep target classes with confidence ≥ 0.40; discard everything else."),
        ("3 · HUMAN GUARD", "Human / person → grey “ignored”; excluded from alert history."),
        ("4 · CONFIRM (3 OF 5)", "Target must appear in at least 3 of the last 5 processed frames."),
        ("5 · COOLDOWN (10 S)", "Alert once per species; no repeats until the 10 s species cooldown ends."),
    ]
    for i, (kicker, detail) in enumerate(steps):
        y = 1.24 + i * 0.60
        add_round_rect(s, 0.45, y, 4.72, 0.52, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Alert step {i+1}")
        add_text(s, 0.59, y + 0.06, 4.44, 0.18,
                 [{"text": kicker, "font": FONT_BODY, "size": 7.8, "bold": True,
                   "color": AMBER}], check=True, check_name=f"Alert step {i+1} kicker")
        add_text(s, 0.59, y + 0.24, 4.44, 0.23,
                 [{"text": detail, "font": FONT_BODY, "size": 8.3, "color": TEXT}],
                 check=True, check_name=f"Alert step {i+1} detail")

    add_round_rect(s, 5.32, 1.24, 4.23, 2.92, fill=PANEL, line=BORDER,
                   radius=0.06, name="Alert outputs card")
    add_text(s, 5.48, 1.36, 3.91, 0.18,
             [{"text": "WHEN AN ALERT FIRES", "font": FONT_BODY, "size": 7.5,
               "bold": True, "color": AMBER}], check=False)
    add_text(s, 5.48, 1.56, 3.91, 0.28,
             [{"text": "Four evidence outputs + live UI", "font": FONT_TITLE,
               "size": 12.5, "bold": True, "color": WHITE}],
             check=True, check_name="Alert outputs heading")
    outputs = [
        "Red on-screen banner: “ALERT: MONKEY 94%”.",
        "Two-tone WAV beep (880 → 1320 Hz) via paplay / pw-play / aplay.",
        "CSV row appended to logs/alerts.csv with all event fields.",
        "Annotated JPEG snapshot saved at the alert moment.",
    ]
    add_text(s, 5.48, 1.94, 3.91, 0.82,
             [{"text": t, "bullet": True, "bullet_indent": 0.13,
               "bullet_color": GREEN, "font": FONT_BODY, "size": 8.6,
               "color": TEXT, "line_spacing": 1.02, "space_after": 2.5}
              for t in outputs],
             check=True, check_name="Alert outputs bullets")
    add_text(s, 5.48, 2.82, 3.91, 0.40,
             [{"text": "Tracked fields: timestamp, event_id, profile, species, confidence, "
                       "latency_ms, frame_index, snapshot.",
               "font": FONT_BODY, "size": 7.8, "color": MUTED, "line_spacing": 1.02}],
             check=True, check_name="Alert fields")
    add_line_h(s, 5.48, 3.28, 3.91, 0.008, color=BORDER, name="Alert divider")
    add_text(s, 5.48, 3.34, 3.91, 0.38,
             [{"text": "Hotkeys: M Monkey Watch · A Animal Watch · S manual snapshot · Q quit.",
               "font": FONT_BODY, "size": 8.0, "color": TEXT, "line_spacing": 1.02}],
             check=True, check_name="Alert hotkeys")
    add_text(s, 5.48, 3.74, 3.91, 0.38,
             [{"text": "Unit tests: 6/6 pass — tracker, cooldown, human/empty suppression, "
                       "CSV + snapshot, profile rules, inference.",
               "font": FONT_BODY, "size": 7.8, "bold": True, "color": GREEN,
               "line_spacing": 1.02}],
             check=True, check_name="Alert tests")

    add_code_block(
        s, 0.45, 4.26, 9.10, 0.83,
        ["timestamp,event_id,profile,species,confidence,latency_ms,frame_index,snapshot",
         "2026-12-20T20:59:25+05:45,20261220_205925_001,monkey,Monkey,0.938,25.0,3,"
         "…/snapshots/20261220_205925_001_monkey_Monkey.jpg"],
        size=7.2, label="CSV log — one row per species per event", name="CSV example")
    return s


def slide_prelim_results(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Preliminary results: detection feasibility", page, total, notes)
    fig2_pic = add_picture_fit(s, FIG2, 0.45, 1.24, 4.60, 2.08, panel_fill=WHITE,
                    panel_line=BORDER, pad=0.09, radius=0.04,
                    name="Preliminary detection figure")
    fig2_pic._element.nvPicPr.cNvPr.set(
        "descr",
        "Preliminary custom YOLOv8n detections on two monkey photographs: "
        "Monkey 92% and Monkey 69% confidence.")

    stats = [
        (5.23, 1.24, "94% · 62%", "Monkey Watch · 416 px — two sample photos", AMBER),
        (7.45, 1.24, "92% · 69%", "Monkey Watch · 640 px — same two photos", AMBER),
        (5.23, 2.32, "76%", "live phone test — Monkey confidence, 30 ms processing", GREEN),
        (7.45, 2.32, "0", "alerts on human-only photo — person 90% / 38% ignored", GREEN),
    ]
    for x, y, value, label, accent in stats:
        add_round_rect(s, x, y, 2.10, 1.00, fill=PANEL, line=BORDER,
                       radius=0.06, name=f"Result {value}")
        add_text(s, x + 0.12, y + 0.08, 1.86, 0.36,
                 [{"text": value, "font": FONT_TITLE, "size": 20, "bold": True,
                   "color": accent}], anchor="middle", check=True,
                 check_name=f"Result value {value}")
        add_text(s, x + 0.12, y + 0.46, 1.86, 0.48,
                 [{"text": label, "font": FONT_BODY, "size": 7.9, "color": TEXT,
                   "line_spacing": 1.02}], check=True,
                 check_name=f"Result label {value}")

    headers = ["Test image", "Profile / model", "Result", "Alert + evidence"]
    rows = [
        ["test_monkey1.jpg", "Monkey Watch · 416 px",
         {"text": "Monkey 93.8% → 94%", "bold": True, "color": GREEN},
         "Alert · CSV row + annotated JPEG"],
        ["test_monkey1.jpg", "Monkey Watch · 640 px",
         {"text": "Monkey 92%", "bold": True, "color": GREEN},
         "Alert (earlier 640 px verification)"],
        ["test_monkey2.jpg", "Monkey Watch · 416 px",
         {"text": "Monkey 62%", "bold": True, "color": GREEN},
         "Alert · CSV + snapshot"],
        ["test_monkey2.jpg", "Monkey Watch · 640 px",
         {"text": "Monkey 69%", "bold": True, "color": GREEN},
         "Alert (earlier 640 px verification)"],
        ["test_monkey2.jpg", "Animal Watch · COCO 640",
         {"text": "bear 59% (misclassified)", "bold": True, "color": AMBER},
         "Caveat: COCO is not a wildlife model"],
        ["human-only test photo", "Animal Watch · COCO 640",
         {"text": "person 90% + 38% → ignored", "bold": True, "color": GREEN},
         "No alert · header-only CSV"],
    ]
    add_table(s, 0.45, 3.46, [1.45, 1.95, 2.15, 3.35], headers, rows,
              row_h=0.225, header_h=0.22, size=7.7, header_size=7.0,
              cell_pad=0.10, name="Preliminary results table")
    return s


def slide_latency(prs, page: int, total: int, notes: str):
    s = add_content_slide(prs, "Latency engineering: 2–3 min → ~0.5 s", page, total, notes)
    add_round_rect(s, 0.45, 1.24, 2.62, 2.78, fill=PANEL, line=BORDER,
                   radius=0.06, name="Before card")
    add_text(s, 0.59, 1.36, 2.34, 0.18,
             [{"text": "BEFORE", "font": FONT_BODY, "size": 7.6, "bold": True,
               "color": RED}], check=False)
    add_text(s, 0.59, 1.56, 2.34, 0.32,
             [{"text": "2–3 minutes behind", "font": FONT_TITLE, "size": 14,
               "bold": True, "color": WHITE}], check=True, check_name="Before heading")
    before = [
        "ORT worker threads spin-waited at ~100% CPU on every core.",
        "Process ~470% CPU — camera, decoder and display starved.",
        "Unbounded frame processing + ffmpeg default sync → backlog grew.",
        "Timing metric included the next-frame wait.",
    ]
    add_text(s, 0.59, 1.96, 2.34, 1.36,
             [{"text": t, "bullet": True, "bullet_indent": 0.12, "bullet_color": RED,
               "font": FONT_BODY, "size": 8.2, "color": TEXT, "line_spacing": 1.02,
               "space_after": 2.0} for t in before],
             check=True, check_name="Before bullets")
    add_text(s, 0.59, 3.44, 2.34, 0.42,
             [{"text": "Lag grew with runtime — it was not constant.", "font": FONT_BODY,
               "size": 7.7, "italic": True, "color": RED, "line_spacing": 1.02}],
             check=True, check_name="Before note")

    add_round_rect(s, 3.33, 1.24, 3.34, 2.78, fill=PANEL_2, line=BORDER,
                   radius=0.06, name="Fix card")
    add_text(s, 3.49, 1.36, 3.02, 0.18,
             [{"text": "THE FIX", "font": FONT_BODY, "size": 7.6, "bold": True,
               "color": AMBER}], check=False)
    add_text(s, 3.49, 1.56, 3.02, 0.32,
             [{"text": "Four targeted changes", "font": FONT_TITLE, "size": 14,
               "bold": True, "color": WHITE}], check=True, check_name="Fix heading")
    fixes = [
        "Disable ORT spin-wait (allow_spinning=0); 3 threads; OpenCV 1 thread.",
        "Reader thread + bounded 2-frame queue drops stale frames.",
        "ffmpeg: 1 thread, -fps_mode vfr, -analyzeduration 100000.",
        "Start latency timer after read; install clean SIGTERM / SIGHUP handlers.",
    ]
    add_text(s, 3.49, 1.96, 3.02, 1.28,
             [{"text": t, "bullet": True, "bullet_indent": 0.12, "bullet_color": AMBER,
               "font": FONT_BODY, "size": 8.4, "color": TEXT, "line_spacing": 1.02,
               "space_after": 2.5} for t in fixes],
             check=True, check_name="Fix bullets")
    add_round_rect(s, 3.49, 3.28, 3.02, 0.56, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.04, name="Fix result note")
    add_text(s, 3.60, 3.32, 2.82, 0.48,
             [{"text": "Result: constant ~0.5 s latency, no drift over 8–9 s runs, "
                       "smooth 15 fps.", "font": FONT_BODY, "size": 8.0, "color": TEXT,
               "line_spacing": 1.02}], anchor="middle", check=True,
             check_name="Fix result text")

    add_round_rect(s, 6.93, 1.24, 2.62, 2.78, fill=PANEL, line=BORDER,
                   radius=0.06, name="After card")
    add_text(s, 7.07, 1.36, 2.34, 0.18,
             [{"text": "AFTER · MEASURED", "font": FONT_BODY, "size": 7.6,
               "bold": True, "color": GREEN}], check=False)
    add_text(s, 7.07, 1.56, 2.34, 0.32,
             [{"text": "~0.5 s, constant", "font": FONT_TITLE, "size": 14,
               "bold": True, "color": WHITE}], check=True, check_name="After heading")
    after = [
        ("0.44–0.68 s", "camera-only end-to-end vs live clock"),
        ("0.44–0.53 s", "with 416 px inference on every frame"),
        ("15.2 FPS", "processed throughput; zero steady drops"),
        ("~0.9 CPU core", "process CPU, down from ~470% (4 cores)"),
    ]
    for i, (value, desc) in enumerate(after):
        yy = 1.96 + i * 0.36
        add_text(s, 7.07, yy, 2.34, 0.35,
                 [{"text": value, "font": FONT_TITLE, "size": 10.8, "bold": True,
                   "color": AMBER, "line_spacing": 0.95},
                  {"text": desc, "font": FONT_BODY, "size": 7.5, "color": MUTED,
                   "line_spacing": 1.0}],
                 check=True, check_name=f"After stat {i+1}")
    add_text(s, 7.07, 3.46, 2.34, 0.40,
             [{"text": "Measured 20 Dec 2026 against a live millisecond clock; latency stayed flat.",
               "font": FONT_BODY, "size": 7.6, "italic": True, "color": MUTED,
               "line_spacing": 1.02}], check=True, check_name="After note")

    add_arrow_right(s, 3.07, 2.48, 0.16, 0.26, fill=AMBER, name="Arrow before-fix")
    add_arrow_right(s, 6.67, 2.48, 0.16, 0.26, fill=AMBER, name="Arrow fix-after")

    add_round_rect(s, 0.45, 4.14, 4.46, 0.94, fill=PANEL, line=BORDER,
                   radius=0.05, name="Benchmark card")
    add_text(s, 0.60, 4.22, 4.16, 0.16,
             [{"text": "PROCESSING BENCHMARK · LAPTOP CPU, NO GPU", "font": FONT_BODY,
               "size": 7.2, "bold": True, "color": AMBER}], check=False)
    add_text(s, 0.60, 4.40, 4.16, 0.28,
             [{"text": "320 px 16 ms  ·  416 px 22–34 ms  ·  640 px 75 ms  ·  COCO 640 63–97 ms",
               "font": FONT_BODY, "size": 8.3, "bold": True, "color": WHITE}],
             check=True, check_name="Benchmark line")
    add_text(s, 0.60, 4.68, 4.16, 0.32,
             [{"text": "Inference only; live 416 runs typically 25–50 ms depending on system load and threads.",
               "font": FONT_BODY, "size": 7.4, "color": MUTED, "line_spacing": 1.0}],
             check=True, check_name="Benchmark note")

    add_round_rect(s, 5.09, 4.14, 4.46, 0.94, fill=PANEL, line=BORDER,
                   radius=0.05, name="Latency budget card")
    add_text(s, 5.24, 4.22, 4.16, 0.16,
             [{"text": "WHERE THE ~0.45–0.55 S GOES", "font": FONT_BODY,
               "size": 7.2, "bold": True, "color": CYAN}], check=False)
    add_text(s, 5.24, 4.40, 4.16, 0.62,
             [{"runs": [("camera + encode + ADB + decode ≈ 0.35–0.45 s (most of it)  ·  "
                         "bounded queue 0–0.13 s", {})],
               "font": FONT_BODY, "size": 7.6, "color": TEXT, "line_spacing": 1.02},
              {"runs": [("inference 25–50 ms  ·  draw/display 2–5 ms  ·  startup ~5–7 s once, "
                         "first burst dropped", {})],
               "font": FONT_BODY, "size": 7.6, "color": MUTED, "line_spacing": 1.02}],
             check=True, check_name="Latency budget")
    return s
