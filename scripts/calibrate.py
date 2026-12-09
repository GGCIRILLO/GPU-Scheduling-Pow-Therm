#!/usr/bin/env python3
"""GPU calibration script (T1.6).

Runs three sequential phases to characterise the GPU power and thermal envelope:
  1. Idle       — no workload, steady-state baseline
  2. Compute    — compute-bound BF16/FP32 matrix multiplications (prefill proxy)
  3. Memory     — memory-bandwidth-bound large-tensor streaming/elementwise ops (decode proxy)

Supports two stress backends:
  - ``--mode pytorch`` (default, Proposal Section 6): synthetic PyTorch kernels
    requiring no CUDA C++ compilation; runs on CUDA if available (BF16 on Ada/Ampere+,
    FP32 fallback) or CPU for dry-run debugging.
  - ``--mode cuda``: optional compiled ``build/stress_runner`` binary from M1/M7.

Telemetry is recorded throughout via :class:`telemetry.logger.NvmlLogger` and
saved append-only to ``results/raw/calibration_<phase>_<timestamp>.csv``.
A Markdown summary is written to ``docs/calibration.md``.

Usage::

    python scripts/calibrate.py --mode pytorch --duration-s 60 --device 0 --env final
"""
from __future__ import annotations

import argparse
import datetime
import math
import subprocess
import sys
import threading
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from harness.metadata import collect_metadata
from telemetry.energy import energy_summary
from telemetry.logger import NvmlLogger
from telemetry.throttle import compute_throttle_stats


# ---------------------------------------------------------------------------
# PyTorch synthetic stress workers (Proposal Section 6)
# ---------------------------------------------------------------------------

