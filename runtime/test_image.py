#!/usr/bin/env python3
"""Run a YOLO ONNX model on a still image and save the annotated result."""

import argparse
import os

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import cv2
import onnxruntime as ort

from detect_webcam import infer, draw


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image")
    ap.add_argument("--model", default="yolov8n.onnx")
    ap.add_argument("--out", default=None)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--names", help="comma-separated class labels")
    args = ap.parse_args()

    session = ort.InferenceSession(args.model, providers=["CPUExecutionProvider"])
    shape = session.get_outputs()[0].shape
    nc = shape[1] - 4 if shape[1] is not None else 80
    names_file = args.model + ".names"
    if args.names:
        names = [n.strip() for n in args.names.split(",")]
    elif os.path.exists(names_file):
        names = [n.strip() for n in open(names_file).read().replace("\n", ",").split(",") if n.strip()]
    else:
        names = ["monkey"] if nc == 1 else [f"class_{i}" for i in range(nc)]

    frame = cv2.imread(args.image)
    if frame is None:
        raise SystemExit(f"Could not read {args.image}")
    detections = infer(session, frame, args.imgsz, args.conf, 0.45)
    tag = args.model.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    draw(frame, detections, 0, names, tag)

    out = args.out or f"result_{tag}_{os.path.basename(args.image)}"
    cv2.imwrite(out, frame)
    print(f"Detections: {[(names[c], round(p, 2)) for _, c, p in detections]}")
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
