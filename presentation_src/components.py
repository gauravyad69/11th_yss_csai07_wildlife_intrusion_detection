"""Reusable PowerPoint drawing components for the YSS-2026 deck."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

from layout_check import fit_check, norm_paras, text_width_in, warn
from theme import (
    AMBER, AMBER_SOFT, BORDER, BORDER_SOFT, CYAN, DIM, FONT_BODY, FONT_CODE,
    FONT_TITLE, FOOTER_TEXT, GREEN, MUTED, NAVY, PANEL, PANEL_2, PANEL_DEEP,
    RED, TEXT, WHITE,
)

ALIGN = {
    "left": PP_ALIGN.LEFT,
    "center": PP_ALIGN.CENTER,
    "right": PP_ALIGN.RIGHT,
    "justify": PP_ALIGN.JUSTIFY,
}
ANCHOR = {
    "top": MSO_ANCHOR.TOP,
    "middle": MSO_ANCHOR.MIDDLE,
    "bottom": MSO_ANCHOR.BOTTOM,
}


def rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#").upper())


def _style_run(run, *, font=FONT_BODY, size=10.0, bold=False, italic=False, color=TEXT):
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bool(bold)
    run.font.italic = bool(italic)
    run.font.color.rgb = rgb(color)


def _apply_bullet(paragraph, para: dict) -> None:
    if not para.get("bullet"):
        return
    bullet = para.get("bullet")
    char = "•" if bullet is True else str(bullet)[:1]
    indent_in = float(para.get("bullet_indent", 0.16))
    pPr = paragraph._p.get_or_add_pPr()
    indent_emu = int(Inches(indent_in))
    pPr.set("marL", str(indent_emu))
    pPr.set("indent", str(-indent_emu))

    def el(tag):
        e = OxmlElement(tag)
        return e

    buClr = el("a:buClr")
    srgb = OxmlElement("a:srgbClr")
    srgb.set("val", para.get("bullet_color", para.get("color", TEXT)).lstrip("#").upper())
    buClr.append(srgb)
    buSzPct = el("a:buSzPct")
    buSzPct.set("val", "85000")
    buFont = el("a:buFont")
    buFont.set("typeface", "Arial")
    buChar = el("a:buChar")
    buChar.set("char", char)
    successors = ("a:tabLst", "a:defRPr", "a:extLst")
    for node in (buClr, buSzPct, buFont, buChar):
        pPr.insert_element_before(node, *successors)


def add_text(slide, x: float, y: float, w: float, h: float, paras, *,
             anchor: str = "top", margins=(0.0, 0.0, 0.0, 0.0),
             wrap: bool = True, name: str | None = None, check: bool = True,
             check_name: str | None = None):
    """Add a textbox with rich paragraphs. Returns the shape."""
    paras = norm_paras(paras)
    if check:
        fit_check(check_name or name or "text", paras, w, h, margins=margins, wrap=wrap)
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = bool(wrap)
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = Inches(margins[0])
    tf.margin_top = Inches(margins[1])
    tf.margin_right = Inches(margins[2])
    tf.margin_bottom = Inches(margins[3])
    tf.vertical_anchor = ANCHOR[anchor]
    tf.clear()

    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        align = para.get("align", "left")
        p.alignment = align if isinstance(align, PP_ALIGN) else ALIGN.get(align, PP_ALIGN.LEFT)
        p.line_spacing = float(para.get("line_spacing", 1.0))
        if para.get("space_before"):
            p.space_before = Pt(float(para["space_before"]))
        if para.get("space_after"):
            p.space_after = Pt(float(para["space_after"]))
        _apply_bullet(p, para)
        base_style = {
            "font": para.get("font", FONT_BODY),
            "size": para.get("size", 10.0),
            "bold": para.get("bold", False),
            "italic": para.get("italic", False),
            "color": para.get("color", TEXT),
        }
        for text, override in para["runs"]:
            run = p.add_run()
            run.text = str(text)
            style = {**base_style, **override}
            _style_run(run, **style)
    return tb


def add_shape(slide, kind, x: float, y: float, w: float, h: float, *,
              fill: str | None = None, line: str | None = None,
              line_w: float = 0.75, radius: float | None = None,
              name: str | None = None):
    shp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        shp.name = name
    if fill:
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill)
    else:
        shp.fill.background()
    if line:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(line_w)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    if radius is not None and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            shp.adjustments[0] = float(radius)
        except Exception:
            pass
    return shp


def add_rect(slide, x, y, w, h, *, fill=PANEL, line=None, line_w=0.75,
             name=None, radius=None, kind=MSO_SHAPE.RECTANGLE):
    return add_shape(slide, kind, x, y, w, h, fill=fill, line=line,
                     line_w=line_w, radius=radius, name=name)


def add_round_rect(slide, x, y, w, h, *, fill=PANEL, line=BORDER,
                   line_w=0.75, radius=0.07, name=None):
    return add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h,
                     fill=fill, line=line, line_w=line_w, radius=radius, name=name)


def add_line_h(slide, x, y, w, thickness=0.01, color=BORDER, name=None):
    return add_rect(slide, x, y, w, thickness, fill=color, name=name)


def add_pill(slide, x: float, y: float, text: str, *, size: float = 8.2,
             bold: bool = True, fill: str = AMBER, color: str = NAVY,
             h: float = 0.24, pad_x: float = 0.10, w: float | None = None,
             line: str | None = None, font: str = FONT_BODY,
             name: str | None = None) -> tuple[float, float]:
    tw = text_width_in(text, font, size, bold)
    width = w if w is not None else tw + 2 * pad_x
    add_round_rect(slide, x, y, width, h, fill=fill, line=line, line_w=0.6,
                   radius=0.5, name=name)
    if tw > width - 0.04:
        warn(f"pill {text!r}: text {tw:.2f}in > pill {width:.2f}in")
    add_text(slide, x, y, width, h,
             [{"text": text, "font": font, "size": size, "bold": bold,
               "color": color, "align": "center", "line_spacing": 1.0}],
             anchor="middle", check=False)
    return x + width, width


def add_arrow_right(slide, x, y, w, h, *, fill=AMBER, name=None):
    return add_shape(slide, MSO_SHAPE.RIGHT_ARROW, x, y, w, h, fill=fill,
                     line=None, name=name)


def add_picture_fit(slide, path, x, y, w, h, *, panel_fill=None,
                    panel_line=None, pad=0.0, radius=0.05, name=None):
    """Fit an image inside a box (aspect preserved, centred), optional card."""
    if panel_fill or panel_line:
        add_round_rect(slide, x, y, w, h, fill=panel_fill or PANEL,
                       line=panel_line, radius=radius,
                       name=f"{name or 'Image'} backdrop")
    with Image.open(path) as im:
        aspect = im.width / im.height
    bx, by, bw, bh = x + pad, y + pad, w - 2 * pad, h - 2 * pad
    if bw / bh > aspect:
        ih = bh
        iw = ih * aspect
    else:
        iw = bw
        ih = iw / aspect
    px = bx + (bw - iw) / 2
    py = by + (bh - ih) / 2
    pic = slide.shapes.add_picture(str(path), Inches(px), Inches(py),
                                   Inches(iw), Inches(ih))
    if name:
        pic.name = name
    return pic


def style_title_placeholder(title_ph, title: str) -> float:
    """Format the slide's title placeholder in the template style."""
    title_ph.left = Inches(0.45)
    title_ph.top = Inches(0.25)
    title_ph.width = Inches(8.12)
    title_ph.height = Inches(0.74)
    title_ph.name = "Slide Title"
    size = 26.0
    while size > 21.5 and text_width_in(title, FONT_TITLE, size, bold=True) > 8.05:
        size -= 0.5
    if text_width_in(title, FONT_TITLE, size, bold=True) > 8.08:
        warn(f"title may wrap: {title!r}")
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
    p.alignment = PP_ALIGN.LEFT
    p.line_spacing = 0.95
    r = p.add_run()
    r.text = title
    _style_run(r, font=FONT_TITLE, size=size, bold=True, color=WHITE)
    return size


