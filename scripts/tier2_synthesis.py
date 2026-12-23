#!/usr/bin/env python3
"""Quantitative paired audit and publication figure for Tier 2 RTX 4070 runs.

Reads strictly from ``results/summary_tier2/per_run_metrics.csv`` (20 runs of
Exp 2B hardware mechanism ablation + 30 runs of Exp 2C open-loop Poisson
arrivals), computes matched-repetition paired t-tests and 95% confidence
intervals, writes summary CSVs and a two-panel publication figure under
``results/v2_synthesis/``, and records canonical tables in Qualia Knowledge.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from analysis.style import apply_workspace_style, policy_color


OUT_DIR = _REPO_ROOT / "results" / "v2_synthesis"
TIER2_CSV = _REPO_ROOT / "results" / "summary_tier2" / "per_run_metrics.csv"
V2_CSV = _REPO_ROOT / "results" / "summary_ps_rr" / "per_run_metrics.csv"


def _paired_summary(df: pd.DataFrame, cond_a: str, cond_b: str, metrics: list[str]) -> list[dict[str, Any]]:
    """Compute matched-repetition paired statistics for ``cond_a - cond_b``."""
    da = df[df["condition_label"] == cond_a].sort_values("repetition").set_index("repetition")
    db = df[df["condition_label"] == cond_b].sort_values("repetition").set_index("repetition")
    common = da.index.intersection(db.index)
    rows: list[dict[str, Any]] = []
    for m in metrics:
        if m not in da.columns:
            continue
        va = da.loc[common, m].to_numpy(dtype=float)
        vb = db.loc[common, m].to_numpy(dtype=float)
        diff = va - vb
        n = len(diff)
        mean_d = float(np.mean(diff))
        sd_d = float(np.std(diff, ddof=1)) if n > 1 else 0.0
        se_d = sd_d / np.sqrt(n) if n > 1 else 0.0
        t_crit = float(stats.t.ppf(0.975, df=n - 1)) if n > 1 else 0.0
        if sd_d > 0.0:
            t_stat, p_val = stats.ttest_rel(va, vb)
            t_stat, p_val = float(t_stat), float(p_val)
        else:
            t_stat, p_val = 0.0, 1.0
        mean_b = float(np.mean(vb))
        pct = (100.0 * mean_d / mean_b) if abs(mean_b) > 1e-12 else 0.0
        rows.append({
            "comparison": f"{cond_a}_vs_{cond_b}",
            "cond_a": cond_a,
            "cond_b": cond_b,
            "metric": m,
            "n_pairs": int(n),
            "mean_a": float(np.mean(va)),
            "mean_b": mean_b,
            "mean_diff": mean_d,
            "ci95_half": float(t_crit * se_d),
            "pct_change": float(pct),
            "t_stat": t_stat,
            "p_ttest": p_val,
        })
    return rows


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(TIER2_CSV)
    v2 = pd.read_csv(V2_CSV)

    # Check exact parity hashes against V2 stress/vram_stress/C=16 and stress/homogeneous
    ab = df[df["tier2_experiment"] == "2b_ablation"].copy()
    pois = df[df["tier2_experiment"] == "2c_poisson"].copy()

    v2_vs16_hashes = set(
        v2[(v2["model_profile"] == "stress") & (v2["workload_profile"] == "vram_stress") & (v2["concurrency"] == 16)][
            "output_parity_sha256"
        ].astype(str)
    )
    ab_hashes = set(ab["output_parity_sha256"].astype(str))
    v2_hom_hashes = set(
        v2[(v2["model_profile"] == "stress") & (v2["workload_profile"] == "homogeneous") & (v2["concurrency"] == 16)][
            "output_parity_sha256"
        ].astype(str)
    )
    pois_hashes = set(pois["output_parity_sha256"].astype(str))

    print(f"Total Tier 2 runs: {len(df)} (2B={len(ab)}, 2C={len(pois)})")
    print(f"2B unique hashes={ab_hashes} | matches V2 vram_stress/C=16 ({v2_vs16_hashes}): {ab_hashes == v2_vs16_hashes}")
    print(f"2C unique hashes={pois_hashes} | matches V2 homogeneous ({v2_hom_hashes}): {pois_hashes == v2_hom_hashes}")

    ab_metrics = [
        "peak_power_w", "power_p99_w", "power_time_above_160w_s",
        "max_consec_prefill_ms", "peak_temp_c", "ttft_p95_s", "tpot_mean_s",
        "total_energy_j", "makespan_s", "jain_throughput", "sw_power_cap_s",
    ]
    ab_rows: list[dict[str, Any]] = []
    for ca, cb in [
        ("ps_rr_1boot", "rr"),
        ("ps_rr_nopace", "ps_rr_1boot"),
        ("ps_rr_full", "ps_rr_nopace"),
        ("ps_rr_full", "rr"),
    ]:
        ab_rows.extend(_paired_summary(ab, ca, cb, ab_metrics))
    df_ab_paired = pd.DataFrame(ab_rows)
    df_ab_paired.to_csv(OUT_DIR / "tier2_ablation_paired.csv", index=False)

    pois_metrics = [
        "peak_power_w", "mean_power_w", "peak_temp_c", "total_energy_j",
        "makespan_s", "ttft_p95_s", "tpot_mean_s", "latency_p95_s",
        "jain_throughput", "max_consec_prefill_ms",
    ]
    pois_rows: list[dict[str, Any]] = []
    for u in ["u60", "u80", "u95"]:
        pois_rows.extend(_paired_summary(pois, f"ps_rr_{u}", f"rr_{u}", pois_metrics))
    df_pois_paired = pd.DataFrame(pois_rows)
    df_pois_paired.to_csv(OUT_DIR / "tier2_poisson_paired.csv", index=False)

    print("\n=== EXP 2B HARDWARE ABLATION MEANS (stress/vram_stress/C=16, n=5) ===")
    ab_order = ["rr", "ps_rr_1boot", "ps_rr_nopace", "ps_rr_full"]
    ab_cols = [c for c in ["peak_power_w", "power_p99_w", "power_time_above_160w_s", "max_consec_prefill_ms", "peak_temp_c", "ttft_p95_s", "tpot_mean_s", "makespan_s", "total_energy_j", "sw_power_cap_s"] if c in ab.columns]
    print(ab.groupby("condition_label")[ab_cols].mean().reindex(ab_order).to_string())

    print("\n=== EXP 2B KEY PAIRED COMPARISONS ===")
    print(
        df_ab_paired[df_ab_paired["metric"].isin(["peak_power_w", "max_consec_prefill_ms", "peak_temp_c", "ttft_p95_s", "tpot_mean_s", "sw_power_cap_s"])][
            ["comparison", "metric", "mean_a", "mean_b", "mean_diff", "pct_change", "p_ttest"]
        ].to_string(index=False)
    )

    print("\n=== EXP 2C OPEN-LOOP POISSON PAIRED COMPARISONS (PS-RR vs RR, n=5) ===")
    print(
        df_pois_paired[df_pois_paired["metric"].isin(["peak_power_w", "makespan_s", "total_energy_j", "ttft_p95_s", "tpot_mean_s", "latency_p95_s", "jain_throughput"])][
            ["comparison", "metric", "mean_a", "mean_b", "mean_diff", "pct_change", "p_ttest"]
        ].to_string(index=False)
    )

    # Build clean 2-panel publication figure
    apply_workspace_style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.5), constrained_layout=True)

    # Panel A: Exp 2B Real-Hardware Causal Ablation Ladder
    x_labels = ["Round Robin\n(Baseline)", "PS-RR\n(1-boot,\nno pace)", "PS-RR\n(B=4,\nno pace)", "PS-RR\n(Full V2,\nB=4 + pace)"]
    bar_colors = [policy_color("rr"), "#56B4E9", "#009E73", policy_color("ps_rr")]
    means_p, ci95_p, bursts, temps = [], [], [], []
    t_crit = float(stats.t.ppf(0.975, df=4))
    for cond in ab_order:
        sub = ab[ab["condition_label"] == cond]
        vals = sub["peak_power_w"].to_numpy(dtype=float)
        means_p.append(float(np.mean(vals)))
        ci95_p.append(t_crit * float(np.std(vals, ddof=1)) / np.sqrt(len(vals)))
        bursts.append(float(sub["max_consec_prefill_ms"].mean()))
        temps.append(float(sub["peak_temp_c"].mean()))

    x1 = np.arange(len(ab_order))
    bars = ax1.bar(x1, means_p, yerr=ci95_p, capsize=4, width=0.58, color=bar_colors, edgecolor="white", linewidth=0.9, zorder=3)
    ax1.axhline(160.0, color="#D55E00", linestyle="--", linewidth=1.3, label="160 W Soft Power Target", zorder=4)
    for bar, m, ci, b_ms, tc in zip(bars, means_p, ci95_p, bursts, temps):
        y_txt = max(m + ci + 3.0, 164.0 if b_ms < 300 else 0.0)
        ax1.text(
            bar.get_x() + bar.get_width() / 2.0,
            y_txt,
            f"{m:.1f} W\n{b_ms:.0f} ms | {tc:.1f}$^\\circ$C",
            ha="center",
            va="bottom",
            fontsize=7.9,
            color="#1F2937",
            fontweight="bold" if b_ms < 300 else "normal",
        )
    ax1.set_xticks(x1)
    ax1.set_xticklabels(x_labels, fontsize=8.4)
    ax1.set_ylabel("Measured Peak GPU Power (W, Mean $\\pm$ 95% CI)")
    ax1.set_ylim(0, 244)
    ax1.set_title("A. Exp 2B Real-GPU Ablation (stress/vram_stress/C=16, n=5)", fontsize=9.8)
    ax1.legend(loc="upper right", fontsize=8.2, frameon=True, framealpha=0.92)

    # Panel B: Exp 2C Open-Loop Poisson Arrivals (TPOT speedup + flat power & makespan)
    utils = ["60% Util\n($\\lambda=0.14$/s)", "80% Util\n($\\lambda=0.19$/s)", "95% Util\n($\\lambda=0.22$/s)"]
    u_keys = ["u60", "u80", "u95"]
    x2 = np.arange(len(u_keys))
    w = 0.34
    rr_tpot, rr_ci, ps_tpot, ps_ci, pct_lbls, p_peaks = [], [], [], [], [], []
    for uk in u_keys:
        sr = pois[pois["condition_label"] == f"rr_{uk}"]
        sp = pois[pois["condition_label"] == f"ps_rr_{uk}"]
        vr = sr["tpot_mean_s"].to_numpy(dtype=float) * 1000.0
        vp = sp["tpot_mean_s"].to_numpy(dtype=float) * 1000.0
        rr_tpot.append(float(np.mean(vr)))
        rr_ci.append(t_crit * float(np.std(vr, ddof=1)) / np.sqrt(len(vr)))
        ps_tpot.append(float(np.mean(vp)))
        ps_ci.append(t_crit * float(np.std(vp, ddof=1)) / np.sqrt(len(vp)))
        pct_lbls.append(100.0 * (np.mean(vp) - np.mean(vr)) / np.mean(vr))
        p_peaks.append((float(sr["peak_power_w"].mean()), float(sp["peak_power_w"].mean())))

    b_rr = ax2.bar(x2 - w / 2, rr_tpot, yerr=rr_ci, capsize=3.5, width=w, color=policy_color("rr"), edgecolor="white", label="Round Robin", zorder=3)
    b_ps = ax2.bar(x2 + w / 2, ps_tpot, yerr=ps_ci, capsize=3.5, width=w, color=policy_color("ps_rr"), edgecolor="white", label="PS-RR (Frozen V2)", zorder=3)

    for i, (m_r, ci_r, m_p, ci_p, dpct, (pkr, pkp)) in enumerate(zip(rr_tpot, rr_ci, ps_tpot, ps_ci, pct_lbls, p_peaks)):
        top_y = max(m_r + ci_r, m_p + ci_p)
        ax2.text(
            x2[i],
            top_y + 2.2,
            f"TPOT {dpct:+.1f}%\nPeak: {pkr:.0f} vs {pkp:.0f} W",
            ha="center",
            va="bottom",
            fontsize=7.9,
            color="#1F2937",
        )

    ax2.set_xticks(x2)
    ax2.set_xticklabels(utils, fontsize=8.5)
    ax2.set_ylabel("Mean Time Per Output Token — TPOT (ms, lower is better)")
    ax2.set_ylim(0, 118)
    ax2.set_title("B. Exp 2C Open-Loop Poisson Arrivals (stress/homogeneous, n=5)", fontsize=9.8)
    ax2.legend(loc="upper left", fontsize=8.2, frameon=True, framealpha=0.92)

    fig_path = OUT_DIR / "fig_tier2_ablation_and_poisson.png"
    fig.savefig(fig_path, bbox_inches="tight", dpi=200)
    plt.close(fig)

    # Record canonical tables into Qualia Knowledge Graph
    async def _record() -> dict[str, str]:
        import qualia

        t_ab = qualia.table("tier2-ablation-paired", title="Tier 2B real-GPU ablation paired comparisons on stress/vram_stress/C=16")
        r_ab = await t_ab.write(
            df_ab_paired.to_dict(orient="records"),
            row_ids=[f"{r['comparison']}_{r['metric']}" for _, r in df_ab_paired.iterrows()],
        )
        t_po = qualia.table("tier2-poisson-paired", title="Tier 2C open-loop Poisson paired comparisons (PS-RR vs RR)")
        r_po = await t_po.write(
            df_pois_paired.to_dict(orient="records"),
            row_ids=[f"{r['comparison']}_{r['metric']}" for _, r in df_pois_paired.iterrows()],
        )
        return {"ablation": str(r_ab["table_id"]), "poisson": str(r_po["table_id"])}

    tids = asyncio.run(_record())
    print("\n=== KG TABLE IDS ===", tids)
    print("FIGURE:", fig_path)


if __name__ == "__main__":
    main()
