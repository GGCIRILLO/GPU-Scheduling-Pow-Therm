"""Statistical aggregation, 95% Student-t CIs, paired comparisons vs FIFO, and parity audits (M6 / T6.3)."""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

from analysis.load import RunBundle

GROUP_COLS = ["env", "model_profile", "workload_profile", "concurrency", "policy"]
PAIR_COLS = ["env", "model_profile", "workload_profile", "concurrency", "repetition"]

HEADLINE_METRICS = [
    "total_energy_j",
    "energy_per_gen_token_j",
    "mean_power_w",
    "peak_power_w",
    "power_p95_w",
    "power_p99_w",
    "power_std_w",
    "power_time_above_160w_s",
    "power_time_above_180w_s",
    "power_time_above_190w_s",
    "power_max_ramp_w_per_s",
    "peak_temp_c",
    "final_temp_c",
    "any_throttle_s",
    "throttle_fraction",
    "sw_power_cap_s",
    "sw_thermal_s",
    "hw_thermal_s",
    "hw_slowdown_s",
    "mean_sm_clock_mhz",
    "sm_clock_drop_mhz",
    "makespan_s",
    "gen_throughput_tok_s",
    "ttft_p50_s",
    "ttft_p95_s",
    "latency_p50_s",
    "latency_p95_s",
    "latency_p99_s",
    "tpot_mean_s",
    "norm_turnaround_mean",
    "jain_throughput",
    "jain_slowdown",
    "total_preemptions",
    "peak_kv_cache_mb",
    "peak_vram_allocated_mb",
    "max_consec_prefill_chunks",
    "max_consec_prefill_ms",
]


def mean_std_ci95(values: Sequence[float]) -> tuple[int, float, float, float, float, float]:
    """Return ``(n, mean, std, ci95_half, ci95_low, ci95_high)`` using Student's t."""
    arr = np.asarray(
        [float(v) for v in values if v is not None and not math.isnan(float(v)) and math.isfinite(float(v))],
        dtype=float,
    )
    n = int(arr.size)
    if n == 0:
        nan = float("nan")
        return 0, nan, nan, nan, nan, nan
    mean = float(np.mean(arr))
    if n == 1:
        return 1, mean, float("nan"), float("nan"), float("nan"), float("nan")
    std = float(np.std(arr, ddof=1))
    se = std / math.sqrt(n)
    t_crit = float(scipy_stats.t.ppf(0.975, df=n - 1))
    half = t_crit * se
    return n, mean, std, half, mean - half, mean + half


def _validate_comparisons(df: pd.DataFrame) -> None:
    """Never collapse distinct trials or compare runs with changed inputs."""
    if df.duplicated(PAIR_COLS + ["policy"]).any():
        raise ValueError("Duplicate policy/repetition. Select a single --campaign.")
    if "run_complete" in df and not df["run_complete"].all():
        raise ValueError("Incomplete run in comparison")
    keys = PAIR_COLS[:-1]
    identity = ["expected_policies", "git_revision", "ignore_eos", "campaign_id", "seed",
                "config_hash", "workload_spec_sha256",
                "model_id", "dtype", "backend", "gpu_name", "real_time_arrivals"]
    cols = [c for c in identity if c in df]
    if cols and df.groupby(keys, dropna=False)[cols].nunique(dropna=False).gt(1).any().any():
        raise ValueError("Incompatible runs in one configuration. Select a single --campaign.")
    if "expected_policies" in df:
        for _, group in df.groupby(PAIR_COLS, dropna=False):
            expected = group["expected_policies"].iloc[0]
            if pd.notna(expected) and expected != ",".join(sorted(group["policy"])):
                raise ValueError("Missing or unexpected policy in comparison")
    if "output_parity_sha256" in df:
        hashes = df["output_parity_sha256"]
        if (hashes.fillna("").eq("").any()
                or df.groupby(PAIR_COLS, dropna=False)["output_parity_sha256"].nunique().gt(1).any()):
            raise ValueError("Missing or unequal output hashes")


