#!/usr/bin/env python3
"""GPU calibration script (T1.6).

Runs three sequential phases to characterise the GPU power and thermal envelope:
  1. Idle       — no kernel, 60 s
  2. Compute    — FMA-bound stress kernel, 60 s  (requires the ``stress_runner`` binary)
  3. Memory     — streaming-copy stress kernel, 60 s

Telemetry is recorded throughout via :class:`telemetry.logger.NvmlLogger` and
saved to ``results/raw/calibration_<phase>_<timestamp>.csv``.

A human-readable summary is written to ``docs/calibration.md``.

Usage::

    python scripts/calibrate.py [--config config.yaml] [--duration-s 60] \\
                                 [--device 0] [--binary build/stress_runner] \\
                                 [--env cloud|final|local]

The ``--env`` flag is recorded in every CSV header and in the summary doc so
cloud vs. final-machine measurements stay distinguishable.
"""
from __future__ import annotations

import argparse
import datetime
import os
import subprocess
import sys
import time
from pathlib import Path

# Ensure the repo root is on sys.path so we can import local packages.
_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from telemetry.logger import NvmlLogger, load_csv
from telemetry.energy import energy_summary
from telemetry.throttle import compute_throttle_stats, throttle_summary_lines
from harness.metadata import collect_metadata


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_tag() -> str:
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def _run_phase(
    name: str,
    duration_s: float,
    device_id: int,
    output_dir: Path,
    env_label: str,
    extra_meta: dict,
    stress_cmd: list[str] | None = None,
) -> dict:
    """Run one calibration phase, return summary dict."""
    print(f"\n{'='*60}")
    print(f"  Phase: {name}  ({duration_s:.0f} s)")
    print(f"{'='*60}")

    logger = NvmlLogger(device_id=device_id, rate_hz=10)
    logger.start()

    t_start = time.monotonic()
    proc = None

    if stress_cmd:
        try:
            proc = subprocess.Popen(stress_cmd, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            print(f"  [WARNING] stress_runner binary not found: {stress_cmd[0]}")
            print("  Running idle instead (compile the CUDA binary to get real stress).")
            proc = None

    # Wait for the requested duration (poll every 0.5 s so we can print progress)
    while time.monotonic() - t_start < duration_s:
        remaining = duration_s - (time.monotonic() - t_start)
        samples = logger.get_samples()
        power_str = ""
        if samples:
            last = samples[-1]
            import math
            if not math.isnan(last.power_w):
                power_str = f"  power={last.power_w:.1f} W"
            if not math.isnan(last.temp_c):
                power_str += f"  temp={last.temp_c:.0f} °C"
        print(f"\r  remaining={remaining:.0f}s  samples={len(samples)}{power_str}    ",
              end="", flush=True)
        time.sleep(0.5)

    if proc is not None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    logger.stop()
    print()  # newline after progress line

    # Save CSV
    timestamp = _now_tag()
    csv_path = output_dir / f"calibration_{name}_{timestamp}.csv"
    meta = {
        "phase": name,
        "env": env_label,
        "duration_s": duration_s,
        **extra_meta,
    }
    logger.to_csv(csv_path, metadata=meta)
    print(f"  Saved: {csv_path}")

    # Compute summary
    samples = logger.get_samples()
    summ = energy_summary(samples)
    throttle = compute_throttle_stats(samples)

    result = {
        "phase": name,
        "csv": str(csv_path),
        "n_samples": summ["n_samples"],
        "duration_s": summ["duration_s"],
        "mean_power_w": summ["mean_power_w"],
        "peak_power_w": summ["peak_power_w"],
        "trapezoid_j": summ["trapezoid_j"],
        "nvml_counter_j": summ["nvml_counter_j"],
        "peak_temp_c": summ["peak_temp_c"],
        "final_temp_c": summ["final_temp_c"],
        "any_throttle_s": throttle.any_throttle_s,
        "throttle_fraction": throttle.throttle_fraction,
        "per_reason_s": throttle.per_reason_s,
    }

    # Print live summary
    import math
    def _fmt(v):
        return f"{v:.2f}" if isinstance(v, float) and not math.isnan(v) else str(v)

    print(f"  Summary: mean_power={_fmt(result['mean_power_w'])} W  "
          f"peak_power={_fmt(result['peak_power_w'])} W  "
          f"energy={_fmt(result['trapezoid_j'])} J  "
          f"peak_temp={_fmt(result['peak_temp_c'])} °C  "
          f"throttle={result['any_throttle_s']:.1f} s")

    return result


def _write_docs(results: list[dict], meta: dict, out_path: Path, env_label: str) -> None:
    """Write a Markdown calibration report to docs/calibration.md."""
    import math

    def _fmt(v):
        if isinstance(v, float):
            return "N/A" if math.isnan(v) else f"{v:.2f}"
        return str(v) if v is not None else "N/A"

    lines = [
        "# GPU Calibration Report",
        "",
        f"> Generated: {datetime.datetime.now().isoformat(timespec='seconds')}  ",
        f"> Environment: `{env_label}`  ",
        f"> Git commit: `{meta.get('git_commit', 'unknown')}`  ",
        f"> Config hash: `{meta.get('config_hash', 'unknown')}`  ",
        f"> Host: `{meta.get('hostname', 'unknown')}`  ",
        f"> GPU: `{meta.get('gpu_name', 'unknown')}`  ",
        "",
        "> [!NOTE]",
        "> Cloud GPU results are for debugging only. Final power/thermal numbers",
        "> must come from the professor's machine (label every dataset with `env: cloud|final`).",
        "",
        "## Phase Summary",
        "",
        "| Phase | Mean Power (W) | Peak Power (W) | Energy (J) | Peak Temp (°C) | Throttle (s) |",
        "| :---- | -------------: | -------------: | ---------: | -------------: | -----------: |",
    ]

    for r in results:
        lines.append(
            f"| {r['phase']} "
            f"| {_fmt(r['mean_power_w'])} "
            f"| {_fmt(r['peak_power_w'])} "
            f"| {_fmt(r['trapezoid_j'])} "
            f"| {_fmt(r['peak_temp_c'])} "
            f"| {r['any_throttle_s']:.2f} |"
        )

    lines += ["", "## Throttle Breakdown", ""]
    for r in results:
        lines.append(f"### {r['phase']}")
        if r["per_reason_s"]:
            for reason, secs in sorted(r["per_reason_s"].items(), key=lambda x: -x[1]):
                lines.append(f"- {reason}: {secs:.2f} s")
        else:
            lines.append("- No throttling detected.")
        lines.append("")

    lines += ["## CSV Files", ""]
    for r in results:
        lines.append(f"- `{r['csv']}`")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nCalibration report written to: {out_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="GPU calibration script (T1.6)")
    parser.add_argument("--config", default=str(_REPO_ROOT / "config.yaml"))
    parser.add_argument("--duration-s", type=float, default=60.0,
                        help="Duration of each phase in seconds (default 60)")
    parser.add_argument("--device", type=int, default=0, help="GPU device index")
    parser.add_argument("--binary", default=str(_REPO_ROOT / "build" / "stress_runner"),
                        help="Path to the compiled stress_runner binary")
    parser.add_argument("--env", default="local", choices=["local", "cloud", "final"],
                        help="Environment label written to every CSV and the report")
    args = parser.parse_args()

    output_dir = _REPO_ROOT / "results" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    docs_dir = _REPO_ROOT / "docs"

    meta = collect_metadata(config_path=args.config, device_id=args.device)
    print("Metadata:", meta)

    duration = args.duration_s
    device = args.device
    binary = args.binary
    env_label = args.env

    extra_meta = {k: v for k, v in meta.items()}

    results = []

    # Phase 1 — Idle
    results.append(_run_phase(
        name="idle",
        duration_s=duration,
        device_id=device,
        output_dir=output_dir,
        env_label=env_label,
        extra_meta=extra_meta,
        stress_cmd=None,
    ))

    # Phase 2 — Compute-bound
    results.append(_run_phase(
        name="compute",
        duration_s=duration,
        device_id=device,
        output_dir=output_dir,
        env_label=env_label,
        extra_meta=extra_meta,
        stress_cmd=[binary, "compute", "--duration-s", str(int(duration))],
    ))

    # Phase 3 — Memory-bound
    results.append(_run_phase(
        name="memory",
        duration_s=duration,
        device_id=device,
        output_dir=output_dir,
        env_label=env_label,
        extra_meta=extra_meta,
        stress_cmd=[binary, "memory", "--duration-s", str(int(duration))],
    ))

    # Write report
    _write_docs(results, meta, docs_dir / "calibration.md", env_label)


if __name__ == "__main__":
    main()

