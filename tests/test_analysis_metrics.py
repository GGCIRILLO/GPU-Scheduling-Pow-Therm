"""Unit tests for M6 analysis loader, metrics, CIs, and paired statistical comparisons."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from analysis.load import RunBundle, load_raw_directory
from analysis.metrics import build_metrics_table, compute_run_metrics, jain_fairness_index
from analysis.stats import (
    aggregate_by_config,
    mean_std_ci95,
    paired_comparison_vs_fifo,
    verify_cross_policy_parity,
)
from harness.runner import run_campaign


def test_jain_fairness_index_exact_bounds():
    assert jain_fairness_index([10.0, 10.0, 10.0, 10.0]) == pytest.approx(1.0)
    # One request gets all service, three get 0 -> 1/4 = 0.25
    assert jain_fairness_index([100.0, 0.0, 0.0, 0.0]) == pytest.approx(0.25)
    assert math.isnan(jain_fairness_index([]))


def test_mean_std_ci95_matches_student_t():
    n, mean, std, half, lo, hi = mean_std_ci95([10.0, 12.0, 14.0, 16.0, 18.0])
    assert n == 5
    assert mean == pytest.approx(14.0)
    assert std == pytest.approx(math.sqrt(10.0))
    # t_{0.975, df=4} = 2.776445105...
    expected_half = 2.776445105 * math.sqrt(10.0) / math.sqrt(5.0)
    assert half == pytest.approx(expected_half, rel=1e-5)
    assert lo == pytest.approx(mean - half)
    assert hi == pytest.approx(mean + half)


def test_empty_telemetry_manifest_nulls_are_missing_not_zero(tmp_path):
    from harness.runner import _json_safe
    from telemetry.energy import energy_summary

    # A fast mock run can finish before the first telemetry sample.
    summary = _json_safe(energy_summary([]))
    bundle = RunBundle("empty", tmp_path, {"telemetry_summary": summary})
    metrics = compute_run_metrics(bundle)
    for key in ("mean_power_w", "peak_power_w", "peak_temp_c", "final_temp_c", "total_energy_j"):
        assert math.isnan(metrics[key])

    # Retain valid summary values, including zero, even with a missing energy reading.
    summary.update(mean_power_w=0.0, peak_power_w=1.5, trapezoid_j=None)
    metrics = compute_run_metrics(bundle)
    assert metrics["mean_power_w"] == 0.0
    assert metrics["peak_power_w"] == 1.5
    assert math.isnan(metrics["total_energy_j"])


def test_compute_run_metrics_synthetic_gpu_trace():
    # Constant 150 W for 2.0 s -> 300 J; 200 generated tokens -> 1.5 J/tok
    tel_df = pd.DataFrame(
        {
            "t_ns": [0, 1_000_000_000, 2_000_000_000],
            "rel_t_s": [0.0, 1.0, 2.0],
            "power_w": [140.0, 150.0, 160.0],  # trapezoid = 145*1 + 155*1 = 300 J
            "energy_j": [1000.0, 1145.0, 1300.0],
            "temp_c": [45.0, 58.0, 64.0],
            "sm_clock_mhz": [2500, 2450, 2350],
            "mem_clock_mhz": [10501, 10501, 10501],
            "util_gpu": [95.0, 98.0, 97.0],
            "util_mem": [70.0, 75.0, 80.0],
            "throttle_mask": [0, 4, 4],  # SwPowerCap (bit 2 = 4) for interval [1s, 2s] = 1.0 s
        }
    )
    req_df = pd.DataFrame(
        {
            "request_id": ["r0", "r1"],
            "state": ["completed", "completed"],
            "weight": [1.0, 2.0],
            "prompt_tokens": [100, 100],
            "generated_tokens": [100, 100],
            "ttft_s": [0.10, 0.20],
            "latency_s": [1.0, 2.0],
            "tpot_s": [0.009, 0.018],
            "throughput_tok_s": [100.0, 200.0],  # throughput/weight = [100, 100] -> Jain = 1.0!
            "normalized_turnaround": [1.2, 1.2],
        }
    )
    manifest = {
        "run_id": "test_run",
        "env": "final",
        "model_profile": "baseline",
        "model_info": {"model_id": "Qwen/Qwen2.5-3B-Instruct"},
        "workload_profile": "weighted",
        "concurrency": 4,
        "repetition": 0,
        "policy": "cfs",
        "seed": 42,
        "output_parity_sha256": "abc123",
        "metadata": {"gpu_name": "NVIDIA GeForce RTX 4070"},
        "dispatch_summary": {
            "makespan_s": 2.0,
            "total_preemptions": 6,
            "peak_vram_allocated_mb": 6800.0,
            "peak_kv_cache_mb": 280.0,
        },
        "rapl_delta_j": {"package-0": 42.5},
    }
    bundle = RunBundle(
        run_id="test_run",
        raw_dir=Path("."),
        manifest=manifest,
        telemetry_df=tel_df,
        requests_df=req_df,
    )
    m = compute_run_metrics(bundle)

    assert m["total_energy_j"] == pytest.approx(300.0)
    assert m["nvml_energy_j"] == pytest.approx(300.0)
    assert m["energy_crosscheck_delta_pct"] == pytest.approx(0.0)
    assert m["energy_per_gen_token_j"] == pytest.approx(1.5)
    assert m["mean_power_w"] == pytest.approx(150.0)
    assert m["peak_power_w"] == pytest.approx(160.0)
    assert m["power_std_w"] == pytest.approx(10.0)
    assert m["temp_rise_c"] == pytest.approx(19.0)
    assert m["sw_power_cap_s"] == pytest.approx(1.0)
    assert m["sm_clock_drop_mhz"] == pytest.approx(150.0)
    tel_df.loc[0, ["sm_clock_mhz", "util_gpu"]] = [210, 0]
    assert compute_run_metrics(bundle)["active_sm_clock_drop_mhz"] == pytest.approx(100.0)
    assert m["jain_throughput"] == pytest.approx(1.0)
    assert m["jain_slowdown"] == pytest.approx(1.0)
    assert m["cpu_rapl_total_j"] == pytest.approx(42.5)


def test_loader_aggregation_and_paired_stats_end_to_end(tmp_path):
    run_campaign(
        model_profile="debug",
        policies=["fifo", "rr", "cfs", "eevdf"],
        workloads=["mixed_short_long"],
        concurrencies=[4],
        repetitions=5,
        num_requests=6,
        seed=42,
        output_dir=tmp_path,
        env_label="local",
        backend_override="mock",
        token_scale=0.1,
        max_new_tokens_cap=10,
        skip_cooldown=True,
        ignore_eos=True,
        verbose=False,
    )

    bundles = load_raw_directory(tmp_path, env="local")
    assert len(bundles) == 20  # 4 policies * 5 reps

    parity_df = verify_cross_policy_parity(bundles)
    assert len(parity_df) == 5
    assert bool(parity_df["parity_ok"].all())

    metrics_df = build_metrics_table(bundles)
    assert len(metrics_df) == 20
    # CPU mock runs have no GPU power -> energy stays NaN rather than misleading 0 J
    assert metrics_df["total_energy_j"].isna().all()
    assert metrics_df["makespan_s"].notna().all()

    agg_df = aggregate_by_config(metrics_df)
    assert len(agg_df) == 4
    assert set(agg_df["policy"]) == {"fifo", "rr", "cfs", "eevdf"}
    assert (agg_df["n_runs"] == 5).all()

    paired_df = paired_comparison_vs_fifo(metrics_df, metrics=["makespan_s", "total_preemptions", "ttft_p50_s"])
    assert set(paired_df["policy"]) == {"rr", "cfs", "eevdf"}
    assert (paired_df["n_pairs"] == 5).all()
    # Preemptions are strictly higher for RR/CFS/EEVDF vs FIFO (0 preemptions)
    preempt_rows = paired_df[paired_df["metric"] == "total_preemptions"]
    assert (preempt_rows["mean_diff"] > 0).all()
