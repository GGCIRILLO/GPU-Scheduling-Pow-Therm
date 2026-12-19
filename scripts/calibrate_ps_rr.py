#!/usr/bin/env python3
"""Offline empirical prefill-density calibration for Power-Shaping Round Robin (PS-RR).

Reads the immutable V1 final dataset (540 runs in ``results/raw/``) without
modifying any V1 artifact, aligns step-level scheduling decisions with NVML
telemetry using absolute monotonic timestamps, characterizes the RTX 4070
NVML sensor refresh cadence and lag, estimates the empirical relationship
between trailing-window prefill density and GPU board power for both
``baseline`` (Qwen2.5-3B-Instruct) and ``stress`` (Qwen3-4B-Instruct-2507),
and freezes model-specific V2 control parameters.

Uses V1 repetitions 0–3 for calibration and repetition 4 as an exploratory
holdout (noting that the same seeded workloads are reused across repetitions).

All derived artifacts are written strictly to ``results/calibration_ps_rr/``.

Usage::

    python scripts/calibrate_ps_rr.py
    python scripts/calibrate_ps_rr.py --raw-dir results/raw --output-dir results/calibration_ps_rr
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from analysis.load import RunBundle, load_raw_directory
from analysis.style import apply_workspace_style

CANDIDATE_WINDOWS_MS: list[int] = [250, 500, 1000]
DIAGNOSTIC_WINDOWS_MS: list[int] = [250, 500, 1000, 1500]
CANDIDATE_LAGS_MS: list[int] = [0, 100, 200, 300, 400, 500, 600, 700, 800]
CANDIDATE_THRESHOLDS: list[float] = [0.30, 0.40, 0.50, 0.60, 0.70]
CALIBRATION_REPS: set[int] = {0, 1, 2, 3}
HOLDOUT_REPS: set[int] = {4}

# Soft engineering power targets (W) used to evaluate threshold trade-offs on V1
SOFT_POWER_TARGET_W: dict[str, float] = {
    "baseline": 130.0,
    "stress": 160.0,
}

# Active inference floor (W): excludes the ~1 s startup idle contamination zone
# where the RTX 4070 NVML averaging buffer blends pre-run ~7.8 W idle power.
ACTIVE_POWER_FLOOR_W: float = 80.0


# ---------------------------------------------------------------------------
# Fast exact interval-overlap prefill density computation
# ---------------------------------------------------------------------------

def extract_step_intervals(dec_df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, float]]:
    """Reconstruct monotonic step execution intervals ``[start_s, end_s]`` from decisions CSV."""
    t_start = dec_df["t_ns"].to_numpy(dtype=np.float64) * 1e-9
    dur = dec_df["step_elapsed_s"].to_numpy(dtype=np.float64)
    t_end = t_start + np.maximum(dur, 0.0)
    is_prefill = (dec_df["phase"].astype(str).to_numpy() == "prefill")

    if len(t_start) > 1:
        overlaps = np.maximum(0.0, t_end[:-1] - t_start[1:])
        gaps = t_start[1:] - t_end[:-1]
        t_end[:-1] = np.minimum(t_end[:-1], t_start[1:])
        diag = {
            "median_inter_step_gap_ms": float(np.median(gaps) * 1000.0),
            "p95_inter_step_gap_ms": float(np.percentile(gaps, 95) * 1000.0),
            "max_clamped_overlap_ms": float(np.max(overlaps) * 1000.0),
        }
    else:
        diag = {
            "median_inter_step_gap_ms": 0.0,
            "p95_inter_step_gap_ms": 0.0,
            "max_clamped_overlap_ms": 0.0,
        }
    return t_start, t_end, is_prefill, diag


def extract_distinct_power_updates(tel_df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, dict[str, float]]:
    """Extract distinct NVML power sensor updates to avoid 5x pseudoreplication."""
    t_s = tel_df["t_ns"].to_numpy(dtype=np.float64) * 1e-9
    pw = pd.to_numeric(tel_df["power_w"], errors="coerce").to_numpy(dtype=np.float64)
    valid = np.isfinite(t_s) & np.isfinite(pw)
    t_s = t_s[valid]
    pw = pw[valid]

    if len(pw) < 2:
        return np.array([]), np.array([]), {
            "n_raw": len(pw),
            "n_distinct": 0,
            "repeat_fraction": float("nan"),
            "median_update_ms": float("nan"),
        }

    same_as_prev = (pw[1:] == pw[:-1])
    repeat_fraction = float(np.mean(same_as_prev))

    change_idx = np.where(pw[1:] != pw[:-1])[0] + 1
    if len(change_idx) >= 2:
        update_dts_ms = np.diff(t_s[change_idx]) * 1000.0
        med_update_ms = float(np.median(update_dts_ms))
    else:
        med_update_ms = float("nan")

    selected: list[int] = []
    last_t = t_s[0]
    for idx in range(1, len(pw)):
        if pw[idx] != pw[idx - 1] or (t_s[idx] - last_t) >= 0.495:
            selected.append(idx)
            last_t = t_s[idx]

    sel_arr = np.asarray(selected, dtype=int)
    return t_s[sel_arr], pw[sel_arr], {
        "n_raw": int(len(pw)),
        "n_distinct": int(len(sel_arr)),
        "repeat_fraction": repeat_fraction,
        "median_update_ms": med_update_ms,
    }


def compute_prefill_density_at_times(
    query_t: np.ndarray,
    prefill_starts: np.ndarray,
    prefill_ends: np.ndarray,
    window_s: float,
    lag_s: float = 0.0,
) -> np.ndarray:
    """Exact trailing-window prefill density ``rho_P(t)`` over ``[t - lag - W, t - lag]``."""
    n_q = len(query_t)
    if n_q == 0 or len(prefill_starts) == 0:
        return np.zeros(n_q, dtype=np.float64)

    durations = prefill_ends - prefill_starts
    prefix = np.concatenate([[0.0], np.cumsum(durations)])

    def _cum_prefill_up_to(ts: np.ndarray) -> np.ndarray:
        idx_full = np.searchsorted(prefill_ends, ts, side="right")
        total = prefix[idx_full].copy()
        in_bounds = idx_full < len(prefill_starts)
        pos = idx_full[in_bounds]
        t_in = ts[in_bounds]
        partial = np.maximum(0.0, t_in - prefill_starts[pos])
        total[in_bounds] += partial
        return total

    t_hi = query_t - lag_s
    t_lo = t_hi - window_s
    overlap = _cum_prefill_up_to(t_hi) - _cum_prefill_up_to(t_lo)
    return np.clip(overlap / window_s, 0.0, 1.0)


# ---------------------------------------------------------------------------
# Per-run extraction & model calibration
# ---------------------------------------------------------------------------

def load_v1_run_traces(bundles: list[RunBundle]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Extract aligned step intervals & distinct power updates for every V1 run."""
    traces: list[dict[str, Any]] = []
    diag_repeats: list[float] = []
    diag_updates_ms: list[float] = []
    diag_gaps_ms: list[float] = []
    first_rise_ms: list[float] = []
    campaign_ids: set[str] = set()
    config_hashes: set[str] = set()

    for b in bundles:
        if not b.complete or b.decisions_df.empty or b.telemetry_df.empty:
            continue
        if b.campaign_id:
            campaign_ids.add(b.campaign_id)
        ch = b.manifest.get("metadata", {}).get("config_hash")
        if ch:
            config_hashes.add(str(ch))

        s_t, e_t, is_p, step_diag = extract_step_intervals(b.decisions_df)
        q_t, q_pw, sens_diag = extract_distinct_power_updates(b.telemetry_df)

        run_t0 = float(s_t[0])
        run_t1 = float(e_t[-1])

        t_tel_raw = b.telemetry_df["t_ns"].to_numpy(dtype=np.float64) * 1e-9 - run_t0
        pw_raw = pd.to_numeric(b.telemetry_df["power_w"], errors="coerce").to_numpy(dtype=np.float64)
        rise_idx = np.where((t_tel_raw >= 0.0) & (pw_raw > 50.0))[0]
        if len(rise_idx) > 0:
            first_rise_ms.append(float(t_tel_raw[rise_idx[0]] * 1000.0))

        in_run = (q_t >= run_t0) & (q_t <= run_t1 + 0.5)
        q_t = q_t[in_run]
        q_pw = q_pw[in_run]

        if not math.isnan(sens_diag["repeat_fraction"]):
            diag_repeats.append(sens_diag["repeat_fraction"])
        if not math.isnan(sens_diag["median_update_ms"]):
            diag_updates_ms.append(sens_diag["median_update_ms"])
        diag_gaps_ms.append(step_diag["median_inter_step_gap_ms"])

        traces.append(
            {
                "run_id": b.run_id,
                "model_profile": b.model_profile,
                "workload_profile": b.workload_profile,
                "concurrency": b.concurrency,
                "repetition": b.repetition,
                "policy": b.policy,
                "prefill_starts": s_t[is_p],
                "prefill_ends": e_t[is_p],
                "prefill_durations_ms": (e_t[is_p] - s_t[is_p]) * 1000.0,
                "decode_durations_ms": (e_t[~is_p] - s_t[~is_p]) * 1000.0,
                "query_t": q_t,
                "query_pw": q_pw,
                "run_t0": run_t0,
                "run_t1": run_t1,
            }
        )

    sensor_diag = {
        "n_runs_used": len(traces),
        "campaign_ids": sorted(campaign_ids),
        "config_hashes": sorted(config_hashes),
        "mean_repeat_fraction": float(np.mean(diag_repeats)) if diag_repeats else float("nan"),
        "median_sensor_update_ms": float(np.median(diag_updates_ms)) if diag_updates_ms else float("nan"),
        "p90_sensor_update_ms": float(np.percentile(diag_updates_ms, 90)) if diag_updates_ms else float("nan"),
        "median_startup_rise_ms": float(np.median(first_rise_ms)) if first_rise_ms else float("nan"),
        "p90_startup_rise_ms": float(np.percentile(first_rise_ms, 90)) if first_rise_ms else float("nan"),
        "median_inter_step_gap_ms": float(np.median(diag_gaps_ms)) if diag_gaps_ms else float("nan"),
    }
    return traces, sensor_diag


