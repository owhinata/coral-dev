#!/usr/bin/env bash
# litert-benchmark.sh — run LiteRT's benchmark_model over the deployed models
# and print one line per model.
#
# usage: litert-benchmark.sh [--device edgetpu|cpu] [--threads N] [--runs N]
#                            [MODEL.tflite ...]
#   --device   edgetpu (default): *_edgetpu.tflite through the Edge TPU delegate
#              cpu: the plain models on the CPU (XNNPACK)
#   --threads  CPU threads (default: 4; the Edge TPU part is not affected)
#   --runs     minimum number of measured runs (default: 50)
#   MODEL      models to run (default: every model for the device next to
#              this script)
#
# For other options run benchmark_model directly: ./benchmark_model --help
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
EDGETPU_LIB=/usr/lib/aarch64-linux-gnu/libedgetpu.so.1
device=edgetpu
threads=4
runs=50
models=()
while [ $# -gt 0 ]; do
    case "$1" in
        --device) device="${2:?}"; shift ;;
        --threads) threads="${2:?}"; shift ;;
        --runs) runs="${2:?}"; shift ;;
        -h|--help) sed -n '2,14p' "$0" | cut -c3-; exit 0 ;;
        -*) echo "Unknown option: $1" >&2; exit 2 ;;
        *) models+=("$1") ;;
    esac
    shift
done
case "$device" in
    edgetpu) extra=(--external_delegate_path="$EDGETPU_LIB") ;;
    cpu) extra=() ;;
    *) echo "Unknown device: $device" >&2; exit 2 ;;
esac
if [ ${#models[@]} = 0 ]; then
    for m in "$DIR"/*.tflite; do
        case "$device:$m" in
            edgetpu:*_edgetpu.tflite) models+=("$m") ;;
            edgetpu:*) ;;
            cpu:*_edgetpu.tflite) ;;
            cpu:*) models+=("$m") ;;
        esac
    done
fi

printf '%-58s %10s %10s %10s\n' "model ($device)" 'init ms' 'first ms' 'avg ms'
status=0
for m in "${models[@]}"; do
    if ! out=$("$DIR/benchmark_model" --graph="$m" --num_threads="$threads" \
                   --num_runs="$runs" "${extra[@]}" 2>&1); then
        echo "$out" | tail -5 >&2
        printf '%-58s %s\n' "$(basename "$m")" FAILED
        status=1
        continue
    fi
    # "Inference timings in us: Init: 91474, First inference: 13463, Warmup (avg): 2961.77, Inference (avg): 2897.84"
    echo "$out" | awk -v name="$(basename "$m")" -F'[:,]' '/Inference timings in us/ {
        printf "%-58s %10.1f %10.1f %10.2f\n", name, $(NF-6) / 1000, $(NF-4) / 1000, $NF / 1000; found = 1 }
        END { if (!found) { printf "%-58s %s\n", name, "NO RESULT"; exit 1 } }' || status=1
done
exit $status
