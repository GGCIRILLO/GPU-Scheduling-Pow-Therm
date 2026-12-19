"""PS-RR comparative publication figures (Spec Section 15 A-G).

Generates diagnostic and comparative figures tailored to Power-Shaping Round Robin
evaluation against FIFO and ordinary Round Robin:

- **B.** ``plot_peak_power_vs_concurrency`` — Peak GPU Power (W) vs. Concurrency (95% CI)
- **C.** ``plot_synchronized_power_density_timeline`` — Aligned early-run step-phase
  ribbon + PS-RR promotion markers + trailing prefill density ``rho_P(t)`` + GPU power ``P(t)``
- **D.** ``plot_peak_power_vs_ttft_pareto`` — Peak GPU Power (W) vs. TTFT p95 (s) trade-off
- **E.** ``plot_ps_rr_scheduling_behavior`` — Bootstrap steps, promotions, paces, missed
  promotions, and worst-case consecutive prefill burst vs. RR
- **F.** ``plot_power_dynamics_summary`` — Mean/p95/peak power, time above 160/180/190 W,
  and max sensor-update power ramp rate (W/s)
- **G.** ``plot_mixed_short_long_breakdown`` — Short vs. Long request TTFT & latency breakdown

Every generator degrades gracefully (returns ``None``) when required GPU telemetry
or workload slices are unavailable (e.g., CPU-only dry-runs).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Sequence

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

from analysis.load import RunBundle
from analysis.plots import _safe_err, _save_fig, _select_representative_bundles
from analysis.style import (
    PREFILL_COLOR,
    apply_workspace_style,
    ordered_policies,
    policy_color,
    policy_label,
    policy_linestyle,
    policy_marker,
)


# ---------------------------------------------------------------------------
# B. Peak GPU Power vs. Concurrency
# ---------------------------------------------------------------------------

def plot_peak_power_vs_concurrency(
    agg_df: pd.DataFrame,
    out_path: str | Path,
    title_suffix: str = "",
) -> Path | None:
    """Plot Peak GPU Power (W) with 95% CI error bars across concurrency levels."""
    apply_workspace_style()
    if agg_df.empty or "peak_power_w_mean" not in agg_df.columns:
        return None
    if agg_df["peak_power_w_mean"].isna().all():
        return None
    if agg_df["concurrency"].nunique() < 2:
        return None

    fig, ax = plt.subplots(figsize=(6.8, 4.3), constrained_layout=True)
    concs = sorted(int(c) for c in agg_df["concurrency"].unique())
    pols = ordered_policies(agg_df["policy"].unique().tolist())

    for pol in pols:
        sub = agg_df[agg_df["policy"] == pol].sort_values("concurrency")
        xs = sub["concurrency"].to_numpy(dtype=float)
        ys = sub["peak_power_w_mean"].to_numpy(dtype=float)
        errs = np.array([_safe_err(v) for v in sub.get("peak_power_w_ci95_half", [0.0] * len(sub))])
        ax.errorbar(
            xs,
            ys,
            yerr=errs,
            label=policy_label(pol),
            color=policy_color(pol),
            marker=policy_marker(pol),
            linestyle=policy_linestyle(pol),
            capsize=4,
            linewidth=2.0,
            markersize=6.5,
        )

    ax.set_xticks(concs)
    ax.set_xticklabels([f"C={c}" for c in concs])
    ax.set_xlabel("Active Concurrency Limit")
    ax.set_ylabel("Peak Sampled GPU Power (W)")
    ax.set_ylim(bottom=max(80.0, float(agg_df["peak_power_w_mean"].min()) - 15.0))
    ax.legend(loc="best", frameon=True, framealpha=0.9)
    title = "Peak GPU Power vs. Concurrency (Mean ± 95% CI)"
    if title_suffix:
        title = f"{title}\n{title_suffix}"
    ax.set_title(title, fontsize=10.5)
    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# C. Synchronized Timeline: Scheduling Phase + Prefill Density + GPU Power
# ---------------------------------------------------------------------------

def _reconstruct_density_trace(
    dec_df: pd.DataFrame,
    window_s: float = 0.5,
    t_max_s: float = 12.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute exact trailing-window prefill density ``rho_P(t)`` from decisions CSV."""
    if dec_df.empty or "rel_t_s" not in dec_df.columns:
        return np.array([]), np.array([])
    starts = pd.to_numeric(dec_df["rel_t_s"], errors="coerce").to_numpy(dtype=float)
    durs = pd.to_numeric(dec_df["step_elapsed_s"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
    ends = starts + np.maximum(durs, 0.0)
    is_p = (dec_df["phase"].astype(str).to_numpy() == "prefill")
    ps, pe = starts[is_p], ends[is_p]

    t_end = min(t_max_s, float(ends[-1]) if len(ends) else t_max_s)
    grid = np.linspace(0.0, max(0.2, t_end), 400)
    if len(ps) == 0:
        return grid, np.zeros_like(grid)

    pref = np.concatenate([[0.0], np.cumsum(pe - ps)])

    def cum(ts: np.ndarray) -> np.ndarray:
        idx = np.searchsorted(pe, ts, side="right")
        tot = pref[idx].copy()
        ib = idx < len(ps)
        tot[ib] += np.maximum(0.0, ts[ib] - ps[idx[ib]])
        return tot

    rho = np.clip((cum(grid) - cum(grid - window_s)) / window_s, 0.0, 1.0)
    return grid, rho


def plot_synchronized_power_density_timeline(
    bundles: Sequence[RunBundle],
    out_path: str | Path,
    title_suffix: str = "",
    max_window_s: float = 12.0,
    repetition: int | None = None,
) -> Path | None:
    """Three-panel synchronized early-run timeline: phase ribbon, rho_P(t), and GPU power."""
    apply_workspace_style()
    rep_map = _select_representative_bundles(bundles, repetition=repetition)
    focus_pols = [p for p in ("fifo", "rr", "ps_rr") if p in rep_map]
    if not focus_pols:
        focus_pols = list(rep_map.keys())[:3]
    if not focus_pols:
        return None

    has_power = any(
        not rep_map[p].telemetry_df.empty
        and "power_w" in rep_map[p].telemetry_df.columns
        and pd.to_numeric(rep_map[p].telemetry_df["power_w"], errors="coerce").notna().any()
        for p in focus_pols
    )
    has_dec = any(not rep_map[p].decisions_df.empty for p in focus_pols)
    if not has_dec:
        return None

    n_panels = 3 if has_power else 2
    heights = [1.1, 1.1, 1.3] if has_power else [1.2, 1.2]
    fig, axes = plt.subplots(
        n_panels, 1, figsize=(9.2, 5.8 if has_power else 4.2),
        sharex=True, constrained_layout=True,
        gridspec_kw={"height_ratios": heights},
    )
    ax_ribbon = axes[0]
    ax_rho = axes[1]
    ax_pow = axes[2] if has_power else None

    # Determine actual time span (capped at max_window_s)
    max_rel = 0.0
    for p in focus_pols:
        dec = rep_map[p].decisions_df
        if not dec.empty and "rel_t_s" in dec.columns:
            max_rel = max(max_rel, float(pd.to_numeric(dec["rel_t_s"], errors="coerce").max() or 0.0))
    t_lim = min(max_window_s, max(0.5, max_rel + 0.5))

    # Panel 1: Step-level phase execution ribbon per policy (+ promotion markers for PS-RR)
    yticks, ylabels = [], []
    for y_idx, pol in enumerate(focus_pols):
        b = rep_map[pol]
        dec = b.decisions_df
        yticks.append(y_idx)
        ylabels.append(policy_label(pol))
        if dec.empty:
            continue
        sub = dec[pd.to_numeric(dec["rel_t_s"], errors="coerce") <= t_lim]
        p_bars, d_bars, prom_ts = [], [], []
        for _, row in sub.iterrows():
            s = float(row["rel_t_s"])
            w = max(0.008, float(row.get("step_elapsed_s", 0.0)))
            if str(row["phase"]) == "prefill":
                p_bars.append((s, w))
            else:
                d_bars.append((s, w))
            if pol == "ps_rr" and row.get("promoted_decode") in (1, True, "1", "True"):
                prom_ts.append(s)
        if p_bars:
            ax_ribbon.broken_barh(p_bars, (y_idx - 0.34, 0.68), facecolors=PREFILL_COLOR, edgecolors="none", alpha=0.9)
        if d_bars:
            ax_ribbon.broken_barh(d_bars, (y_idx - 0.34, 0.68), facecolors=policy_color(pol), edgecolors="none", alpha=0.72)
        if prom_ts:
            ax_ribbon.scatter(prom_ts, [y_idx + 0.38] * len(prom_ts), marker="v", color="#D55E00", s=22, zorder=5)

    ax_ribbon.set_yticks(yticks)
    ax_ribbon.set_yticklabels(ylabels)
    ax_ribbon.set_ylim(-0.55, len(focus_pols) - 0.35)
    ax_ribbon.set_ylabel("Phase Ribbon")
    ribbon_handles = [
        Patch(facecolor=PREFILL_COLOR, label="Prefill chunk"),
        Patch(facecolor=policy_color("ps_rr" if "ps_rr" in focus_pols else focus_pols[0]), alpha=0.72, label="Decode turn"),
    ]
    if "ps_rr" in focus_pols:
        ribbon_handles.append(plt.Line2D([0], [0], marker="v", color="w", markerfacecolor="#D55E00", markersize=6, label="PS-RR promotion"))
    ax_ribbon.legend(handles=ribbon_handles, loc="upper right", ncol=3, frameon=True, framealpha=0.9, fontsize=8.0)

    # Panel 2: Trailing prefill density rho_P(t)
    ps_tau = None
    ps_win_s = 0.5
    if "ps_rr" in rep_map:
        ps_dec = rep_map["ps_rr"].decisions_df
        if "density_threshold" in ps_dec.columns and ps_dec["density_threshold"].notna().any():
            ps_tau = float(pd.to_numeric(ps_dec["density_threshold"], errors="coerce").dropna().iloc[0])
        if "window_ms" in ps_dec.columns and ps_dec["window_ms"].notna().any():
            ps_win_s = float(pd.to_numeric(ps_dec["window_ms"], errors="coerce").dropna().iloc[0]) / 1000.0

    for pol in focus_pols:
        grid, rho = _reconstruct_density_trace(rep_map[pol].decisions_df, window_s=ps_win_s, t_max_s=t_lim)
        if len(grid):
            ax_rho.plot(
                grid,
                rho,
                label=policy_label(pol),
                color=policy_color(pol),
                linestyle=policy_linestyle(pol),
                linewidth=1.8,
            )
    if ps_tau is not None:
        ax_rho.axhline(ps_tau, color="#D55E00", linestyle=":", linewidth=1.3, label=f"Threshold τ={ps_tau:.2f}")
    ax_rho.set_ylabel(f"Prefill Density ρ_P\n(W={int(ps_win_s*1000)} ms)")
    ax_rho.set_ylim(-0.04, 1.08)
    ax_rho.legend(loc="upper right", ncol=min(4, len(focus_pols) + 1), frameon=True, framealpha=0.9, fontsize=8.0)

    # Panel 3: Synchronized NVML Board Power P(t) aligned to first decision timestamp
    if ax_pow is not None:
        for pol in focus_pols:
            b = rep_map[pol]
            tel = b.telemetry_df
            dec = b.decisions_df
            if tel.empty or "power_w" not in tel.columns:
                continue
            if "t_ns" in tel.columns and not dec.empty and "t_ns" in dec.columns:
                t0_ns = float(dec["t_ns"].iloc[0])
                t_rel = (pd.to_numeric(tel["t_ns"], errors="coerce") - t0_ns) * 1e-9
            else:
                t_rel = pd.to_numeric(tel.get("rel_t_s", pd.Series(dtype=float)), errors="coerce")
            pw = pd.to_numeric(tel["power_w"], errors="coerce")
            mask = t_rel.notna() & pw.notna() & (t_rel >= 0.0) & (t_rel <= t_lim)
            if mask.any():
                ax_pow.plot(
                    t_rel[mask],
                    pw[mask],
                    label=policy_label(pol),
                    color=policy_color(pol),
                    linestyle=policy_linestyle(pol),
                    linewidth=1.9,
                )
        ax_pow.set_ylabel("GPU Power (W)")
        ax_pow.set_xlabel("Time Since First Scheduling Decision (s)")
        ax_pow.set_ylim(bottom=0)
        if ax_pow.get_legend_handles_labels()[0]:
            ax_pow.legend(loc="lower right", ncol=len(focus_pols), frameon=True, framealpha=0.9, fontsize=8.0)
    else:
        ax_rho.set_xlabel("Time Since First Scheduling Decision (s)")

    axes[0].set_xlim(0.0, t_lim)
    title = "Synchronized Early-Run Phase Interleaving, Prefill Density, and GPU Power"
    if title_suffix:
        title = f"{title}\n{title_suffix}"
    fig.suptitle(title, fontsize=10.8, fontweight="bold")
    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# D. Peak GPU Power vs. TTFT p95 Pareto Trade-Off
# ---------------------------------------------------------------------------

def plot_peak_power_vs_ttft_pareto(
    agg_df: pd.DataFrame,
    out_path: str | Path,
    title_suffix: str = "",
) -> Path | None:
    """Scatter Pareto plot: Peak GPU Power (W) vs. Admission TTFT p95 (s) with 95% CIs."""
    apply_workspace_style()
    req_cols = {"peak_power_w_mean", "ttft_p95_s_mean"}
    if agg_df.empty or not req_cols.issubset(agg_df.columns):
        return None
    if agg_df["peak_power_w_mean"].isna().all() or agg_df["ttft_p95_s_mean"].isna().all():
        return None

    fig, ax = plt.subplots(figsize=(6.8, 4.5), constrained_layout=True)
    pols = ordered_policies(agg_df["policy"].unique().tolist())

    y_vals = agg_df["peak_power_w_mean"].dropna().to_numpy(dtype=float)
    y_min = float(np.min(y_vals)) if len(y_vals) else 100.0
    y_max = float(np.max(y_vals)) if len(y_vals) else 200.0
    y_span = max(10.0, y_max - y_min)

    # Plot sorted by x so alternating top/bottom centered short labels never collide even near TDP
    short_names = {"fifo": "FIFO", "rr": "RR", "ps_rr": "PS-RR", "cfs": "CFS", "eevdf": "EEVDF"}
    points = []
    for pol in pols:
        sub = agg_df[agg_df["policy"] == pol]
        if sub.empty:
            continue
        points.append(
            (
                float(sub["ttft_p95_s_mean"].iloc[0]),
                float(sub["peak_power_w_mean"].iloc[0]),
                _safe_err(sub["ttft_p95_s_ci95_half"].iloc[0]) if "ttft_p95_s_ci95_half" in sub else 0.0,
                _safe_err(sub["peak_power_w_ci95_half"].iloc[0]) if "peak_power_w_ci95_half" in sub else 0.0,
                pol,
            )
        )
    points.sort(key=lambda item: item[0])

    for idx, (x, y, xerr, yerr, pol) in enumerate(points):
        ax.errorbar(
            x,
            y,
            xerr=xerr,
            yerr=yerr,
            fmt=policy_marker(pol),
            color=policy_color(pol),
            label=policy_label(pol),
            markersize=9.0,
            capsize=4,
            linewidth=1.8,
        )
        dy = 10 if (idx % 2 == 0) else -16
        ax.annotate(
            short_names.get(pol, policy_label(pol)),
            xy=(x, y),
            xytext=(0, dy),
            textcoords="offset points",
            ha="center",
            fontsize=8.5,
            fontweight="bold",
            color=policy_color(pol),
        )

    ax.set_ylim(y_min - 0.14 * y_span, y_max + 0.18 * y_span)

    ax.set_xlabel("Admission TTFT p95 (s) — lower is more responsive")
    ax.set_ylabel("Peak Sampled GPU Power (W) — lower is better")
    ax.annotate(
        "← Better (lower power & faster TTFT)",
        xy=(0.03, 0.04),
        xycoords="axes fraction",
        fontsize=8.2,
        color="#4B5563",
        style="italic",
    )
    title = "Peak GPU Power vs. Responsiveness (TTFT p95) Trade-Off"
    if title_suffix:
        title = f"{title}\n{title_suffix}"
    ax.set_title(title, fontsize=10.5)
    ax.legend(loc="best", frameon=True, framealpha=0.9)
    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# E. PS-RR Scheduling Behavior Diagnostics
# ---------------------------------------------------------------------------

def plot_ps_rr_scheduling_behavior(
    metrics_df: pd.DataFrame,
    out_path: str | Path,
    title_suffix: str = "",
) -> Path | None:
    """Two-panel diagnostic: PS-RR intervention counts and worst prefill burst vs RR."""
    apply_workspace_style()
    if metrics_df.empty or "ps_rr" not in set(metrics_df["policy"]):
        return None
    if "max_consec_prefill_ms" not in metrics_df.columns:
        return None

    ps_df = metrics_df[metrics_df["policy"] == "ps_rr"]
    if ps_df.empty:
        return None

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.6, 4.1), constrained_layout=True)

    # Panel 1: PS-RR mean counts by concurrency
    grp = ps_df.groupby("concurrency", sort=True)[
        ["ps_rr_bootstrap_steps", "ps_rr_promotions", "ps_rr_prefill_paces", "ps_rr_missed_promotions"]
    ].mean()
    concs = [int(c) for c in grp.index]
    x = np.arange(len(concs))
    w = 0.2
    series = [
        ("ps_rr_bootstrap_steps", "Bootstrap steps", "#0072B2"),
        ("ps_rr_promotions", "Decode promotions", "#CC79A7"),
        ("ps_rr_prefill_paces", "Prefill paces", "#009E73"),
        ("ps_rr_missed_promotions", "Promotion unavailable", "#D55E00"),
    ]
    for i, (col, lbl, color) in enumerate(series):
        ax1.bar(x + (i - 1.5) * w, grp[col].to_numpy(), width=w, label=lbl, color=color)
    max_y1 = float(grp.to_numpy().max()) if not grp.empty else 1.0
    ax1.set_ylim(0, max(1.0, max_y1 * 1.28))
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"C={c}" for c in concs])
    ax1.set_xlabel("Concurrency")
    ax1.set_ylabel("Mean Count per Run")
    ax1.set_title("PS-RR Scheduling Interventions")
    ax1.legend(loc="upper left", ncol=2, fontsize=7.6, frameon=True, framealpha=0.92)

    # Panel 2: Worst consecutive prefill burst (ms) across policies by concurrency
    pols = [p for p in ordered_policies(metrics_df["policy"].unique().tolist()) if p in ("fifo", "rr", "ps_rr")]
    bw = 0.25
    for i, pol in enumerate(pols):
        sub = metrics_df[metrics_df["policy"] == pol].groupby("concurrency", sort=True)["max_consec_prefill_ms"].mean()
        vals = [float(sub.get(c, 0.0)) for c in concs]
        ax2.bar(x + (i - (len(pols) - 1) / 2.0) * bw, vals, width=bw, label=policy_label(pol), color=policy_color(pol))
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"C={c}" for c in concs])
    ax2.set_xlabel("Concurrency")
    ax2.set_ylabel("Max Consecutive Prefill Burst (ms)")
    ax2.set_title("Worst-Case Prefill Burst Duration")
    ax2.legend(loc="best", fontsize=8.2, frameon=True, framealpha=0.9)

    title = "PS-RR Scheduling Behavior & Prefill-Burst Suppression"
    if title_suffix:
        title = f"{title} — {title_suffix}"
    fig.suptitle(title, fontsize=11.0, fontweight="bold")
    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# F. Power Dynamics (Mean/p95/Peak, Threshold Dwell Time, Ramp Rate)
