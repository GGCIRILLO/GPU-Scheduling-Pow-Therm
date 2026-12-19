"""Metric computation for RQ1–RQ4 across loaded experiment runs (M6 / T6.2).

Computes per-run scalar metrics directly from raw telemetry traces, per-request
latency logs, and run manifests:

- **RQ1 (Energy):** total energy (trapezoid J, NVML counter J, discrepancy %),
  energy per generated token (J/tok), energy per total token (J/tok), optional CPU RAPL J.
- **RQ2 (Power & Thermal):** mean, peak, std, variance of power (W); start,
  peak, final temperature (°C) and temperature rise (°C).
- **RQ3 (Throttling & Clocks):** total throttle duration (s), throttle fraction,
  per-reason durations (SW power cap, SW/HW thermal, HW slowdown), SM clock mean/min/max/drop.
- **RQ4 (Latency, Throughput & Fairness):** makespan, generated & total throughput (tok/s),
  TTFT (mean, p50, p95, p99), request latency (mean, p50, p95, p99), TPOT,
  normalized turnaround (mean, p95), Jain's fairness index (weight-normalized
  throughput and slowdown-based), preemptions, peak VRAM & KV cache (MiB).
"""
from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
import pandas as pd

from analysis.load import RunBundle
from telemetry.energy import energy_summary
from telemetry.throttle import compute_throttle_stats


def jain_fairness_index(values: Sequence[float]) -> float:
    """Compute Jain's fairness index: ``(sum(x))^2 / (n * sum(x^2))`` in ``[1/n, 1]``.

    Returns ``NaN`` when no positive finite values are provided.
    """
    arr = np.asarray([v for v in values if v is not None and math.isfinite(float(v))], dtype=float)
    if arr.size == 0:
        return float("nan")
    denom = float(arr.size) * float(np.sum(arr ** 2))
    if denom <= 0.0:
        return float("nan")
    return float((np.sum(arr) ** 2) / denom)


def _safe_quantile(series: pd.Series, q: float) -> float:
    vals = pd.to_numeric(series, errors="coerce").dropna()
    if vals.empty:
        return float("nan")
    return float(np.percentile(vals.to_numpy(dtype=float), q * 100.0))


def _safe_mean(series: pd.Series) -> float:
    vals = pd.to_numeric(series, errors="coerce").dropna()
    return float(vals.mean()) if not vals.empty else float("nan")