def _run_pytorch_stress(
    phase: str,
    stop_event: threading.Event,
    device_id: int,
    matmul_dim: int,
    memory_buffer_mb: int,
    stats_out: dict,
) -> None:
    """Run synthetic compute-bound or memory-bound PyTorch stress until stopped."""
    import torch

    use_cuda = torch.cuda.is_available()
    device = torch.device(f"cuda:{device_id}" if use_cuda else "cpu")
    dtype = (
        torch.bfloat16
        if (use_cuda and torch.cuda.is_bf16_supported())
        else torch.float32
    )
    stats_out["device"] = str(device)
    stats_out["dtype"] = str(dtype)

    iters = 0
    if phase == "compute":
        dim = matmul_dim if use_cuda else min(matmul_dim, 512)
        a = torch.randn((dim, dim), device=device, dtype=dtype)
        b = torch.randn((dim, dim), device=device, dtype=dtype)
        # Warmup once before timed loop
        _ = torch.matmul(a, b)
        if use_cuda:
            torch.cuda.synchronize(device)
        t0 = time.monotonic()
        with torch.no_grad():
            while not stop_event.is_set():
                c = torch.matmul(a, b)
                # Keep dependency light without host sync every single op
                if iters % 8 == 0 and use_cuda:
                    torch.cuda.synchronize(device)
                iters += 1
        if use_cuda:
            torch.cuda.synchronize(device)
        elapsed = max(time.monotonic() - t0, 1e-9)
        flops_per_iter = 2.0 * (dim ** 3)
        stats_out["iters"] = iters
        stats_out["achieved_tflops"] = (flops_per_iter * iters) / elapsed / 1e12
        del a, b
    elif phase == "memory":
        buf_mb = memory_buffer_mb if use_cuda else min(memory_buffer_mb, 32)
        elem_bytes = 2 if dtype == torch.bfloat16 else 4
        n_elems = (buf_mb * 1024 * 1024) // elem_bytes
        x = torch.randn(n_elems, device=device, dtype=dtype)
        y = torch.randn(n_elems, device=device, dtype=dtype)
        out = torch.empty_like(x)
        # Warmup
        torch.add(x, y, alpha=1.01, out=out)
        if use_cuda:
            torch.cuda.synchronize(device)
        t0 = time.monotonic()
        with torch.no_grad():
            while not stop_event.is_set():
                # Triad-like streaming op: 2 reads + 1 write = 3 * buffer bytes
                torch.add(x, y, alpha=1.01, out=out)
                if iters % 8 == 0 and use_cuda:
                    torch.cuda.synchronize(device)
                iters += 1
        if use_cuda:
            torch.cuda.synchronize(device)
        elapsed = max(time.monotonic() - t0, 1e-9)
        bytes_per_iter = 3.0 * n_elems * elem_bytes
        stats_out["iters"] = iters
        stats_out["achieved_gb_s"] = (bytes_per_iter * iters) / elapsed / 1e9
        del x, y, out

    if use_cuda:
        torch.cuda.empty_cache()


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
    mode: str = "pytorch",
    matmul_dim: int = 4096,
    memory_buffer_mb: int = 512,
    stress_cmd: list[str] | None = None,
) -> dict:
    """Run one calibration phase and return its summary dict."""
    print(f"\n{'=' * 60}")
    print(f"  Phase: {name}  ({duration_s:.0f} s, mode={mode})")
    print(f"{'=' * 60}")

    logger = NvmlLogger(device_id=device_id, rate_hz=10.0)
    logger.start()

    t_start = time.monotonic()
    proc: subprocess.Popen | None = None
    worker_thread: threading.Thread | None = None
    stop_event = threading.Event()
    worker_stats: dict = {}

    if name != "idle":
        if mode == "pytorch":
            worker_thread = threading.Thread(
                target=_run_pytorch_stress,
                args=(name, stop_event, device_id, matmul_dim, memory_buffer_mb, worker_stats),
                daemon=True,
            )
            worker_thread.start()
        elif mode == "cuda" and stress_cmd:
            try:
                proc = subprocess.Popen(
                    stress_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
            except FileNotFoundError:
                print(f"  [WARNING] stress_runner binary not found: {stress_cmd[0]}")
                print("  Falling back to idle (build CUDA binary or pass --mode pytorch).")

    while time.monotonic() - t_start < duration_s:
        remaining = max(0.0, duration_s - (time.monotonic() - t_start))
        samples = logger.get_samples()
        power_str = ""
        if samples:
            last = samples[-1]
            if not math.isnan(last.power_w):
                power_str = f"  power={last.power_w:.1f} W"
            if not math.isnan(last.temp_c):
                power_str += f"  temp={last.temp_c:.0f} °C"
        print(
            f"\r  remaining={remaining:.0f}s  samples={len(samples)}{power_str}    ",
            end="",
            flush=True,
        )
        time.sleep(min(0.5, remaining) if remaining > 0 else 0.05)

    if worker_thread is not None:
        stop_event.set()
        worker_thread.join(timeout=15.0)

    if proc is not None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    logger.stop()
    print()

    timestamp = _now_tag()
    csv_path = output_dir / f"calibration_{mode}_{name}_{timestamp}.csv"
    meta = {
        "phase": name,
        "calibration_mode": mode,
        "env": env_label,
        "duration_s": duration_s,
        **extra_meta,
        **{f"stress_{k}": v for k, v in worker_stats.items()},
    }
    logger.to_csv(csv_path, metadata=meta)
    print(f"  Saved: {csv_path}")

    samples = logger.get_samples()
    summ = energy_summary(samples)
    throttle = compute_throttle_stats(samples)

    result = {
        "phase": name,
        "mode": mode,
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
        "worker_stats": worker_stats,
    }

    def _fmt(v: object) -> str:
        return f"{v:.2f}" if isinstance(v, float) and not math.isnan(v) else str(v)

    perf_note = ""
    if "achieved_tflops" in worker_stats:
        perf_note = f"  ({worker_stats['achieved_tflops']:.2f} TFLOP/s)"
    elif "achieved_gb_s" in worker_stats:
        perf_note = f"  ({worker_stats['achieved_gb_s']:.1f} GB/s)"

    print(
        f"  Summary: mean_power={_fmt(result['mean_power_w'])} W  "
        f"peak_power={_fmt(result['peak_power_w'])} W  "
        f"energy={_fmt(result['trapezoid_j'])} J  "
        f"peak_temp={_fmt(result['peak_temp_c'])} °C  "
        f"throttle={result['any_throttle_s']:.1f} s{perf_note}"
    )
    return result


def _write_docs(results: list[dict], meta: dict, out_path: Path, env_label: str, mode: str) -> None:
    """Write a Markdown calibration report to docs/calibration.md."""

    def _fmt(v: object) -> str:
        if isinstance(v, float):
            return "N/A" if math.isnan(v) else f"{v:.2f}"
        return str(v) if v is not None else "N/A"

    lines = [
        "# GPU Calibration Report",
        "",
        f"> Generated: {datetime.datetime.now().isoformat(timespec='seconds')}  ",
        f"> Mode: `{mode}`  ",
        f"> Environment: `{env_label}`  ",
        f"> Git commit: `{meta.get('git_commit', 'unknown')}`  ",
        f"> Config hash: `{meta.get('config_hash', 'unknown')}`  ",
        f"> Host: `{meta.get('hostname', 'unknown')}`  ",
        f"> GPU: `{meta.get('gpu_name', 'unknown')}`  ",
        "",
        "> **Note:** Final reported calibration numbers must come from the target RTX 4070 (`env: final`).",
        "",
        "## Phase Summary",
        "",
        "| Phase | Mean Power (W) | Peak Power (W) | Energy (J) | Peak Temp (°C) | Throttle (s) | Throughput |",
        "| :---- | -------------: | -------------: | ---------: | -------------: | -----------: | :--------- |",
    ]

    for r in results:
        ws = r.get("worker_stats", {})
        if "achieved_tflops" in ws:
            tp = f"{ws['achieved_tflops']:.2f} TFLOP/s"
        elif "achieved_gb_s" in ws:
            tp = f"{ws['achieved_gb_s']:.1f} GB/s"
        else:
            tp = "—"
        lines.append(
            f"| {r['phase']} "
            f"| {_fmt(r['mean_power_w'])} "
            f"| {_fmt(r['peak_power_w'])} "
            f"| {_fmt(r['trapezoid_j'])} "
            f"| {_fmt(r['peak_temp_c'])} "
            f"| {r['any_throttle_s']:.2f} "
            f"| {tp} |"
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
    parser.add_argument(
        "--mode",
        default="pytorch",
        choices=["pytorch", "cuda"],
        help="Stress backend: 'pytorch' (default) or optional 'cuda' stress_runner binary",
    )
    parser.add_argument(
        "--duration-s",
        type=float,
        default=60.0,
        help="Duration of each phase in seconds (default 60)",
    )
    parser.add_argument("--device", type=int, default=0, help="GPU device index")
    parser.add_argument(
        "--matmul-dim",
        type=int,
        default=4096,
        help="Matrix dimension for PyTorch compute-bound GEMM stress (default 4096)",
    )
    parser.add_argument(
        "--memory-buffer-mb",
        type=int,
        default=512,
        help="Tensor buffer size in MB for PyTorch memory-bound stress (default 512)",
    )
    parser.add_argument(
        "--binary",
        default=str(_REPO_ROOT / "build" / "stress_runner"),
        help="Path to the compiled CUDA stress_runner binary (when --mode cuda)",
    )
    parser.add_argument(
        "--output-dir",
        default=str(_REPO_ROOT / "results" / "raw"),
        help="Output directory for raw calibration CSVs",
    )
    parser.add_argument(
        "--report-path",
        default=str(_REPO_ROOT / "docs" / "calibration.md"),
        help="Path for Markdown calibration report",
    )
    parser.add_argument(
        "--env",
        default="local",
        choices=["local", "cloud", "final"],
        help="Environment label written to every CSV and the report",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    meta = collect_metadata(config_path=args.config, device_id=args.device)
    print("Metadata:", meta)

    extra_meta = dict(meta)
    results = []

    results.append(
        _run_phase(
            name="idle",
            duration_s=args.duration_s,
            device_id=args.device,
            output_dir=output_dir,
            env_label=args.env,
            extra_meta=extra_meta,
            mode=args.mode,
        )
    )

    results.append(
        _run_phase(
            name="compute",
            duration_s=args.duration_s,
            device_id=args.device,
            output_dir=output_dir,
            env_label=args.env,
            extra_meta=extra_meta,
            mode=args.mode,
            matmul_dim=args.matmul_dim,
            memory_buffer_mb=args.memory_buffer_mb,
            stress_cmd=[args.binary, "compute", "--duration-s", str(int(args.duration_s))],
        )
    )

    results.append(
        _run_phase(
            name="memory",
            duration_s=args.duration_s,
            device_id=args.device,
            output_dir=output_dir,
            env_label=args.env,
            extra_meta=extra_meta,
            mode=args.mode,
            matmul_dim=args.matmul_dim,
            memory_buffer_mb=args.memory_buffer_mb,
            stress_cmd=[args.binary, "memory", "--duration-s", str(int(args.duration_s))],
        )
    )

    _write_docs(results, meta, Path(args.report_path), args.env, args.mode)


if __name__ == "__main__":
    main()
