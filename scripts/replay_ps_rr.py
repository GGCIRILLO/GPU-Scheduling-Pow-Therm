#!/usr/bin/env python3
"""Deterministic offline scheduling replay for Power-Shaping Round Robin (Spec Section 12.4).

Drives the real :class:`scheduler.PowerShapingRoundRobinPolicy` and
:class:`scheduler.RoundRobinPolicy` implementations with a deterministic virtual
clock advancing by historical V1 RTX 4070 per-step durations (read-only from
``results/raw/``) across all 27 ``(model, workload, concurrency)`` cells.

Compares three configurations side-by-side:
1. ``rr``: Ordinary Round Robin (reproducing V1 step order).
2. ``ps_rr_1boot``: Strict 1-decoder, one-way PS-RR (ablation baseline).
3. ``ps_rr``: Frozen V2 PS-RR (bounded density-interleaved bootstrap +
   scarcity-guarded symmetric within-round pacing, calibrated from V1).

.. important::
    This replay is a **functional and behavioral verification tool**, NOT a
    substitute for real GPU power/thermal benchmarking on the RTX 4070.
    Predicted power values are empirical projections from the V1 binned
    power-vs-density curve and do not capture dynamic clock/thermal coupling.

Outputs are written strictly under ``results/calibration_ps_rr/``.

Usage::

    python scripts/replay_ps_rr.py
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import deque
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

from analysis.style import apply_workspace_style, policy_color
from engine.request import InferenceRequest, RequestState
from scheduler.power_shaping_rr import PowerShapingRoundRobinPolicy
from scheduler.round_robin import RoundRobinPolicy


class VirtualClock:
    """Deterministic virtual monotonic clock (seconds) driven by V1 step durations."""

    def __init__(self, start_s: float = 0.0) -> None:
        self.t: float = float(start_s)

    def __call__(self) -> float:
        return self.t

    def advance(self, dt_s: float) -> float:
        self.t += max(0.0, float(dt_s))
        return self.t


def _load_v1_trace_template(
    raw_dir: Path,
    run_id: str,
) -> tuple[list[dict[str, Any]], dict[str, list[tuple[str, int, int, float]]]]:
    """Extract request metadata and exact per-request step durations from a V1 RR run."""
    man = json.loads((raw_dir / f"manifest_{run_id}.json").read_text(encoding="utf-8"))
    req_df = pd.read_csv(raw_dir / man["files"]["requests_csv"], comment="#", dtype={"request_id": str})
    dec_df = pd.read_csv(raw_dir / man["files"]["decisions_csv"], comment="#", dtype={"request_id": str})

    req_specs: list[dict[str, Any]] = []
    for seq_idx, r in req_df.iterrows():
        req_specs.append(
            {
                "request_id": str(r["request_id"]),
                "prompt_tokens": int(r["prompt_tokens"]),
                "max_new_tokens": int(r["generated_tokens"]),
                "arrival_seq": int(seq_idx),
            }
        )

    step_map: dict[str, list[tuple[str, int, int, float]]] = {}
    for rid, grp in dec_df.groupby("request_id", sort=False):
        step_map[str(rid)] = [
            (str(ph), int(tp), int(tg), float(dt))
            for ph, tp, tg, dt in zip(
                grp["phase"],
                grp["tokens_processed"],
                grp["tokens_generated"],
                grp["step_elapsed_s"],
            )
        ]
    return req_specs, step_map


def _replay_single(
    req_specs: list[dict[str, Any]],
    step_map: dict[str, list[tuple[str, int, int, float]]],
    concurrency: int,
    policy_variant: str,
    window_ms: float,
    threshold: float,
    burst_cap: int | None,
    symmetric_pacing: bool,
) -> tuple[dict[str, Any], dict[str, list[tuple[str, int, int]]]]:
    """Run one deterministic virtual-clock replay using the real scheduler classes."""
    clock = VirtualClock(0.0)

    if policy_variant == "rr":
        policy: Any = RoundRobinPolicy(quantum_tokens=16)
    elif policy_variant == "ps_rr_1boot":
        policy = PowerShapingRoundRobinPolicy(
            quantum_tokens=16,
            prefill_chunk_size=256,
            window_ms=window_ms,
            prefill_density_threshold=threshold,
            bootstrap_enabled=True,
            bootstrap_max_prefill_burst=None,
            symmetric_round_pacing=False,
            clock=clock,
        )
    elif policy_variant == "ps_rr":
        policy = PowerShapingRoundRobinPolicy(
            quantum_tokens=16,
            prefill_chunk_size=256,
            window_ms=window_ms,
            prefill_density_threshold=threshold,
            bootstrap_enabled=True,
            bootstrap_max_prefill_burst=burst_cap,
            symmetric_round_pacing=symmetric_pacing,
            clock=clock,
        )
    else:
        raise ValueError(f"Unknown policy variant: {policy_variant}")

    # Instantiate fresh InferenceRequest objects matching V1 prompt & generation lengths
    waiting: deque[InferenceRequest] = deque()
    for spec in req_specs:
        req = InferenceRequest(
            request_id=spec["request_id"],
            prompt_text="",
            prompt_token_ids=[1] * spec["prompt_tokens"],
            max_new_tokens=spec["max_new_tokens"],
            arrival_seq=spec["arrival_seq"],
        )
        waiting.append(req)

    step_idx_by_req: dict[str, int] = {s["request_id"]: 0 for s in req_specs}
    observed_seqs: dict[str, list[tuple[str, int, int]]] = {s["request_id"]: [] for s in req_specs}
    active_ids: set[str] = set()
    admit_t: dict[str, float] = {}
    first_tok_t: dict[str, float] = {}
    complete_t: dict[str, float] = {}
    gpu_time_by_req: dict[str, float] = {s["request_id"]: 0.0 for s in req_specs}

    def admit_up_to_concurrency() -> None:
        while waiting and len(active_ids) < concurrency:
            r = waiting.popleft()
            active_ids.add(r.request_id)
            admit_t[r.request_id] = clock.t
            policy.on_arrival(r)

    admit_up_to_concurrency()

    prefill_intervals: list[tuple[float, float]] = []
    event_phases: list[tuple[str, float]] = []
    densities_observed: list[float] = []
    total_steps = 0

    while active_ids:
        pick = policy.pick_next()
        assert pick is not None, "Work-conservation violated: pick_next returned None with active requests"
        req, quantum = pick
        rid = req.request_id
        idx = step_idx_by_req[rid]
        ph_expected, toks_proc, toks_gen, dt_s = step_map[rid][idx]

        # Enforce phase consistency between real policy state and V1 step template
        assert req.current_phase == ph_expected, (
            f"Phase mismatch on {rid} step {idx}: {req.current_phase} != {ph_expected}"
        )
        if ph_expected == "decode":
            assert quantum == 16, f"Decode quantum changed: {quantum} != 16"

        if isinstance(policy, PowerShapingRoundRobinPolicy):
            densities_observed.append(float(policy.snapshot_state(req)["prefill_density"]))

        t_start = clock.t
        clock.advance(dt_s)
        t_end = clock.t

        # Advance request progress exactly as the backend would
        if ph_expected == "prefill":
            req.prompt_pos += toks_proc
            if toks_gen > 0:
                req.generated_token_ids.extend([1] * toks_gen)
                first_tok_t.setdefault(rid, t_end - admit_t[rid])
            if req.prompt_pos >= req.prompt_len:
                if len(req.generated_token_ids) >= req.max_new_tokens:
                    req.state = RequestState.COMPLETED
                else:
                    req.state = RequestState.DECODING
            else:
                req.state = RequestState.PREFILLING
            prefill_intervals.append((t_start, t_end))
        else:
            req.generated_token_ids.extend([1] * toks_gen)
            if len(req.generated_token_ids) >= req.max_new_tokens:
                req.state = RequestState.COMPLETED

        step_idx_by_req[rid] += 1
        gpu_time_by_req[rid] += dt_s
        observed_seqs[rid].append((ph_expected, toks_proc, toks_gen))
        event_phases.append((ph_expected, dt_s))
        total_steps += 1

        policy.on_step_done(req, toks_proc, ph_expected)

        if step_idx_by_req[rid] >= len(step_map[rid]):
            req.state = RequestState.COMPLETED
            complete_t[rid] = t_end - admit_t[rid]
            policy.on_complete(req)
            active_ids.remove(rid)
            admit_up_to_concurrency()

    # Compute consecutive prefill burst stats
    max_burst_ch = 0
    max_burst_ms = 0.0
    cur_ch = 0
    cur_ms = 0.0
    for ph, dt_s in event_phases:
        if ph == "prefill":
            cur_ch += 1
            cur_ms += dt_s * 1000.0
            if cur_ms > max_burst_ms:
                max_burst_ms = cur_ms
                max_burst_ch = cur_ch
        else:
            cur_ch = 0
            cur_ms = 0.0

    # Trailing 500 ms and 1000 ms prefill density on 50 ms virtual grid
    makespan_s = clock.t
    ps = np.array([s for s, _ in prefill_intervals], dtype=np.float64)
    pe = np.array([e for _, e in prefill_intervals], dtype=np.float64)
    grid = np.arange(0.5, makespan_s, 0.05)

    def _max_p95_rho(w_s: float) -> tuple[float, float]:
        if len(ps) == 0 or len(grid) == 0:
            return 0.0, 0.0
        pref = np.concatenate([[0.0], np.cumsum(pe - ps)])

        def cum(ts: np.ndarray) -> np.ndarray:
            idx = np.searchsorted(pe, ts, side="right")
            tot = pref[idx].copy()
            ib = idx < len(ps)
            tot[ib] += np.maximum(0.0, ts[ib] - ps[idx[ib]])
            return tot

        vals = np.clip((cum(grid) - cum(grid - w_s)) / w_s, 0.0, 1.0)
        return float(np.max(vals)), float(np.percentile(vals, 95))

    max_rho_500, p95_rho_500 = _max_p95_rho(0.5)
    max_rho_1000, p95_rho_1000 = _max_p95_rho(1.0)

    ttfts = list(first_tok_t.values())
    ttft_p95 = float(np.percentile(ttfts, 95)) if ttfts else 0.0
    tps = np.array([s["max_new_tokens"] / complete_t[s["request_id"]] for s in req_specs], dtype=np.float64)
    jain = float((tps.sum() ** 2) / (len(tps) * (tps ** 2).sum())) if len(tps) else float("nan")
    turn_counts = [len(v) for v in observed_seqs.values()]

    is_ps = isinstance(policy, PowerShapingRoundRobinPolicy)
    summary = {
        "policy": policy_variant,
        "total_steps": total_steps,
        "makespan_s": makespan_s,
        "bootstrap_steps": int(policy.bootstrap_steps) if is_ps else 0,
        "bootstrap_cool_steps": int(policy.bootstrap_cool_steps) if is_ps else 0,
        "bootstrap_service_s": float(policy.bootstrap_service_s) if is_ps else 0.0,
        "logical_rounds": int(policy._logical_round_id) if is_ps else 0,
        "promotions_triggered": int(policy.total_promotions) if is_ps else 0,
        "prefill_paces": int(policy.total_prefill_paces) if is_ps else 0,
        "missed_promotions": int(policy.total_promotion_unavailable) if is_ps else 0,
        "max_consecutive_prefill_chunks": max_burst_ch,
        "max_consecutive_prefill_ms": max_burst_ms,
        "max_rho_500ms": max_rho_500,
        "p95_rho_500ms": p95_rho_500,
        "max_rho_1000ms": max_rho_1000,
        "p95_rho_1000ms": p95_rho_1000,
        "per_request_turns_min": int(min(turn_counts)),
        "per_request_turns_max": int(max(turn_counts)),
        "starvation_free": bool(len(complete_t) == len(req_specs)),
        "approx_admission_ttft_p95_s": ttft_p95,
        "approx_jain_throughput": jain,
    }
    return summary, observed_seqs


def plot_offline_replay_comparison(df: pd.DataFrame, out_path: Path) -> Path:
    """Two-panel bar plot comparing worst-case prefill burst duration and projected p95 power."""
    apply_workspace_style()
    focus = df[df["concurrency"] == 16].copy()
    prefix = focus["model_profile"].map({"baseline": "Base", "stress": "Stress"}).fillna(focus["model_profile"])
    focus["case"] = prefix + "\n" + focus["workload_profile"].str.replace("_", "\n")

    cases = list(dict.fromkeys(focus["case"].tolist()))
    x = np.arange(len(cases))
    width = 0.26

    variants = [
        ("rr", "RR (V1 step order)", policy_color("rr")),
        ("ps_rr_1boot", "PS-RR (1-boot, one-way)", "#56B4E9"),
        ("ps_rr", "PS-RR (Frozen V2)", policy_color("ps_rr")),
    ]

    fig, axes = plt.subplots(2, 1, figsize=(10.5, 6.4), sharex=True, constrained_layout=True)

    for i, (var, label, color) in enumerate(variants):
        sub = focus[focus["policy"] == var].set_index("case").reindex(cases)
        offset = (i - 1) * width
        axes[0].bar(x + offset, sub["max_consecutive_prefill_ms"], width=width, color=color, label=label, edgecolor="white")
        axes[1].bar(x + offset, sub["projected_p95_power_w"], width=width, color=color, label=label, edgecolor="white")

    axes[0].set_ylabel("Max Consecutive Prefill Burst (ms)")
    axes[0].set_title("Offline Replay (C=16, V1 Step Durations): Worst-Case Prefill Burst Duration", fontsize=10.5)
    axes[0].legend(loc="upper right", frameon=True, framealpha=0.9, fontsize=8.5)

    axes[1].set_ylabel("Empirical Projected Peak p95 Power (W)")
    axes[1].set_title("Empirical Projection from V1 Power-vs-Density Curve (NOT Measured GPU Benchmark)", fontsize=10.0)
    axes[1].axhline(179.83, color="#D55E00", linestyle="--", linewidth=1.3, label="Stress vram_stress C16 target (≤179.8 W)")
    axes[1].set_ylim(100, 218)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(cases, fontsize=8.3)
    axes[1].legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=8.2, ncol=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight", dpi=200)
    plt.close(fig)
    return out_path


def run_offline_replay(
    raw_dir: str | Path = _REPO_ROOT / "results" / "raw",
    summary_dir: str | Path = _REPO_ROOT / "results" / "summary",
    calibration_dir: str | Path = _REPO_ROOT / "results" / "calibration_ps_rr",
) -> pd.DataFrame:
    raw_path = Path(raw_dir)
    cal_path = Path(calibration_dir)

    per_run = pd.read_csv(Path(summary_dir) / "per_run_metrics.csv")
    cal_summary = json.loads((cal_path / "calibration_summary.json").read_text(encoding="utf-8"))
    binned = pd.read_csv(cal_path / "binned_power_vs_density.csv")

    predictors: dict[str, Any] = {}
    for model in ("baseline", "stress"):
        sub = binned[(binned["model_profile"] == model) & (binned["split"] == "calibration") & (binned["n_obs"] >= 5)]
        xs = sub["bin_mid"].to_numpy(dtype=np.float64)
        ym = sub["mean_power_w"].to_numpy(dtype=np.float64)
        y95 = sub["p95_power_w"].to_numpy(dtype=np.float64)
        predictors[model] = (xs, ym, y95)

    # Select V1 RR rep 0 across all 27 (model, workload, concurrency) configurations
    rr_rep0 = per_run[(per_run["policy"] == "rr") & (per_run["repetition"] == 0)].sort_values(
        ["model_profile", "workload_profile", "concurrency"]
    )

    rows: list[dict[str, Any]] = []
    for _, r in rr_rep0.iterrows():
        model = str(r["model_profile"])
        wl = str(r["workload_profile"])
        conc = int(r["concurrency"])
        v1_rr_peak_w = float(r["peak_power_w"])

        req_specs, step_map = _load_v1_trace_template(raw_path, str(r["run_id"]))
        m_cfg = cal_summary["models"][model]
        xs, ym, y95 = predictors[model]

        rr_res, rr_seqs = _replay_single(
            req_specs, step_map, conc, "rr",
            window_ms=m_cfg["window_ms"],
            threshold=m_cfg["prefill_density_threshold"],
            burst_cap=m_cfg["bootstrap_max_prefill_burst"],
            symmetric_pacing=m_cfg["symmetric_round_pacing"],
        )

        for variant in ("rr", "ps_rr_1boot", "ps_rr"):
            if variant == "rr":
                res, seqs = rr_res, rr_seqs
            else:
                res, seqs = _replay_single(
                    req_specs, step_map, conc, variant,
                    window_ms=m_cfg["window_ms"],
                    threshold=m_cfg["prefill_density_threshold"],
                    burst_cap=m_cfg["bootstrap_max_prefill_burst"],
                    symmetric_pacing=m_cfg["symmetric_round_pacing"],
                )
            conserved = (seqs == rr_seqs)
            assert conserved, f"Step sequence not conserved on {model}/{wl}/C{conc}/{variant}"
            assert res["starvation_free"], f"Starvation detected on {model}/{wl}/C{conc}/{variant}"

            pred_mean = float(np.interp(res["max_rho_1000ms"], xs, ym))
            pred_p95 = float(np.interp(res["max_rho_1000ms"], xs, y95))
            rows.append(
                {
                    "model_profile": model,
                    "workload_profile": wl,
                    "concurrency": conc,
                    "v1_actual_rr_peak_w": v1_rr_peak_w,
                    **res,
                    "step_sequence_conserved": conserved,
                    "projected_mean_power_w": pred_mean,
                    "projected_p95_power_w": pred_p95,
                }
            )

    df = pd.DataFrame(rows)
    df.to_csv(cal_path / "offline_replay_summary.csv", index=False)
    fig_path = plot_offline_replay_comparison(df, cal_path / "fig_offline_replay_bursts.png")

    # Compact Markdown summary report
    lines = [
        "# PS-RR Offline Scheduling Replay Report (All 27 V1 Configurations)",
        "",
        "> **Scope notice:** This offline replay executes the real `PowerShapingRoundRobinPolicy` and `RoundRobinPolicy` classes against historical V1 RTX 4070 per-step durations using a deterministic virtual clock. It verifies functional behavior, step-sequence conservation, starvation freedom, bootstrap counts, promotion behavior, and consecutive prefill bursts. Projected power values are empirical interpolations from the V1 power-vs-density curve and are **NOT** a substitute for real V2 GPU power/thermal experiments.",
        "",
        f"- **Configurations replayed:** `{len(rr_rep0)}` (all 12 `baseline` + 15 `stress` V1 cells × 3 variants = `{len(df)}` traces)",
        f"- **Exact per-request step-sequence conservation vs RR:** `{bool(df['step_sequence_conserved'].all())}` (`{int(df['step_sequence_conserved'].sum())}/{len(df)}`)",
        f"- **Starvation-free completion (all 32 reqs):** `{bool(df['starvation_free'].all())}` (`{int(df['starvation_free'].sum())}/{len(df)}`)",
        "",
        "## C=16 Headline Comparison (RR vs. 1-Boot One-Way PS-RR vs. Frozen V2 PS-RR)",
        "",
        "| Model | Workload | Policy | V1 RR Peak (W) | Max Prefill Burst | Max rho_1000ms | Projected p95 P (W) | Boot | Prom | Pace | Missed | Approx TTFT p95 (s) | Approx Jain |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    c16 = df[df["concurrency"] == 16]
    for _, row in c16.iterrows():
        lines.append(
            f"| `{row['model_profile']}` | `{row['workload_profile']}` | `{row['policy']}` "
            f"| {row['v1_actual_rr_peak_w']:.1f} "
            f"| {int(row['max_consecutive_prefill_chunks'])}ch ({row['max_consecutive_prefill_ms']:.0f} ms) "
            f"| {row['max_rho_1000ms']:.3f} | {row['projected_p95_power_w']:.1f} "
            f"| {int(row['bootstrap_steps'])} | {int(row['promotions_triggered'])} "
            f"| {int(row['prefill_paces'])} | {int(row['missed_promotions'])} "
            f"| {row['approx_admission_ttft_p95_s']:.2f} | {row['approx_jain_throughput']:.3f} |"
        )

    report_path = cal_path / "offline_replay_report.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        f"Replayed {len(df)} traces across {len(rr_rep0)} V1 configs "
        f"(100% step-sequence conserved, 0 starvation). Saved {report_path} & {fig_path}."
    )
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic offline PS-RR replay on V1 step durations")
    parser.add_argument("--raw-dir", default=str(_REPO_ROOT / "results" / "raw"))
    parser.add_argument("--summary-dir", default=str(_REPO_ROOT / "results" / "summary"))
    parser.add_argument("--calibration-dir", default=str(_REPO_ROOT / "results" / "calibration_ps_rr"))
    args = parser.parse_args()
    run_offline_replay(raw_dir=args.raw_dir, summary_dir=args.summary_dir, calibration_dir=args.calibration_dir)


if __name__ == "__main__":
    main()
