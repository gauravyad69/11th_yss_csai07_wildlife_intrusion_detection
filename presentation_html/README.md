# YSS-2026 presentation — HTML version (template-aligned)

Open **`index.html`** in any modern browser (Chrome, Edge, Firefox, Safari). Everything is local and works offline.

## Structure — follows the YSS-2026 template

The six required sections from `Powepoint Templet YSS-2026.pptx` are kept in the same order, with a table-of-contents slide after the title and one backup references slide at the end:

1. **Title** — project title, YSS-2026 line, YSS logo, school logo, researcher names, mentor, school/college
2. **Table of contents** — route through the talk, section page numbers and backup references note
3. **Motivation** — problem statistics + **Objectives** (required subsection)
4. **Research design** — offline pipeline, profiles, alert logic, and an Animal Watch example
5. **Live results and bench tests** — 22 Dec tabletop results, 24 Dec dusk field examples (hits and failures), measured benchmarks
6. **Monkey Watch: 416 px vs 640 px** — measured comparison on 20 Swayambhu clips
7. **Conclusion** — takeaways, limits and next steps
8. **Thank-you** — closing slide with team, mentor, school and contact
9. **References** — backup sources and footage credit, not spoken

All slides use the existing blue theme and header, with `assets/logo_ss.jpeg` for the school logo. The title and thank-you layouts are unchanged. Slide 3 puts the Motivation text and objectives together, with the detection photo alongside them.

## Presenting

- **← / →**, **Space**, **PageUp / PageDown** — change slide
- **F** — fullscreen
- **N** — toggle speaker notes
- **Home / End** — first / last slide
- Mouse/touch controls appear at the bottom when you move the mouse
- Add `?clean=1` to the URL to hide controls (useful for screenshots or screen recording)
- Add `#4` to the URL to open slide 4 directly

Speaker notes cover slides 1–8: **526 spoken words ≈ 4.0–4.2 min at 125–130 wpm** (slide 9 notes are a backup reminder only).

## Evidence shown

- **Slide 1** — actual low-light field-test alert on a real monkey, 24 Dec 2026, 5–6 pm: **Monkey 81%**.
- **Slide 3** — actual dusk field-test screenshot showing **Monkey 81%**. Statistics: 74% / 17% (Baral et al., 2021) and US$14.9 ≈ NPR 1,750 / 4.2% (Koirala et al., 2021; conversion uses the paper's stated rate 1 NPR = US$0.0085).
- **Slide 4** — offline pipeline plus the actual low-light frame: dog 78%, two people marked `person (ignored)`.
- **Slide 5** — live phone test at 76%; 24 Dec, 5–6 pm dusk examples, including monkey detections at 81%, 64% and 41%, a person mislabeled Monkey at 76% with another monkey missed, a dog mislabeled Monkey at 79%, and cows labeled Elephant at 55%. It also shows 22 Dec tabletop confidence scores, laptop benchmarks, and the later 46/46 automated software-test result.
- **Slide 6** — [Swayambhu comparison](../data/video_pilot/README.md): 416 px vs 640 px on the same daylight clips, with verified alert counts, false alerts on monkey-free clips, and CPU processing speed.
- **Slide 7** — 24 Dec, 5:36 pm: one of three monkeys boxed at 65%, two unboxed.
- **Slide 8** — 24 Dec, 5:38 pm: two real monkeys, 64% & 41%.

The Dec 22 and Dec 24 sessions are **preliminary convenience sessions, not a controlled accuracy estimate**. The Swayambhu comparison is separate from the planned controlled tabletop trials. Models are pre-exported third-party YOLOv8n models. The system is alert-only. The closing slide lists mentor contact: **numkantprj@gmail.com**.

## PowerPoint export

`presentation.pptx` is a one-image-per-slide export of this HTML deck. Rebuild it after slide wording or visual changes so presenters get the current version. The HTML is the editable source; text on the exported PowerPoint slides is not individually editable.