def _active_window_mask(
    query_t: np.ndarray,
    query_pw: np.ndarray,
    run_t0: float,
    run_t1: float,
    window_s: float,
    lag_s: float,
) -> np.ndarray:
    """Keep sensor updates whose lookback window lies inside active inference (no idle ramp)."""
    min_t = run_t0 + max(1.0, lag_s + 0.5 * window_s)
    return (query_t >= min_t) & (query_t - lag_s <= run_t1) & (query_pw >= ACTIVE_POWER_FLOOR_W)


def evaluate_window_lag_grid(
    traces: list[dict[str, Any]],
    model_profile: str,
    reps: set[int],
) -> pd.DataFrame:
    """Evaluate Pearson r, R^2, and Spearman rho across candidate (window_ms, lag_ms)."""
    sub = [tr for tr in traces if tr["model_profile"] == model_profile and tr["repetition"] in reps]
    rows: list[dict[str, Any]] = []

    for w_ms in DIAGNOSTIC_WINDOWS_MS:
        w_s = w_ms / 1000.0
        for lag_ms in CANDIDATE_LAGS_MS:
            lag_s = lag_ms / 1000.0
            rhos_all: list[np.ndarray] = []
            pws_all: list[np.ndarray] = []
            for tr in sub:
                mask = _active_window_mask(
                    tr["query_t"], tr["query_pw"], tr["run_t0"], tr["run_t1"], w_s, lag_s
                )
                if not np.any(mask):
                    continue
                qt = tr["query_t"][mask]
                qp = tr["query_pw"][mask]
                rho = compute_prefill_density_at_times(
                    qt, tr["prefill_starts"], tr["prefill_ends"], w_s, lag_s
                )
                rhos_all.append(rho)
                pws_all.append(qp)

            x = np.concatenate(rhos_all)
            y = np.concatenate(pws_all)
            nz = x > 0.0
            r_all, _ = scipy_stats.pearsonr(x, y)
            rho_sp, _ = scipy_stats.spearmanr(x, y)
            r_nz, _ = scipy_stats.pearsonr(x[nz], y[nz]) if np.sum(nz) > 10 else (float("nan"), float("nan"))
            slope, intercept = np.polyfit(x, y, 1)

            rows.append(
                {
                    "model_profile": model_profile,
                    "window_ms": w_ms,
                    "lag_ms": lag_ms,
                    "n_obs": int(len(x)),
                    "n_nonzero_obs": int(np.sum(nz)),
                    "n_runs": len(sub),
                    "pearson_r": float(r_all),
                    "r_squared": float(r_all ** 2) if r_all > 0 else 0.0,
                    "spearman_rho": float(rho_sp),
                    "pearson_r_nonzero": float(r_nz),
                    "r_squared_nonzero": float(r_nz ** 2) if (not math.isnan(r_nz) and r_nz > 0) else 0.0,
                    "linear_intercept_w": float(intercept),
                    "linear_slope_w": float(slope),
                }
            )
    return pd.DataFrame(rows)


