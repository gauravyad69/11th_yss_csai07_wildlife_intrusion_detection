#!/usr/bin/env python3
"""Build the revised 2-page YSS-2026 extended abstract from the reviewed template file."""

from __future__ import annotations

import copy
import posixpath
import re
import sys
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from docx.text.paragraph import Paragraph

BASE = Path(__file__).resolve().parent.parent
REVIEW = BASE / "CSAI 07__Gaurav Kumar Yadav_Numkant Parajuli_Wildlife_Intrusion_Detection_and_Alert_System - .docx"
FIG = BASE / "figures" / "fig2_preliminary_detection.png"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "_work_abs" / "draft_v1.docx"

HEADINGS = [
    "1.\tINTRODUCTION",
    "2.\tMATERIALS AND METHODS",
    "3.\tRESULTS AND DISCUSSION",
    "4.\tCONCLUSION",
    "5.\tACKNOWLEDGEMENT",
    "6.\tREFERENCES",
]

INTRO = [
    "Human–wildlife conflict threatens rural livelihoods in Nepal. In Kaski and Tanahun, rhesus "
    "monkeys were the most common crop raiders (74% of crop damage; losses averaged 17% of "
    "household income) [1]; in Kavrepalanchok, macaque damage cost households US$14.9 "
    "(≈ NPR 1,750) on average, or 4.2% of crop income [2]. Current responses are "
    "labour-intensive and only "
    "partly effective, while camera traps and cloud surveillance need dedicated hardware and "
    "connectivity. Because many households and schools own idle smartphones and laptops—and "
    "lightweight detectors such as YOLOv8 run on consumer CPUs without a GPU [3]—this project "
    "develops the Wildlife Intrusion Detection and Alert System: a smartphone acts only as "
    "camera and a laptop performs local inference. A pre-exported YOLOv8n model detects "
    "monkeys, a COCO model covers selected common animals [4], and humans never trigger "
    "alerts. The contribution is an offline, privacy-preserving, alert-only prototype with "
    "switchable profiles and multi-frame confirmation.",
]

METHODS = [
    "A stock Android phone (Android phone A) is the camera; a laptop (Intel Core laptop CPU, "
    "standard laptop RAM, no GPU) processes all frames locally. No phone app is installed: 640 × 480 "
    "video at 15 fps is captured over USB ADB with scrcpy (wireless ADB is a backup), decoded "
    "by ffmpeg, and passed through a bounded two-frame queue that drops stale frames; MJPEG, "
    "snapshot-URL, webcam and still-image sources are also supported. Two pre-exported "
    "third-party YOLOv8n ONNX models run on the laptop CPU: Monkey Watch (416 px) alerts on "
    "Monkey and ignores Human; Animal Watch (640 px) filters COCO to ten animals (dog, cat, "
    "bird, cow, elephant, sheep, horse, bear, zebra, giraffe) and ignores person. Only one "
    "profile runs at a time.",

    "By default, detections require confidence ≥0.40; Human/person are excluded. A target "
    "must appear in 3 of the last 5 frames, with a 10 s per-species cooldown, before an "
    "on-screen banner, two-tone beep, CSV row and annotated JPEG snapshot are produced. "
    "Pending tabletop trials will test 0.5 m vs 2.0 m, bright vs dim light and 416 vs 640 px "
    "in 20 positive and 15 negative trials (empty, human-only, non-target) plus a "
    "printed-animal pilot, measuring detection rate, false alerts, FPS and alert latency.",
]

