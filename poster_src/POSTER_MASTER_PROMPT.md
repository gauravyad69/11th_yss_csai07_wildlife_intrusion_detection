# YSS-2026 Poster — Complete Summary and Master Prompt

## 1. Project identity

- **Event:** 11th Young Scientists Summit (YSS-2026)
- **Category:** Computer Science and Artificial Intelligence
- **Poster code:** CSAI 07
- **Title:** Wildlife Intrusion Detection and Alert System
- **Researchers:** Gaurav Kumar Yadav and Shishir Poudel
- **Mentor:** Numkant Parajuli
- **Institution:** St. Lawrence SS/College, Chabahil, Kathmandu
- **Mentor email:** numkantprj@gmail.com

## 2. Original poster requirements

The poster must:

- Use the official YSS poster template as the visual starting point.
- Be portrait and exactly **80 cm wide × 100 cm high**.
- Keep the YSS branding, school identity, portrait structure, and section hierarchy.
- Be a native, editable PowerPoint poster rather than a flattened image-only poster.
- Use **Times New Roman** throughout.
- Use at least **25 pt** text.
- Use **1.5 line spacing**.
- Justify body paragraphs where appropriate.
- Keep prose to approximately one-quarter of the poster area.
- Include:
  - Title, authors, mentor, institution, category, and poster code.
  - Brief background and objectives.
  - Materials and Methods, preferably as a flowchart.
  - Analytical Results with figures, charts, captions, and labels.
  - A concise bullet-point Conclusion.
  - No more than five references.
  - Optional acknowledgement.
- Reserve the upper-right header area for the poster code.
- Use clear visuals, readable labels, titled figures, and captions.
- Use photos at least **5 × 7 inches** when used as poster evidence.
- Avoid crowded layouts, advertising language, and unsupported claims.

## 3. Evidence and factual decisions

### Background evidence

- In Kaski and Tanahun, rhesus monkeys accounted for **74% of crop damage**.
- Affected households lost about **17% of household income**.
- In Kavrepalanchok, macaque damage averaged **US$14.90 per household**, approximately NPR 1,750, or 4.2% of crop income.
- These values are cited to Baral et al. (2021) and Koirala et al. (2021).

### System description

- A stock Android phone acts as the camera.
- Video is captured at **640 × 480 and 15 FPS** over USB ADB and scrcpy.
- ffmpeg decodes the video.
- A bounded **two-frame queue** drops stale frames.
- The laptop runs pretrained, third-party YOLOv8n ONNX models locally on the CPU.
- **Monkey Watch:** monkey detection at 416 px; human detections are ignored.
- **Animal Watch:** ten selected COCO animal classes at 640 px; people are ignored.
- Confirmation requires confidence of at least 0.40 and a target in **3 of the last 5 frames**.
- A **10-second per-species cooldown** reduces repeated alerts.
- A confirmed alert produces a banner, beep, CSV event, and annotated JPEG.
- The project integrated and tested the system; the team did not train the models.

### Recorded results

Use these as preliminary engineering and field observations, not as accuracy rates:

- Live phone test: Monkey at **76%**, with approximately **30 ms processing time**.
- Dusk field observation, 24 Dec 2026:
  - Real monkey alert at **81%**.
  - Two real monkeys at **64% and 41%**.
  - Person mislabelled as Monkey at **76%**, while another monkey in the same frame was missed.
  - Dog mislabelled as Monkey at **79%** in another observation.
  - Cows were observed labelled as Elephant at **55%**.
  - Motion blur produced false alerts.
- Printed-photo tabletop test, 22 Dec 2026:
  - Monkey **80%**.
  - Cow **92%**.
  - The final poster chart intentionally shows only Monkey and Cow to keep the graphic compact.
  - Elephant and Horse are not shown in Figure 3, although they may remain in source notes if needed.
- Laptop benchmark:
  - **15.2 FPS** processed throughput.
  - **0.44–0.53 s** camera-to-output latency at 416 px.
  - CPU use reduced from approximately **470% to 92%** after queue and runtime fixes.
  - Human-only test produced **0 alerts**.
- Controlled 20-positive / 15-negative trials and the full 416-vs-640 comparison are planned and must be labelled **not yet run** unless new data is supplied.

### Required caveats

- Confidence scores are model confidence values, not detection rates.
- The Dec 22 and Dec 24 observations are preliminary convenience observations, not controlled accuracy estimates.
- A short field session cannot establish field reliability, false-alert rate, or missed-detection rate.
- The system is alert-only and does not deter wildlife.
- Pretrained models are third-party models and were not trained by the team.

## 4. Poster revision history

The poster was revised through the following user requests and decisions:

