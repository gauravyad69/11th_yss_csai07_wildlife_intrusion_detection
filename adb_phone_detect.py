#!/usr/bin/env python3
"""Laptop camera -> Android phone (via ADB) -> ONNX Runtime on phone -> laptop display.

The phone only runs the neural network; capture, pre/post-processing and display
happen on the laptop. Requires phone_infer + ONNX Runtime pushed to the phone.
"""

import argparse
import os
import struct
import subprocess
import time

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

import cv2
import numpy as np

from detect_webcam import draw, postprocess

DEVICE_DIR = "/data/local/tmp/ort"
PHONE_MODEL = DEVICE_DIR + "/monkey_yolov8n.onnx"


def adb_devices():
    out = subprocess.run(["adb", "devices"], capture_output=True, text=True, check=True).stdout
    return [line.split()[0] for line in out.splitlines() if line.endswith("device")]


def device_model(serial):
    return subprocess.run(["adb", "-s", serial, "shell", "getprop", "ro.product.model"],
                          capture_output=True, text=True).stdout.strip()


def find_serial(prefer="phone_a"):
    serials = adb_devices()
    if not serials:
        raise SystemExit("No ADB device connected")
    for s in serials:
        model = device_model(s)
        if prefer == "phone_b" and model.startswith("SM-S938"):
            return s, model
        if prefer == "phone_a" and model.startswith("CPH"):
            return s, model
    return serials[0], device_model(serials[0])


class PhoneWorker:
    def __init__(self, serial, model, imgsz, provider):
        self.serial = serial
        cmd = ["adb", "-s", serial, "shell",
               f"LD_LIBRARY_PATH={DEVICE_DIR} {DEVICE_DIR}/phone_infer "
               f"{model} {imgsz} {provider} 2>{DEVICE_DIR}/log.txt"]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     bufsize=0)

    def _exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.proc.stdout.read(n - len(buf))
            if not chunk:
                raise EOFError("phone worker closed the stream (check phone log)")
            buf += chunk
        return buf

    def infer(self, frame, imgsz, nc):
        ok, enc = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            raise RuntimeError("JPEG encoding failed")
        payload = struct.pack("<I", len(enc)) + enc.tobytes()
        self.proc.stdin.write(payload)
        self.proc.stdin.flush()
        rows, cols = struct.unpack("<II", self._exact(8))
        data = self._exact(int(rows) * int(cols) * 4)
        arr = np.frombuffer(data, np.float32).reshape(int(rows), int(cols))
        return arr.reshape(1, 4 + nc, -1)[0].T  # (anchors, 4+nc)

    def log(self):
        return subprocess.run(["adb", "-s", self.serial, "shell", f"cat {DEVICE_DIR}/log.txt"],
                              capture_output=True, text=True).stdout.strip()

    def close(self):
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        self.proc.terminate()



class StillSource:
    def __init__(self, path):
        self.frame = cv2.imread(path)
        if self.frame is None:
            raise SystemExit(f"Cannot read {path}")

    def read(self):
        return True, self.frame.copy()

    def release(self):
        pass


def geometry(frame, imgsz):
    h, w = frame.shape[:2]
    r = min(imgsz / h, imgsz / w)
    nw, nh = int(round(w * r)), int(round(h * r))
    return r, (imgsz - nw) // 2, (imgsz - nh) // 2


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial", help="ADB serial (overrides --phone)")
    ap.add_argument("--phone", choices=["phone_a", "phone_b"], default=None,
                    help="pick a connected phone by model (default: Android phone A)")
    ap.add_argument("--phone-model", default=PHONE_MODEL)
    ap.add_argument("--provider", choices=["cpu", "nnapi"], default="cpu")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--image", help="use a still image instead of the webcam (for testing)")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=0.45)
    ap.add_argument("--names", help="comma-separated class labels")
    ap.add_argument("--only", help="comma-separated labels to keep, e.g. Monkey")
    ap.add_argument("--no-display", action="store_true")
    ap.add_argument("--benchmark", type=int, default=0, metavar="N")
    args = ap.parse_args()

    if args.serial:
        serial, model_name = args.serial, device_model(args.serial)
    else:
        serial, model_name = find_serial(args.phone or "phone_a")
    if args.names:
        names = [n.strip() for n in args.names.split(",")]
    else:
        names_file = "monkey_yolov8n.onnx.names"
        if os.path.exists(names_file):
            names = [n.strip() for n in open(names_file).read().replace("\n", ",").split(",") if n.strip()]
        else:
            names = ["monkey"]
    nc = len(names)
    keep = None
    if args.only:
        wanted = {n.strip() for n in args.only.split(",")}
        keep = {i for i, n in enumerate(names) if n in wanted}

    if args.image:
        cap = StillSource(args.image)
        print(f"Using still image: {args.image}")
    else:
        cap = cv2.VideoCapture(args.camera, cv2.CAP_V4L2)
        if not cap.isOpened():
            raise SystemExit(f"Cannot open laptop camera /dev/video{args.camera}")
    worker = PhoneWorker(serial, args.phone_model, args.imgsz, args.provider)
    print(f"Phone: {model_name} ({serial}) | provider: {args.provider} | classes: {names}")
    try:
        if args.benchmark:
            times = []
            for _ in range(args.benchmark):
                ok, frame = cap.read()
                if not ok:
                    break
                t0 = time.perf_counter()
                out = worker.infer(frame, args.imgsz, nc)
                times.append((time.perf_counter() - t0) * 1000)
            cap.release(); worker.close()
            t = np.array(times)
            print(f"{len(t)} frames: mean {t.mean():.0f} ms, median {np.median(t):.0f} ms "
                  f"(~{1000 / t.mean():.1f} FPS end-to-end incl. ADB)")
            print("Phone log:\n" + worker.log())
            return

        print("Press q to quit (or Ctrl+C).")
        fps, last = 0.0, time.perf_counter()
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Camera read failed")
                break
            out = worker.infer(frame, args.imgsz, nc)
            dets = postprocess(out, frame, geometry(frame, args.imgsz),
                               args.imgsz, args.conf, args.iou)
            if keep is not None:
                dets = [d for d in dets if d[1] in keep]
            now = time.perf_counter()
            fps = 0.9 * fps + 0.1 / max(now - last, 1e-6)
            last = now
            if args.no_display:
                summary = ", ".join(f"{names[c]} {p:.0%}" for _, c, p in dets)
                print(f"\rFPS {fps:5.1f} | {len(dets)} objects: {summary:<50}", end="", flush=True)
            else:
                draw(frame, dets, fps, names, "phone-ORT")
                cv2.imshow("Object recognition - phone inference via ADB", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        print("\nInterrupted")
    finally:
        cap.release()
        worker.close()
        cv2.destroyAllWindows()
        print("\nDone")


if __name__ == "__main__":
    main()
