"""Publication figure generators for RQ1–RQ4 (M6 / T6.4).

Generates six diagnostic and summary figures from raw run bundles and
aggregated configuration statistics:

1. ``power_temp_trajectories.png`` — Power (W) and Temperature (°C) vs. time (RQ2)
2. ``energy_comparison.png``       — Total Energy (J) & J/token bars with 95% CI (RQ1)
3. ``energy_latency_pareto.png``   — Total Energy (J) vs. p95 Latency Pareto scatter (RQ1 vs. RQ4)
4. ``throttling_and_clocks.png``   — Throttle time by reason & SM clock trace (RQ3)
5. ``latency_cdf_fairness.png``    — Per-request TTFT CDF & Jain Fairness Index (RQ4)
6. ``scheduling_gantt.png``        — Step-level prefill/decode interleaving Gantt timeline

Every function degrades gracefully (returns ``None``) when required GPU
telemetry columns are absent or all NaN (e.g. CPU-only dry-runs).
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
from analysis.style import (
    DECODE_ALPHA,
    PREFILL_COLOR,
    THROTTLE_COLORS,
    THROTTLE_LABELS,
    apply_workspace_style,
    ordered_policies,
    policy_color,
    policy_label,
    policy_linestyle,
    policy_marker,
)


def _select_representative_bundles(
    bundles: Sequence[RunBundle],
    repetition: int | None = None,
) -> dict[str, RunBundle]:
    """Pick one bundle per policy (preferring ``repetition`` or the earliest available)."""
    by_pol: dict[str, list[RunBundle]] = {}
    for b in bundles:
        by_pol.setdefault(b.policy, []).append(b)

    selected: dict[str, RunBundle] = {}
    for pol in ordered_policies(by_pol.keys()):
        cands = sorted(by_pol[pol], key=lambda x: (x.repetition, x.run_id))
        if repetition is not None:
            exact = [c for c in cands if c.repetition == repetition]
            selected[pol] = exact[0] if exact else cands[0]
        else:
            selected[pol] = cands[0]
    return selected


def _safe_err(val: float) -> float:
    return 0.0 if (val is None or math.isnan(float(val))) else float(val)


def _save_fig(fig: plt.Figure, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight", dpi=200)
    plt.close(fig)
    return out_path


# ---------------------------------------------------------------------------
# Figure 1: Power & Temperature Trajectories (RQ2)
# ---------------------------------------------------------------------------

def plot_power_temp_trajectories(
    bundles: Sequence[RunBundle],
    out_path: str | Path,
    title_suffix: str = "",
    repetition: int | None = None,
) -> Path | None:
    """Plot instantaneous GPU Power (W) and Temperature (°C) over relative run time."""
    apply_workspace_style()
    rep_map = _select_representative_bundles(bundles, repetition=repetition)
    if not rep_map:
        return None

    # Verify at least one bundle has non-NaN power or temperature
    has_power = any(
        not b.telemetry_df.empty
        and "power_w" in b.telemetry_df.columns
        and pd.to_numeric(b.telemetry_df["power_w"], errors="coerce").notna().any()
        for b in rep_map.values()
    )
    has_temp = any(
        not b.telemetry_df.empty
        and "temp_c" in b.telemetry_df.columns
        and pd.to_numeric(b.telemetry_df["temp_c"], errors="coerce").notna().any()
        for b in rep_map.values()
    )
    if not has_power and not has_temp:
        return None

    fig, (ax_p, ax_t) = plt.subplots(
        2, 1, figsize=(7.6, 5.4), sharex=True, constrained_layout=True
    )

    max_power = 0.0
    min_temp = float("inf")
    max_temp = 0.0

    for pol, b in rep_map.items():
        df = b.telemetry_df
        if df.empty or "rel_t_s" not in df.columns:
            continue
        t = pd.to_numeric(df["rel_t_s"], errors="coerce")
        p = pd.to_numeric(df.get("power_w", pd.Series(dtype=float)), errors="coerce")
        temp = pd.to_numeric(df.get("temp_c", pd.Series(dtype=float)), errors="coerce")

        valid_p = t.notna() & p.notna()
        if valid_p.any():
            ax_p.plot(
                t[valid_p],
                p[valid_p],
                label=policy_label(pol),
                color=policy_color(pol),
                linestyle=policy_linestyle(pol),
            )
            max_power = max(max_power, float(p[valid_p].max()))

        valid_t = t.notna() & temp.notna()
        if valid_t.any():
            ax_t.plot(
                t[valid_t],
                temp[valid_t],
                label=policy_label(pol),
                color=policy_color(pol),
                linestyle=policy_linestyle(pol),
            )
            min_temp = min(min_temp, float(temp[valid_t].min()))
            max_temp = max(max_temp, float(temp[valid_t].max()))

    ax_p.set_ylabel("Board Power (W)")
    ax_p.set_ylim(0, max(10.0, max_power * 1.15))
    ax_p.set_xlim(left=0)

    ax_t.set_ylabel("GPU Temperature (°C)")
    ax_t.set_xlabel("Elapsed Run Time (s)")
    if math.isfinite(min_temp) and max_temp > 0:
        ax_t.set_ylim(max(0.0, min(35.0, min_temp - 5.0)), max_temp + 8.0)

    title = "GPU Power and Thermal Trajectories by Policy"
    if title_suffix:
        title = f"{title} — {title_suffix}"
    fig.suptitle(title, fontsize=11.5, fontweight="bold")

    handles, labels = ax_p.get_legend_handles_labels()
    if handles:
        ax_p.legend(
            handles,
            labels,
            loc="lower center",
            bbox_to_anchor=(0.5, 1.02),
            ncol=min(4, len(handles)),
            frameon=False,
        )

    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# Figure 2: Total Energy (J) and Energy per Token (J/tok) with 95% CI (RQ1)
# ---------------------------------------------------------------------------

def plot_energy_comparison(
    agg_df: pd.DataFrame,
    out_path: str | Path,
    title_suffix: str = "",
) -> Path | None:
    """Grouped bar chart of Total Energy (J) and Energy/Token (J/tok) with 95% CIs."""
    apply_workspace_style()
    if agg_df.empty or "total_energy_j_mean" not in agg_df.columns:
        return None
    if agg_df["total_energy_j_mean"].isna().all():
        return None

    pols = ordered_policies(agg_df["policy"].unique().tolist())
    row_by_pol = {r["policy"]: r for _, r in agg_df.iterrows()}

    e_means = [float(row_by_pol[p]["total_energy_j_mean"]) for p in pols]
    e_cis = [_safe_err(row_by_pol[p].get("total_energy_j_ci95_half", 0.0)) for p in pols]

    jpt_means = [float(row_by_pol[p].get("energy_per_gen_token_j_mean", float("nan"))) for p in pols]
    jpt_cis = [_safe_err(row_by_pol[p].get("energy_per_gen_token_j_ci95_half", 0.0)) for p in pols]

    x = np.arange(len(pols))
    colors = [policy_color(p) for p in pols]
    labels = [policy_label(p) for p in pols]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.8, 3.9), constrained_layout=True)

    bars1 = ax1.bar(x, e_means, width=0.58, yerr=e_cis, capsize=4, color=colors, edgecolor="#222222", linewidth=0.6)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_ylabel("Total Energy (J)")
    ax1.set_title("Total Run Energy (mean ± 95% CI)")
    top1 = max((m + c for m, c in zip(e_means, e_cis) if math.isfinite(m)), default=1.0)
    ax1.set_ylim(0, top1 * 1.20)
    for bar, m, c in zip(bars1, e_means, e_cis):
        if math.isfinite(m):
            ax1.text(
                bar.get_x() + bar.get_width() / 2.0,
                m + c + top1 * 0.025,
                f"{m:.1f} J",
                ha="center",
                va="bottom",
                fontsize=8.5,
            )

    bars2 = ax2.bar(x, jpt_means, width=0.58, yerr=jpt_cis, capsize=4, color=colors, edgecolor="#222222", linewidth=0.6)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)
    ax2.set_ylabel("Energy per Generated Token (J/tok)")
    ax2.set_title("Energy Efficiency (mean ± 95% CI)")
    top2 = max((m + c for m, c in zip(jpt_means, jpt_cis) if math.isfinite(m)), default=1.0)
    ax2.set_ylim(0, top2 * 1.20)
    for bar, m, c in zip(bars2, jpt_means, jpt_cis):
        if math.isfinite(m):
            ax2.text(
                bar.get_x() + bar.get_width() / 2.0,
                m + c + top2 * 0.025,
                f"{m:.3f}",
                ha="center",
                va="bottom",
                fontsize=8.5,
            )

    if title_suffix:
        fig.suptitle(f"Energy Comparison by Policy — {title_suffix}", fontsize=11.5, fontweight="bold")

    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# Figure 3: Energy vs Tail Latency Pareto Scatter (RQ1 vs RQ4)
# ---------------------------------------------------------------------------

def plot_energy_latency_pareto(
    agg_df: pd.DataFrame,
    out_path: str | Path,
    latency_col: str = "latency_p95_s",
    title_suffix: str = "",
) -> Path | None:
    """Scatter plot of Total Energy (J) vs p95 Latency (s) with 95% CI crosshairs."""
    apply_workspace_style()
    e_col = "total_energy_j_mean"
    l_col = f"{latency_col}_mean"
    if agg_df.empty or e_col not in agg_df.columns or l_col not in agg_df.columns:
        return None
    if agg_df[e_col].isna().all() or agg_df[l_col].isna().all():
        return None

    pols = ordered_policies(agg_df["policy"].unique().tolist())
    row_by_pol = {r["policy"]: r for _, r in agg_df.iterrows()}

    fig, ax = plt.subplots(figsize=(6.6, 4.5), constrained_layout=True)

    xs, ys = [], []

    for pol in pols:
        r = row_by_pol[pol]
        lx = float(r[l_col])
        ey = float(r[e_col])
        if not (math.isfinite(lx) and math.isfinite(ey)):
            continue
        xerr = _safe_err(r.get(f"{latency_col}_ci95_half", 0.0))
        yerr = _safe_err(r.get("total_energy_j_ci95_half", 0.0))
        xs.append(lx + xerr)
        ys.append(ey + yerr)

        ax.errorbar(
            lx,
            ey,
            xerr=xerr if xerr > 0 else None,
            yerr=yerr if yerr > 0 else None,
            fmt=policy_marker(pol),
            color=policy_color(pol),
            ecolor=policy_color(pol),
            markeredgecolor="#222222",
            markeredgewidth=0.7,
            capsize=4,
            markersize=8.5,
            label=policy_label(pol),
            zorder=4,
        )

    if not xs:
        plt.close(fig)
        return None

    lat_label = "p95 TTFT (s)" if "ttft" in latency_col else "p95 Request Latency (s)"
    ax.set_xlabel(lat_label)
    ax.set_ylabel("Total Energy (J)")
    ax.set_xlim(0, max(xs) * 1.18)
    ax.set_ylim(0, max(ys) * 1.18)

    title = "Energy vs. Tail Latency Trade-off (mean ± 95% CI)"
    if title_suffix:
        title = f"{title}\n{title_suffix}"
    ax.set_title(title)
    ax.legend(loc="lower right", frameon=True, framealpha=0.9)

    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# Figure 4: Throttling Breakdown & SM Clock Behaviour (RQ3)
# ---------------------------------------------------------------------------

def plot_throttling_and_clocks(
    bundles: Sequence[RunBundle],
    agg_df: pd.DataFrame,
    out_path: str | Path,
    title_suffix: str = "",
    repetition: int | None = None,
) -> Path | None:
    """Two-panel figure: stacked throttle duration by reason + SM clock trajectory."""
    apply_workspace_style()
    rep_map = _select_representative_bundles(bundles, repetition=repetition)
    if not rep_map or agg_df.empty:
        return None

    has_clocks = any(
        not b.telemetry_df.empty
        and "sm_clock_mhz" in b.telemetry_df.columns
        and (pd.to_numeric(b.telemetry_df["sm_clock_mhz"], errors="coerce") > 0).any()
        for b in rep_map.values()
    )
    has_throttle = any(
        col in agg_df.columns and agg_df[col].fillna(0).sum() > 0
        for col in [f"{k}_mean" for k in THROTTLE_COLORS]
    )
    if not has_clocks and not has_throttle:
        return None

    pols = ordered_policies(agg_df["policy"].unique().tolist())
    row_by_pol = {r["policy"]: r for _, r in agg_df.iterrows()}

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 4.0), constrained_layout=True)

    # Panel A: Stacked throttle durations by NVML reason
    x = np.arange(len(pols))
    bottom = np.zeros(len(pols))
    for reason_key, r_color in THROTTLE_COLORS.items():
        col = f"{reason_key}_mean"
        vals = np.array(
            [
                max(0.0, float(row_by_pol[p].get(col, 0.0)))
                if (p in row_by_pol and not math.isnan(float(row_by_pol[p].get(col, 0.0))))
                else 0.0
                for p in pols
            ]
        )
        if np.any(vals > 0):
            ax1.bar(
                x,
                vals,
                width=0.55,
                bottom=bottom,
                label=THROTTLE_LABELS[reason_key],
                color=r_color,
                edgecolor="#222222",
                linewidth=0.5,
            )
            bottom += vals

    ax1.set_xticks(x)
    ax1.set_xticklabels([policy_label(p) for p in pols])
    ax1.set_ylabel("Duration Under Throttling (s)")
    ax1.set_title("NVML Throttle Time by Reason")
    max_th = float(np.max(bottom)) if bottom.size else 0.0
    ax1.set_ylim(0, max(1.0, max_th * 1.25))
    if max_th == 0.0:
        ax1.text(
            0.5,
            0.5,
            "No throttling observed",
            transform=ax1.transAxes,
            ha="center",
            va="center",
            color="#555555",
            fontsize=9.5,
        )
    else:
        ax1.legend(loc="upper right", frameon=True, framealpha=0.9, fontsize=8.5)

    # Panel B: SM Clock trajectory over time
    max_clk = 0.0
    for pol, b in rep_map.items():
        df = b.telemetry_df
        if df.empty or "sm_clock_mhz" not in df.columns or "rel_t_s" not in df.columns:
            continue
        t = pd.to_numeric(df["rel_t_s"], errors="coerce")
        clk = pd.to_numeric(df["sm_clock_mhz"], errors="coerce")
        valid = t.notna() & clk.notna() & (clk > 0)
        if valid.any():
            ax2.plot(
                t[valid],
                clk[valid],
                label=policy_label(pol),
                color=policy_color(pol),
                linestyle=policy_linestyle(pol),
            )
            max_clk = max(max_clk, float(clk[valid].max()))

    ax2.set_xlabel("Elapsed Run Time (s)")
    ax2.set_ylabel("SM Clock Frequency (MHz)")
    ax2.set_title("SM Clock Trajectory")
    ax2.set_xlim(left=0)
    ax2.set_ylim(0, max(1000.0, max_clk * 1.15))
    if max_clk > 0:
        ax2.legend(loc="lower left", frameon=True, framealpha=0.9, fontsize=8.5)

    if title_suffix:
        fig.suptitle(f"Throttling & SM Clock Behaviour — {title_suffix}", fontsize=11.5, fontweight="bold")

    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# Figure 5: Latency CDF (TTFT) & Jain Fairness Index (RQ4)
# ---------------------------------------------------------------------------

def plot_latency_cdf_and_fairness(
    bundles: Sequence[RunBundle],
    agg_df: pd.DataFrame,
    out_path: str | Path,
    latency_field: str = "ttft_s",
    title_suffix: str = "",
) -> Path | None:
    """Two-panel RQ4 figure: per-request latency CDF and Jain fairness bars [0, 1]."""
    apply_workspace_style()
    if not bundles or agg_df.empty:
        return None

    by_pol_vals: dict[str, list[float]] = {}
    for b in bundles:
        if b.requests_df.empty or latency_field not in b.requests_df.columns:
            continue
        df = b.requests_df
        if "state" in df.columns:
            df = df[df["state"] == "completed"]
        vals = pd.to_numeric(df[latency_field], errors="coerce").dropna().tolist()
        by_pol_vals.setdefault(b.policy, []).extend(vals)

    pols = ordered_policies(set(by_pol_vals.keys()) | set(agg_df["policy"].unique()))
    if not pols:
        return None

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 4.0), constrained_layout=True)

    # Panel A: Empirical CDF
    max_x = 0.0
    for pol in pols:
        vals = sorted(by_pol_vals.get(pol, []))
        if not vals:
            continue
        arr = np.asarray(vals, dtype=float)
        y = np.arange(1, arr.size + 1) / float(arr.size)
        ax1.step(
            arr,
            y,
            where="post",
            label=policy_label(pol),
            color=policy_color(pol),
            linestyle=policy_linestyle(pol),
        )
        max_x = max(max_x, float(arr[-1]))

    ax1.axhline(0.95, color="#888888", linestyle=":", linewidth=1.1)
    ax1.text(max_x * 0.98 if max_x > 0 else 0.98, 0.96, "p95", ha="right", va="bottom", fontsize=8, color="#666666")
    ax1.set_xlim(0, max(1e-3, max_x * 1.05))
    ax1.set_ylim(0, 1.03)
    ax1.set_xlabel("Time to First Token (s)" if latency_field == "ttft_s" else "Request Latency (s)")
    ax1.set_ylabel("Cumulative Fraction of Requests")
    ax1.set_title("Per-Request TTFT Distribution (CDF)" if latency_field == "ttft_s" else "Request Latency CDF")
    ax1.legend(loc="lower right", frameon=True, framealpha=0.9, fontsize=8.5)

    # Panel B: Jain Fairness Index (full [0, 1] scale)
    row_by_pol = {r["policy"]: r for _, r in agg_df.iterrows()}
    x = np.arange(len(pols))
    w = 0.34

    jt_means = [
        float(row_by_pol[p].get("jain_throughput_mean", float("nan"))) if p in row_by_pol else float("nan")
        for p in pols
    ]
    jt_cis = [
        _safe_err(row_by_pol[p].get("jain_throughput_ci95_half", 0.0)) if p in row_by_pol else 0.0
        for p in pols
    ]
    js_means = [
        float(row_by_pol[p].get("jain_slowdown_mean", float("nan"))) if p in row_by_pol else float("nan")
        for p in pols
    ]
    js_cis = [
        _safe_err(row_by_pol[p].get("jain_slowdown_ci95_half", 0.0)) if p in row_by_pol else 0.0
        for p in pols
    ]

    ax2.bar(
        x - w / 2 - 0.02,
        [0.0 if math.isnan(v) else v for v in jt_means],
        width=w,
        yerr=jt_cis,
        capsize=3,
        label="Weighted Throughput",
        color="#0072B2",
        edgecolor="#222222",
        linewidth=0.5,
    )
    ax2.bar(
        x + w / 2 + 0.02,
        [0.0 if math.isnan(v) else v for v in js_means],
        width=w,
        yerr=js_cis,
        capsize=3,
        label="Slowdown Efficiency",
        color="#56B4E9",
        edgecolor="#222222",
        linewidth=0.5,
    )
    ax2.axhline(1.0, color="#888888", linestyle="--", linewidth=0.9)
    ax2.set_xticks(x)
    ax2.set_xticklabels([policy_label(p) for p in pols])
    ax2.set_ylim(0, 1.25)
    ax2.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax2.set_ylabel("Jain's Fairness Index (0–1)")
    ax2.set_title("Fairness Across Requests (mean ± 95% CI)")
    ax2.legend(loc="upper center", ncol=2, frameon=False, fontsize=8.5)

    if title_suffix:
        fig.suptitle(f"Latency & Fairness Analysis — {title_suffix}", fontsize=11.5, fontweight="bold")

    return _save_fig(fig, Path(out_path))


# ---------------------------------------------------------------------------
# Figure 6: Step-Level Scheduling Gantt Timeline
# ---------------------------------------------------------------------------

def plot_scheduling_gantt(
    bundles: Sequence[RunBundle],
    out_path: str | Path,
    max_requests: int = 10,
    title_suffix: str = "",
    repetition: int | None = None,
) -> Path | None:
    """Small-multiples Gantt timeline showing prefill vs decode step interleaving per policy."""
    apply_workspace_style()
    rep_map = _select_representative_bundles(bundles, repetition=repetition)
    valid_map = {p: b for p, b in rep_map.items() if not b.decisions_df.empty}
    if not valid_map:
        return None

    pols = ordered_policies(valid_map.keys())
    n_pols = len(pols)

    # Consistent request ordering across panels (up to max_requests)
    first_df = valid_map[pols[0]].decisions_df
    all_rids = sorted(first_df["request_id"].astype(str).unique().tolist())[:max_requests]
    y_index = {rid: idx for idx, rid in enumerate(all_rids)}

    fig, axes = plt.subplots(
        n_pols,
        1,
        figsize=(8.8, max(3.6, 1.55 * n_pols + 1.0)),
        sharex=True,
        constrained_layout=True,
    )
    if n_pols == 1:
        axes = [axes]

    max_end = 0.0
    for ax, pol in zip(axes, pols):
        df = valid_map[pol].decisions_df
        sub = df[df["request_id"].astype(str).isin(y_index)]
        p_col = policy_color(pol)

        for row in sub.to_dict(orient="records"):
            rid = str(row["request_id"])
            start = float(row["rel_t_s"])
            dur = max(float(row["step_elapsed_s"]), 1e-5)
            phase = str(row["phase"])
            max_end = max(max_end, start + dur)

            ax.barh(
                y_index[rid],
                dur,
                left=start,
                height=0.68,
                color=PREFILL_COLOR if phase == "prefill" else p_col,
                alpha=0.95 if phase == "prefill" else DECODE_ALPHA,
                edgecolor="none",
            )

        ax.set_yticks(range(len(all_rids)))
        ax.set_yticklabels(all_rids, fontsize=8)
        ax.invert_yaxis()
        ax.set_ylabel(policy_label(pol), fontweight="bold")
        ax.grid(axis="x", alpha=0.25)
        ax.grid(axis="y", visible=False)

    axes[-1].set_xlabel("Elapsed Run Time (s)")
    axes[-1].set_xlim(0, max(1e-3, max_end * 1.03))

    title = "Request-Level Scheduling Interleaving Timeline (Prefill vs. Decode Steps)"
    if title_suffix:
        title = f"{title} — {title_suffix}"
    fig.suptitle(title, fontsize=11.5, fontweight="bold")

    legend_handles = [
        Patch(facecolor=PREFILL_COLOR, label="Prefill chunk"),
        *[Patch(facecolor=policy_color(p), alpha=DECODE_ALPHA, label=f"{policy_label(p)} decode") for p in pols],
    ]
    axes[0].legend(
        handles=legend_handles,
        loc="lower center",
        bbox_to_anchor=(0.5, 1.04),
        ncol=min(5, len(legend_handles)),
        frameon=False,
        fontsize=8.5,
    )

    return _save_fig(fig, Path(out_path))
