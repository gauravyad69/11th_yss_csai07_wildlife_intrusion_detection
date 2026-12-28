# Wildlife Intrusion Detection and Alert System — YSS-2026

Combined repository for the YSS-2026 project **Wildlife Intrusion Detection and Alert System: Smartphone-as-Camera and Laptop-Based YOLOv8 Inference for Low-Cost Early Warning of Monkeys and Selected Animals in Nepal**.

It contains both the project deliverables (abstract, poster, presentation, editable sources, and pilot evidence) and the application runtime in one repository.

## Repository layout

| Path | Contents |
| --- | --- |
| `YSS_2026_Wildlife_Intrusion_Detection_Poster.pptx` / `.pdf` / `_preview.png` | Final editable poster, 80 × 100 cm print PDF, and preview |
| `poster_src/` | Poster generator (`build_poster.py`) and master prompt |
| `YSS_2026_Extended_Abstract_Wildlife_Intrusion_Detection_and_Alert_System.docx` | Revised extended abstract |
| `abstract_src/`, `figures/` | Abstract build source and figure assets |
| `YSS_2026_Presentation_Wildlife_Intrusion_Detection_and_Alert_System.pptx` / `.pdf` | Presentation exports |
| `presentation_html/index.html` | Editable nine-slide HTML presentation and speaker notes |
| `presentation_src/` | Presentation build source |
| `data/video_pilot/` | Reviewed 416 px vs 640 px Swayambhu recorded-video pilot and per-clip CSV |
| `runtime/` | Phone-camera + laptop YOLOv8n application, tests, and runtime documentation |
| `others/` | Shared reference presentation decks |

The final submitted copies also include the `CSAI 07_Gaurav Kumar Yadav_St. Lawrence SS College_Wildlife Intrusion Detection and Alert System` Word/PDF files at the repository root. Official YSS templates and shared identity assets are kept alongside them.

## Branches

Both branches include the same YSS-2026 deliverables at the repository root. They differ only in `runtime/`:

- **`main`** — final runtime: browser launcher, locked experiment presets for the controlled tabletop trials, combined Monkey + Animals profile, phone dashboard, hotspot/wireless ADB support, field controls, and the full test suite.
- **`expo-mode`** — Expo Mode runtime: Monkey, Cow, and Elephant with recorded animal-sound alerts, Animal Watch restricted to Cow and Elephant, and the small local web dashboard.

## Runtime quick start

```bash
cd runtime
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Main branch: browser launcher
./start_launcher.sh

# Expo Mode branch: live demo and dashboard
.venv/bin/python wildlife_alert.py --expo
.venv/bin/python web_dashboard.py   # add --port 8081 if 8080 is already in use
```

See `runtime/README.md` and `runtime/docs/` for camera/phone requirements, model provenance, experiment commands, and troubleshooting.

Large model binaries (`*.onnx`, `*.pt`) and the large source video downloads are intentionally ignored by Git; see `runtime/docs/03_models_benchmarks_tests.md` for model provenance and local setup notes.
