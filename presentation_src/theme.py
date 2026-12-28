"""Design tokens for the YSS-2026 Wildlife Intrusion Detection presentation.

Palette and typography are derived from the official YSS-2026 PowerPoint
template (``Powepoint Templet YSS-2026.pptx``): deep blue master background,
white Times New Roman titles, Arial body, YSS logo and amber accent.
"""

from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
TEMPLATE = BASE / "Powepoint Templet YSS-2026.pptx"
OUTPUT_PPTX = BASE / "YSS_2026_Presentation_Wildlife_Intrusion_Detection_and_Alert_System.pptx"
OUTPUT_PDF = BASE / "YSS_2026_Presentation_Wildlife_Intrusion_Detection_and_Alert_System.pdf"
FIG2 = BASE / "figures" / "fig2_preliminary_detection.png"

# Slide geometry (inches) — 16:9, matches template (10.0 x 5.625 in)
SLIDE_W = 10.0
SLIDE_H = 5.625
MARGIN_X = 0.45
CONTENT_W = 9.10
CONTENT_TOP = 1.24
CONTENT_BOTTOM = 5.14

# Colours
BG = "093378"          # template master background
PANEL = "0E4190"       # card surface
PANEL_2 = "124A9F"     # raised card surface
PANEL_DEEP = "0A2C6B"  # recessed / code strip
BORDER = "3A72C4"
BORDER_SOFT = "2C5FB0"
WHITE = "FFFFFF"
TEXT = "F2F7FF"
MUTED = "BFD3F0"
DIM = "8FB3E8"
AMBER = "FFAB40"       # template accent4
AMBER_SOFT = "FFD699"
AMBER_DARK = "7A4A08"
CYAN = "5BC0EB"
TEAL = "63E6BE"
GREEN = "7EE787"
RED = "FF8A8A"
RED_DARK = "B33939"
GREY = "B8C4D9"
NAVY = "06235C"
CODE_BG = "061D4A"

# Typography
FONT_TITLE = "Times New Roman"
FONT_BODY = "Arial"
FONT_CODE = "Consolas"
FONT_SCRIPT = "Caveat SemiBold"

FOOTER_TEXT = "Wildlife Intrusion Detection and Alert System  ·  YSS-2026  ·  Computer Science and Artificial Intelligence"
