#!/usr/bin/env bash
# ==============================================================================
# GPU Thermal Cooldown Helper Script
# Waits until GPU temperature drops below TARGET_TEMP before starting a test run.
# ==============================================================================

set -e

TARGET_TEMP=${1:-45}
GPU_INDEX=${2:-0}
POLL_INTERVAL_S=${3:-2}
TIMEOUT_S=${4:-300}

echo "=== GPU Cooldown Monitor ==="
echo "Target Temperature: <= ${TARGET_TEMP}°C"
echo "GPU Device Index:   ${GPU_INDEX}"
echo "Poll Interval:      ${POLL_INTERVAL_S}s"
echo "Timeout:            ${TIMEOUT_S}s"

if ! command -v nvidia-smi &> /dev/null; then
    echo "Warning: nvidia-smi not available. Skipping cooldown wait."
    exit 0
fi

START_TIME=$(date +%s)

while true; do
    CURRENT_TEMP=$(nvidia-smi -i "${GPU_INDEX}" --query-gpu=temperature.gpu --format=csv,noheader,nounits 2>/dev/null || echo "")

    if [ -z "$CURRENT_TEMP" ]; then
        echo "Error: Failed to query GPU temperature."
        exit 1
    fi

    NOW=$(date +%s)
    ELAPSED=$((NOW - START_TIME))

    echo "[${ELAPSED}s] Current GPU ${GPU_INDEX} temperature: ${CURRENT_TEMP}°C (Target: <= ${TARGET_TEMP}°C)"

    if [ "$CURRENT_TEMP" -le "$TARGET_TEMP" ]; then
        echo "GPU has reached target temperature (${CURRENT_TEMP}°C <= ${TARGET_TEMP}°C). Ready to proceed."
        exit 0
    fi

    if [ "$ELAPSED" -ge "$TIMEOUT_S" ]; then
        echo "Warning: Cooldown timed out after ${TIMEOUT_S}s (Current: ${CURRENT_TEMP}°C)."
        exit 1
    fi

    sleep "$POLL_INTERVAL_S"
done