RESULTS = [
    "Preliminary validation—not overall accuracy or field performance—is reported. Monkey "
    "Watch detected monkeys at 94% and 62% at 416 px (92% and 69% at 640 px; Figure 1). A "
    "live phone test detected Monkey at 76% (30 ms processing latency) and saved an annotated "
    "alert snapshot. Disabling ONNX Runtime spin-waiting and bounding the frame queue cut CPU "
    "from ~470% to ~92% and eliminated a 2–3 minute lag; throughput reached 15.2 FPS with "
    "zero steady drops, and against a live clock, end-to-end latency was 0.44–0.68 s "
    "camera-only and 0.44–0.53 s with 416 px inference. A human-only test produced "
    "person detections at 90% and 38%, both ignored, with zero alerts and a header-only CSV; "
    "all six unit tests passed.",

    "Monkey Watch uses a pre-exported third-party Monkey/Human model (training data not "
    "verified by the team); a human photo yielded a Monkey 65% false positive at confidence "
    "0.25, so 0.5 is advised for demonstrations. Animal Watch is a COCO model filtered to ten "
    "animals, not a Nepal wildlife detector: COCO lacks monkeys, wild boars, leopards, deer "
    "and rhinos, and it misclassified a monkey photo as bear 59%. No controlled tabletop or "
    "field trial has yet been completed, so farm-level detection or false-alert rates cannot "
    "be claimed; planned trials will quantify distance and lighting effects, while "
    "broader species coverage and night evaluation remain future work.",
]

FIGURE_CAPTION = (
    "Figure 1. ",
    "Preliminary single-image detections by the pre-exported Monkey/Human YOLOv8n model on "
    "two sample photographs (92% and 69% confidence at 640 px; 94% and 62% at 416 px). These "
    "images show feasibility only; overall accuracy will be measured in the planned trials.",
)

CONCLUSION = [
    "The prototype demonstrates a working, offline, privacy-preserving early-warning pipeline "
    "that ignores human detections and delivers sub-second alerts on existing devices. "
    "Controlled tabletop trials and field validation are the necessary next step before "
    "claiming farm or conservation impact.",
]

ACK = [
    "We thank St. Lawrence SS/College, Chabahil, Kathmandu, our mentor Numkant Parajuli, our "
    "science teachers, school administration and classmates for their support.",
]

def clone_single_run(tpl_el, text: str) -> Paragraph:
    el = copy.deepcopy(tpl_el)
    p = Paragraph(el, None)
    runs = p.runs
    for extra in runs[1:]:
        extra._element.getparent().remove(extra._element)
    if runs:
        runs[0].text = text
    else:
        raise RuntimeError("template paragraph has no run")
    return p


REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
IMAGE_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"


def _owner_part(rels_name: str) -> str | None:
    if rels_name == "_rels/.rels" or not rels_name.endswith(".rels"):
        return None
    directory, filename = rels_name.rsplit("/", 1)
    if not directory.endswith("/_rels"):
        return None
    base = directory[: -len("/_rels")]
    part = filename[: -len(".rels")]
    return f"{base}/{part}" if base else part


def strip_unused_media(path: Path) -> tuple[int, int]:
    """Remove unreferenced image relationships/media from a saved .docx package."""
    from lxml import etree

    with zipfile.ZipFile(path, "r") as zin:
        infos = zin.infolist()
        entries = {info.filename: zin.read(info.filename) for info in infos}

    removed_rels = 0
    for name in list(entries):
        owner = _owner_part(name)
        if not owner or owner not in entries:
            continue
        root = etree.fromstring(entries[name])
        owner_data = entries[owner]
        changed = False
        for rel in list(root.findall(f"{{{REL_NS}}}Relationship")):
            if rel.get("Type") != IMAGE_REL_TYPE or rel.get("TargetMode") == "External":
                continue
            rid = rel.get("Id", "")
            pattern = rb'r:(?:embed|id|link)="' + re.escape(rid.encode()) + rb'"'
            if not re.search(pattern, owner_data):
                root.remove(rel)
                removed_rels += 1
                changed = True
        if changed:
            entries[name] = etree.tostring(
                root, xml_declaration=True, encoding="UTF-8", standalone=True
            )

    referenced_media: set[str] = set()
    for name, data in entries.items():
        owner = _owner_part(name)
        if not owner:
            continue
        root = etree.fromstring(data)
        base_dir = posixpath.dirname(owner)
        for rel in root.findall(f"{{{REL_NS}}}Relationship"):
            if rel.get("Type") != IMAGE_REL_TYPE or rel.get("TargetMode") == "External":
                continue
            target = rel.get("Target", "")
            if target:
                referenced_media.add(posixpath.normpath(posixpath.join(base_dir, target)))

    removed_media = 0
    keep = []
    for info in infos:
        name = info.filename
        if name.startswith("word/media/") and name not in referenced_media:
            removed_media += 1
            continue
        keep.append(info)

    tmp = path.with_name(path.name + ".tmp")
    with zipfile.ZipFile(tmp, "w") as zout:
        for info in keep:
            zout.writestr(info, entries[info.filename])
    tmp.replace(path)
    return removed_rels, removed_media

