# Monkey Watch: 416 px vs 640 px recorded-video pilot

**Source:** DuckTravel, [Swayambhu: The Monkey Temple Watching Over Kathmandu Valley](https://www.youtube.com/watch?v=Y6j9Z-e7Ox8). The Pashupatinath clip was still downloading when the pilot was run and is not included.

## Results

| Outcome | 416 px | 640 px |
| --- | ---: | ---: |
| Monkey-present clips with a verified monkey alert | 7 / 9 | 8 / 9 |
| Monkey-present clips with an alert on the wrong subject | 1 / 9 | 1 / 9 |
| Monkey-present clips with no alert | 1 / 9 | 0 / 9 |
| Monkey-free clips with a false alert | 3 / 11 | 4 / 11 |
| CPU processing throughput | 28.1 FPS | 12.8 FPS |
| Mean CPU processing time per frame | 35.5 ms | 78.0 ms |

416 px processed the footage **2.2× as fast**. At 02:19, 640 px alerted on a monkey briefly visible at the left edge; 416 px did not alert. At 00:18, both presets alerted on a foreground dog instead of the monkeys in the background. That clip counts as a wrong-subject alert, even though its ground-truth label is monkey-present.

The [per-clip CSV](swayambhu_clip_results.csv) contains source timestamps, initial and reviewed labels, alert outcomes, and processing times for both presets. The raw alert count records what the app did; use `first_alert_review` to distinguish a real monkey alert from a wrong-subject alert.

## Method

- Selected 20 non-overlapping six-second windows from one daylight video and labeled them from six one-second-spaced preview frames per window before running the models. Some windows show the same scene or animals. The initial labels were 8 monkey-present and 12 monkey-free.
- Visually reviewed the alert boxes and checked neighboring unannotated frames for ambiguous cases. This found one briefly visible monkey missed during the initial screening, giving 9 monkey-present and 11 monkey-free clips in the reviewed set. This is clip-level annotation with an alert audit; it is not frame-by-frame bounding-box ground truth.
- Fed the same 90 frames per clip to both presets: 640 × 360 video frames sampled at 15 FPS, preserving the 16:9 framing. Each model used the app's regular letterboxing to its own square input size. Used the existing Monkey Watch ONNX exports (`exp_monkey_416` and `exp_monkey_640`) from the same documented source weights.
- Used the project’s CPU detector and alert confirmation logic: confidence ≥0.40, IoU threshold 0.45 for non-maximum suppression, confirmation in 3 of the last 5 frames, and a 10 s cooldown. Reset alert state between clips and used video time as the tracker clock. The timing run processed 1,800 frames per preset on an Intel Core laptop CPU, using three ONNX Runtime threads and alternating preset order by clip after warming both models.
- Processing speed covers preprocessing, CPU inference, postprocessing, and alert confirmation. It excludes video decode, camera transport, display, and evidence saving. Source time of the first alert is a timestamp in the file.

This is a small daylight pilot from one source. It is separate from the planned tabletop study and does not estimate field reliability, low-light performance, or live camera-to-alert latency.