def aggregate_by_config(
    metrics_df: pd.DataFrame,
    metrics: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Compute per-configuration ``n, mean, std, ci95_half, ci95_low, ci95_high``."""
    if metrics_df.empty:
        return pd.DataFrame()

    _validate_comparisons(metrics_df)
    cols = [m for m in (metrics or HEADLINE_METRICS) if m in metrics_df.columns]
    rows: list[dict] = []

    for keys, grp in metrics_df.groupby(GROUP_COLS, sort=True, dropna=False):
        rec = dict(zip(GROUP_COLS, keys))
        rec["n_runs"] = len(grp)
        for m in cols:
            n, mean, std, half, lo, hi = mean_std_ci95(grp[m].tolist())
            rec[f"{m}_n"] = n
            rec[f"{m}_mean"] = mean
            rec[f"{m}_std"] = std
            rec[f"{m}_ci95_half"] = half
            rec[f"{m}_ci95_low"] = lo
            rec[f"{m}_ci95_high"] = hi
        rows.append(rec)

    return pd.DataFrame(rows)


def paired_comparison_vs_fifo(
    metrics_df: pd.DataFrame,
    metrics: Sequence[str] | None = None,
    baseline_policy: str = "fifo",
) -> pd.DataFrame:
    """Run paired comparisons (paired t-test & Wilcoxon signed-rank) of each policy vs FIFO.

    Pairs each policy run with the baseline run sharing identical
    ``(env, model_profile, workload_profile, concurrency, repetition)``.
    """
    if metrics_df.empty:
        return pd.DataFrame()

    _validate_comparisons(metrics_df)
    cols = [m for m in (metrics or HEADLINE_METRICS) if m in metrics_df.columns]
    base_df = metrics_df[metrics_df["policy"] == baseline_policy].copy()
    if base_df.empty:
        return pd.DataFrame()

    # Keep the latest run if duplicate repetition rows exist in an append-only raw dir
    other_policies = [p for p in sorted(metrics_df["policy"].unique()) if p != baseline_policy]

    rows: list[dict] = []
    cfg_cols = ["env", "model_profile", "workload_profile", "concurrency"]

    for pol in other_policies:
        pol_df = metrics_df[metrics_df["policy"] == pol]
        merged = pd.merge(
            pol_df,
            base_df,
            on=PAIR_COLS,
            suffixes=("_pol", "_base"),
            how="inner",
            validate="one_to_one",
        )
        if merged.empty:
            continue

        for cfg_keys, grp in merged.groupby(cfg_cols, sort=True, dropna=False):
            cfg_rec = dict(zip(cfg_cols, cfg_keys))
            for m in cols:
                a = pd.to_numeric(grp[f"{m}_pol"], errors="coerce")
                b = pd.to_numeric(grp[f"{m}_base"], errors="coerce")
                valid = a.notna() & b.notna()
                xa = a[valid].to_numpy(dtype=float)
                xb = b[valid].to_numpy(dtype=float)
                n_pairs = int(xa.size)
                if n_pairs == 0:
                    continue

                diffs = xa - xb
                _, mean_diff, std_diff, half_diff, _, _ = mean_std_ci95(diffs)
                mean_pol = float(np.mean(xa))
                mean_base = float(np.mean(xb))
                pct_diff = ((mean_pol - mean_base) / abs(mean_base) * 100.0) if abs(mean_base) > 1e-12 else float("nan")

                # Paired t-test (undefined when n < 2 or near-zero variance)
                t_stat = float("nan")
                p_ttest = float("nan")
                if n_pairs >= 2:
                    std_d = float(np.std(diffs, ddof=1))
                    scale = max(1.0, float(np.mean(np.abs(diffs))))
                    if np.allclose(diffs, 0.0):
                        t_stat = 0.0
                        p_ttest = 1.0
                    elif std_d > 1e-12 * scale:
                        res = scipy_stats.ttest_rel(xa, xb)
                        t_stat = float(res.statistic)
                        p_ttest = float(res.pvalue)

                # Wilcoxon signed-rank test (requires non-zero differences)
                p_wilcoxon = float("nan")
                non_zero = diffs[np.abs(diffs) > 1e-15]
                if n_pairs >= 2 and non_zero.size >= 1:
                    try:
                        w_res = scipy_stats.wilcoxon(non_zero, zero_method="wilcox")
                        p_wilcoxon = float(w_res.pvalue)
                    except ValueError:
                        p_wilcoxon = float("nan")

                rows.append(
                    {
                        **cfg_rec,
                        "policy": pol,
                        "baseline": baseline_policy,
                        "metric": m,
                        "n_pairs": n_pairs,
                        "mean_policy": mean_pol,
                        "mean_baseline": mean_base,
                        "mean_diff": mean_diff,
                        "std_diff": std_diff,
                        "ci95_diff_half": half_diff,
                        "pct_change_vs_baseline": pct_diff,
                        "t_stat": t_stat,
                        "p_ttest": p_ttest,
                        "p_wilcoxon": p_wilcoxon,
                    }
                )

    return pd.DataFrame(rows)


def verify_cross_policy_parity(bundles: Sequence[RunBundle]) -> pd.DataFrame:
    """Audit that all policies in each matched cell produced identical output SHA-256 digests."""
    by_cell: dict[tuple, list[RunBundle]] = {}
    for b in bundles:
        key = (b.env, b.model_profile, b.workload_profile, b.concurrency, b.repetition)
        by_cell.setdefault(key, []).append(b)

    rows: list[dict] = []
    for key, group in sorted(by_cell.items()):
        policies = {b.policy for b in group}
        expected = set(group[0].expected_policies or ("fifo", "rr", "cfs", "eevdf"))
        unique = {b.output_parity_sha256 for b in group if b.output_parity_sha256}
        comparable = (
            len(group) == len(policies) and policies == expected and len(expected) >= 2
            and all(b.complete and b.output_parity_sha256 for b in group)
            and len({b.campaign_id for b in group}) == 1
            and len({b.manifest.get("seed") for b in group}) == 1
            and len({b.manifest.get("workload_spec_sha256") for b in group}) == 1
            and len({b.manifest.get("metadata", {}).get("config_hash") for b in group}) == 1
        )
        rows.append(
            {
                "env": key[0],
                "model_profile": key[1],
                "workload_profile": key[2],
                "concurrency": key[3],
                "repetition": key[4],
                "n_policies": len(policies),
                "parity_ok": comparable and len(unique) == 1,
                "unique_hashes": len(unique),
                "policies": ",".join(sorted(policies)),
            }
        )
    return pd.DataFrame(rows)
