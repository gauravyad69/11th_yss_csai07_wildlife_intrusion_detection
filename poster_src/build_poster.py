"""Build the editable YSS poster and a browser layout proof."""

from base64 import b64encode
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import gettempdir

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Cm, Pt

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'presentation_html' / 'assets'
OUT = ROOT / 'YSS_2026_Wildlife_Intrusion_Detection_Poster.pptx'
FONT = 'Times New Roman'
NAVY, INK, SLATE = '153553', '172F45', '40586D'
TEAL, LIGHT, PALE = '166D65', 'F3F7FA', 'E3F1EE'
WHITE, LINE, RED = 'FFFFFF', 'D4E1E9', '8C3C32'


def build():
    deck = Presentation(ROOT / 'Poster Templet YSS-2026.pptx')
    deck.slide_width, deck.slide_height = Cm(80), Cm(100)
    slide = deck.slides[0]
    template_logo = next(s.image.blob for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE)
    for shape in list(slide.shapes):
        shape._element.getparent().remove(shape._element)
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = RGBColor.from_string(WHITE)
    proof = []

    def position(x, y, w, h):
        assert x >= 0 and y >= 0 and x + w <= 80.001 and y + h <= 100.001
        return f'left:{x*1.25}%;top:{y}%;width:{w*1.25}%;height:{h}%;'

    def rect(name, x, y, w, h, color, kind=MSO_SHAPE.RECTANGLE):
        shape = slide.shapes.add_shape(kind, Cm(x), Cm(y), Cm(w), Cm(h))
        shape.name = name
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(color)
        shape.line.fill.background()
        arrow_clips = {
            MSO_SHAPE.RIGHT_ARROW: 'polygon(0 34%,65% 34%,65% 0,100% 50%,65% 100%,65% 66%,0 66%)',
            MSO_SHAPE.DOWN_ARROW: 'polygon(35% 0,65% 0,65% 50%,100% 50%,50% 100%,0 50%,35% 50%)',
            MSO_SHAPE.LEFT_ARROW: 'polygon(0 50%,35% 0,35% 34%,100% 34%,100% 66%,35% 66%,35% 100%)',
        }
        clip = f';clip-path:{arrow_clips[kind]}' if kind in arrow_clips else ''
        proof.append(f'<div class="item" style="{position(x,y,w,h)}background:#{color}{clip}"></div>')

    def text(name, x, y, w, h, value, size=30, color=INK, bold=False, align='left', middle=False):
        assert size >= 25
        shape = slide.shapes.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h))
        shape.name = name
        frame = shape.text_frame
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE if middle else MSO_ANCHOR.TOP
        for i, line in enumerate(value.split('\n')):
            p = frame.paragraphs[0] if not i else frame.add_paragraph()
            p.alignment = {'left': PP_ALIGN.LEFT, 'center': PP_ALIGN.CENTER,
                           'right': PP_ALIGN.RIGHT, 'justify': PP_ALIGN.JUSTIFY}[align]
            p.line_spacing = 1.5
            p.space_before = p.space_after = Pt(0)
            run = p.add_run()
            run.text = line
            run.font.name, run.font.size, run.font.bold = FONT, Pt(size), bold
            run.font.color.rgb = RGBColor.from_string(color)
        style = (f'{position(x,y,w,h)}font-size:{size * 0.04409722}cqw;color:#{color};'
                 f'font-weight:{700 if bold else 400};text-align:{align};')
        cls = 'item copy middle' if middle else 'item copy'
        proof.append(f'<div class="{cls}" style="{style}">' +
                     ''.join(f'<p>{escape(line)}</p>' for line in value.split('\n')) + '</div>')

    def picture(name, source, x, y, w, h, evidence=False):
        blob = source.read_bytes() if isinstance(source, Path) else source
        with Image.open(BytesIO(blob)) as img:
            if evidence:
                assert min(w, h) >= 12.7 and max(w, h) >= 17.78
                print(f'{name}: {img.width}×{img.height} px, {img.width / (w / 2.54):.0f} ppi at print size')
            mime = Image.MIME[img.format]
        shape = slide.shapes.add_picture(BytesIO(blob), Cm(x), Cm(y), Cm(w), Cm(h))
        shape.name = name
        shape._element.nvPicPr.cNvPr.set('descr', name)
        data = b64encode(blob).decode()
        proof.append(f'<img class="item" alt="{escape(name)}" style="{position(x,y,w,h)}" src="data:{mime};base64,{data}">')

    def section(title, x, y, w):
        rect(title + ' rule', x, y, w, .13, TEAL)
        text(title, x, y + .33, w, 2.65, title, 47, NAVY, True)

    # Template header: school on the left, summit mark and board number on the right.
    rect('Header', 0, 0, 80, 15, LIGHT)
    rect('Header top rule', 0, 0, 80, .38, NAVY)
    rect('Header bottom rule', 0, 14.8, 80, .2, NAVY)
    picture('St. Lawrence Secondary School logo', ROOT / 'logo_ss.jpeg', 2, 4.3, 7.3, 5.93)
    picture('Young Scientists Summit logo from template', template_logo, 69, 1.0, 9.5, 9.5)
    text('Summit', 10, .9, 59, 2.05, '11th Young Scientists Summit (YSS-2026)', 37, TEAL, True, 'center', True)
    text('Project title', 10, 3.25, 59, 4.35, 'Wildlife Intrusion Detection and Alert System', 77, NAVY, True, 'center', True)
    text('Project subtitle', 10, 7.7, 59, 1.7, 'Offline wildlife alerts with a smartphone camera and laptop', 31, TEAL, False, 'center', True)
    text('Authors and mentor', 10, 9.55, 59, 1.5, 'Gaurav Kumar Yadav and Shishir Poudel  ·  Mentor: Numkant Parajuli', 31, INK, True, 'center', True)
    text('Affiliation', 10, 11.0, 59, 1.35, 'St. Lawrence SS/College, Chabahil, Kathmandu', 27, INK, False, 'center', True)
    text('Mentor contact', 10, 12.32, 59, 1.25, 'Mentor email: numkantprj@gmail.com', 25, INK, False, 'center', True)
    text('Category', 10, 13.42, 59, 1.4, 'Computer Science and Artificial Intelligence', 26, TEAL, True, 'center', True)
    rect('Poster number box', 69.25, 10.65, 9, 3.55, WHITE)
    text('Poster number (editable)', 69.25, 10.65, 9, 3.55, 'Poster No.\nCSAI 07', 26, NAVY, True, 'center', True)

    left, lw, right, rw = 2, 34.8, 38.6, 39.4
    section('Background / Introduction', left, 16.4, lw)
    text('Background and objective', left, 19.55, lw, 4.3,
         'Crop raiding threatens rural livelihoods in Nepal. We tested whether a spare phone and an ordinary laptop could provide offline wildlife alerts.', 33, align='justify')
    for x, value, label in [(2, '74%', 'crop damage from\nrhesus monkeys [1]'),
                            (19.8, '17%', 'household income lost\nto crop damage [1]')]:
        rect('Background statistic', x, 24.15, 17, 5.75, PALE)
        text('Statistic value', x+.55, 24.15, 15.9, 2.55, value, 46, TEAL, True, 'left', True)
        text('Statistic label', x+.55, 26.85, 15.9, 2.65, label, 25)
    text('Background sources and context', left, 30.0, lw, 2.3,
         'Kaski and Tanahun [1]; Kavrepalanchok macaque damage averaged US$14.90 per household [2].', 25, align='justify')

    section('Materials and Methods', left, 33, lw)
    flow = [
        (left, 36.0, '1 · CAPTURE', 'Phone video\n640 × 480 · 15 FPS\nUSB ADB + scrcpy'),
        (20.25, 36.0, '2 · PROCESS', 'ffmpeg → 2-frame queue\nLaptop CPU · YOLOv8n ONNX\nMonkey 416 px / Animals 640 px'),
        (20.25, 47.75, '3 · CONFIRM', 'Profile filters detections\nPeople ignored · ≥40% confidence\nTarget in 3 of last 5 frames'),
        (left, 47.75, '4 · ALERT + SAVE', '10 s cooldown per species\nBanner + beep\nCSV event + annotated JPEG'),
    ]
    for x, y, heading, detail in flow:
        rect(heading + ' block', x, y, 16.35, 9.25, LIGHT)
        rect(heading + ' top rule', x, y, 16.35, .26, TEAL)
        text(heading, x+.6, y+.55, 15.2, 2.0, heading, 29, NAVY, True)
        text(heading + ' detail', x+.6, y+2.7, 15.2, 6.0, detail, 25)
    rect('Capture to process arrow', 18.0, 39.15, 1.9, 2.1, TEAL, MSO_SHAPE.RIGHT_ARROW)
    rect('Process to confirm arrow', 27.15, 45.65, 2.0, 1.75, TEAL, MSO_SHAPE.DOWN_ARROW)
    rect('Confirm to alert arrow', 18.0, 51.3, 1.9, 2.1, TEAL, MSO_SHAPE.LEFT_ARROW)
    text('Figure 1 caption', left, 57.4, lw, 1.7, 'Fig. 1. Offline phone-to-laptop alert flow.', 27, SLATE)
    text('Model profiles', left, 59.15, lw, 4.4,
         'Monkey Watch targets monkeys at 416 px. Animal Watch checks ten COCO classes at 640 px.', 25, align='justify')

    section('Bench Results', left, 66.1, lw)
    for (x, y), (value, label) in zip([(2, 69.4), (19.8, 69.4), (2, 74.95), (19.8, 74.95)], [
        ('15.2 FPS', 'processed throughput'),
        ('0.44–0.53 s', 'camera-to-output latency'),
        ('470% → 92%', 'process CPU use'),
        ('0 alerts', 'human-only test'),
    ]):
        rect(label + ' tile', x, y, 17, 5.05, PALE)
        text(label + ' value', x+.45, y+.15, 16.1, 2.8, value, 43, TEAL, True, 'center', True)
        text(label, x+.45, y+3.03, 16.1, 1.65, label, 26, INK, False, 'center', True)
    text('Benchmark notes', left, 80.55, lw, 2.85,
         'Timing measured with 416 px inference on a laptop. CPU scale: 100% = one logical core.', 25, SLATE, align='justify')

    section('System limitations', left, 84.4, lw)
    limitations = [
        'Low light and motion blur can cause missed detections.',
        'A wrong class can cause false alerts; frame checks cannot correct a mislabel.',
        'COCO covers ten selected animals, but has no monkey class or many local wild species.',
    ]
    for i, line in enumerate(limitations):
        y = 87.35 + i*1.85
        text('System limitation bullet', left, y, 1, 1.45, '•', 28, RED, True)
        text(f'System limitation {i+1}', left+1.05, y, lw-1.05, 1.55, line, 25)

    section('Results', right, 16.4, rw)
    text('Field results title', right, 19.45, rw, 2.15,
         'Fig. 2. Dusk observations · 24 Dec 2026', 35, NAVY, True)
    evidence = [
        (38.6, 22.0, 'field_monkey_81.jpg', 'A · Correct monkey alert', 'Monkey on a post: 81%.', TEAL),
        (59.8, 22.0, 'field_monkey_pair.jpg', 'B · Two monkeys detected', 'Model confidence: 64% and 41%.', TEAL),
        (38.6, 40.4, 'field_person_monkey_76.jpg', 'C · False alert and missed monkey', 'Person labelled Monkey (76%);\nmonkey on the wall unboxed.', RED),
        (59.8, 40.4, 'dog_ignored.jpg', 'D · Dog alert; people ignored', 'Dog: 78%; two people filtered\nin Animal Watch.', TEAL),
    ]
    for x, y, file, heading, detail, accent in evidence:
        picture(heading, ASSETS / file, x, y, 18.2, 13.65, True)
        text(heading, x, y+13.8, 18.2, 1.5, heading, 27, accent, True)
        text('Evidence detail ' + file, x, y+15.35, 18.2, 2.76, detail, 25)
    text('Field result caveat', right, 59.05, rw, 2.9,
         'Selected examples from one dusk session. Confidence scores do not estimate detection or false-alert rates.', 26, SLATE, align='justify')

    rect('Tabletop chart panel', right, 62.55, rw, 10.35, LIGHT)
    text('Figure 3 chart title', right+.7, 62.8, rw-1.4, 1.75,
         'Fig. 3. Tabletop test · 22 Dec', 32, NAVY, True)
    text('Figure 3 chart caption', right+.7, 64.65, rw-1.4, 1.5,
         'Model confidence for detection (%)', 26, SLATE)
    for i, (animal, value) in enumerate([('Monkey', 80), ('Cow', 92)]):
        y = 66.9 + i*2.05
        text(animal + ' chart label', right+.65, y-.2, 7.0, 1.6, animal, 26, middle=True)
        rect(animal + ' chart scale', right+8.0, y+.12, 24.7, .95, LINE)
        rect(animal + ' chart value bar', right+8.0, y+.12, 24.7*value/100, .95, TEAL)
        text(animal + ' chart value', right+33.0, y-.2, 4.7, 1.6, f'{value}%', 27, TEAL, True, 'right', True)
    for x, label in [(46.6, '0%'), (58.95, '50%'), (71.3, '100%')]:
        rect('Scale tick ' + label, x, 71.05, .07, .36, SLATE)
        text('Scale ' + label, x-2.0, 71.45, 4.0, 1.4, label, 25, SLATE, align='center')

    section('Conclusion', right, 73.8, rw)
    for i, line in enumerate([
        'The phone-to-laptop system works offline at 15.2 FPS with sub-second alerts.',
        'Dusk tests caught monkeys, but also missed one and mislabelled a person.',
        'It warns people; it does not deter wildlife. Controlled trials are still needed.',
    ]):
        y = 76.85 + i*1.85
        height = 1.75
        text('Conclusion bullet', right, y, 1, 1.65, '•', 28, TEAL, True)
        text(f'Conclusion {i+1}', right+1.05, y, rw-1.05, height, line, 27)

    section('References', right, 85.0, rw)
    refs = [
        '[1] Baral et al. 2021. Sustainability 13:13170.',
        '[2] Koirala et al. 2021. J. Environ. Manage. 297:113331.',
        '[3] Jocher et al. 2023. Ultralytics YOLOv8 v8.0.',
        '[4] Lin et al. 2014. Microsoft COCO. ECCV 2014.',
    ]
    for i, ref in enumerate(refs):
        text(f'Reference {i+1}', right, 88.15 + i*1.75, rw, 1.5, ref, 25)

    deck.core_properties.title = 'Wildlife Intrusion Detection and Alert System — YSS-2026 Poster'
    deck.core_properties.author = 'Gaurav Kumar Yadav; Shishir Poudel'
    deck.save(OUT)
    proof_path = Path(gettempdir()) / 'opencode' / 'yss_poster_proof.html'
    proof_path.parent.mkdir(exist_ok=True)
    proof_path.write_text('''<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0}main{position:relative;width:100vw;aspect-ratio:4/5;container-type:inline-size;background:white}
.item{position:absolute}.copy{font-family:"Times New Roman","Liberation Serif",serif;line-height:1.5}.copy p{margin:0}.middle{display:flex;flex-direction:column;justify-content:center}
</style><main>''' + ''.join(proof) + '</main><script>window.addEventListener("load",()=>{const bad=[...document.querySelectorAll(".copy")].filter(e=>e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1);document.documentElement.dataset.overflow=bad.map(e=>e.textContent).join(" | ");});</script>')
    print(OUT)
    print(proof_path)


if __name__ == '__main__':
    build()