# ---------------------------------------------------------------------------

def plot_power_dynamics_summary(
    agg_df: pd.DataFrame,
    out_path: str | Path,
    title_suffix: str = "",
) -> Path | None:
    """Two-panel power dynamics plot: (left) Mean/p95/Peak W, (right) Dwell >=160/180/190 W."""
    apply_workspace_style()
    if agg_df.empty or "peak_power_w_mean" not in agg_df.columns:
        return None
    if agg_df["peak_power_w_mean"].isna().all():
        return None

    pols = ordered_policies(agg_df["policy"].unique().tolist())
    row_by_pol = {r["policy"]: r for _, r in agg_df.iterrows()}
    x = np.arange(len(pols))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 4.1), constrained_layout=True)

    # Panel 1: Mean, p95, and Peak Power
    w = 0.25
    max_p1 = 0.0
    for i, (col, lbl, alpha) in enumerate([
        ("mean_power_w_mean", "Mean Power", 0.45),
        ("power_p95_w_mean", "p95 Power", 0.72),
        ("peak_power_w_mean", "Peak Power", 1.00),
    ]):
        vals = [float(row_by_pol[p].get(col, float("nan"))) for p in pols]
        finite_vals = [v for v in vals if math.isfinite(v)]
        if finite_vals:
            max_p1 = max(max_p1, max(finite_vals))
        ax1.bar(
            x + (i - 1) * w,
            vals,
            width=w,
            color=[policy_color(p) for p in pols],
            alpha=alpha,
            edgecolor="white",
        )
    ax1.set_ylim(0, max(50.0, max_p1 * 1.22))
    ax1.set_xticks(x)
    ax1.set_xticklabels([policy_label(p) for p in pols])
    ax1.set_ylabel("GPU Board Power (W)")
    ax1.set_title("Mean, p95, and Peak Board Power")
    shade_handles = [
        Patch(facecolor="#4B5563", alpha=0.45, label="Mean Power"),
        Patch(facecolor="#4B5563", alpha=0.72, label="p95 Power"),
        Patch(facecolor="#4B5563", alpha=1.00, label="Peak Power"),
    ]
    ax1.legend(handles=shade_handles, loc="upper left", ncol=3, fontsize=7.6, frameon=True, framealpha=0.92)

    # Panel 2: Dwell time above 160 W, 180 W, 190 W (seconds)
    max_t2 = 0.0
    for i, (col, lbl, color) in enumerate([
        ("power_time_above_160w_s_mean", "≥ 160 W", "#E69F00"),
        ("power_time_above_180w_s_mean", "≥ 180 W", "#D55E00"),
        ("power_time_above_190w_s_mean", "≥ 190 W", "#882255"),
    ]):
        vals = [
            0.0 if math.isnan(float(row_by_pol[p].get(col, 0.0))) else float(row_by_pol[p].get(col, 0.0))
            for p in pols
        ]
        if vals:
            max_t2 = max(max_t2, max(vals))
        ax2.bar(x + (i - 1) * w, vals, width=w, color=color, label=lbl, edgecolor="white")
    ax2.set_ylim(0, max(1.0, max_t2 * 1.22))
    ax2.set_xticks(x)
    ax2.set_xticklabels([policy_label(p) for p in pols])
    ax2.set_ylabel("Time Above Power Threshold (s)")
    ax2.set_title("High-Power Excursion Dwell Time")
    ax2.legend(loc="upper left", ncol=3, fontsize=7.8, frameon=True, framealpha=0.92)

    title = "GPU Power Dynamics by Scheduling Policy"
    if title_suffix:
        title = f"{title} — {title_suffix}"
    fig.suptitle(title, fontsize=11.0, fontweight="bold")
    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# G. Short vs. Long Request Breakdown (mixed_short_long)
