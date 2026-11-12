#!/usr/bin/env python3
"""GPU thermal cooldown monitor (T1.7).

Waits until the GPU temperature drops to or below ``target_c`` for at least
``stable_s`` consecutive seconds (or until ``timeout_s`` is exceeded).

Writes one log line per poll tick, and returns a JSON summary on stdout (when
``--json`` is passed) so the harness can capture the wait time.

Usage::

    python scripts/cooldown.py [--target-c 45] [--stable-s 5] [--timeout-s 300] \\
                                [--device 0] [--poll-s 2] [--json]

Exit codes:
  0  — temperature reached the target within the timeout
  1  — timeout exceeded (temperature still above target)
  2  — NVML unavailable (skipped; treated as success by the harness)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))


def _gpu_temp(device_id: int) -> float | None:
    """Return the current GPU temperature (°C), or ``None`` if unavailable."""
    try:
        import pynvml
        pynvml.nvmlInit()
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(device_id)
            return float(pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU))
        finally:
            pynvml.nvmlShutdown()
    except Exception:
        return None


def wait_for_cooldown(
    target_c: float = 45.0,
    stable_s: float = 5.0,
    timeout_s: float = 300.0,
    device_id: int = 0,
    poll_s: float = 2.0,
    verbose: bool = True,
) -> dict:
    """Block until the GPU is at or below ``target_c`` for ``stable_s`` seconds.

    Parameters
    ----------
    target_c:   Target temperature ceiling in °C.
    stable_s:   Seconds that must elapse while temp <= target before we declare
                the GPU cool (prevents declaring success on a single lucky sample).
    timeout_s:  Hard limit in seconds; returns with ``success=False`` if exceeded.
    device_id:  GPU device index.
    poll_s:     Polling interval in seconds.
    verbose:    Print a status line on each poll tick when True.

    Returns
    -------
    dict with keys: ``success``, ``elapsed_s``, ``final_temp_c``, ``nvml_available``.
    """
    # Quick check for NVML availability
    temp = _gpu_temp(device_id)
    if temp is None:
        if verbose:
            print("[cooldown] NVML unavailable — skipping cooldown wait (treating as success).")
        return {"success": True, "elapsed_s": 0.0, "final_temp_c": None, "nvml_available": False}

    t_start = time.monotonic()
    stable_since: float | None = None

    while True:
        elapsed = time.monotonic() - t_start
        temp = _gpu_temp(device_id)

        if temp is None:
            if verbose:
                print(f"  [{elapsed:6.1f}s] NVML query failed — aborting cooldown.")
            return {"success": False, "elapsed_s": elapsed, "final_temp_c": None, "nvml_available": True}

        at_target = temp <= target_c

        if at_target:
            if stable_since is None:
                stable_since = time.monotonic()
            stable_elapsed = time.monotonic() - stable_since
        else:
            stable_since = None
            stable_elapsed = 0.0

        if verbose:
            bar = "✓" if at_target else "↓"
            stable_str = f"  stable={stable_elapsed:.0f}/{stable_s:.0f}s" if at_target else ""
            print(f"  [{elapsed:6.1f}s] temp={temp:.1f}°C  target≤{target_c:.0f}°C  {bar}{stable_str}",
                  flush=True)

        if at_target and stable_elapsed >= stable_s:
            if verbose:
                print(f"[cooldown] GPU reached {temp:.1f}°C ≤ {target_c:.0f}°C "
                      f"for {stable_s:.0f}s. Ready.")
            return {"success": True, "elapsed_s": elapsed, "final_temp_c": temp, "nvml_available": True}

        if elapsed >= timeout_s:
            if verbose:
                print(f"[cooldown] Timeout after {elapsed:.1f}s. "
                      f"Current temp: {temp:.1f}°C (target: {target_c:.0f}°C).")
            return {"success": False, "elapsed_s": elapsed, "final_temp_c": temp, "nvml_available": True}

        time.sleep(poll_s)


def main() -> None:
    parser = argparse.ArgumentParser(description="GPU thermal cooldown monitor (T1.7)")
    parser.add_argument("--target-c",  type=float, default=45.0, help="Target temperature (°C)")
    parser.add_argument("--stable-s",  type=float, default=5.0,
                        help="Seconds to remain at or below target (default 5)")
    parser.add_argument("--timeout-s", type=float, default=300.0, help="Hard timeout (s)")
    parser.add_argument("--device",    type=int,   default=0,     help="GPU device index")
    parser.add_argument("--poll-s",    type=float, default=2.0,   help="Poll interval (s)")
    parser.add_argument("--json",      action="store_true",
                        help="Print a JSON summary to stdout on completion")
    args = parser.parse_args()

    result = wait_for_cooldown(
        target_c=args.target_c,
        stable_s=args.stable_s,
        timeout_s=args.timeout_s,
        device_id=args.device,
        poll_s=args.poll_s,
        verbose=True,
    )

    if args.json:
        import json as _json
        print(_json.dumps(result))

    sys.exit(0 if result["success"] else (2 if not result["nvml_available"] else 1))


if __name__ == "__main__":
    main()

