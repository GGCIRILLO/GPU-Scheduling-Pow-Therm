"""Tests for M6 plotting pipeline and CLI (both realistic GPU telemetry and CPU NaN fallback)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.run import run_analysis
from harness.runner import run_campaign


def _inject_synthetic_gpu_telemetry(raw_dir: Path) -> None:
    """Populate realistic RTX-4070-like synthetic telemetry into temp test CSVs."""
    profiles = {
        "fifo": (162.0, 22.0, 45.0, 69.0, 2520, 4, 0.30),
        "rr": (158.0, 14.0, 45.0, 66.0, 2505, 4, 0.18),
        "cfs": (156.0, 12.0, 45.0, 65.0, 2515, 4, 0.15),
        "eevdf": (157.0, 11.0, 45.0, 65.5, 2518, 4, 0.12),
    }

    for man_path in sorted(raw_dir.glob("manifest_*.json")):
        man = json.loads(man_path.read_text(encoding="utf-8"))
        pol = man["policy"]
        rep = int(man["repetition"])
        rng = np.random.default_rng(1000 + rep * 17 + sum(ord(c) for c in pol))

        base_p, p_amp, t0_c, t_end_c, clk0, th_bit, th_frac = profiles[pol]
        n = 60  # 6.0 s @ 10 Hz
        ts_s = np.linspace(0.0, 5.9, n)
        t_ns = (ts_s * 1e9).astype(np.int64) + 10_000_000_000

        wave = np.sin(ts_s * (1.2 if pol == "fifo" else 4.5))
        power_w = np.clip(base_p + p_amp * wave + rng.normal(0.0, 2.5, size=n), 35.0, 200.0)
        temp_c = t0_c + (t_end_c - t0_c) * (1.0 - np.exp(-ts_s / 2.2)) + rng.normal(0.0, 0.25, size=n)
        energy_j = np.cumsum(np.r_[0.0, 0.5 * (power_w[:-1] + power_w[1:]) * np.diff(ts_s)]) + 5000.0

        th_start = int(n * (1.0 - th_frac))
        throttle_mask = np.zeros(n, dtype=int)
        throttle_mask[th_start:] = th_bit
        sm_clock = np.where(throttle_mask > 0, clk0 - 135, clk0) + rng.integers(-15, 16, size=n)

        tel_path = raw_dir / man["files"]["telemetry_csv"]
        comments = [ln for ln in tel_path.read_text(encoding="utf-8").splitlines() if ln.startswith("#")]
        df = pd.DataFrame(
            {
                "t_ns": t_ns,
                "power_w": np.round(power_w, 2),
                "energy_j": np.round(energy_j, 3),
                "temp_c": np.round(temp_c, 2),
                "sm_clock_mhz": sm_clock,
                "mem_clock_mhz": np.full(n, 10501),
                "util_gpu": np.full(n, 94.0),
                "util_mem": np.full(n, 72.0),
                "throttle_mask": throttle_mask,
            }
        )
        with tel_path.open("w", encoding="utf-8") as f:
            for c in comments:
                f.write(c + "\n")
            df.to_csv(f, index=False)


def test_analysis_cli_cpu_only_graceful_skip_of_gpu_plots(tmp_path):
    raw_dir = tmp_path / "raw"
    fig_dir = tmp_path / "figures"
    sum_dir = tmp_path / "summary"

    run_campaign(
        model_profile="debug",
        policies=["fifo", "rr", "cfs", "eevdf"],
        workloads=["mixed_short_long"],
        concurrencies=[4],
        repetitions=2,
        num_requests=6,
        seed=42,
        output_dir=raw_dir,
        env_label="local",
        backend_override="mock",
        token_scale=0.1,
        max_new_tokens_cap=10,
        skip_cooldown=True,
        ignore_eos=True,
        verbose=False,
    )

    res = run_analysis(raw_dir=raw_dir, figures_dir=fig_dir, summary_dir=sum_dir)
    assert res["n_runs"] == 8
    assert res["parity_all_ok"] is True
    # Latency/fairness and Gantt plots render even without GPU NVML counters
    assert len(res["figures"]) == 2
    assert (sum_dir / "summary_by_config.csv").is_file()
    assert (sum_dir / "paired_vs_fifo.csv").is_file()
    summary = sum_dir / "analysis_summary.md"
    assert summary.is_file()
    before = summary.read_bytes()
    again = run_analysis(raw_dir=raw_dir, figures_dir=fig_dir, summary_dir=sum_dir)
    assert Path(again["summary_md"]).parent != sum_dir
    assert summary.read_bytes() == before


def test_analysis_cli_generates_all_6_figures_with_gpu_telemetry(tmp_path):
    raw_dir = tmp_path / "raw"
    fig_dir = tmp_path / "figures"
    sum_dir = tmp_path / "summary"

    run_campaign(
        model_profile="debug",
        policies=["fifo", "rr", "cfs", "eevdf"],
        workloads=["mixed_short_long"],
        concurrencies=[4],
        repetitions=3,
        num_requests=8,
        seed=42,
        output_dir=raw_dir,
        env_label="local",
        backend_override="mock",
        token_scale=0.1,
        max_new_tokens_cap=12,
        skip_cooldown=True,
        ignore_eos=True,
        verbose=False,
    )
    _inject_synthetic_gpu_telemetry(raw_dir)

    res = run_analysis(raw_dir=raw_dir, figures_dir=fig_dir, summary_dir=sum_dir)
    assert res["n_runs"] == 12
    assert len(res["figures"]) == 6
    for fpath in res["figures"]:
        p = Path(fpath)
        assert p.is_file() and p.stat().st_size > 5_000