def main() -> int:
    doc = Document(str(REVIEW))
    body = doc.element.body
    sect_pr = body.sectPr

    paras = doc.paragraphs
    # Verify expected title block / reviewer file shape before editing.
    assert len(paras) > 55
    assert paras[0].text.startswith("WILDLIFE INTRUSION DETECTION")
    assert paras[6].text == "1.\tINTRODUCTION"
    assert paras[51].text == "Reviewer’s Comment"

    title_block = [p._p for p in paras[:6]]
    heading_tpl = copy.deepcopy(paras[6]._p)
    body_tpl = copy.deepcopy(paras[7]._p)
    caption_tpl = copy.deepcopy(paras[38]._p)
    refs_tpl = [copy.deepcopy(paras[i]._p) for i in (47, 48, 49, 50)]

    # Remove everything after the title block, keeping the final section properties.
    start = list(body).index(paras[6]._p)
    for child in list(body)[start:]:
        if child is not sect_pr:
            body.remove(child)

    def append_el(el):
        sect_pr.addprevious(el)

    def add_heading(text: str):
        p = clone_single_run(heading_tpl, text)
        p._p.getparent()  # no-op
        append_el(p._p)

    def add_body(text: str):
        p = clone_single_run(body_tpl, text)
        append_el(p._p)

    def add_caption(prefix: str, rest: str):
        p = clone_single_run(caption_tpl, prefix)
        r2 = p.add_run(rest)
        r2.font.name = "Times New Roman"
        r2.font.size = Pt(11)
        rPr = r2._element.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = rPr.makeelement(qn("w:rFonts"), {})
            rPr.insert(0, rFonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rFonts.set(qn(attr), "Times New Roman")
        append_el(p._p)

    def add_figure():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf = p.paragraph_format
        pf.space_before = Pt(4)
        pf.space_after = Pt(3)
        pf.keep_with_next = True
        pf.line_spacing = 1.0
        run = p.add_run()
        run.add_picture(str(FIG), width=Inches(5.7))
        append_el(p._p)

    # 1. Introduction
    add_heading(HEADINGS[0])
    for text in INTRO:
        add_body(text)
    # 2. Materials and Methods (materials list removed; concise design)
    add_heading(HEADINGS[1])
    for text in METHODS:
        add_body(text)
    # 3. Results and Discussion
    add_heading(HEADINGS[2])
    add_body(RESULTS[0])
    add_figure()
    add_caption(*FIGURE_CAPTION)
    add_body(RESULTS[1])
    # 4. Conclusion
    add_heading(HEADINGS[3])
    for text in CONCLUSION:
        add_body(text)
    # 5. Acknowledgement
    add_heading(HEADINGS[4])
    for text in ACK:
        add_body(text)
    # 6. References (preserve template formatting and hyperlink relationships)
    add_heading(HEADINGS[5])
    for ref in refs_tpl:
        append_el(ref)

    # Metadata
    cp = doc.core_properties
    cp.title = ("Wildlife Intrusion Detection and Alert System: Smartphone-as-Camera and "
                "Laptop-Based YOLOv8 Inference for Low-Cost Early Warning of Monkeys and "
                "Selected Animals in Nepal")
    cp.author = "Gaurav Kumar Yadav; Shishir Poudel"
    cp.subject = "YSS-2026 Extended Abstract — Computer Science and Artificial Intelligence"
    cp.keywords = "YSS-2026; YOLOv8n; smartphone camera; wildlife; Nepal; edge AI"
    cp.comments = "Revised to two pages per reviewer comments; mentor: Numkant Parajuli."

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    removed_rels, removed_media = strip_unused_media(OUT)
    words = sum(len(t.split()) for group in (INTRO, METHODS, RESULTS, CONCLUSION, ACK) for t in group)
    print("saved", OUT)
    print("paragraphs:", len(doc.paragraphs), "body words:", words)
    print("stripped unused image rels:", removed_rels, "media files:", removed_media)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