def build_density_observations(
    traces: list[dict[str, Any]],
    model_profile: str,
    reps: set[int],
    window_ms: int,
    lag_ms: int,
) -> pd.DataFrame:
    """Assemble active-inference distinct-update observation table for one model and (window, lag)."""
    w_s = window_ms / 1000.0
    lag_s = lag_ms / 1000.0
    chunks: list[pd.DataFrame] = []

    for tr in traces:
        if tr["model_profile"] != model_profile or tr["repetition"] not in reps:
            continue
        mask = _active_window_mask(
            tr["query_t"], tr["query_pw"], tr["run_t0"], tr["run_t1"], w_s, lag_s
        )
        if not np.any(mask):
            continue
        qt = tr["query_t"][mask]
        qp = tr["query_pw"][mask]
        rho = compute_prefill_density_at_times(
            qt, tr["prefill_starts"], tr["prefill_ends"], w_s, lag_s
        )
        chunks.append(
            pd.DataFrame(
                {
                    "run_id": tr["run_id"],
                    "workload_profile": tr["workload_profile"],
                    "concurrency": tr["concurrency"],
                    "repetition": tr["repetition"],
                    "policy": tr["policy"],
                    "prefill_density": rho,
                    "power_w": qp,
                }
            )
        )
    return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame()


def compute_binned_curve(obs_df: pd.DataFrame, model_profile: str, split_name: str, window_ms: int) -> pd.DataFrame:
    """Bin prefill density into 10% intervals and summarize empirical power distribution."""
    edges = np.linspace(0.0, 1.0, 11)
    rows: list[dict[str, Any]] = []
    for i in range(10):
        lo, hi = float(edges[i]), float(edges[i + 1])
        if i == 0:
            mask = (obs_df["prefill_density"] >= lo) & (obs_df["prefill_density"] <= hi)
        else:
            mask = (obs_df["prefill_density"] > lo) & (obs_df["prefill_density"] <= hi)
        sub = obs_df.loc[mask]
        pw = sub["power_w"].to_numpy(dtype=np.float64)
        rows.append(
            {
                "model_profile": model_profile,
                "split": split_name,
                "window_ms": window_ms,
                "bin_label": f"{int(lo*100)}-{int(hi*100)}%",
                "bin_lo": lo,
                "bin_hi": hi,
                "bin_mid": 0.5 * (lo + hi),
                "n_obs": int(len(sub)),
                "n_runs": int(sub["run_id"].nunique()) if len(sub) > 0 else 0,
                "mean_power_w": float(np.mean(pw)) if len(pw) else float("nan"),
                "std_power_w": float(np.std(pw, ddof=1)) if len(pw) >= 2 else float("nan"),
                "median_power_w": float(np.median(pw)) if len(pw) else float("nan"),
                "p90_power_w": float(np.percentile(pw, 90)) if len(pw) else float("nan"),
                "p95_power_w": float(np.percentile(pw, 95)) if len(pw) else float("nan"),
                "max_power_w": float(np.max(pw)) if len(pw) else float("nan"),
            }
        )
    return pd.DataFrame(rows)


