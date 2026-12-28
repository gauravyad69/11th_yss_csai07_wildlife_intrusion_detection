#!/bin/sh
# Push the ONNX Runtime worker + monkey model to a connected Android phone.
# Usage: ./setup_phone.sh <adb-serial>
set -e
if [ -z "${1:-}" ]; then
  echo "Usage: $0 <adb-serial>" >&2
  exit 2
fi
ROOT=$(cd "$(dirname "$0")" && pwd)
S="$1"
D=/data/local/tmp/ort

echo "Target: $S"
adb -s "$S" shell "mkdir -p $D"
adb -s "$S" push "$ROOT/mobile/phone_infer" "$D/phone_infer"
adb -s "$S" push "$ROOT/mobile/lib/libonnxruntime.so" "$D/libonnxruntime.so"
adb -s "$S" push /opt/android-ndk/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/libc++_shared.so "$D/libc++_shared.so"
for m in monkey_yolov8n.onnx monkey_yolov8n_320.onnx monkey_yolov8n_416.onnx; do
  if [ -f "$ROOT/$m" ]; then
    adb -s "$S" push "$ROOT/$m" "$D/$m"
  fi
done
adb -s "$S" shell "chmod +x $D/phone_infer && ls -lh $D"
echo "Done. Run: .venv/bin/python adb_phone_detect.py --serial $S"
