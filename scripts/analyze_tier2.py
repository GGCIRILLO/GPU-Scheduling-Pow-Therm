#!/usr/bin/env python3
"""Analysis and visualization script for Tier 2 GPU validation runs.

Reads append-only raw outputs under ``results/raw_tier2/`` (``exp2a_power_cap``,
``exp2b_ablation``, ``exp2c_poisson``) using the canonical :mod:`analysis.load`
and :mod:`analysis.metrics` pipeline, producing summary CSVs under
``results/summary_tier2/`` and comparison plots under ``results/figures_tier2/``.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from analysis.load import load_run_bundle
from analysis.metrics import compute_run_metrics
from analysis.style import apply_workspace_style, policy_color


def analyze_tier2(
    raw_root: str | Path = _REPO_ROOT / "results" / "raw_tier2",
    summary_dir: str | Path = _REPO_ROOT / "results" / "summary_tier2",
    figures_dir: str | Path = _REPO_ROOT / "results" / "figures_tier2",
) -> pd.DataFrame:
    raw_path = Path(raw_root)
    sum_path = Path(summary_dir)
    fig_path = Path(figures_dir)
    sum_path.mkdir(parents=True, exist_ok=True)
    fig_path.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    for sub in sorted(raw_path.glob("exp2*")):
        if not sub.is_dir():
            continue
        bundles = [load_run_bundle(p) for p in sorted(sub.glob("manifest_*.json"))]
        for b in bundles:
            m = compute_run_metrics(b)
            opts = b.manifest.get("run_options") or {}
            m["tier2_experiment"] = str(opts.get("tier2_experiment", sub.name))
            m["condition_label"] = str(opts.get("condition_label", b.manifest.get("policy", "unknown")))
            m["hardware_power_limit_w"] = opts.get("hardware_power_limit_w")
            m["target_utilization"] = opts.get("target_utilization")
            m["arrival_rate_rps"] = opts.get("arrival_rate_rps")
            rows.append(m)

    if not rows:
        print(f"No Tier 2 runs found under {raw_path}.")
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df.to_csv(sum_path / "per_run_metrics.csv", index=False)

    agg_cols = [
        c for c in [
            "peak_power_w", "power_p99_w", "mean_power_w", "peak_temp_c",
            "total_energy_j", "makespan_s", "ttft_p95_s", "tpot_mean_s",
            "latency_p95_s", "jain_throughput", "sw_power_cap_s",
            "max_consec_prefill_ms", "mean_sm_clock_mhz",
        ]
        if c in df.columns
    ]
    grouped = df.groupby(["tier2_experiment", "condition_label", "policy"], dropna=False)[agg_cols].agg(["mean", "std"]).reset_index()
    grouped.columns = ["_".join([x for x in col if x]).rstrip("_") for col in grouped.columns]
    grouped.to_csv(sum_path / "summary_by_condition.csv", index=False)

    # Parity check per experiment
    parity_rows = []
    for (exp_name, rep), grp in df.groupby(["tier2_experiment", "repetition"]):
        hashes = set(grp["output_parity_sha256"].dropna().astype(str))
        parity_rows.append({
            "tier2_experiment": exp_name,
            "repetition": int(rep),
            "n_runs": len(grp),
            "unique_hashes": len(hashes),
            "parity_ok": len(hashes) <= 1,
        })
    pd.DataFrame(parity_rows).to_csv(sum_path / "parity_audit.csv", index=False)

    # Generate comparison plots when telemetry/metrics are finite
    apply_workspace_style()
    for exp_name in df["tier2_experiment"].unique():
        sub = df[df["tier2_experiment"] == exp_name]
        if sub["makespan_s"].dropna().empty:
            continue
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 4.0), constrained_layout=True)
        g = sub.groupby("condition_label", sort=True)[["peak_power_w", "makespan_s", "ttft_p95_s"]].mean()
        labels = list(g.index)
        colors = [policy_color("ps_rr") if "ps_rr" in l else policy_color("rr") for l in labels]

        if g["peak_power_w"].notna().any():
            ax1.bar(labels, g["peak_power_w"].fillna(0.0), color=colors, edgecolor="white")
            ax1.set_ylabel("Mean Peak GPU Power (W)")
        else:
            ax1.bar(labels, g["makespan_s"].fillna(0.0), color=colors, edgecolor="white")
            ax1.set_ylabel("Mean Makespan (s)")
        ax1.set_title(f"{exp_name}: Power / Makespan")
        ax1.tick_params(axis="x", rotation=20)

        ax2.bar(labels, g["ttft_p95_s"].fillna(0.0), color=colors, edgecolor="white")
        ax2.set_ylabel("Mean Admission TTFT p95 (s)")
        ax2.set_title(f"{exp_name}: Responsiveness (TTFT p95)")
        ax2.tick_params(axis="x", rotation=20)

        fig.savefig(fig_path / f"tier2_{exp_name}_summary.png", bbox_inches="tight", dpi=200)
        plt.close(fig)

    print(f"Analyzed {len(df)} Tier 2 runs across {df['tier2_experiment'].nunique()} experiment(s). Saved to {sum_path}.")
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze Tier 2 GPU validation results")
    parser.add_argument("--raw-dir", default=str(_REPO_ROOT / "results" / "raw_tier2"))
    parser.add_argument("--summary-dir", default=str(_REPO_ROOT / "results" / "summary_tier2"))
    parser.add_argument("--figures-dir", default=str(_REPO_ROOT / "results" / "figures_tier2"))
    args = parser.parse_args()
    analyze_tier2(args.raw_dir, args.summary_dir, args.figures_dir)


if __name__ == "__main__":
    main()
