#!/usr/bin/env python3
"""Tier 1 zero-GPU deepening analyses on immutable V1/V2 artifacts.

Computes three complementary analyses strictly from existing read-only data
(``results/raw/``, ``results/calibration_ps_rr/``, ``results/summary/``, and
``results/summary_ps_rr/``), writing all outputs to ``results/v2_synthesis/``:

1. Offline ``tau`` sensitivity (V-shaped optimum) and ``B`` / mechanism ablation
   using the real :class:`scheduler.PowerShapingRoundRobinPolicy` on V1 traces.
2. Lumped thermal RC models (1-pole die + 2-pole Foster die/heatsink) driven by
   true step-level phase power on real RTX 4070 10 Hz telemetry traces, plus
   closed-form analytical ``tau`` verification against V1 curves.
3. Power-constrained SLO compliance and compliant goodput across all 405 real
   V2 RTX 4070 runs.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import minimize

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from analysis.style import apply_workspace_style, policy_color, policy_label, policy_marker
from scripts.replay_ps_rr import _load_v1_trace_template, _replay_single


OUT_DIR = _REPO_ROOT / "results" / "v2_synthesis"
RAW_DIR = _REPO_ROOT / "results" / "raw"
CAL_DIR = _REPO_ROOT / "results" / "calibration_ps_rr"
V1_SUM_DIR = _REPO_ROOT / "results" / "summary"
V2_SUM_DIR = _REPO_ROOT / "results" / "summary_ps_rr"


# ---------------------------------------------------------------------------
# 1. Offline tau Sensitivity & Mechanism / B Ablation Sweep
# ---------------------------------------------------------------------------

def run_tau_b_pareto_sweep() -> tuple[pd.DataFrame, pd.DataFrame, Path]:
    v1_per_run = pd.read_csv(V1_SUM_DIR / "per_run_metrics.csv")
    binned = pd.read_csv(CAL_DIR / "binned_power_vs_density.csv")

    sub_bin = binned[
        (binned["model_profile"] == "stress")
        & (binned["split"] == "calibration")
        & (binned["n_obs"] >= 5)
    ]
    xs = sub_bin["bin_mid"].to_numpy(dtype=np.float64)
    ym = sub_bin["mean_power_w"].to_numpy(dtype=np.float64)
    y95 = sub_bin["p95_power_w"].to_numpy(dtype=np.float64)

    row0 = v1_per_run[
        (v1_per_run["model_profile"] == "stress")
        & (v1_per_run["workload_profile"] == "vram_stress")
        & (v1_per_run["concurrency"] == 16)
        & (v1_per_run["policy"] == "rr")
        & (v1_per_run["repetition"] == 0)
    ].iloc[0]
    req_specs, step_map = _load_v1_trace_template(RAW_DIR, str(row0["run_id"]))

    _, rr_seqs = _replay_single(
        req_specs, step_map, 16, "rr",
        window_ms=500.0, threshold=0.40, burst_cap=4, symmetric_pacing=True,
    )

    taus = [0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.60, 0.70, 0.80, 0.90]
    tau_rows: list[dict[str, Any]] = []
    for tau in taus:
        res, seqs = _replay_single(
            req_specs, step_map, 16, "ps_rr",
            window_ms=500.0, threshold=tau, burst_cap=4, symmetric_pacing=True,
        )
        assert seqs == rr_seqs, f"Step parity broken at tau={tau}"
        tau_rows.append({
            "sweep": "tau",
            "tau": tau,
            "burst_cap": 4,
            "symmetric_pacing": True,
            "label": f"tau={tau:.2f}",
            "max_consecutive_prefill_ms": res["max_consecutive_prefill_ms"],
            "max_consecutive_prefill_chunks": res["max_consecutive_prefill_chunks"],
            "max_rho_1000ms": res["max_rho_1000ms"],
            "projected_mean_power_w": float(np.interp(res["max_rho_1000ms"], xs, ym)),
            "projected_p95_power_w": float(np.interp(res["max_rho_1000ms"], xs, y95)),
            "approx_admission_ttft_p95_s": res["approx_admission_ttft_p95_s"],
            "approx_jain_throughput": res["approx_jain_throughput"],
            "promotions_triggered": res["promotions_triggered"],
            "prefill_paces": res["prefill_paces"],
            "missed_promotions": res["missed_promotions"],
        })

    ablation_specs = [
        ("RR (baseline)", "rr", None, False),
        ("PS-RR (1-boot, no pace)", "ps_rr_1boot", None, False),
        ("PS-RR (B=4, no pace)", "ps_rr", 4, False),
        ("PS-RR (B=8, paced)", "ps_rr", 8, True),
        ("PS-RR (B=6, paced)", "ps_rr", 6, True),
        ("PS-RR (B=4, Frozen V2)", "ps_rr", 4, True),
        ("PS-RR (B=2, paced)", "ps_rr", 2, True),
        ("PS-RR (B=1, paced)", "ps_rr", 1, True),
    ]
    b_rows: list[dict[str, Any]] = []
    for label, var, bcap, sym in ablation_specs:
        res, seqs = _replay_single(
            req_specs, step_map, 16, var,
            window_ms=500.0, threshold=0.40, burst_cap=bcap, symmetric_pacing=sym,
        )
        assert seqs == rr_seqs, f"Step parity broken for {label}"
        b_rows.append({
            "variant": label,
            "policy_var": var,
            "burst_cap": -1 if bcap is None else int(bcap),
            "symmetric_pacing": bool(sym),
            "max_consecutive_prefill_ms": res["max_consecutive_prefill_ms"],
            "max_consecutive_prefill_chunks": res["max_consecutive_prefill_chunks"],
            "max_rho_1000ms": res["max_rho_1000ms"],
            "projected_p95_power_w": float(np.interp(res["max_rho_1000ms"], xs, y95)),
            "approx_admission_ttft_p95_s": res["approx_admission_ttft_p95_s"],
            "approx_jain_throughput": res["approx_jain_throughput"],
            "missed_promotions": res["missed_promotions"],
        })

    df_tau = pd.DataFrame(tau_rows)
    df_b = pd.DataFrame(b_rows)
    df_tau.to_csv(OUT_DIR / "tier1_tau_sweep.csv", index=False)
    df_b.to_csv(OUT_DIR / "tier1_ablation_b_sweep.csv", index=False)

    apply_workspace_style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.5), constrained_layout=True)

    # Panel A: V-shaped tau sensitivity (burst ms on left axis, missed promotions on right axis)
    ln1 = ax1.plot(
        df_tau["tau"],
        df_tau["max_consecutive_prefill_ms"],
        color=policy_color("ps_rr"),
        marker="o",
        linewidth=2.1,
        markersize=5.8,
        label="Worst Prefill Burst (ms)",
        zorder=4,
    )
    ax1.axvline(0.40, color="#1F2937", linestyle=":", linewidth=1.3, zorder=2)
    ax1.scatter([0.40], [251.005], s=110, facecolors="none", edgecolors="#1F2937", linewidths=1.8, zorder=5)
    ax1.annotate(
        "Frozen V2 ($\\tau=0.40$)\n251 ms, 0 missed",
        xy=(0.40, 251.0),
        xytext=(0.47, 155.0),
        fontsize=8.2,
        color="#1F2937",
        arrowprops={"arrowstyle": "->", "color": "#1F2937", "lw": 1.0},
    )
    ax1.set_xlabel("Density Threshold $\\tau$ ($W=500$ ms, $B=4$, paced)")
    ax1.set_ylabel("Worst Consecutive Prefill Burst (ms)", color=policy_color("ps_rr"))
    ax1.tick_params(axis="y", labelcolor=policy_color("ps_rr"))
    ax1.set_xlim(0.12, 0.93)
    ax1.set_ylim(0, 560)
    ax1.set_title("A. V-Shaped $\\tau$ Sensitivity (stress/vram_stress/C=16)", fontsize=10.2)

    ax1_r = ax1.twinx()
    ax1_r.spines["top"].set_visible(False)
    ln2 = ax1_r.plot(
        df_tau["tau"],
        df_tau["missed_promotions"],
        color="#D55E00",
        linestyle="--",
        marker="^",
        linewidth=1.7,
        markersize=5.5,
        label="Missed Promotions (count)",
        zorder=3,
    )
    ax1_r.set_ylabel("Missed Decode Promotions (count)", color="#D55E00")
    ax1_r.tick_params(axis="y", labelcolor="#D55E00")
    ax1_r.set_ylim(-3, 62)
    ax1_r.grid(False)

    lines = ln1 + ln2
    labels = [l.get_label() for l in lines]
    ax1.legend(lines, labels, loc="upper right", fontsize=8.0, frameon=True, framealpha=0.92)

    # Panel B: Component ablation & bootstrap cap B
    y_pos = np.arange(len(df_b))
    bar_colors = []
    for v in df_b["variant"]:
        if "RR (baseline)" in v:
            bar_colors.append(policy_color("rr"))
        elif "Frozen V2" in v:
            bar_colors.append(policy_color("ps_rr"))
        elif "no pace" in v:
            bar_colors.append("#56B4E9")
        else:
            bar_colors.append("#9CA3AF")

    bars = ax2.barh(y_pos, df_b["max_consecutive_prefill_ms"], color=bar_colors, edgecolor="white", height=0.66)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(df_b["variant"], fontsize=8.4)
    ax2.invert_yaxis()
    ax2.set_xlabel("Worst Consecutive Prefill Burst (ms) — lower is cooler")
    ax2.set_title("B. Component Ablation & Cap $B$ (stress/vram_stress/C=16)", fontsize=10.2)
    ax2.set_xlim(0, 4150)

    for bar, (_, r) in zip(bars, df_b.iterrows()):
        w = bar.get_width()
        mp = int(r["missed_promotions"])
        ttft = float(r["approx_admission_ttft_p95_s"])
        txt = f"{w:.0f} ms | TTFT {ttft:.1f} s"
        if mp > 0:
            txt += f" | {mp} missed"
        ax2.text(w + 50, bar.get_y() + bar.get_height() / 2.0, txt, va="center", ha="left", fontsize=7.8, color="#1F2937")

    fig_path = OUT_DIR / "fig_tier1_tau_b_pareto.png"
    fig.savefig(fig_path, bbox_inches="tight", dpi=200)
    plt.close(fig)
    return df_tau, df_b, fig_path


# ---------------------------------------------------------------------------
# 2. Thermal RC Models (Step-Power Driven) & Closed-Form Analytical tau
# ---------------------------------------------------------------------------

def _build_true_step_power(
    run_id: str,
    p_idle: float = 27.0,
    p_dec: float = 122.0,
    p_pre: float = 196.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    tel = pd.read_csv(RAW_DIR / f"telemetry_{run_id}.csv", comment="#")
    dec = pd.read_csv(RAW_DIR / f"decisions_{run_id}.csv", comment="#")
    t0 = int(tel["t_ns"].iloc[0])
    t_s = (tel["t_ns"].to_numpy(dtype=np.float64) - t0) * 1e-9
    temp_c = tel["temp_c"].to_numpy(dtype=np.float64)
    p_nvml = tel["power_w"].to_numpy(dtype=np.float64)

    d_start = (dec["t_ns"].to_numpy(dtype=np.float64) - t0) * 1e-9
    d_end = d_start + dec["step_elapsed_s"].to_numpy(dtype=np.float64)
    d_phase = dec["phase"].to_numpy()

    p_step = np.full_like(t_s, p_idle)
    for s, e, ph in zip(d_start, d_end, d_phase):
        mask = (t_s >= s) & (t_s <= e)
        p_step[mask] = p_pre if ph == "prefill" else p_dec
    active = (t_s >= d_start[0]) & (t_s <= d_end[-1])
    for i in range(1, len(p_step)):
        if active[i] and p_step[i] == p_idle:
            p_step[i] = p_step[i - 1]
    return t_s, p_step, p_nvml, temp_c


def _sim_rc_1pole(t_s: np.ndarray, p_w: np.ndarray, t0: float, r_th: float, tau_th: float, t_amb: float) -> np.ndarray:
    n = len(t_s)
    pred = np.empty(n, dtype=np.float64)
    pred[0] = t0
    for i in range(1, n):
        dt = max(0.0, t_s[i] - t_s[i - 1])
        alpha = np.exp(-dt / tau_th)
        t_eq = t_amb + r_th * p_w[i - 1]
        pred[i] = t_eq + (pred[i - 1] - t_eq) * alpha
    return pred


def _sim_rc_2pole(
    t_s: np.ndarray,
    p_w: np.ndarray,
    t0: float,
    r_fast: float,
    tau_fast: float,
    r_slow: float,
    tau_slow: float,
    t_base: float,
) -> np.ndarray:
    n = len(t_s)
    df = np.zeros(n, dtype=np.float64)
    ds = np.zeros(n, dtype=np.float64)
    init_delta = t0 - t_base
    frac = r_fast / (r_fast + r_slow)
    df[0] = init_delta * frac
    ds[0] = init_delta * (1.0 - frac)
    for i in range(1, n):
        dt = max(0.0, t_s[i] - t_s[i - 1])
        af = np.exp(-dt / tau_fast)
        as_ = np.exp(-dt / tau_slow)
        p = p_w[i - 1]
        df[i] = r_fast * p + (df[i - 1] - r_fast * p) * af
        ds[i] = r_slow * p + (ds[i - 1] - r_slow * p) * as_
    return t_base + df + ds


def run_thermal_rc_and_analytic_tau() -> tuple[dict[str, Any], Path]:
    v1_per_run = pd.read_csv(V1_SUM_DIR / "per_run_metrics.csv")
    cal_summary = json.loads((CAL_DIR / "calibration_summary.json").read_text(encoding="utf-8"))
    binned = pd.read_csv(CAL_DIR / "binned_power_vs_density.csv")

    vs16_rr = v1_per_run[
        (v1_per_run["model_profile"] == "stress")
        & (v1_per_run["workload_profile"] == "vram_stress")
        & (v1_per_run["concurrency"] == 16)
        & (v1_per_run["policy"] == "rr")
    ].sort_values("repetition")

    traces = [_build_true_step_power(str(r["run_id"])) for _, r in vs16_rr.iterrows()]
    train, test = traces[:4], traces[4]
    t_test, p_step_test, p_nvml_test, temp_test = test

    # 1-pole RC driven by true step-level phase power
    def loss_1p(x: np.ndarray) -> float:
        r_th, tau_th, t_amb = x
        return float(np.mean([np.mean((_sim_rc_1pole(t, p, y[0], r_th, tau_th, t_amb) - y) ** 2) for t, p, _, y in train]))

    opt_1p = minimize(loss_1p, [0.15, 1.0, 42.0], bounds=[(0.02, 0.5), (0.15, 30.0), (20.0, 52.0)], method="L-BFGS-B")
    r1, tau1, tamb1 = [float(v) for v in opt_1p.x]
    pred_1p = _sim_rc_1pole(t_test, p_step_test, temp_test[0], r1, tau1, tamb1)
    r2_1p = float(1.0 - np.sum((temp_test - pred_1p) ** 2) / np.sum((temp_test - np.mean(temp_test)) ** 2))
    rmse_1p = float(np.sqrt(np.mean((temp_test - pred_1p) ** 2)))
    mae_1p = float(np.mean(np.abs(temp_test - pred_1p)))

    # 2-pole Foster RC (fast silicon die + slow heatsink/fan) driven by true step-level phase power
    def loss_2p(x: np.ndarray) -> float:
        rf, tf, rs, ts, tb = x
        return float(np.mean([np.mean((_sim_rc_2pole(t, p, y[0], rf, tf, rs, ts, tb) - y) ** 2) for t, p, _, y in train]))

    opt_2p = minimize(
        loss_2p,
        [0.14, 0.7, 0.02, 40.0, 40.0],
        bounds=[(0.01, 0.3), (0.1, 10.0), (0.001, 0.3), (10.0, 300.0), (20.0, 52.0)],
        method="L-BFGS-B",
    )
    rf, tf, rs, ts, tb = [float(v) for v in opt_2p.x]
    pred_2p = _sim_rc_2pole(t_test, p_step_test, temp_test[0], rf, tf, rs, ts, tb)
    r2_2p = float(1.0 - np.sum((temp_test - pred_2p) ** 2) / np.sum((temp_test - np.mean(temp_test)) ** 2))
    rmse_2p = float(np.sqrt(np.mean((temp_test - pred_2p) ** 2)))
    mae_2p = float(np.mean(np.abs(temp_test - pred_2p)))

    # Diagnostic comparison: 1-pole RC driven by lagging NVML board power (proves die reacts faster than NVML!)
    def loss_nvml(x: np.ndarray) -> float:
        r_th, tau_th, t_amb = x
        return float(np.mean([np.mean((_sim_rc_1pole(t, pn, y[0], r_th, tau_th, t_amb) - y) ** 2) for t, _, pn, y in train]))

    opt_nv = minimize(loss_nvml, [0.10, 1.0, 46.0], bounds=[(0.02, 0.5), (0.5, 30.0), (20.0, 50.0)], method="L-BFGS-B")
    pred_nv = _sim_rc_1pole(t_test, p_nvml_test, temp_test[0], *[float(v) for v in opt_nv.x])
    r2_nv = float(1.0 - np.sum((temp_test - pred_nv) ** 2) / np.sum((temp_test - np.mean(temp_test)) ** 2))
    rmse_nv = float(np.sqrt(np.mean((temp_test - pred_nv) ** 2)))

    # Cross-policy check on FIFO rep 4 (exposes fan-hysteresis plateau offset)
    r4_fifo = v1_per_run[
        (v1_per_run["model_profile"] == "stress")
        & (v1_per_run["workload_profile"] == "vram_stress")
        & (v1_per_run["concurrency"] == 16)
        & (v1_per_run["policy"] == "fifo")
        & (v1_per_run["repetition"] == 4)
    ].iloc[0]
    tf_s, pf_step, _, yf = _build_true_step_power(str(r4_fifo["run_id"]))
    pred_fifo = _sim_rc_1pole(tf_s, pf_step, yf[0], r1, tau1, tamb1)
    fifo_mean_bias_c = float(np.mean(yf - pred_fifo))

    # Analytical linear power-density model vs empirical V1 calibration
    analytic_rows: dict[str, dict[str, float]] = {}
    for model, target_w in [("baseline", 130.0), ("stress", 160.0)]:
        m_cal = cal_summary["models"][model]
        sub_b = binned[(binned["model_profile"] == model) & (binned["split"] == "calibration") & (binned["n_obs"] >= 5)]
        p_d = float(sub_b.iloc[0]["mean_power_w"])
        p_p_linear = float(m_cal["linear_intercept_w"] + m_cal["linear_slope_w"])
        p_p_micro = 195.88 if model == "stress" else p_p_linear
        p95_margin = float(np.median(sub_b["p95_power_w"] - sub_b["mean_power_w"]))
        analytic_rows[model] = {
            "target_w": target_w,
            "p_decode_w": p_d,
            "p_prefill_linear_w": p_p_linear,
            "p_prefill_micro_w": p_p_micro,
            "p95_margin_w": p95_margin,
            "tau_analytic_mean": float((target_w - p_d) / (p_p_linear - p_d)),
            "tau_analytic_micro_mean": float((target_w - p_d) / (p_p_micro - p_d)),
            "tau_analytic_p95": float((target_w - p95_margin - p_d) / (p_p_linear - p_d)),
            "tau_frozen_v2": float(m_cal["prefill_density_threshold"]),
        }

    summary = {
        "rc_1pole_step_power": {
            "r_th_c_per_w": r1,
            "c_th_j_per_c": tau1 / r1,
            "tau_th_s": tau1,
            "t_amb_eff_c": tamb1,
            "holdout_r2": r2_1p,
            "holdout_rmse_c": rmse_1p,
            "holdout_mae_c": mae_1p,
            "holdout_peak_meas_c": float(np.max(temp_test)),
            "holdout_peak_pred_c": float(np.max(pred_1p)),
            "cross_policy_fifo_bias_c": fifo_mean_bias_c,
        },
        "rc_2pole_foster_step_power": {
            "r_fast_c_per_w": rf,
            "tau_fast_s": tf,
            "r_slow_c_per_w": rs,
            "tau_slow_s": ts,
            "t_base_c": tb,
            "holdout_r2": r2_2p,
            "holdout_rmse_c": rmse_2p,
            "holdout_mae_c": mae_2p,
            "holdout_peak_meas_c": float(np.max(temp_test)),
            "holdout_peak_pred_c": float(np.max(pred_2p)),
        },
        "rc_1pole_nvml_power_baseline": {
            "holdout_r2": r2_nv,
            "holdout_rmse_c": rmse_nv,
            "holdout_peak_pred_c": float(np.max(pred_nv)),
        },
        "analytical_tau": analytic_rows,
    }
    (OUT_DIR / "tier1_thermal_rc_and_analytic_tau.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Plot 2-panel figure
    apply_workspace_style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.4), constrained_layout=True)

    mask_plot = t_test <= 165.0
    ax1.plot(t_test[mask_plot], temp_test[mask_plot], color=policy_color("rr"), linewidth=2.0, label="Measured RTX 4070 Die Temp (Holdout Rep 4)")
    ax1.plot(
        t_test[mask_plot],
        pred_2p[mask_plot],
        color="#1F2937",
        linestyle="--",
        linewidth=1.6,
        label=f"2-Pole RC (Step Power: $\\tau_{{\\mathrm{{die}}}}={tf:.2f}$ s, $R^2={r2_2p:.2f}$, RMSE={rmse_2p:.2f} $^\\circ$C)",
    )
    ax1.plot(
        t_test[mask_plot],
        pred_nv[mask_plot],
        color="#56B4E9",
        linestyle=":",
        linewidth=1.5,
        label=f"1-Pole RC (Lagging NVML Power: $R^2={r2_nv:.2f}$, RMSE={rmse_nv:.2f} $^\\circ$C)",
    )
    ax1.set_xlabel("Elapsed Run Time (s)")
    ax1.set_ylabel("GPU Die Temperature ($^\\circ$C)")
    ax1.set_title("A. Silicon Die RC Model: Step Power vs. Lagging NVML", fontsize=10.0)
    ax1.set_ylim(50, 79)
    ax1.legend(loc="upper center", fontsize=7.6, frameon=True, framealpha=0.93)

    rho_grid = np.linspace(0.0, 1.0, 100)
    for model, col, label_prefix in [("stress", policy_color("ps_rr"), "Stress (Qwen3-4B)"), ("baseline", policy_color("fifo"), "Baseline (Qwen2.5-3B)")]:
        sub_b = binned[(binned["model_profile"] == model) & (binned["split"] == "calibration") & (binned["n_obs"] >= 5)]
        ax2.plot(sub_b["bin_mid"], sub_b["mean_power_w"], color=col, marker="o", markersize=4.5, linewidth=1.8, label=f"{label_prefix} Empirical Mean")
        ax2.plot(sub_b["bin_mid"], sub_b["p95_power_w"], color=col, linestyle=":", linewidth=1.4, label=f"{label_prefix} Empirical p95")
        ar = analytic_rows[model]
        p_lin = ar["p_decode_w"] + rho_grid * (ar["p_prefill_linear_w"] - ar["p_decode_w"])
        ax2.plot(rho_grid, p_lin, color=col, linestyle="--", linewidth=1.3, alpha=0.8)

    ax2.axhline(160.0, color="#D55E00", linestyle="-.", linewidth=1.1, alpha=0.85)
    ax2.axhline(130.0, color="#0072B2", linestyle="-.", linewidth=1.1, alpha=0.65)
    ax2.axvline(analytic_rows["stress"]["tau_frozen_v2"], color=policy_color("ps_rr"), linestyle="-", linewidth=1.2, alpha=0.6)
    ax2.axvline(analytic_rows["stress"]["tau_analytic_p95"], color="#1F2937", linestyle=":", linewidth=1.3, alpha=0.85)
    ax2.text(0.45, 203, f"Frozen $\\tau$=0.40\nAnalytic p95 $\\tau$={analytic_rows['stress']['tau_analytic_p95']:.2f}", fontsize=7.8, color="#1F2937", va="top")
    ax2.text(0.02, 162.5, "160 W stress target", fontsize=7.6, color="#D55E00")
    ax2.text(0.02, 132.0, "130 W baseline target", fontsize=7.6, color="#0072B2")
    ax2.set_xlabel("Trailing 1 s Prefill Density $\\rho_P$")
    ax2.set_ylabel("GPU Board Power (W)")
    ax2.set_title("B. Closed-Form Linear Model vs. Empirical V1 Calibration", fontsize=10.0)
    ax2.set_xlim(0, 1.0)
    ax2.set_ylim(105, 210)
    ax2.legend(loc="lower right", fontsize=7.5, frameon=True, framealpha=0.92)

    fig_path = OUT_DIR / "fig_tier1_thermal_rc_and_analytic_tau.png"
    fig.savefig(fig_path, bbox_inches="tight", dpi=200)
    plt.close(fig)
    return summary, fig_path


# ---------------------------------------------------------------------------
# 3. Power-Constrained SLO Compliance Across All 405 V2 Runs
# ---------------------------------------------------------------------------

def run_power_slo_compliance() -> tuple[pd.DataFrame, Path]:
    v2 = pd.read_csv(V2_SUM_DIR / "per_run_metrics.csv")
    budgets = [135, 140, 145, 150, 155, 160, 165, 170, 175, 180, 190, 200, 205]

    rows: list[dict[str, Any]] = []
    subsets = [
        ("all_27_configs", v2, 30.0),
        ("stress_15_configs", v2[v2["model_profile"] == "stress"], 30.0),
        ("stress_vram_stress", v2[(v2["model_profile"] == "stress") & (v2["workload_profile"] == "vram_stress")], 30.0),
    ]
    for scope_name, df_sub, ttft_slo in subsets:
        for pol in ["fifo", "rr", "ps_rr"]:
            dp = df_sub[df_sub["policy"] == pol]
            n_tot = len(dp)
            for pb in budgets:
                ok_pow = dp["peak_power_w"] <= pb
                ok_ttft = dp["ttft_p95_s"] <= ttft_slo
                ok_both = ok_pow & ok_ttft
                rows.append({
                    "scope": scope_name,
                    "policy": pol,
                    "power_budget_w": pb,
                    "ttft_slo_s": ttft_slo,
                    "n_runs": n_tot,
                    "pct_power_compliant": 100.0 * float(ok_pow.mean()),
                    "pct_ttft_compliant": 100.0 * float(ok_ttft.mean()),
                    "pct_joint_compliant": 100.0 * float(ok_both.mean()),
                    "compliant_goodput_tok_s": float(dp.loc[ok_both, "gen_throughput_tok_s"].sum() / n_tot),
                })

    df_slo = pd.DataFrame(rows)
    df_slo.to_csv(OUT_DIR / "tier1_power_slo_compliance.csv", index=False)

    apply_workspace_style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.3), sharey=True, constrained_layout=True)

    for ax, scope_name, title in [
        (ax1, "stress_15_configs", "A. All 15 Stress Configs (n=75 runs/policy, TTFT p95 <= 30 s)"),
        (ax2, "stress_vram_stress", "B. Heavy VRAM Stress (C=4,8,16; n=15 runs/policy, TTFT p95 <= 30 s)"),
    ]:
        sub = df_slo[df_slo["scope"] == scope_name]
        for pol in ["fifo", "rr", "ps_rr"]:
            sp = sub[sub["policy"] == pol]
            ax.plot(
                sp["power_budget_w"],
                sp["pct_joint_compliant"],
                color=policy_color(pol),
                marker=policy_marker(pol),
                linewidth=2.1,
                markersize=6.0,
                label=policy_label(pol),
            )
        ax.axvline(160.0, color="#D55E00", linestyle=":", linewidth=1.3, label="160 W Rack Power Cap")
        ax.set_xlabel("Peak GPU Power Budget (W)")
        ax.set_title(title, fontsize=9.8)
        ax.set_xlim(133, 207)
        ax.set_ylim(-4, 106)
        ax.legend(loc="lower right", fontsize=8.3, frameon=True, framealpha=0.92)

    ax1.set_ylabel("Runs Meeting BOTH Power Cap & TTFT SLO (%)")

    fig_path = OUT_DIR / "fig_tier1_power_slo_compliance.png"
    fig.savefig(fig_path, bbox_inches="tight", dpi=200)
    plt.close(fig)
    return df_slo, fig_path


async def record_updated_rc_table(rc_summary: dict[str, Any]) -> str:
    import qualia

    rc_rows = [
        {"fit_name": "rc_1pole_step_power", **rc_summary["rc_1pole_step_power"]},
        {"fit_name": "rc_2pole_foster_step_power", **rc_summary["rc_2pole_foster_step_power"]},
        {"fit_name": "rc_1pole_nvml_power_baseline", **rc_summary["rc_1pole_nvml_power_baseline"]},
    ]
    r = await qualia.table("tier1-thermal-rc-step-power").write(
        rc_rows,
        row_ids=["rc_1pole_step_power", "rc_2pole_foster_step_power", "rc_1pole_nvml_power_baseline"],
    )
    return str(r["table_id"])


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df_tau, df_b, fig1 = run_tau_b_pareto_sweep()
    rc_summary, fig2 = run_thermal_rc_and_analytic_tau()
    df_slo, fig3 = run_power_slo_compliance()

    rc_table_id = asyncio.run(record_updated_rc_table(rc_summary))
    print("UPDATED RC TABLE ID:", rc_table_id)
    print(json.dumps(rc_summary, indent=2))
    print("SAVED FIGURES:", fig1, fig2, fig3)


if __name__ == "__main__":
    main()