def compute_run_metrics(bundle: RunBundle) -> dict[str, Any]:
    """Compute the full RQ1–RQ4 metric dictionary for one :class:`RunBundle`."""
    man = bundle.manifest
    disp = man.get("dispatch_summary", {})
    req_df = bundle.requests_df
    tel_df = bundle.telemetry_df

    # Recompute telemetry energy & throttle stats directly from raw telemetry CSV
    samples = bundle.telemetry_samples()
    if samples:
        e_sum = energy_summary(samples)
        t_stats = compute_throttle_stats(samples)
        per_reason = t_stats.per_reason_s
        any_throttle_s = t_stats.any_throttle_s
        throttle_fraction = t_stats.throttle_fraction
    else:
        # The harness serializes unavailable readings as JSON null. Drop only
        # those keys so the NaN fallbacks below apply without losing real zeros.
        summary = man.get("telemetry_summary") or {}
        e_sum = {key: value for key, value in summary.items() if value is not None}
        t_man = man.get("throttle_summary", {})
        per_reason = t_man.get("per_reason_s", {})
        any_throttle_s = float(t_man.get("any_throttle_s", 0.0))
        throttle_fraction = float(t_man.get("throttle_fraction", 0.0))

    # Power statistics (mean, peak, p95, p99, std, variance, threshold durations, ramp rate)
    power_p95_w = power_p99_w = float("nan")
    time_above_160w = time_above_180w = time_above_190w = float("nan")
    max_power_ramp_w_s = float("nan")
    if not tel_df.empty and "power_w" in tel_df.columns:
        pw_series = pd.to_numeric(tel_df["power_w"], errors="coerce")
        pw = pw_series.dropna()
        mean_power_w = float(pw.mean()) if not pw.empty else float("nan")
        peak_power_w = float(pw.max()) if not pw.empty else float("nan")
        power_std_w = float(pw.std(ddof=1)) if len(pw) >= 2 else (0.0 if len(pw) == 1 else float("nan"))
        power_var_w = float(pw.var(ddof=1)) if len(pw) >= 2 else (0.0 if len(pw) == 1 else float("nan"))
        if not pw.empty:
            pw_arr = pw.to_numpy(dtype=float)
            power_p95_w = float(np.percentile(pw_arr, 95))
            power_p99_w = float(np.percentile(pw_arr, 99))
            if "t_ns" in tel_df.columns:
                valid_mask = pw_series.notna() & pd.to_numeric(tel_df["t_ns"], errors="coerce").notna()
                t_valid = pd.to_numeric(tel_df.loc[valid_mask, "t_ns"], errors="coerce").to_numpy(dtype=float) * 1e-9
                p_valid = pw_series.loc[valid_mask].to_numpy(dtype=float)
                if len(t_valid) >= 2:
                    dt = np.diff(t_valid)
                    p_mid = 0.5 * (p_valid[:-1] + p_valid[1:])
                    time_above_160w = float(np.sum(dt[p_mid >= 160.0]))
                    time_above_180w = float(np.sum(dt[p_mid >= 180.0]))
                    time_above_190w = float(np.sum(dt[p_mid >= 190.0]))
                    # Ramp rate between distinct hardware sensor updates (avoids 0/dt artifacts on repeated polls)
                    change_idx = np.where(p_valid[1:] != p_valid[:-1])[0] + 1
                    if len(change_idx) >= 2:
                        idx_seq = np.concatenate([[0], change_idx])
                        dp = np.diff(p_valid[idx_seq])
                        dt_chg = np.diff(t_valid[idx_seq])
                        pos = dt_chg > 0.05
                        if np.any(pos):
                            max_power_ramp_w_s = float(np.max(np.maximum(0.0, dp[pos] / dt_chg[pos])))
                        else:
                            max_power_ramp_w_s = 0.0
                    else:
                        max_power_ramp_w_s = 0.0
    else:
        mean_power_w = float(e_sum.get("mean_power_w", float("nan")))
        peak_power_w = float(e_sum.get("peak_power_w", float("nan")))
        power_std_w = float("nan")
        power_var_w = float("nan")

    # Thermal trajectory
    if not tel_df.empty and "temp_c" in tel_df.columns:
        temps = pd.to_numeric(tel_df["temp_c"], errors="coerce").dropna()
        start_temp_c = float(temps.iloc[0]) if not temps.empty else float("nan")
        peak_temp_c = float(temps.max()) if not temps.empty else float("nan")
        final_temp_c = float(temps.iloc[-1]) if not temps.empty else float("nan")
        temp_rise_c = peak_temp_c - start_temp_c if not temps.empty else float("nan")
    else:
        start_temp_c = float("nan")
        peak_temp_c = float(e_sum.get("peak_temp_c", float("nan")))
        final_temp_c = float(e_sum.get("final_temp_c", float("nan")))
        temp_rise_c = float("nan")

    # SM clock behaviour (filter out 0 MHz placeholders from CPU/NVML-absent runs)
    if not tel_df.empty and "sm_clock_mhz" in tel_df.columns:
        clks = pd.to_numeric(tel_df["sm_clock_mhz"], errors="coerce").dropna()
        clks = clks[clks > 0]
        mean_sm_clk = float(clks.mean()) if not clks.empty else float("nan")
        min_sm_clk = float(clks.min()) if not clks.empty else float("nan")
        max_sm_clk = float(clks.max()) if not clks.empty else float("nan")
        sm_clk_drop = (max_sm_clk - min_sm_clk) if not clks.empty else float("nan")
    else:
        mean_sm_clk = min_sm_clk = max_sm_clk = sm_clk_drop = float("nan")

    # Token & makespan performance metrics
    active_clock_drop = float("nan")
    if {"sm_clock_mhz", "util_gpu"}.issubset(tel_df):
        clocks = pd.to_numeric(tel_df["sm_clock_mhz"], errors="coerce")
        active = clocks[(clocks > 0) & (pd.to_numeric(tel_df["util_gpu"], errors="coerce") > 0)]
        if len(active) >= 2:
            active_clock_drop = float(active.max() - active.min())

    makespan_s = float(disp.get("makespan_s", float("nan")))
    if not req_df.empty:
        ok_df = req_df[req_df["state"] == "completed"] if "state" in req_df.columns else req_df
        total_prompt_tokens = int(pd.to_numeric(ok_df["prompt_tokens"], errors="coerce").fillna(0).sum())
        total_gen_tokens = int(pd.to_numeric(ok_df["generated_tokens"], errors="coerce").fillna(0).sum())
        n_completed = len(ok_df)
        n_failed = len(req_df) - n_completed
    else:
        ok_df = pd.DataFrame()
        total_prompt_tokens = int(disp.get("total_prompt_tokens", 0))
        total_gen_tokens = int(disp.get("total_generated_tokens", 0))
        n_completed = int(man.get("num_requests", 0)) - int(disp.get("failed_requests", 0))
        n_failed = int(disp.get("failed_requests", 0))

    # Nominal timestamps in a saturated, staggered workload were not enforced.
    arrival_ttft = arrival_latency = float("nan")
    if not ok_df.empty and {"arrival_time_s", "first_token_at_s", "completed_at_s"}.issubset(ok_df):
        arrivals = ok_df["arrival_time_s"]
        if man.get("real_time_arrivals") or arrivals.eq(0).all():
            arrival_ttft = _safe_quantile(ok_df["first_token_at_s"] - arrivals, 0.95)
            arrival_latency = _safe_quantile(ok_df["completed_at_s"] - arrivals, 0.95)

    total_tokens = total_prompt_tokens + total_gen_tokens
    gen_throughput = (total_gen_tokens / makespan_s) if (makespan_s and makespan_s > 0) else float("nan")
    total_throughput = (total_tokens / makespan_s) if (makespan_s and makespan_s > 0) else float("nan")

    # Energy (mark NaN if telemetry had no valid power samples, distinguishing missing NVML from 0 J)
    has_power = not math.isnan(mean_power_w)
    trap_j = float(e_sum.get("trapezoid_j", float("nan"))) if has_power else float("nan")
    nvml_raw = e_sum.get("nvml_counter_j")
    nvml_j = float(nvml_raw) if nvml_raw is not None else float("nan")
    delta_raw = e_sum.get("delta_pct")
    delta_pct = float(delta_raw) if delta_raw is not None else float("nan")

    energy_per_gen = (trap_j / total_gen_tokens) if (has_power and total_gen_tokens > 0) else float("nan")
    energy_per_total = (trap_j / total_tokens) if (has_power and total_tokens > 0) else float("nan")

    rapl_dict = man.get("rapl_delta_j") or {}
    cpu_rapl_j = float(sum(float(v) for v in rapl_dict.values())) if rapl_dict else float("nan")

    # Per-request latency & fairness metrics
    if not ok_df.empty:
        ttft_mean = _safe_mean(ok_df["ttft_s"])
        ttft_p50 = _safe_quantile(ok_df["ttft_s"], 0.50)
        ttft_p95 = _safe_quantile(ok_df["ttft_s"], 0.95)
        ttft_p99 = _safe_quantile(ok_df["ttft_s"], 0.99)

        lat_mean = _safe_mean(ok_df["latency_s"])
        lat_p50 = _safe_quantile(ok_df["latency_s"], 0.50)
        lat_p95 = _safe_quantile(ok_df["latency_s"], 0.95)
        lat_p99 = _safe_quantile(ok_df["latency_s"], 0.99)

        tpot_mean = _safe_mean(ok_df["tpot_s"])
        nt_mean = _safe_mean(ok_df["normalized_turnaround"])
        nt_p95 = _safe_quantile(ok_df["normalized_turnaround"], 0.95)

        # Weight-normalized throughput fairness: J(throughput_i / weight_i)
        tp_vals = pd.to_numeric(ok_df["throughput_tok_s"], errors="coerce")
        w_vals = pd.to_numeric(ok_df["weight"], errors="coerce").replace(0, np.nan).fillna(1.0)
        norm_tp = (tp_vals / w_vals).dropna().tolist()
        jain_tp = jain_fairness_index(norm_tp)

        # Slowdown fairness: J(1 / normalized_turnaround_i) = J(service_time / total_latency)
        nt_vals = pd.to_numeric(ok_df["normalized_turnaround"], errors="coerce").dropna()
        inv_nt = (1.0 / nt_vals[nt_vals > 0]).tolist()
        jain_slowdown = jain_fairness_index(inv_nt)
    else:
        ttft_mean = ttft_p50 = ttft_p95 = ttft_p99 = float("nan")
        lat_mean = lat_p50 = lat_p95 = lat_p99 = float("nan")
        tpot_mean = nt_mean = nt_p95 = jain_tp = jain_slowdown = float("nan")

    # Consecutive prefill burst & optional PS-RR scheduling behavior diagnostics from decisions CSV
    max_consec_p_chunks = 0
    max_consec_p_ms = 0.0
    ps_bootstrap_steps = 0
    ps_promotions = 0
    ps_prefill_paces = 0
    ps_missed_promotions = 0
    ps_logical_rounds = 0
    ps_max_density = float("nan")

    dec_df = bundle.decisions_df
    if not dec_df.empty and "phase" in dec_df.columns:
        phases = dec_df["phase"].astype(str).tolist()
        elaps = (
            pd.to_numeric(dec_df["step_elapsed_s"], errors="coerce").fillna(0.0).tolist()
            if "step_elapsed_s" in dec_df.columns
            else [0.0] * len(phases)
        )
        cur_ch = 0
        cur_ms = 0.0
        for ph, dt_s in zip(phases, elaps):
            if ph == "prefill":
                cur_ch += 1
                cur_ms += float(dt_s) * 1000.0
                if cur_ch > max_consec_p_chunks:
                    max_consec_p_chunks = cur_ch
                if cur_ms > max_consec_p_ms:
                    max_consec_p_ms = cur_ms
            else:
                cur_ch = 0
                cur_ms = 0.0

        if "scheduling_mode" in dec_df.columns:
            modes = dec_df["scheduling_mode"].astype(str)
            ps_bootstrap_steps = int((modes == "bootstrap").sum())
            ps_prefill_paces = int((modes == "prefill_pace").sum())
        if "promoted_decode" in dec_df.columns:
            ps_promotions = int(pd.to_numeric(dec_df["promoted_decode"], errors="coerce").fillna(0).sum())
        if "promotion_unavailable" in dec_df.columns:
            ps_missed_promotions = int(
                pd.to_numeric(dec_df["promotion_unavailable"], errors="coerce").fillna(0).sum()
            )
        if "logical_round_id" in dec_df.columns:
            rids = pd.to_numeric(dec_df["logical_round_id"], errors="coerce").dropna()
            ps_logical_rounds = int(rids.max()) if not rids.empty else 0
        if "prefill_density" in dec_df.columns:
            dens = pd.to_numeric(dec_df["prefill_density"], errors="coerce").dropna()
            if not dens.empty:
                ps_max_density = float(dens.max())

    record = {
        # Identifiers
        "run_id": bundle.run_id,
        "campaign_id": bundle.campaign_id,
        "expected_policies": ",".join(sorted(bundle.expected_policies)) or None,
        "ignore_eos": man.get("run_options", {}).get("ignore_eos"),
        "git_revision": str(man.get("metadata", {}).get("git_commit", "")).removesuffix("-dirty"),
        "config_hash": man.get("metadata", {}).get("config_hash"),
        "workload_spec_sha256": man.get("workload_spec_sha256"),
        "dtype": man.get("model_info", {}).get("dtype"),
        "backend": man.get("model_info", {}).get("backend"),
        "real_time_arrivals": man.get("real_time_arrivals"),
        "run_complete": bundle.complete,
        "arrival_ttft_p95_s": arrival_ttft,
        "arrival_latency_p95_s": arrival_latency,
        "active_sm_clock_drop_mhz": active_clock_drop,
        "allocator_peak_mib": disp.get("allocator_peak_mib"),
        "env": bundle.env,
        "model_profile": bundle.model_profile,
        "model_id": man.get("model_info", {}).get("model_id", "unknown"),
        "workload_profile": bundle.workload_profile,
        "concurrency": bundle.concurrency,
        "repetition": bundle.repetition,
        "policy": bundle.policy,
        "seed": int(man.get("seed", 0)),
        "gpu_name": man.get("metadata", {}).get("gpu_name", "none"),
        "output_parity_sha256": bundle.output_parity_sha256,
        # RQ1 — Energy
        "total_energy_j": trap_j,
        "nvml_energy_j": nvml_j,
        "energy_crosscheck_delta_pct": delta_pct,
        "energy_per_gen_token_j": energy_per_gen,
        "energy_per_total_token_j": energy_per_total,
        "cpu_rapl_total_j": cpu_rapl_j,
        # RQ2 — Power & Thermal
        "mean_power_w": mean_power_w,
        "peak_power_w": peak_power_w,
        "power_p95_w": power_p95_w,
        "power_p99_w": power_p99_w,
        "power_std_w": power_std_w,
        "power_var_w": power_var_w,
        "power_time_above_160w_s": time_above_160w,
        "power_time_above_180w_s": time_above_180w,
        "power_time_above_190w_s": time_above_190w,
        "power_max_ramp_w_per_s": max_power_ramp_w_s,
        "start_temp_c": start_temp_c,
        "peak_temp_c": peak_temp_c,
        "final_temp_c": final_temp_c,
        "temp_rise_c": temp_rise_c,
        # RQ3 — Throttling & Clocks
        "any_throttle_s": any_throttle_s,
        "throttle_fraction": throttle_fraction,
        "sw_power_cap_s": float(per_reason.get("SwPowerCap", 0.0)),
        "sw_thermal_s": float(per_reason.get("SwThermalSlowdown", 0.0)),
        "hw_thermal_s": float(per_reason.get("HwThermalSlowdown", 0.0)),
        "hw_slowdown_s": float(per_reason.get("HwSlowdown", 0.0)),
        "mean_sm_clock_mhz": mean_sm_clk,
        "min_sm_clock_mhz": min_sm_clk,
        "max_sm_clock_mhz": max_sm_clk,
        "sm_clock_drop_mhz": sm_clk_drop,
        # RQ4 — Performance, Latency, Fairness & Memory
        "makespan_s": makespan_s,
        "total_prompt_tokens": total_prompt_tokens,
        "total_generated_tokens": total_gen_tokens,
        "gen_throughput_tok_s": gen_throughput,
        "total_throughput_tok_s": total_throughput,
        "ttft_mean_s": ttft_mean,
        "ttft_p50_s": ttft_p50,
        "ttft_p95_s": ttft_p95,
        "ttft_p99_s": ttft_p99,
        "latency_mean_s": lat_mean,
        "latency_p50_s": lat_p50,
        "latency_p95_s": lat_p95,
        "latency_p99_s": lat_p99,
        "tpot_mean_s": tpot_mean,
        "norm_turnaround_mean": nt_mean,
        "norm_turnaround_p95": nt_p95,
        "jain_throughput": jain_tp,
        "jain_slowdown": jain_slowdown,
        "total_preemptions": int(disp.get("total_preemptions", 0)),
        "peak_vram_allocated_mb": float(disp.get("peak_vram_allocated_mb", 0.0)),
        "peak_kv_cache_mb": float(disp.get("peak_kv_cache_mb", 0.0)),
        "completed_requests": n_completed,
        "failed_requests": n_failed,
        # Prefill burst & PS-RR scheduling behavior diagnostics
        "max_consec_prefill_chunks": max_consec_p_chunks,
        "max_consec_prefill_ms": max_consec_p_ms,
        "ps_rr_bootstrap_steps": ps_bootstrap_steps,
        "ps_rr_promotions": ps_promotions,
        "ps_rr_prefill_paces": ps_prefill_paces,
        "ps_rr_missed_promotions": ps_missed_promotions,
        "ps_rr_logical_rounds": ps_logical_rounds,
        "ps_rr_max_density": ps_max_density,
    }
    if man.get("throttle_logging") is False or man.get("nvml_capabilities", {}).get("throttle_reasons") is False:
        for name in ("any_throttle_s", "throttle_fraction", "sw_power_cap_s",
                     "sw_thermal_s", "hw_thermal_s", "hw_slowdown_s"):
            record[name] = float("nan")
    return record


def build_metrics_table(bundles: Sequence[RunBundle]) -> pd.DataFrame:
    """Build a per-run metrics DataFrame across all loaded :class:`RunBundle` objects."""
    if not bundles:
        return pd.DataFrame()
    return pd.DataFrame([compute_run_metrics(b) for b in bundles])