1. Build a native editable YSS poster from the official template at 80 × 100 cm.
2. Replace instructional template placeholders with project content, visuals, methods, results, conclusions, recommendations, acknowledgements, and references.
3. Replace the literal school-logo placeholder with a real school logo.
4. Reserve the upper-right poster-number field and later set it to **CSAI 07**.
5. Use the verified mentor email **numkantprj@gmail.com**.
6. Enforce Times New Roman, 25 pt minimum, and 1.5 line spacing without text autofit shrinking.
7. Use the actual low-light field screenshots and clearly separate correct alerts, false alerts, missed detections, and confidence scores.
8. Replace small tabletop thumbnails with a clearer analytical chart.
9. Replace the old/superseded architecture graphic with a current offline phone-to-laptop workflow.
10. Fix the conclusion spacing and add a limitations section below the conclusion.
11. Remove the Recommendation section from the final poster.
12. Remove the software-test-passed benchmark tile and replace it with the more useful **0 alerts / human-only test** result.
13. Rename Figure 3 to **Tabletop test · 22 Dec**.
14. Change the Figure 3 caption to **Model confidence for detection (%)**.
15. Remove Elephant and Horse from Figure 3; retain only Monkey and Cow.
16. Replace the methods cards with a four-step flowchart:
    - Capture
    - Process
    - Confirm
    - Alert + Save
17. Replace the school mark with `logo_ss.jpeg`.
18. Compact the conclusion, system limitations, and references so there are no large gaps.
19. Use systematic limitations rather than wording that only describes the team’s unfinished work.

## 5. Final layout specification

### Header

- Light background with a dark top and bottom rule.
- `logo_ss.jpeg` at upper left.
- YSS logo from the official template at upper right.
- Centered summit name, project title, subtitle, authors, mentor, institution, mentor email, and category.
- Poster number box at upper right containing:

  ```text
  Poster No.
  CSAI 07
  ```

### Left column

1. **Background / Introduction**
   - Short problem statement.
   - 74% and 17% statistic tiles.
   - One concise source/context line.

2. **Materials and Methods**
   - Four-step flowchart with directional arrows:
     - 1 · Capture — Android phone, 640 × 480, 15 FPS, USB ADB + scrcpy.
     - 2 · Process — ffmpeg, two-frame queue, laptop CPU, YOLOv8n, Monkey 416 px / Animals 640 px.
     - 3 · Confirm — profile filtering, people ignored, confidence ≥40%, target in 3 of 5 frames.
     - 4 · Alert + Save — cooldown, banner, beep, CSV, annotated JPEG.

3. **Bench Results**
   - 15.2 FPS.
   - 0.44–0.53 s camera-to-output latency.
   - 470% → 92% process CPU use.
   - 0 alerts in the human-only test.

4. **System limitations** as compact bullet points:
   - Low light and motion blur can cause missed detections.
   - A wrong class can cause false alerts; frame checks cannot correct a mislabel.
   - COCO covers ten selected animals but has no monkey class or many local wild species.

### Right column

1. **Results**
   - Four dusk observation images with captions:
     - Correct monkey alert at 81%.
     - Two monkeys at 64% and 41%.
     - Person → Monkey at 76% with a missed monkey.
     - Dog at 78% with people filtered in Animal Watch.
   - Clearly label these as selected examples from one dusk session.

2. **Figure 3 — Tabletop test · 22 Dec**
   - Horizontal chart with only Monkey 80% and Cow 92%.
   - Caption: **Model confidence for detection (%)**.

3. **Conclusion**
   - The phone-to-laptop system works offline at 15.2 FPS with sub-second alerts.
   - Dusk tests caught monkeys, but also missed one and mislabelled a person.
   - It warns people; it does not deter wildlife. Controlled trials are still needed.

4. **References**
   - Keep four compact references, within the five-reference maximum.

## 6. Current deliverables

- Editable PowerPoint: `YSS_2026_Wildlife_Intrusion_Detection_Poster.pptx`
- Print PDF: `YSS_2026_Wildlife_Intrusion_Detection_Poster.pdf`
- PNG preview: `YSS_2026_Wildlife_Intrusion_Detection_Poster_preview.png`
- Generator: `poster_src/build_poster.py`
- Official template: `Poster Templet YSS-2026.pptx`

## 7. Master prompt for recreating the poster

