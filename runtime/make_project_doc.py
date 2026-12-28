#!/usr/bin/env python3
"""Generate a concise but complete Word document for the wildlife project."""

from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

OUT = "Wildlife_Intrusion_Detection_and_Alert_System.docx"

doc = Document()
section = doc.sections[0]
section.top_margin = Inches(0.8)
section.bottom_margin = Inches(0.8)
section.left_margin = Inches(1)
section.right_margin = Inches(1)

style = doc.styles["Normal"]
style.font.name = "Calibri"
style.font.size = Pt(12)

def bullets(items):
    for item in items:
        doc.add_paragraph(item, style="List Bullet")

title = doc.add_heading("Wildlife Intrusion Detection and Alert System", level=0)
title.alignment = WD_ALIGN_PARAGRAPH.CENTER

doc.add_heading("Topic", level=1)
doc.add_paragraph(
    "This project is a camera-based warning system. It watches an area and alerts "
    "people when wild animals appear."
)

doc.add_heading("Objective", level=1)
bullets([
    "To watch for wild animals in farms, streets, parks and schools.",
    "To give a quick alert when an animal is seen.",
    "To help people and wildlife live together without harming animals.",
])

doc.add_heading("Materials", level=1)
bullets([
    "A USB webcam.",
    "A laptop with recognition software.",
    "A way to give an alert, such as a screen message or a buzzer.",
    "A file or notebook to record sightings.",
])

doc.add_heading("Methods", level=1)
bullets([
    "Place the webcam so it faces the area to be watched.",
    "Let the laptop check the camera pictures for animals.",
    "When an animal is seen, the system gives an alert.",
    "Save the time and the animal in a record.",
    "Study the records to learn which animals visit and when.",
])

doc.add_heading("Demonstration model", level=1)
doc.add_paragraph(
    "A small tabletop farmland model is used for the demonstration. Animal cards are "
    "placed in the model to act as visitors. The webcam detects them and the laptop "
    "gives an alert."
)

doc.add_heading("Expected results", level=1)
bullets([
    "The camera shows a clear live picture.",
    "The system detects the animal and gives an alert quickly.",
    "A record of each sighting is saved.",
    "False alarms can be reduced if needed.",
])

doc.add_heading("Conclusion", level=1)
doc.add_paragraph(
    "This project shows that a webcam, a laptop and simple recognition software can "
    "detect wildlife and warn people. It is low-cost, safe for animals, and useful "
    "for homes, farms, streets and schools."
)

doc.save(OUT)
print("Saved:", OUT)
