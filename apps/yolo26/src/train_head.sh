#!/usr/bin/env bash
# train_head.sh — Train the head detector on a GPU machine: YOLO26n on the Open Images heads, then QAT.
#
# Usage: train_head.sh <heads> <out> [yolo detect train options...]
#   heads  dataset directory written by fetch_heads.py
#   out    receives head.pt (the float model) and head_qat.pt (the checkpoint for convert.py --qat)
#
# Environment variables:
#   EPOCHS      epochs of the float training (default 60)
#   QAT_EPOCHS  epochs of the quantization-aware fine-tuning (default 3)
#
# Run it in the environment of requirements-qat.txt.
set -euo pipefail

heads=$(realpath "$1")
mkdir -p "$2"
out=$(realpath "$2")
shift 2
src=$(cd "$(dirname "$0")" && pwd)
export YOLO_AUTOINSTALL=false

cd "$out"        # ultralytics downloads the pretrained weights here
yolo detect train data="$heads/heads.yaml" model=yolo26n.pt imgsz=480 epochs="${EPOCHS:-60}" batch=64 \
    workers=8 project="$out/runs" name=head exist_ok=True plots=False "$@"
cp runs/head/weights/best.pt head.pt

# The QAT picks its checkpoint on validation images, so the test split stays unseen.
python "$src/prepare_heads.py" "$heads" qat_data --split validation --count 500
python "$src/qat.py" --images "$heads/images/train" --data qat_data --weights head.pt --size 480 \
    --epochs "${QAT_EPOCHS:-3}" --out head_qat.pt