```text
Create a native, editable PowerPoint research poster using the official YSS-2026 poster template as the starting file.

Project identity:
- Event: 11th Young Scientists Summit (YSS-2026)
- Category: Computer Science and Artificial Intelligence
- Poster code: CSAI 07
- Title: Wildlife Intrusion Detection and Alert System
- Researchers: Gaurav Kumar Yadav and Shishir Poudel
- Mentor: Numkant Parajuli
- Institution: St. Lawrence SS/College, Chabahil, Kathmandu
- Mentor email: numkantprj@gmail.com

Canvas and typography:
- Exact portrait size: 80 cm wide × 100 cm high.
- Keep YSS branding and the official portrait hierarchy.
- Use `logo_ss.jpeg` as the school logo.
- Use the YSS logo from the official template.
- Use Times New Roman everywhere.
- Minimum font size: 25 pt.
- Set all paragraph line spacing to 1.5.
- Justify body paragraphs where appropriate.
- Do not use autofit that shrinks text below 25 pt.
- Keep text concise and reserve most of the poster for visual evidence.

Header:
- Put the summit name, title, subtitle, researchers, mentor, institution, mentor email, and category in a centered header.
- Put a visible upper-right box containing “Poster No.” and “CSAI 07”.

Background:
- Explain in a few lines that crop raiding threatens rural livelihoods in Nepal and that a spare phone plus laptop can provide offline wildlife alerts.
- Show 74% crop damage from rhesus monkeys and 17% household income loss as compact statistic tiles.
- Mention the Kavrepalanchok macaque loss of US$14.90 per household with citations [1] and [2].

Materials and Methods:
- Use a clear four-step flowchart instead of dense cards:
  1. Capture — Android phone, 640 × 480, 15 FPS, USB ADB + scrcpy.
  2. Process — ffmpeg, bounded two-frame queue, laptop CPU, pretrained YOLOv8n ONNX; Monkey Watch at 416 px and Animal Watch at 640 px.
  3. Confirm — profile filtering, people ignored, confidence ≥0.40, target in 3 of the last 5 frames.
  4. Alert + Save — 10-second cooldown, banner, beep, CSV event, annotated JPEG.
- Connect the four steps with directional arrows.

Results:
- Use four clearly captioned dusk observation images from the supplied assets:
  - `field_monkey_81.jpg`: correct monkey alert, 81%.
  - `field_monkey_pair.jpg`: two monkeys, 64% and 41%.
  - `field_person_monkey_76.jpg`: person mislabelled Monkey at 76%, with another monkey missed.
  - `dog_ignored.jpg`: dog at 78%, while people are filtered in Animal Watch.
- State that these are selected examples from one dusk session and that confidence scores are not detection rates.
- Include a compact Bench Results area with:
  - 15.2 FPS processed throughput.
  - 0.44–0.53 s camera-to-output latency at 416 px.
  - 470% → 92% process CPU use.
  - 0 alerts in the human-only test.
- Add Figure 3 titled exactly “Fig. 3. Tabletop test · 22 Dec”.
- Use a horizontal chart with only:
  - Monkey — 80%.
  - Cow — 92%.
- Use the caption exactly: “Model confidence for detection (%)”.
- Do not include Elephant or Horse in Figure 3.

Conclusion:
Use three short bullets:
- The phone-to-laptop system works offline at 15.2 FPS with sub-second alerts.
- Dusk tests caught monkeys, but also missed one and mislabelled a person.
- It warns people; it does not deter wildlife. Controlled trials are still needed.

System limitations:
Use compact bullet points describing general system limitations:
- Low light and motion blur can cause missed detections.
- A wrong class can cause false alerts; frame checks cannot correct a mislabel.
- COCO covers ten selected animals but has no monkey class or many local wild species.

References:
Use no more than four compact references:
- [1] Baral et al. 2021. Sustainability 13:13170.
- [2] Koirala et al. 2021. J. Environ. Manage. 297:113331.
- [3] Jocher et al. 2023. Ultralytics YOLOv8 v8.0.
- [4] Lin et al. 2014. Microsoft COCO. ECCV 2014.

Accuracy and evidence rules:
- Call all Dec 22 and Dec 24 observations preliminary convenience observations.
- Label percentages as model confidence, never as accuracy or detection rates.
- State that the models are pretrained third-party models and were not trained by the team.
- Do not claim that the planned 20-positive / 15-negative trials have been completed.
- State that the system is alert-only and does not deter wildlife.

Validation before delivery:
- Confirm one slide only, exactly 80 × 100 cm.
- Confirm all text uses Times New Roman, is at least 25 pt, and has 1.5 line spacing.
- Confirm all text and pictures stay inside the slide bounds.
- Confirm the school logo is `logo_ss.jpeg` and the poster code is CSAI 07.
- Confirm there is no Recommendation section.
- Confirm Figure 3 contains only Monkey and Cow.
- Render the native PowerPoint to PDF and inspect the final visual preview.
- Deliver the editable PPTX, one-page PDF, preview PNG, and generator source.
```
