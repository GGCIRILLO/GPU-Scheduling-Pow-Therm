"""Generate V2 PS-RR cross-configuration and replay-vs-hardware synthesis figures.

Reads committed V2 summaries (``results/summary_ps_rr/``) and V1 offline replay
results (``results/calibration_ps_rr/``) read-only, and writes overview figures
to ``results/v2_synthesis/`` without modifying immutable V1 or V2 campaign outputs.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis.style import POLICY_COLORS, apply_workspace_style

WORKLOAD_ORDER = ["vram_stress", "homogeneous", "weighted", "bursty", "mixed_short_long"]
WORKLOAD_SHORT = {
    "vram_stress": "vram_stress",
    "homogeneous": "homogeneous",
    "weighted": "weighted",
    "bursty": "bursty",
    "mixed_short_long": "mixed_s/l",
}


def load_v2_synthesis_frame() -> pd.DataFrame:
    v2 = pd.read_csv(ROOT / "results/summary_ps_rr/per_run_metrics.csv")
    p_rr = pd.read_csv(ROOT / "results/summary_ps_rr/paired_vs_rr.csv")
    replay = pd.read_csv(ROOT / "results/calibration_ps_rr/offline_replay_summary.csv")

    ps_rr_pairs = p_rr[p_rr["policy"] == "ps_rr"].copy()
    pk = ps_rr_pairs[ps_rr_pairs["metric"] == "peak_power_w"].set_index(
        ["model_profile", "workload_profile", "concurrency"]
    )
    en = ps_rr_pairs[ps_rr_pairs["metric"] == "total_energy_j"].set_index(
        ["model_profile", "workload_profile", "concurrency"]
    )
    mk = ps_rr_pairs[ps_rr_pairs["metric"] == "makespan_s"].set_index(
        ["model_profile", "workload_profile", "concurrency"]
    )

    hw_ps = (
        v2[v2["policy"] == "ps_rr"]
        .groupby(["model_profile", "workload_profile", "concurrency"])[
            ["peak_power_w", "ttft_p95_s", "max_consec_prefill_ms"]
        ]
        .mean()
    )
    rep_ps = replay[replay["policy"] == "ps_rr"].set_index(
        ["model_profile", "workload_profile", "concurrency"]
    )

    records = []
    for (model, wl, c), row in pk.iterrows():
        records.append(
            {
                "model_profile": model,
                "workload_profile": wl,
                "concurrency": int(c),
                "label": f"{model} | {WORKLOAD_SHORT[wl]} | C={int(c)}",
                "pk_diff_w": float(row["mean_diff"]),
                "pk_ci95_w": float(row["ci95_diff_half"]),
                "pk_pct": float(row["pct_change_vs_baseline"]),
                "pk_p": float(row["p_ttest"]),
                "en_pct": float(en.loc[(model, wl, c), "pct_change_vs_baseline"]),
                "mk_pct": float(mk.loc[(model, wl, c), "pct_change_vs_baseline"]),
                "hw_peak_w": float(hw_ps.loc[(model, wl, c), "peak_power_w"]),
                "rep_p95_w": float(rep_ps.loc[(model, wl, c), "projected_p95_power_w"]),
                "hw_ttft_s": float(hw_ps.loc[(model, wl, c), "ttft_p95_s"]),
                "rep_ttft_s": float(rep_ps.loc[(model, wl, c), "approx_admission_ttft_p95_s"]),
            }
        )

    df = pd.DataFrame(records)
    df["model_rank"] = df["model_profile"].map({"stress": 0, "baseline": 1})
    df["wl_rank"] = df["workload_profile"].map({w: i for i, w in enumerate(WORKLOAD_ORDER)})
    df = df.sort_values(["model_rank", "wl_rank", "concurrency"], ascending=[True, True, False]).reset_index(drop=True)
    return df


def plot_all27_overview(df: pd.DataFrame, out_path: Path) -> None:
    apply_workspace_style()
    fig, (ax_pk, ax_ov) = plt.subplots(
        1, 2, figsize=(11.5, 8.2), sharey=True, constrained_layout=True,
        gridspec_kw={"width_ratios": [1.55, 1.0]},
    )

    y = np.arange(len(df))
    # Color bars semantically: magenta (PS-RR) for significant reduction, muted blue-gray for n.s., vermilion for sig increase
    colors = []
    for _, r in df.iterrows():
        if r["pk_diff_w"] < 0 and r["pk_p"] < 0.05:
            colors.append(POLICY_COLORS["ps_rr"])
        elif r["pk_diff_w"] > 0 and r["pk_p"] < 0.05:
            colors.append(POLICY_COLORS["eevdf"])
        else:
            colors.append("#9CA3AF")

    ax_pk.axvline(0.0, color="#374151", linewidth=1.0, zorder=2)
    ax_pk.barh(y, df["pk_diff_w"], xerr=df["pk_ci95_w"], height=0.68, color=colors, edgecolor="#1F2937", linewidth=0.5, capsize=2.2, error_kw={"elinewidth": 1.0}, zorder=3)

    # Subtle separator between stress (top 15) and baseline (bottom 12)
    split_idx = int((df["model_profile"] == "stress").sum()) - 0.5
    ax_pk.axhline(split_idx, color="#6B7280", linestyle="--", linewidth=0.9, alpha=0.7)
    ax_ov.axhline(split_idx, color="#6B7280", linestyle="--", linewidth=0.9, alpha=0.7)

    # Direct numeric annotations on the largest reductions
    for idx, r in df.iterrows():
        val = r["pk_diff_w"]
        ci = r["pk_ci95_w"]
        if val <= -15.0:
            ax_pk.text(val - ci - 0.9, idx, f"{val:+.1f} W ({r['pk_pct']:+.1f}%)", va="center", ha="right", fontsize=7.8, color="#1F2937")
        elif val > 0 and r["pk_p"] < 0.05:
            ax_pk.text(val + ci + 0.7, idx, f"{val:+.1f} W*", va="center", ha="left", fontsize=7.8, color="#9A3412")

    ax_pk.set_yticks(y)
    ax_pk.set_yticklabels(df["label"], fontsize=8.3)
    ax_pk.invert_yaxis()
    ax_pk.set_xlim(-67, 13)
    ax_pk.set_xlabel("Paired Peak GPU Power Delta: PS-RR − RR (W, Mean ± 95% CI)")
    ax_pk.set_title("Peak Sampled Power Reduction vs. Round Robin")

    # Legend for left panel bar semantics
    from matplotlib.patches import Patch
    ax_pk.legend(
        handles=[
            Patch(facecolor=POLICY_COLORS["ps_rr"], edgecolor="#1F2937", linewidth=0.5, label="Lower peak (p < 0.05): 17/27"),
            Patch(facecolor="#9CA3AF", edgecolor="#1F2937", linewidth=0.5, label="Not significant (p ≥ 0.05): 8/27"),
            Patch(facecolor=POLICY_COLORS["eevdf"], edgecolor="#1F2937", linewidth=0.5, label="Higher peak (p < 0.05): 2/27"),
        ],
        loc="lower left",
        frameon=True,
        fontsize=8.0,
    )

    # Right panel: Energy and Makespan % overhead vs RR within ±2% conservation band
    ax_ov.axvspan(-2.0, 2.0, color="#E5E7EB", alpha=0.45, zorder=1, label="±2% target band")
    ax_ov.axvline(0.0, color="#374151", linewidth=1.0, zorder=2)
    ax_ov.scatter(df["en_pct"], y - 0.14, color=POLICY_COLORS["fifo"], marker="o", s=34, label="Total Energy % vs. RR", zorder=4)
    ax_ov.scatter(df["mk_pct"], y + 0.14, color=POLICY_COLORS["cfs"], marker="^", s=36, label="Makespan % vs. RR", zorder=4)
    ax_ov.set_xlim(-2.3, 3.1)
    ax_ov.set_xlabel("PS-RR vs. RR Overhead (%)")
    ax_ov.set_title("Energy & Makespan Conservation")
    ax_ov.legend(loc="lower right", frameon=True, fontsize=8.0)

    fig.suptitle(
        "V2 RTX 4070 Campaign (405 Runs, 27 Configs): PS-RR Peak Power Delta and Overhead vs. Round Robin",
        fontsize=11.5,
        fontweight="bold",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_replay_vs_hardware(df: pd.DataFrame, out_path: Path) -> None:
    apply_workspace_style()
    fig, (ax_p, ax_t) = plt.subplots(1, 2, figsize=(10.4, 4.6), constrained_layout=True)

    model_colors = {"baseline": POLICY_COLORS["fifo"], "stress": POLICY_COLORS["ps_rr"]}
    model_markers = {"baseline": "o", "stress": "P"}

    # Panel A: Offline Replay Projected p95 Power vs Real RTX 4070 Peak Power
    lo_p, hi_p = 120.0, 172.0
    ax_p.plot([lo_p, hi_p], [lo_p, hi_p], linestyle="--", color="#6B7280", linewidth=1.1, label="y = x (exact match)")
    ax_p.axhline(160.0, linestyle=":", color=POLICY_COLORS["eevdf"], linewidth=1.2, label="160 W stress soft target")
    for model in ("baseline", "stress"):
        sub = df[df["model_profile"] == model]
        ax_p.scatter(
            sub["rep_p95_w"],
            sub["hw_peak_w"],
            color=model_colors[model],
            marker=model_markers[model],
            s=55,
            edgecolor="#1F2937",
            linewidth=0.5,
            label=f"{model} ({len(sub)} configs)",
            zorder=4,
        )
    # Annotate primary target vram_stress C=16 cleanly inside open space
    vs16 = df[(df["model_profile"] == "stress") & (df["workload_profile"] == "vram_stress") & (df["concurrency"] == 16)].iloc[0]
    ax_p.annotate(
        f"vram_stress C=16\n({vs16['rep_p95_w']:.1f} → {vs16['hw_peak_w']:.1f} W)",
        xy=(vs16["rep_p95_w"] - 0.6, vs16["hw_peak_w"]),
        xytext=(138.0, 152.5),
        fontsize=8.1,
        arrowprops={"arrowstyle": "->", "color": "#374151", "lw": 0.9},
    )
    ax_p.set_xlim(lo_p, hi_p)
    ax_p.set_ylim(lo_p, hi_p)
    ax_p.set_aspect("equal", adjustable="box")
    ax_p.set_xlabel("V1 Offline Replay Projected p95 Power (W)")
    ax_p.set_ylabel("V2 RTX 4070 Measured Peak Power (W)")
    ax_p.set_title("Peak Power: Conservative Offline Bound vs. Hardware")
    ax_p.legend(loc="upper left", frameon=True, fontsize=7.9)

    # Panel B: Offline Replay Projected TTFT p95 vs Real RTX 4070 TTFT p95
    hi_t = 31.0
    ax_t.plot([0.0, hi_t], [0.0, hi_t], linestyle="--", color="#6B7280", linewidth=1.1, label="y = x (exact match)")
    for model in ("baseline", "stress"):
        sub = df[df["model_profile"] == model]
        ax_t.scatter(
            sub["rep_ttft_s"],
            sub["hw_ttft_s"],
            color=model_colors[model],
            marker=model_markers[model],
            s=55,
            edgecolor="#1F2937",
            linewidth=0.5,
            label=f"{model} ({len(sub)} configs)",
            zorder=4,
        )
    ax_t.annotate(
        f"vram_stress C=16\n({vs16['rep_ttft_s']:.1f} → {vs16['hw_ttft_s']:.1f} s)",
        xy=(vs16["rep_ttft_s"], vs16["hw_ttft_s"]),
        xytext=(13.5, 25.5),
        fontsize=8.2,
        arrowprops={"arrowstyle": "->", "color": "#374151", "lw": 0.9},
    )
    # Compute R^2 for TTFT
    r2_ttft = float(np.corrcoef(df["rep_ttft_s"], df["hw_ttft_s"])[0, 1] ** 2)
    mae_ttft = float(np.mean(np.abs(df["hw_ttft_s"] - df["rep_ttft_s"])))
    ax_t.text(1.2, 27.8, f"R² = {r2_ttft:.4f}\nMAE = {mae_ttft:.2f} s", fontsize=8.5, bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "edgecolor": "#D1D5DB"})
    ax_t.set_xlim(0.0, hi_t)
    ax_t.set_ylim(0.0, hi_t)
    ax_t.set_aspect("equal", adjustable="box")
    ax_t.set_xlabel("V1 Offline Replay Predicted TTFT p95 (s)")
    ax_t.set_ylabel("V2 RTX 4070 Measured TTFT p95 (s)")
    ax_t.set_title("Admission TTFT p95: Offline Replay vs. Hardware")
    ax_t.legend(loc="lower right", frameon=True, fontsize=8.0)

    fig.suptitle(
        "Pre-Registered V1 Offline Replay Predictions vs. Real RTX 4070 V2 Measurements (27 Configs)",
        fontsize=11.0,
        fontweight="bold",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    df = load_v2_synthesis_frame()
    out_dir = ROOT / "results/v2_synthesis"
    p1 = out_dir / "fig_v2_all27_peak_power_and_overhead.png"
    p2 = out_dir / "fig_v2_replay_vs_hardware_validation.png"
    plot_all27_overview(df, p1)
    plot_replay_vs_hardware(df, p2)
    r2_ttft = float(np.corrcoef(df["rep_ttft_s"], df["hw_ttft_s"])[0, 1] ** 2)
    mae_ttft = float(np.mean(np.abs(df["hw_ttft_s"] - df["rep_ttft_s"])))
    print(f"Wrote {p1} and {p2} | TTFT replay-vs-hw R2={r2_ttft:.4f}, MAE={mae_ttft:.2f}s")


if __name__ == "__main__":
    main()
