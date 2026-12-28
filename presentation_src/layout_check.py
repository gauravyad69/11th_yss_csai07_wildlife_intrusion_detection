"""Text measurement and fit checking for the YSS-2026 deck.

Uses the metric-compatible Liberation font family (same metrics as
Times New Roman / Arial / Courier New) to estimate wrapped text height
and flag any box where text would overflow in PowerPoint.
"""

from __future__ import annotations

import re
from functools import lru_cache

from PIL import ImageFont

FONT_DIR = "/usr/share/fonts/liberation"
WARNINGS: list[str] = []


def reset_warnings() -> None:
    WARNINGS.clear()


def warn(message: str) -> None:
    WARNINGS.append(message)


def _family(font_name: str) -> str:
    name = (font_name or "").lower()
    if "times" in name or "serif" in name or "caveat" in name or "georgia" in name:
        return "serif"
    if "consolas" in name or "courier" in name or "mono" in name:
        return "mono"
    return "sans"


@lru_cache(maxsize=512)
def _font(family: str, pixel_size: int, bold: bool, italic: bool):
    prefix = {
        "serif": "LiberationSerif",
        "sans": "LiberationSans",
        "mono": "LiberationMono",
    }[family]
    style = ("Bold" if bold else "") + ("Italic" if italic else "")
    if not style:
        style = "Regular"
    path = f"{FONT_DIR}/{prefix}-{style}.ttf"
    return ImageFont.truetype(path, max(1, pixel_size))


def text_width_pt(text: str, font: str = "Arial", size: float = 10.0,
                  bold: bool = False, italic: bool = False) -> float:
    scale = 4
    f = _font(_family(font), max(1, round(size * scale)), bool(bold), bool(italic))
    return f.getlength(text) / scale


def text_width_in(text: str, font: str = "Arial", size: float = 10.0,
                  bold: bool = False, italic: bool = False) -> float:
    return text_width_pt(text, font, size, bold, italic) / 72.0


def _metric_factor(font: str, size: float, bold: bool, italic: bool) -> float:
    scale = 4
    px = max(1, round(size * scale))
    f = _font(_family(font), px, bool(bold), bool(italic))
    asc, desc = f.getmetrics()
    return (asc + desc) / px


def norm_paras(paras):
    """Normalise paragraph specs to a list of dicts with runs."""
    if isinstance(paras, (str, dict)):
        paras = [paras]
    out = []
    for para in paras:
        if isinstance(para, str):
            para = {"text": para}
        else:
            para = dict(para)
        runs = para.get("runs")
        if runs is None:
            runs = [(para.get("text", ""), {})]
        norm_runs = []
        for run in runs:
            if isinstance(run, str):
                norm_runs.append((run, {}))
            elif isinstance(run, (tuple, list)):
                text = run[0]
                style = run[1] if len(run) > 1 and run[1] else {}
                norm_runs.append((text, dict(style)))
            elif isinstance(run, dict):
                style = {k: v for k, v in run.items() if k != "text"}
                norm_runs.append((run.get("text", ""), style))
            else:
                norm_runs.append((str(run), {}))
        para["runs"] = norm_runs
        out.append(para)
    return out


def _base_style(para: dict) -> dict:
    return {
        "font": para.get("font", "Arial"),
        "size": para.get("size", 10.0),
        "bold": para.get("bold", False),
        "italic": para.get("italic", False),
    }


def measure_paras(paras, width_in: float, *, margins=(0.0, 0.0, 0.0, 0.0),
                  wrap: bool = True) -> tuple[float, float]:
    """Return (needed_height_in, horizontal_overflow_in)."""
    paras = norm_paras(paras)
    usable_pt = max(1.0, (width_in - margins[0] - margins[2]) * 72.0)
    total_pt = 0.0
    max_overflow_pt = 0.0

    for para in paras:
        base = _base_style(para)
        ls = para.get("line_spacing", 1.0)
        if isinstance(ls, str):
            ls = 1.0
        bullet = para.get("bullet")
        bullet_indent_in = para.get("bullet_indent", 0.16) if bullet else 0.0
        avail_pt = max(1.0, usable_pt - bullet_indent_in * 72.0)

        # tokens: (text, style, is_space, is_newline)
        tokens = []
        if bullet:
            bullet_char = "•" if bullet is True else str(bullet)
            bstyle = dict(base)
            bstyle["size"] = base["size"] * 0.95
            tokens.append((bullet_char + "\u00a0", bstyle, False, False))
        for text, override in para["runs"]:
            style = {**base, **override}
            parts = str(text).split("\n")
            for pi, part in enumerate(parts):
                if pi > 0:
                    tokens.append(("\n", style, True, True))
                for tok in re.findall(r"\S+|\s+", part):
                    tokens.append((tok, style, tok.isspace(), False))

        lines = []  # each: [width_pt, max_size, metric, max_size_on_line]
        cur_w = 0.0
        cur_max_size = 0.0
        cur_metric = 1.15

        def finish_line():
            nonlocal cur_w, cur_max_size, cur_metric
            size_for_height = cur_max_size if cur_max_size > 0 else base["size"]
            lines.append((cur_w, size_for_height, cur_metric if cur_max_size > 0 else _metric_factor(
                base["font"], base["size"], base["bold"], base["italic"])))
            cur_w = 0.0
            cur_max_size = 0.0
            cur_metric = 1.15

        for tok, style, is_space, is_newline in tokens:
            if is_newline:
                finish_line()
                continue
            fw_pt = text_width_pt(tok, style["font"], style["size"], style["bold"], style["italic"])
            if (wrap and not is_space and cur_w > 0.0
                    and cur_w + fw_pt > avail_pt + 0.05):
                finish_line()
            if is_space and cur_w == 0.0:
                continue
            cur_w += fw_pt
            if not is_space:
                if style["size"] > cur_max_size:
                    cur_max_size = style["size"]
                    cur_metric = _metric_factor(
                        style["font"], style["size"], style["bold"], style["italic"])
        finish_line()

        widths = [line[0] for line in lines]
        if widths:
            max_overflow_pt = max(max_overflow_pt, max(widths) - avail_pt)

        for line_w, size_for_height, metric in lines:
            total_pt += size_for_height * metric * float(ls)

        total_pt += float(para.get("space_before", 0.0))
        total_pt += float(para.get("space_after", 0.0))

    needed_in = total_pt / 72.0 + margins[1] + margins[3]
    return needed_in, max(0.0, max_overflow_pt) / 72.0


def fit_check(name: str, paras, width_in: float, height_in: float, *,
              margins=(0.0, 0.0, 0.0, 0.0), wrap: bool = True,
              tolerance: float = 0.03) -> float:
    """Measure text and record a warning if it does not fit its box."""
    needed, overflow = measure_paras(paras, width_in, margins=margins, wrap=wrap)
    if needed > height_in + tolerance:
        sample = norm_paras(paras)[0]["runs"][0][0][:48]
        warn(f"{name}: needs {needed:.2f}in > box {height_in:.2f}in  ({sample!r})")
    if overflow > tolerance:
        sample = norm_paras(paras)[0]["runs"][0][0][:48]
        warn(f"{name}: line overflows width by {overflow:.2f}in  ({sample!r})")
    return needed
