#!/usr/bin/env python3
"""Real-time object recognition on the laptop webcam using YOLOv8n (ONNX Runtime, CPU).

Model is intentionally the "nano" variant: ~12 MB, ~8.7 GFLOPs, no discrete GPU needed.
"""

import argparse
import os
import time

# This laptop runs Wayland; OpenCV's bundled Qt lacks the Wayland plugin, so
# force its X11/XWayland (xcb) backend when a display is available.
if os.environ.get("DISPLAY") and "wayland" in os.environ.get("QT_QPA_PLATFORM", ""):
    os.environ["QT_QPA_PLATFORM"] = "xcb"

import cv2
import numpy as np
import onnxruntime as ort

from esp32_feed import MJPEGSource, SnapshotSource

COCO_NAMES = [
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck",
    "boat", "traffic light", "fire hydrant", "stop sign", "parking meter", "bench",
    "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra",
    "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove",
    "skateboard", "surfboard", "tennis racket", "bottle", "wine glass", "cup",
    "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
    "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier",
    "toothbrush",
]

COLORS = np.random.default_rng(42).integers(60, 255, size=(len(COCO_NAMES), 3)).tolist()


def letterbox(frame, imgsz):
    """Resize with aspect ratio kept and pad to imgsz x imgsz (YOLO style)."""
    h, w = frame.shape[:2]
    r = min(imgsz / h, imgsz / w)
    nw, nh = int(round(w * r)), int(round(h * r))
    resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((imgsz, imgsz, 3), 114, dtype=np.uint8)
    dw, dh = (imgsz - nw) / 2, (imgsz - nh) / 2
    x0, y0 = int(round(dw)), int(round(dh))
    canvas[y0:y0 + nh, x0:x0 + nw] = resized
    blob = canvas[:, :, ::-1].transpose(2, 0, 1).astype(np.float32) / 255.0
    return np.ascontiguousarray(blob[None, ...]), (r, dw, dh)


def nms(boxes, scores, iou_thres):
    if len(boxes) == 0:
        return []
    order = scores.argsort()[::-1]
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        if order.size == 1:
            break
        rest = order[1:]
        xx1 = np.maximum(boxes[i, 0], boxes[rest, 0])
        yy1 = np.maximum(boxes[i, 1], boxes[rest, 1])
        xx2 = np.minimum(boxes[i, 2], boxes[rest, 2])
        yy2 = np.minimum(boxes[i, 3], boxes[rest, 3])
        inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
        area_i = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
        area_r = (boxes[rest, 2] - boxes[rest, 0]) * (boxes[rest, 3] - boxes[rest, 1])
        iou = inter / np.maximum(area_i + area_r - inter, 1e-6)
        order = rest[iou <= iou_thres]
    return keep


def postprocess(out, frame, geo, imgsz, conf_thres, iou_thres):
    """Decode a (anchors, 4+nc) model output into detections in frame pixels."""
    r, dw, dh = geo
    # ONNX exports differ: some emit pixel-space boxes + raw logits, others
    # emit normalised boxes + already-activated scores. Detect both layouts.
    box_scale = imgsz if out[:, :4].max() <= 2.0 else 1.0
    cls_raw = out[:, 4:]
    scores = (1.0 / (1.0 + np.exp(-cls_raw))
              if cls_raw.min() < 0 or cls_raw.max() > 1 else cls_raw)

    cx, cy, bw, bh = (out[:, 0] * box_scale, out[:, 1] * box_scale,
                      out[:, 2] * box_scale, out[:, 3] * box_scale)
    cls_id = scores.argmax(axis=1)
    conf = scores[np.arange(len(cls_id)), cls_id]
    mask = conf >= conf_thres

    boxes = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], axis=1)[mask]
    boxes[:, [0, 2]] = (boxes[:, [0, 2]] - dw) / r
    boxes[:, [1, 3]] = (boxes[:, [1, 3]] - dh) / r
    h, w = frame.shape[:2]
    boxes[:, [0, 2]] = np.clip(boxes[:, [0, 2]], 0, w)
    boxes[:, [1, 3]] = np.clip(boxes[:, [1, 3]], 0, h)

    kept = nms(boxes, conf[mask], iou_thres)
    return [(boxes[i], int(cls_id[mask][i]), float(conf[mask][i])) for i in kept]


def infer(session, frame, imgsz, conf_thres, iou_thres):
    blob, geo = letterbox(frame, imgsz)
    out = session.run(None, {session.get_inputs()[0].name: blob})[0][0].T  # (anchors, 4+nc)
    return postprocess(out, frame, geo, imgsz, conf_thres, iou_thres)