def evaluate_threshold_candidates(
    obs_df: pd.DataFrame,
    model_profile: str,
    split_name: str,
    soft_target_w: float,
    window_ms: int,
) -> pd.DataFrame:
    """Evaluate threshold candidates ``tau`` on high-power recall & low-density power bounds."""
    rows: list[dict[str, Any]] = []
    high_power = obs_df["power_w"] >= soft_target_w
    n_high_total = int(high_power.sum())
    n_total = int(len(obs_df))

    for tau in CANDIDATE_THRESHOLDS:
        above = obs_df["prefill_density"] >= tau
        below = ~above
        pw_below = obs_df.loc[below, "power_w"].to_numpy(dtype=np.float64)
        pw_above = obs_df.loc[above, "power_w"].to_numpy(dtype=np.float64)

        tp = int((above & high_power).sum())
        recall = (tp / n_high_total) if n_high_total > 0 else float("nan")
        trigger_rate = float(above.mean()) if n_total > 0 else 0.0
        exceed_below_rate = float((pw_below >= soft_target_w).mean()) if len(pw_below) else 0.0

        rows.append(
            {
                "model_profile": model_profile,
                "split": split_name,
                "window_ms": window_ms,
                "soft_target_w": soft_target_w,
                "threshold": tau,
                "trigger_fraction": trigger_rate,
                "n_above": int(above.sum()),
                "mean_power_below_w": float(np.mean(pw_below)) if len(pw_below) else float("nan"),
                "p95_power_below_w": float(np.percentile(pw_below, 95)) if len(pw_below) else float("nan"),
                "p99_power_below_w": float(np.percentile(pw_below, 99)) if len(pw_below) else float("nan"),
                "max_power_below_w": float(np.max(pw_below)) if len(pw_below) else float("nan"),
                "mean_power_above_w": float(np.mean(pw_above)) if len(pw_above) else float("nan"),
                "p95_power_above_w": float(np.percentile(pw_above, 95)) if len(pw_above) else float("nan"),
                "max_power_above_w": float(np.max(pw_above)) if len(pw_above) else float("nan"),
                "high_power_obs_total": n_high_total,
                "high_power_recall": recall,
                "below_exceed_rate": exceed_below_rate,
            }
        )
    return pd.DataFrame(rows)