def add_footer(slide, page_no: int, total: int) -> None:
    add_text(slide, 0.45, 5.27, 7.35, 0.22,
             [{"text": FOOTER_TEXT, "font": FONT_BODY, "size": 7.4, "color": DIM}],
             anchor="middle", check=False, name="Footer")
    add_text(slide, 8.95, 5.26, 0.60, 0.22,
             [{"text": f"{page_no:02d}", "font": FONT_BODY, "size": 8.5,
               "bold": True, "color": MUTED, "align": "right"}],
             anchor="middle", check=False, name="Slide number")


def add_content_slide(prs, title: str, page_no: int, total: int, notes: str = ""):
    layout = prs.slide_layouts[2]  # TITLE_AND_BODY (YSS logo top-right)
    slide = prs.slides.add_slide(layout)
    for ph in list(slide.placeholders):
        if ph.placeholder_format.idx == 1:
            ph._element.getparent().remove(ph._element)
    style_title_placeholder(slide.shapes.title, title)
    add_rect(slide, 0.45, 1.035, 1.15, 0.045, fill=AMBER, name="Title accent")
    add_footer(slide, page_no, total)
    if notes:
        slide.notes_slide.notes_text_frame.text = notes
    return slide


def add_table(slide, x: float, y: float, col_widths, headers, rows, *,
              row_h: float = 0.25, header_h: float = 0.25, size: float = 8.0,
              header_size: float = 7.2, header_color: str = AMBER,
              cell_pad: float = 0.10, row_fills: list[str | None] | None = None,
              name: str = "Table") -> tuple[float, float]:
    total_w = sum(col_widths) + 2 * cell_pad
    total_h = header_h + row_h * len(rows)
    add_round_rect(slide, x, y, total_w, total_h, fill=PANEL_DEEP,
                   line=BORDER_SOFT, radius=0.04, name=f"{name} panel")
    xs = [x + cell_pad]
    for cw in col_widths[:-1]:
        xs.append(xs[-1] + cw)
    for j, header in enumerate(headers):
        add_text(slide, xs[j], y + 0.015, col_widths[j], header_h - 0.03,
                 [{"text": header.upper(), "font": FONT_BODY, "size": header_size,
                   "bold": True, "color": header_color}],
                 anchor="middle", check=True, check_name=f"{name} header {j}")
    add_line_h(slide, x + cell_pad, y + header_h - 0.012,
               total_w - 2 * cell_pad, 0.012, color=BORDER, name=f"{name} header rule")
    for i, row in enumerate(rows):
        ry = y + header_h + i * row_h
        fill = row_fills[i] if row_fills and i < len(row_fills) else None
        if fill:
            add_rect(slide, x + 0.015, ry + 0.005, total_w - 0.03, row_h - 0.01,
                     fill=fill, name=f"{name} row {i} fill")
        if i > 0:
            add_line_h(slide, x + cell_pad, ry, total_w - 2 * cell_pad, 0.006,
                       color=BORDER_SOFT, name=f"{name} row {i} rule")
        for j, cell in enumerate(row):
            if isinstance(cell, dict):
                spec = dict(cell)
            else:
                spec = {"text": str(cell)}
            spec.setdefault("font", FONT_BODY)
            spec.setdefault("size", size)
            spec.setdefault("bold", False)
            spec.setdefault("color", TEXT)
            spec.setdefault("align", "left")
            add_text(slide, xs[j], ry + 0.015, col_widths[j], row_h - 0.03,
                     [spec], anchor="middle", check=True,
                     check_name=f"{name} r{i}c{j}")
    return total_w, total_h


def add_code_block(slide, x: float, y: float, w: float, h: float, lines, *,
                   size: float = 7.5, color: str = MUTED, accent: str = AMBER,
                   label: str | None = None, name: str = "Code block"):
    add_round_rect(slide, x, y, w, h, fill=PANEL_DEEP, line=BORDER_SOFT,
                   radius=0.05, name=f"{name} panel")
    add_rect(slide, x + 0.02, y + 0.08, 0.045, h - 0.16, fill=accent,
             name=f"{name} accent")
    top = y
    tx = x + 0.16
    if label:
        add_text(slide, tx, y + 0.05, w - 0.25, 0.15,
                 [{"text": label.upper(), "font": FONT_BODY, "size": 6.8,
                   "bold": True, "color": accent}], check=False)
        top = y + 0.21
    paras = []
    for line in lines:
        if isinstance(line, dict):
            paras.append(line)
        else:
            paras.append({"text": line, "font": FONT_CODE, "size": size,
                          "color": color, "line_spacing": 1.0})
    add_text(slide, tx, top, w - 0.25, h - (top - y) - 0.05, paras,
             anchor="middle" if not label else "top", wrap=False, check=True,
             check_name=name)