def draw(frame, detections, fps, names, model_tag):
    for box, cls_id, conf in detections:
        x1, y1, x2, y2 = box.astype(int)
        color = COLORS[cls_id]
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        label = f"{names[cls_id]} {conf:.0%}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        ty = y1 - th - 8 if y1 - th - 8 > 0 else y1 + 2
        cv2.rectangle(frame, (x1, ty), (x1 + tw + 6, ty + th + 6), color, -1)
        cv2.putText(frame, label, (x1 + 3, ty + th + 1), cv2.FONT_HERSHEY_SIMPLEX,
                    0.6, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(frame, f"{model_tag} (CPU) | {fps:.1f} FPS | {len(detections)} objects",
                (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2, cv2.LINE_AA)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="yolov8n.onnx")
    ap.add_argument("--camera", type=int, default=0, help="webcam index (default 0)")
    ap.add_argument("--url", help="ESP32-CAM feed URL, e.g. http://192.168.1.50:81/stream")
    ap.add_argument("--snapshot", action="store_true",
                    help="treat --url as a single-JPEG endpoint (e.g. /capture)")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--conf", type=float, default=0.25, help="confidence threshold")
    ap.add_argument("--iou", type=float, default=0.45, help="NMS IoU threshold")
    ap.add_argument("--no-display", action="store_true", help="print detections only")
    ap.add_argument("--names", help="comma-separated class labels (auto-detected by default)")
    ap.add_argument("--only", help="comma-separated labels to keep, e.g. 'Monkey'")
    ap.add_argument("--benchmark", type=int, default=0, metavar="N",
                    help="run N frames, print inference timing, then exit")
    args = ap.parse_args()

    options = ort.SessionOptions()
    options.intra_op_num_threads = 4   # 4 physical cores on this i7
    session = ort.InferenceSession(args.model, options,
                                   providers=["CPUExecutionProvider"])
    print(f"Model: {args.model} | provider: {session.get_providers()[0]}")

    out_shape = session.get_outputs()[0].shape
    nc = (out_shape[1] - 4) if out_shape[1] is not None else 80
    names_file = args.model + ".names"
    if args.names:
        names = [n.strip() for n in args.names.split(",")]
    elif os.path.exists(names_file):
        with open(names_file) as fh:
            names = [n.strip() for n in fh.read().replace("\n", ",").split(",") if n.strip()]
    elif nc == 80:
        names = COCO_NAMES
    elif nc == 1:
        names = ["monkey"]
    else:
        names = [f"class_{i}" for i in range(nc)]
    keep = None
    if args.only:
        wanted = {n.strip() for n in args.only.split(",")}
        keep = {i for i, n in enumerate(names) if n in wanted}
        print(f"Showing only: {args.only}")
    model_tag = args.model.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    print(f"Classes ({nc}): {', '.join(names)}")

    if args.url:
        if args.snapshot or "/capture" in args.url:
            cap = SnapshotSource(args.url)
            print(f"ESP32-CAM snapshot feed: {args.url}")
        else:
            cap = MJPEGSource(args.url)
            print(f"ESP32-CAM MJPEG stream: {args.url}")
    else:
        cap = cv2.VideoCapture(args.camera, cv2.CAP_V4L2)
        if not cap.isOpened():
            raise SystemExit(f"Cannot open camera /dev/video{args.camera} (try --camera 1/2/3)")
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        print(f"Camera opened: {int(cap.get(3))}x{int(cap.get(4))}")

    if args.benchmark:
        times = []
        for _ in range(args.benchmark):
            ok, frame = cap.read()
            if not ok:
                break
            blob, _ = letterbox(frame, args.imgsz)
            t0 = time.perf_counter()
            session.run(None, {session.get_inputs()[0].name: blob})
            times.append((time.perf_counter() - t0) * 1000)
        cap.release()
        times = np.array(times)
        print(f"Inference over {len(times)} frames: mean {times.mean():.1f} ms, "
              f"median {np.median(times):.1f} ms, p95 {np.percentile(times, 95):.1f} ms "
              f"(~{1000 / times.mean():.1f} FPS max on CPU)")
        return

    print("Press 'q' in the video window to quit (or Ctrl+C in terminal).")
    fps, last = 0.0, time.perf_counter()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Camera frame read failed")
                break
            detections = infer(session, frame, args.imgsz, args.conf, args.iou)
            if keep is not None:
                detections = [d for d in detections if d[1] in keep]
            now = time.perf_counter()
            fps = 0.9 * fps + 0.1 / max(now - last, 1e-6)
            last = now

            if args.no_display:
                summary = ", ".join(f"{names[c]} {p:.0%}" for _, c, p in detections)
                print(f"\rFPS {fps:5.1f} | {len(detections)} objects: {summary:<60}", end="", flush=True)
            else:
                draw(frame, detections, fps, names, model_tag)
                cv2.imshow(f"Object recognition - {model_tag}", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        print("\nInterrupted")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        print("\nDone")


if __name__ == "__main__":
    main()