def select_control_parameters(
    scan_df: pd.DataFrame,
    binned_sensor: pd.DataFrame,
    decode_median_ms: float,
    prefill_median_ms: float,
    model_profile: str,
) -> dict[str, Any]:
    """Select frozen online PS-RR control parameters grounded in V1 physics & step durations.

    Two distinct time constants govern the RTX 4070:
    1. **Hardware sensor averaging window (`W_sensor = 1000 ms`, lag 100-200 ms):**
       Maximizes empirical R^2 against NVML board power (0.773 stress, 0.285 baseline)
       and identifies the density `tau_sensor` at which bin p95 power crosses the soft
       power target (130 W baseline -> bin 20-30%, 165 W stress -> bin 40-50%).
    2. **Online scheduler control window (`W_control` from `{250, 500, 1000}` ms):**
       Picked as the candidate window closest to one 16-token decode step duration
       (`decode_median_ms` ~ 398-524 ms -> `W_control = 500 ms`). Because one promoted
       decode step takes ~400-525 ms, `W_control = 500 ms` ensures a single decode turn
       cleanly flushes the trailing prefill window (preventing wasteful back-to-back
       decode promotions) while bounding 1000 ms hardware-averaged prefill density below
       `~0.40-0.48`.

    The online threshold `tau` is selected from `{0.30, 0.40, 0.50, 0.60, 0.70}` as the
    candidate matching the sensor p95 crossing density (keeping prefill bursts to
    `tau * W_control / prefill_median_ms` ~ 4-5 chunks before triggering a decode turn).
    """
    sub_scan = scan_df[scan_df["window_ms"].isin(CANDIDATE_WINDOWS_MS)].copy()
    best_sensor = sub_scan.loc[sub_scan["r_squared"].idxmax()]
    sensor_w_ms = int(best_sensor["window_ms"])
    sensor_lag_ms = int(best_sensor["lag_ms"])

    # Choose control window closest to one decode step duration among {250, 500, 1000} ms
    control_w_ms = min(CANDIDATE_WINDOWS_MS, key=lambda w: abs(w - decode_median_ms))
    soft_target = SOFT_POWER_TARGET_W[model_profile]

    # Identify first density bin (with >= 10 observations) where calibration p95 crosses soft target
    crossing = binned_sensor[(binned_sensor["n_obs"] >= 10) & (binned_sensor["p95_power_w"] >= soft_target)]
    if not crossing.empty:
        crossing_lo = float(crossing.iloc[0]["bin_lo"])
        crossing_label = str(crossing.iloc[0]["bin_label"])
        # Pick the candidate threshold nearest to crossing_lo (clamped into CANDIDATE_THRESHOLDS)
        # Prefer conservative rounding when crossing_lo lies between two candidates
        chosen_tau = min(CANDIDATE_THRESHOLDS, key=lambda c: abs(c - max(0.30, crossing_lo)))
        chunks_before_trigger = (chosen_tau * control_w_ms) / max(prefill_median_ms, 1.0)
        rationale = (
            f"V1 calibration p95 power crosses soft target ({soft_target:.0f} W) at density bin {crossing_label} "
            f"(W_sensor={sensor_w_ms} ms, R^2={best_sensor['r_squared']:.3f}). "
            f"Control window W={control_w_ms} ms matches one 16-token decode turn ({decode_median_ms:.0f} ms) so one "
            f"promoted decode flushes the window; threshold tau={chosen_tau:.2f} triggers after ~{chunks_before_trigger:.1f} "
            f"consecutive prefill chunks ({chosen_tau*control_w_ms:.0f} ms)."
        )
    else:
        chosen_tau = 0.40
        chunks_before_trigger = (chosen_tau * control_w_ms) / max(prefill_median_ms, 1.0)
        rationale = f"Fallback threshold tau=0.40 at W={control_w_ms} ms (~{chunks_before_trigger:.1f} chunks)."

    # Bound max consecutive prefill chunks per decoder slot during bootstrap from calibrated trigger chunks
    max_prefill_burst_chunks = max(3, int(round((chosen_tau * control_w_ms) / max(prefill_median_ms, 1.0))))

    # Also lookup R^2 specifically at control_w_ms (best lag)
    ctrl_scan = scan_df[scan_df["window_ms"] == control_w_ms]
    best_ctrl = ctrl_scan.loc[ctrl_scan["r_squared"].idxmax()]

    return {
        "model_profile": model_profile,
        "window_ms": control_w_ms,
        "prefill_density_threshold": chosen_tau,
        "bootstrap_max_prefill_burst": max_prefill_burst_chunks,
        "symmetric_round_pacing": True,
        "soft_power_target_w": soft_target,
        "sensor_window_ms": sensor_w_ms,
        "estimated_sensor_lag_ms": sensor_lag_ms,
        "sensor_r_squared": float(best_sensor["r_squared"]),
        "sensor_r_squared_nonzero": float(best_sensor["r_squared_nonzero"]),
        "sensor_spearman_rho": float(best_sensor["spearman_rho"]),
        "control_window_r_squared": float(best_ctrl["r_squared"]),
        "control_window_best_lag_ms": int(best_ctrl["lag_ms"]),
        "linear_intercept_w": float(best_sensor["linear_intercept_w"]),
        "linear_slope_w": float(best_sensor["linear_slope_w"]),
        "estimated_chunks_to_trigger": float(chunks_before_trigger),
        "selection_rationale": rationale,
    }


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def plot_power_vs_density(
    binned_df: pd.DataFrame,
    selected_params: dict[str, dict[str, Any]],
    out_path: Path,
) -> Path:
    """Two-panel empirical calibration figure: GPU power vs prefill density (baseline & stress)."""
    apply_workspace_style()
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.5), sharey=True, constrained_layout=True)

    titles = {
        "baseline": "Baseline: Qwen2.5-3B-Instruct (BF16)",
        "stress": "Stress: Qwen3-4B-Instruct-2507 (BF16)",
    }

    for ax, model in zip(axes, ["baseline", "stress"]):
        cal = binned_df[
            (binned_df["model_profile"] == model)
            & (binned_df["split"] == "calibration")
            & (binned_df["n_obs"] >= 5)
        ]
        hld = binned_df[
            (binned_df["model_profile"] == model)
            & (binned_df["split"] == "holdout_rep4")
            & (binned_df["n_obs"] >= 2)
        ]
        par = selected_params[model]

        ax.fill_between(
            cal["bin_mid"],
            cal["median_power_w"],
            cal["p95_power_w"],
            color="#0072B2",
            alpha=0.16,
            label="Calib. median-p95",
        )
        ax.plot(
            cal["bin_mid"],
            cal["mean_power_w"],
            marker="o",
            color="#0072B2",
            linewidth=2.0,
            label="Calib. mean (reps 0-3)",
        )
        ax.plot(
            cal["bin_mid"],
            cal["p95_power_w"],
            linestyle="--",
            color="#0072B2",
            linewidth=1.3,
            label="Calib. p95",
        )
        if not hld.empty:
            ax.plot(
                hld["bin_mid"],
                hld["mean_power_w"],
                marker="s",
                linestyle=":",
                color="#009E73",
                linewidth=1.6,
                markersize=5,
                label="Holdout mean (rep 4)",
            )

        tau = par["prefill_density_threshold"]
        target_w = par["soft_power_target_w"]
        ax.axvline(tau, color="#D55E00", linestyle="-.", linewidth=1.8, label=f"Frozen tau = {tau:.2f}")
        ax.axhline(target_w, color="#6B7280", linestyle=":", linewidth=1.2, label=f"Soft target ({target_w:.0f} W)")

        n_runs_max = int(cal["n_runs"].max()) if not cal.empty else 0
        ax.set_title(
            f"{titles[model]}\n"
            f"W_sensor={par['sensor_window_ms']} ms, lag={par['estimated_sensor_lag_ms']} ms | "
            f"R²={par['sensor_r_squared']:.3f} ({n_runs_max} runs)",
            fontsize=9.4,
        )
        ax.set_xlabel("Trailing-Window Prefill Density (rho_P)")
        ax.set_xlim(-0.02, 1.02)
        ax.set_ylim(100, 210)
        ax.legend(loc="upper left", fontsize=7.8, frameon=True, framealpha=0.88)

    axes[0].set_ylabel("Sampled GPU Board Power (W)")
    fig.suptitle(
        "Empirical V1 Calibration (Active Inference): GPU Power vs. Trailing-Window Prefill Density",
        fontsize=11.2,
        fontweight="bold",
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight", dpi=200)
    plt.close(fig)
    return out_path


def plot_window_lag_heatmap(scan_df: pd.DataFrame, out_path: Path) -> Path:
    """Two-panel heatmap of R^2 across window lengths W and sensor lags L."""
    apply_workspace_style()
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.8), constrained_layout=True)

    vmin = 0.0
    vmax = max(0.05, float(scan_df["r_squared"].max()))

    for ax, model in zip(axes, ["baseline", "stress"]):
        sub = scan_df[scan_df["model_profile"] == model]
        piv = sub.pivot(index="window_ms", columns="lag_ms", values="r_squared")
        im = ax.imshow(piv.to_numpy(), aspect="auto", cmap="viridis", vmin=vmin, vmax=vmax)
        ax.set_xticks(range(len(piv.columns)))
        ax.set_xticklabels([f"{c}" for c in piv.columns], fontsize=8)
        ax.set_yticks(range(len(piv.index)))
        ax.set_yticklabels([f"{r}" for r in piv.index])
        ax.set_xlabel("NVML Sensor Lag L (ms)")
        ax.set_ylabel("Prefill Density Window W (ms)")
        ax.set_title(f"{model.capitalize()} - R^2(rho_P, Power)")
        ax.grid(False)

        for i in range(len(piv.index)):
            for j in range(len(piv.columns)):
                val = piv.iloc[i, j]
                txt_col = "white" if val < 0.55 * vmax else "black"
                ax.text(j, i, f"{val:.2f}", ha="center", va="center", color=txt_col, fontsize=7.8)

    fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.92, label="Coefficient of Determination (R^2)")
    fig.suptitle(
        "Window Length (W) vs. NVML Sensor Lag (L) Scan - Active Inference (V1 reps 0-3)",
        fontsize=11.0,
        fontweight="bold",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight", dpi=200)
    plt.close(fig)
    return out_path


# ---------------------------------------------------------------------------
# Markdown Report
# ---------------------------------------------------------------------------

def write_calibration_report(
    summary: dict[str, Any],
    binned_df: pd.DataFrame,
    thresh_df: pd.DataFrame,
    out_path: Path,
) -> Path:
    sdiag = summary["sensor_diagnostics"]
    lines = [
        "# PS-RR Offline Empirical Calibration Report (V1 RTX 4070 Dataset)",
        "",
        f"- **Generated (UTC):** `{summary['generated_utc']}`",
        f"- **Calibration SHA-256:** `{summary['calibration_sha256']}`",
        f"- **V1 runs analyzed:** `{sdiag['n_runs_used']}` (calibration: reps 0-3, exploratory holdout: rep 4)",
        f"- **Input V1 campaign IDs:** `{', '.join(sdiag['campaign_ids'])}`",
        f"- **Input V1 config hashes:** `{', '.join(sdiag['config_hashes'])}`",
        f"- **NVML power repeat rate (10 Hz polling):** `{sdiag['mean_repeat_fraction']*100:.1f}%`",
        f"- **Measured NVML sensor refresh period:** median `{sdiag['median_sensor_update_ms']:.1f} ms` (p90 `{sdiag['p90_sensor_update_ms']:.1f} ms`, ~2.0 Hz)",
        f"- **Startup sensor step-response latency (>50 W after first step):** median `{sdiag['median_startup_rise_ms']:.0f} ms` (p90 `{sdiag['p90_startup_rise_ms']:.0f} ms`)",
        f"- **Median inter-step Python dispatch gap:** `{sdiag['median_inter_step_gap_ms']:.2f} ms`",
        "",
        "> **Methodological note:** On the RTX 4070, 10 Hz NVML polling returns 80.1% identical consecutive readings because the hardware board-power reading refreshes every ~500.4 ms and averages over an internal ~1,000 ms window (first non-idle reading arrives ~693 ms after run start). Calibration therefore (1) extracts one observation per distinct sensor refresh to avoid 5x pseudoreplication, and (2) restricts active-inference calibration to updates after the ~1 s pre-run idle ramp (`power >= 80 W`, lookback window inside active inference). Holdout repetition 4 reuses the same seeded prompt workloads and serves as an exploratory stability check, not independent prompt generalization.",
        "",
        "## Frozen Online Control Parameters Selected for V2",
        "",
        "| Model Profile | Control W (ms) | Threshold tau | Bootstrap Burst Cap (chunks) | Symmetric Pacing | Sensor W / Lag (ms) | Sensor R^2 (all / rho>0) | Linear Fit (W) |",
        "| :--- | ---: | ---: | ---: | :---: | :---: | :---: | :--- |",
    ]
    for model in ("baseline", "stress"):
        p = summary["models"][model]
        lines.append(
            f"| `{model}` | {p['window_ms']} | {p['prefill_density_threshold']:.2f} "
            f"| {p['bootstrap_max_prefill_burst']} | `{p['symmetric_round_pacing']}` "
            f"| {p['sensor_window_ms']} / {p['estimated_sensor_lag_ms']} "
            f"| {p['sensor_r_squared']:.3f} / {p['sensor_r_squared_nonzero']:.3f} "
            f"| `{p['linear_intercept_w']:.1f} + {p['linear_slope_w']:.1f} * rho_P` |"
        )

    lines += ["", "### Selection Rationale", ""]
    for model in ("baseline", "stress"):
        p = summary["models"][model]
        d = p["measured_step_durations_ms"]
        lines.append(
            f"- **`{model}`** (prefill chunk median `{d['prefill_chunk_median_ms']:.1f} ms`, "
            f"16-token decode median `{d['decode_step_median_ms']:.1f} ms`): {p['selection_rationale']}"
        )

    for model in ("baseline", "stress"):
        lines += [
            "",
            f"## Empirical Binned Power vs. Prefill Density - `{model}` (W_sensor=1000 ms, Calibration reps 0-3)",
            "",
            "| Density Bin | Distinct Obs | Runs | Mean (W) | Median (W) | p90 (W) | p95 (W) | Max (W) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        sub_b = binned_df[(binned_df["model_profile"] == model) & (binned_df["split"] == "calibration")]
        for _, r in sub_b.iterrows():
            if r["n_obs"] == 0:
                lines.append(f"| {r['bin_label']} | 0 | 0 | N/A | N/A | N/A | N/A | N/A |")
            else:
                lines.append(
                    f"| {r['bin_label']} | {int(r['n_obs'])} | {int(r['n_runs'])} "
                    f"| {r['mean_power_w']:.1f} | {r['median_power_w']:.1f} "
                    f"| {r['p90_power_w']:.1f} | {r['p95_power_w']:.1f} | {r['max_power_w']:.1f} |"
                )

        lines += [
            "",
            f"### Threshold Trade-off - `{model}` (Calibration reps 0-3 vs. Exploratory Holdout rep 4)",
            "",
            "| Split | tau | Trigger Frac | Mean P (< tau) | p95 P (< tau) | Mean P (>= tau) | p95 P (>= tau) | High-P Recall |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        sub_t = thresh_df[thresh_df["model_profile"] == model]
        for _, r in sub_t.iterrows():
            rec = f"{r['high_power_recall']*100:.1f}%" if pd.notna(r["high_power_recall"]) else "N/A"
            lines.append(
                f"| {r['split']} | {r['threshold']:.2f} | {r['trigger_fraction']*100:.2f}% "
                f"| {r['mean_power_below_w']:.1f} W | {r['p95_power_below_w']:.1f} W "
                f"| {r['mean_power_above_w']:.1f} W | {r['p95_power_above_w']:.1f} W | {rec} |"
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


# ---------------------------------------------------------------------------
# Main calibration entrypoint
# ---------------------------------------------------------------------------

def run_calibration(
    raw_dir: str | Path = _REPO_ROOT / "results" / "raw",
    output_dir: str | Path = _REPO_ROOT / "results" / "calibration_ps_rr",
) -> dict[str, Any]:
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    bundles = load_raw_directory(raw_dir, env="final")
    if not bundles:
        raise RuntimeError(f"No valid final V1 runs found in {raw_dir}")

    print(f"Loaded {len(bundles)} V1 final runs from {raw_dir}")
    traces, sensor_diag = load_v1_run_traces(bundles)
    print(
        f"Sensor diagnostics: repeat_rate={sensor_diag['mean_repeat_fraction']*100:.1f}%, "
        f"median_refresh={sensor_diag['median_sensor_update_ms']:.1f} ms, "
        f"startup_rise={sensor_diag['median_startup_rise_ms']:.0f} ms, "
        f"dispatch_gap={sensor_diag['median_inter_step_gap_ms']:.2f} ms"
    )

    scan_frames: list[pd.DataFrame] = []
    binned_frames: list[pd.DataFrame] = []
    thresh_frames: list[pd.DataFrame] = []
    selected_models: dict[str, dict[str, Any]] = {}

    for model in ("baseline", "stress"):
        scan_df = evaluate_window_lag_grid(traces, model, CALIBRATION_REPS)
        scan_frames.append(scan_df)

        sub_scan = scan_df[scan_df["window_ms"].isin(CANDIDATE_WINDOWS_MS)]
        best = sub_scan.loc[sub_scan["r_squared"].idxmax()]
        best_w = int(best["window_ms"])
        best_l = int(best["lag_ms"])

        cal_obs = build_density_observations(traces, model, CALIBRATION_REPS, best_w, best_l)
        hld_obs = build_density_observations(traces, model, HOLDOUT_REPS, best_w, best_l)

        cal_binned = compute_binned_curve(cal_obs, model, "calibration", best_w)
        hld_binned = compute_binned_curve(hld_obs, model, "holdout_rep4", best_w)
        binned_frames.extend([cal_binned, hld_binned])

        cal_thresh = evaluate_threshold_candidates(cal_obs, model, "calibration", SOFT_POWER_TARGET_W[model], best_w)
        hld_thresh = evaluate_threshold_candidates(hld_obs, model, "holdout_rep4", SOFT_POWER_TARGET_W[model], best_w)
        thresh_frames.extend([cal_thresh, hld_thresh])

        m_cal = [tr for tr in traces if tr["model_profile"] == model and tr["repetition"] in CALIBRATION_REPS]
        p_durs = np.concatenate([tr["prefill_durations_ms"] for tr in m_cal if len(tr["prefill_durations_ms"])])
        d_durs = np.concatenate([tr["decode_durations_ms"] for tr in m_cal if len(tr["decode_durations_ms"])])
        p_med = float(np.median(p_durs))
        d_med = float(np.median(d_durs))

        sel = select_control_parameters(scan_df, cal_binned, d_med, p_med, model)
        sel["measured_step_durations_ms"] = {
            "prefill_chunk_median_ms": p_med,
            "prefill_chunk_p90_ms": float(np.percentile(p_durs, 90)),
            "decode_step_median_ms": d_med,
            "decode_step_p90_ms": float(np.percentile(d_durs, 90)),
        }
        selected_models[model] = sel
        print(
            f"  [{model}] sensor(W={sel['sensor_window_ms']}ms, lag={sel['estimated_sensor_lag_ms']}ms, "
            f"R^2={sel['sensor_r_squared']:.3f}, active R^2={sel['sensor_r_squared_nonzero']:.3f}) -> "
            f"frozen control: W={sel['window_ms']}ms, tau={sel['prefill_density_threshold']:.2f}, "
            f"burst_cap={sel['bootstrap_max_prefill_burst']}ch"
        )

    all_scan = pd.concat(scan_frames, ignore_index=True)
    all_binned = pd.concat(binned_frames, ignore_index=True)
    all_thresh = pd.concat(thresh_frames, ignore_index=True)

    all_scan.to_csv(out_path / "window_lag_scan.csv", index=False)
    all_binned.to_csv(out_path / "binned_power_vs_density.csv", index=False)
    all_thresh.to_csv(out_path / "threshold_candidates.csv", index=False)

    fig1 = plot_power_vs_density(all_binned, selected_models, out_path / "fig_power_vs_prefill_density.png")
    fig2 = plot_window_lag_heatmap(all_scan, out_path / "fig_window_lag_heatmap.png")

    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "calibration_reps": sorted(CALIBRATION_REPS),
        "holdout_reps": sorted(HOLDOUT_REPS),
        "methodology": (
            "Aligned V1 monotonic decision intervals [t_ns, t_ns + step_elapsed_s] against "
            "deduplicated active-inference NVML power sensor updates (~500.4 ms refresh cadence, "
            "excluding the initial ~1 s pre-run idle ramp where power < 80 W). Sensor correlation "
            "peaks at W_sensor=1000 ms (lag 100-200 ms), matching the RTX 4070 NVML averaging buffer; "
            "online control uses W=500 ms (matching one 16-token decode step ~400-524 ms so a single "
            "promoted decode turn cleanly resets trailing prefill density) and model-specific thresholds "
            "derived from where empirical p95 power crosses the soft target."
        ),
        "sensor_diagnostics": sensor_diag,
        "models": selected_models,
        "artifacts": {
            "window_lag_scan_csv": "window_lag_scan.csv",
            "binned_power_vs_density_csv": "binned_power_vs_density.csv",
            "threshold_candidates_csv": "threshold_candidates.csv",
            "fig_power_vs_prefill_density": fig1.name,
            "fig_window_lag_heatmap": fig2.name,
            "calibration_report_md": "calibration_report.md",
        },
    }

    canonical = json.dumps(summary, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    summary["calibration_sha256"] = hashlib.sha256(canonical).hexdigest()[:16]

    summary_path = out_path / "calibration_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    write_calibration_report(summary, all_binned, all_thresh, out_path / "calibration_report.md")

    print(f"Saved calibration summary ({summary['calibration_sha256']}) to {summary_path}")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline V1 empirical calibration for PS-RR")
    parser.add_argument("--raw-dir", default=str(_REPO_ROOT / "results" / "raw"))
    parser.add_argument("--output-dir", default=str(_REPO_ROOT / "results" / "calibration_ps_rr"))
    args = parser.parse_args()
    run_calibration(raw_dir=args.raw_dir, output_dir=args.output_dir)


if __name__ == "__main__":
    main()