# ---------------------------------------------------------------------------

def plot_mixed_short_long_breakdown(
    bundles: Sequence[RunBundle],
    out_path: str | Path,
    title_suffix: str = "",
) -> Path | None:
    """Compare short vs. long request TTFT p95 and latency p95 across policies."""
    apply_workspace_style()
    if not bundles:
        return None

    rows = []
    for b in bundles:
        req = b.requests_df
        if req.empty or not {"prompt_tokens", "ttft_s", "latency_s"}.issubset(req.columns):
            continue
        ok = req[req["state"] == "completed"] if "state" in req.columns else req
        if ok.empty:
            continue
        med_prompt = float(pd.to_numeric(ok["prompt_tokens"], errors="coerce").median())
        for _, r in ok.iterrows():
            cls = "short" if float(r["prompt_tokens"]) <= med_prompt else "long"
            rows.append(
                {
                    "policy": b.policy,
                    "req_class": cls,
                    "ttft_s": float(r["ttft_s"]),
                    "latency_s": float(r["latency_s"]),
                }
            )
    if not rows:
        return None

    df = pd.DataFrame(rows).dropna()
    if df.empty or df["req_class"].nunique() < 2:
        return None

    pols = ordered_policies(df["policy"].unique().tolist())
    x = np.arange(len(pols))
    w = 0.34

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 4.0), constrained_layout=True)

    for ax, metric, ylabel, sub_title in [
        (ax1, "ttft_s", "Admission TTFT p95 (s)", "Time to First Token (p95)"),
        (ax2, "latency_s", "Completion Latency p95 (s)", "Request Latency (p95)"),
    ]:
        short_vals, long_vals = [], []
        for p in pols:
            s_sub = df[(df["policy"] == p) & (df["req_class"] == "short")][metric]
            l_sub = df[(df["policy"] == p) & (df["req_class"] == "long")][metric]
            short_vals.append(float(np.percentile(s_sub, 95)) if len(s_sub) else 0.0)
            long_vals.append(float(np.percentile(l_sub, 95)) if len(l_sub) else 0.0)
        ax.bar(x - w / 2, short_vals, width=w, color="#56B4E9", label="Short requests")
        ax.bar(x + w / 2, long_vals, width=w, color="#0072B2", label="Long requests")
        ax.set_xticks(x)
        ax.set_xticklabels([policy_label(p) for p in pols])
        ax.set_ylabel(ylabel)
        ax.set_title(sub_title)
        ax.legend(loc="best", fontsize=8.2, frameon=True, framealpha=0.9)

    title = "Short vs. Long Request Responsiveness (mixed_short_long)"
    if title_suffix:
        title = f"{title} — {title_suffix}"
    fig.suptitle(title, fontsize=11.0, fontweight="bold")
    return _save_fig(fig, Path(out_path))
