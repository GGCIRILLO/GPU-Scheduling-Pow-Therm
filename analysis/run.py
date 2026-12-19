#!/usr/bin/env python3
"""One-command analysis & figure regeneration CLI (M6 / T6.4, T8.3).

Loads raw experiment outputs from ``--raw-dir``, verifies cross-policy output
parity, writes aggregated CSVs and a Markdown summary report to
``--summary-dir``, and regenerates all RQ1–RQ4 figures in ``--figures-dir``.

Usage::

    python -m analysis.run --raw-dir results/raw --figures-dir results/figures
    python -m analysis.run --raw-dir results/raw --env final --model baseline
"""
from __future__ import annotations

import argparse
import math
import sys
import uuid
from pathlib import Path
from typing import Any

import pandas as pd

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from analysis.load import RunBundle, load_raw_directory
from analysis.metrics import build_metrics_table
from analysis.plots import (
    plot_energy_comparison,
    plot_energy_latency_pareto,
    plot_latency_cdf_and_fairness,
    plot_power_temp_trajectories,
    plot_scheduling_gantt,
    plot_throttling_and_clocks,
)
from analysis.ps_rr_plots import (
    plot_mixed_short_long_breakdown,
    plot_peak_power_vs_concurrency,
    plot_peak_power_vs_ttft_pareto,
    plot_power_dynamics_summary,
    plot_ps_rr_scheduling_behavior,
    plot_synchronized_power_density_timeline,
)
from analysis.stats import (
    aggregate_by_config,
    paired_comparison_vs_fifo,
    verify_cross_policy_parity,
)
from analysis.style import ordered_policies, policy_label


def _fmt_ci(mean: float, half: float | None, fmt: str = ".2f") -> str:
    if mean is None or math.isnan(float(mean)):
        return "N/A"
    if half is None or math.isnan(float(half)):
        return f"{mean:{fmt}}"
    return f"{mean:{fmt}} ± {half:{fmt}}"


def write_markdown_summary(
    agg_df: pd.DataFrame,
    paired_df: pd.DataFrame,
    parity_df: pd.DataFrame,
    out_path: Path,
    metrics_df: pd.DataFrame | None = None,
    paired_vs_rr_df: pd.DataFrame | None = None,
) -> Path:
    """Write a human-readable Markdown summary table across all analyzed configurations."""
    lines = [
        "# Experiment Analysis Summary",
        "",
        f"- **Configurations aggregated:** {len(agg_df)}",
        f"- **Cross-policy parity cells verified:** {len(parity_df)} "
        f"(all ok: `{bool(parity_df['parity_ok'].all()) if not parity_df.empty else True}`)",
        "",
    ]

    if metrics_df is not None:
        lines += [
            "TTFT and latency start at admission. Arrival-based p95 values are available in "
            "the per-run CSV when arrivals were enforced or all requests arrived at zero.",
            "",
            "## Energy cross-check and initial temperature",
            "",
            "| Environment | Model | Runs | Start (°C) | Integrated (J) | NVML (J) | Mean symmetric gap (%) | Above 5% / valid |",
            "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for (env, model), group in metrics_df.groupby(["env", "model_profile"]):
            matched = group.dropna(subset=["total_energy_j", "nvml_energy_j", "energy_crosscheck_delta_pct"])
            gap = matched["energy_crosscheck_delta_pct"]
            lines.append(
                f"| {env} | {model} | {len(group)} | {_fmt_ci(group['start_temp_c'].mean(), None)} "
                f"| {_fmt_ci(matched['total_energy_j'].mean(), None)} "
                f"| {_fmt_ci(matched['nvml_energy_j'].mean(), None)} "
                f"| {_fmt_ci(gap.mean(), None)} | {int((gap > 5).sum())} / {len(gap)} |"
            )
        lines += ["", "Energy means use runs with both readings and include all selected workloads.", ""]

    if not agg_df.empty:
        cfg_cols = ["env", "model_profile", "workload_profile", "concurrency"]
        for cfg_keys, grp in agg_df.groupby(cfg_cols, sort=True):
            env, model, wl, conc = cfg_keys
            lines += [
                f"## `{model}` | `{wl}` | concurrency={conc} (`env={env}`)",
                "",
                "| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |",
                "| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |",
            ]
            row_map = {r["policy"]: r for _, r in grp.iterrows()}
            for pol in ordered_policies(row_map.keys()):
                r = row_map[pol]
                lines.append(
                    f"| {policy_label(pol)} "
                    f"| {int(r['n_runs'])} "
                    f"| {_fmt_ci(r.get('total_energy_j_mean'), r.get('total_energy_j_ci95_half'), '.1f')} "
                    f"| {_fmt_ci(r.get('energy_per_gen_token_j_mean'), r.get('energy_per_gen_token_j_ci95_half'), '.3f')} "
                    f"| {_fmt_ci(r.get('mean_power_w_mean'), r.get('mean_power_w_ci95_half'), '.1f')} "
                    f"| {_fmt_ci(r.get('peak_temp_c_mean'), r.get('peak_temp_c_ci95_half'), '.1f')} "
                    f"| {_fmt_ci(r.get('any_throttle_s_mean'), r.get('any_throttle_s_ci95_half'), '.2f')} "
                    f"| {_fmt_ci(r.get('makespan_s_mean'), r.get('makespan_s_ci95_half'), '.3f')} "
                    f"| {_fmt_ci(r.get('ttft_p95_s_mean'), r.get('ttft_p95_s_ci95_half'), '.3f')} "
                    f"| {_fmt_ci(r.get('latency_p95_s_mean'), r.get('latency_p95_s_ci95_half'), '.3f')} "
                    f"| {_fmt_ci(r.get('jain_throughput_mean'), r.get('jain_throughput_ci95_half'), '.3f')} |"
                )
            lines.append("")

    if not paired_df.empty:
        lines += ["## Paired Comparisons vs. FIFO (Key Metrics)", ""]
        key_metrics = {"total_energy_j", "makespan_s", "ttft_p95_s", "latency_p95_s", "jain_throughput"}
        sub = paired_df[paired_df["metric"].isin(key_metrics)]
        if not sub.empty:
            lines += [
                "| Model | Workload | C | Policy | Metric | % vs FIFO | Paired t p-val | Wilcoxon p-val |",
                "| :--- | :--- | -: | :--- | :--- | -: | -: | -: |",
            ]
            for _, r in sub.iterrows():
                pct = f"{r['pct_change_vs_baseline']:+.2f}%" if pd.notna(r["pct_change_vs_baseline"]) else "N/A"
                pt = f"{r['p_ttest']:.4f}" if pd.notna(r["p_ttest"]) else "N/A"
                pw = f"{r['p_wilcoxon']:.4f}" if pd.notna(r["p_wilcoxon"]) else "N/A"
                lines.append(
                    f"| {r['model_profile']} | {r['workload_profile']} | {int(r['concurrency'])} "
                    f"| {policy_label(str(r['policy']))} | `{r['metric']}` | {pct} | {pt} | {pw} |"
                )
            lines.append("")

    if paired_vs_rr_df is not None and not paired_vs_rr_df.empty:
        lines += ["## Paired Comparisons vs. Round Robin (PS-RR & Key Metrics)", ""]
        rr_key_metrics = {
            "peak_power_w",
            "power_p95_w",
            "total_energy_j",
            "makespan_s",
            "ttft_p95_s",
            "latency_p95_s",
            "jain_throughput",
            "max_consec_prefill_ms",
        }
        sub_rr = paired_vs_rr_df[paired_vs_rr_df["metric"].isin(rr_key_metrics)]
        if not sub_rr.empty:
            lines += [
                "| Model | Workload | C | Policy | Metric | % vs RR | Mean Diff | Paired t p-val | Wilcoxon p-val |",
                "| :--- | :--- | -: | :--- | :--- | -: | -: | -: | -: |",
            ]
            for _, r in sub_rr.iterrows():
                pct = f"{r['pct_change_vs_baseline']:+.2f}%" if pd.notna(r["pct_change_vs_baseline"]) else "N/A"
                diff = f"{r['mean_diff']:+.3f}" if pd.notna(r["mean_diff"]) else "N/A"
                pt = f"{r['p_ttest']:.4f}" if pd.notna(r["p_ttest"]) else "N/A"
                pw = f"{r['p_wilcoxon']:.4f}" if pd.notna(r["p_wilcoxon"]) else "N/A"
                lines.append(
                    f"| {r['model_profile']} | {r['workload_profile']} | {int(r['concurrency'])} "
                    f"| {policy_label(str(r['policy']))} | `{r['metric']}` | {pct} | {diff} | {pt} | {pw} |"
                )
            lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def run_analysis(
    raw_dir: str | Path = _REPO_ROOT / "results" / "raw",
    figures_dir: str | Path = _REPO_ROOT / "results" / "figures",
    summary_dir: str | Path | None = None,
    env: str | None = None,
    model_profile: str | None = None,
    workload_profile: str | None = None,
    concurrency: int | None = None,
    campaign_id: str | None = None,
) -> dict[str, Any]:
    """Run full M6 analysis pipeline and regenerate tables & figures."""
    raw_path = Path(raw_dir)
    fig_path = Path(figures_dir)
    sum_path = Path(summary_dir) if summary_dir is not None else (fig_path.parent / "summary")

    bundles = load_raw_directory(
        raw_path,
        env=env,
        model_profile=model_profile,
        workload_profile=workload_profile,
        concurrency=concurrency,
        campaign_id=campaign_id,
    )
    if not bundles and campaign_id is not None:
        raise ValueError(f"No matching runs for campaign {campaign_id}")
    if not bundles:
        print(f"No matching runs found in {raw_path}.")
        return {"n_runs": 0, "figures": []}

    parity_df = verify_cross_policy_parity(bundles)
    invalid = parity_df[~parity_df["parity_ok"]]
    if not invalid.empty:
        raise ValueError("Incomplete, duplicate, incompatible or unequal runs. "
                         "Check the campaign index or select --campaign.\n" + invalid.to_string(index=False))
    metrics_df = build_metrics_table(bundles)
    agg_df = aggregate_by_config(metrics_df)
    paired_df = paired_comparison_vs_fifo(metrics_df, baseline_policy="fifo")
    paired_rr_df = paired_comparison_vs_fifo(metrics_df, baseline_policy="rr")

    for target in (fig_path, sum_path):
        if target.resolve().is_relative_to(raw_path.resolve()):
            raise ValueError("Analysis output must be outside the raw directory")
    # Keep previously published tables and figures immutable on subsequent invocations.
    if any(path.is_dir() and any(path.iterdir()) for path in (fig_path, sum_path)):
        suffix = f"analysis_{uuid.uuid4().hex[:12]}"
        fig_path /= suffix
        sum_path /= suffix
    fig_path.mkdir(parents=True, exist_ok=True)
    sum_path.mkdir(parents=True, exist_ok=True)

    metrics_df.to_csv(sum_path / "per_run_metrics.csv", index=False)
    agg_df.to_csv(sum_path / "summary_by_config.csv", index=False)
    paired_df.to_csv(sum_path / "paired_vs_fifo.csv", index=False)
    if not paired_rr_df.empty:
        paired_rr_df.to_csv(sum_path / "paired_vs_rr.csv", index=False)
    parity_df.to_csv(sum_path / "parity_audit.csv", index=False)
    md_path = write_markdown_summary(
        agg_df,
        paired_df,
        parity_df,
        sum_path / "analysis_summary.md",
        metrics_df,
        paired_vs_rr_df=paired_rr_df,
    )

    # Generate all 6 core RQ1-RQ4 figures per slice; add PS-RR comparative figures (B-G) when ps_rr is present
    has_ps_rr = "ps_rr" in set(metrics_df["policy"].unique())
    generated_figs: list[str] = []
    by_slice: dict[tuple[str, str, str, int], list[RunBundle]] = {}
    for b in bundles:
        by_slice.setdefault((b.env, b.model_profile, b.workload_profile, b.concurrency), []).append(b)

    for (s_env, s_model, s_wl, s_conc), slice_bundles in sorted(by_slice.items()):
        tag = f"{s_env}_{s_model}_{s_wl}_c{s_conc}"
        title_suffix = f"{s_model} | {s_wl} (C={s_conc}, {s_env})"
        sub_agg = agg_df[
            (agg_df["env"] == s_env)
            & (agg_df["model_profile"] == s_model)
            & (agg_df["workload_profile"] == s_wl)
            & (agg_df["concurrency"] == s_conc)
        ]

        fig_calls = [
            plot_power_temp_trajectories(
                slice_bundles, fig_path / f"{tag}_power_temp.png", title_suffix=title_suffix
            ),
            plot_energy_comparison(
                sub_agg, fig_path / f"{tag}_energy_bars.png", title_suffix=title_suffix
            ),
            plot_energy_latency_pareto(
                sub_agg, fig_path / f"{tag}_energy_latency_pareto.png", title_suffix=title_suffix
            ),
            plot_throttling_and_clocks(
                slice_bundles, sub_agg, fig_path / f"{tag}_throttling_clocks.png", title_suffix=title_suffix
            ),
            plot_latency_cdf_and_fairness(
                slice_bundles, sub_agg, fig_path / f"{tag}_latency_fairness.png", title_suffix=title_suffix
            ),
            plot_scheduling_gantt(
                slice_bundles, fig_path / f"{tag}_scheduling_gantt.png", title_suffix=title_suffix
            ),
        ]
        if has_ps_rr:
            fig_calls.extend(
                [
                    plot_synchronized_power_density_timeline(
                        slice_bundles, fig_path / f"{tag}_sync_power_density.png", title_suffix=title_suffix
                    ),
                    plot_peak_power_vs_ttft_pareto(
                        sub_agg, fig_path / f"{tag}_peak_power_ttft_pareto.png", title_suffix=title_suffix
                    ),
                    plot_power_dynamics_summary(
                        sub_agg, fig_path / f"{tag}_power_dynamics.png", title_suffix=title_suffix
                    ),
                ]
            )
            if s_wl == "mixed_short_long":
                fig_calls.append(
                    plot_mixed_short_long_breakdown(
                        slice_bundles, fig_path / f"{tag}_short_long_breakdown.png", title_suffix=title_suffix
                    )
                )
        for p in fig_calls:
            if p is not None:
                generated_figs.append(str(p))

    # Cross-concurrency PS-RR comparative figures per (env, model_profile, workload_profile)
    if has_ps_rr:
        for (s_env, s_model, s_wl), grp_agg in agg_df.groupby(
            ["env", "model_profile", "workload_profile"], sort=True
        ):
            wl_tag = f"{s_env}_{s_model}_{s_wl}"
            wl_title = f"{s_model} | {s_wl} ({s_env})"
            p_conc = plot_peak_power_vs_concurrency(
                grp_agg, fig_path / f"{wl_tag}_peak_power_vs_concurrency.png", title_suffix=wl_title
            )
            if p_conc is not None:
                generated_figs.append(str(p_conc))

            grp_metrics = metrics_df[
                (metrics_df["env"] == s_env)
                & (metrics_df["model_profile"] == s_model)
                & (metrics_df["workload_profile"] == s_wl)
            ]
            p_beh = plot_ps_rr_scheduling_behavior(
                grp_metrics, fig_path / f"{wl_tag}_ps_rr_behavior.png", title_suffix=wl_title
            )
            if p_beh is not None:
                generated_figs.append(str(p_beh))

    print(
        f"Analyzed {len(bundles)} runs across {len(by_slice)} configuration slice(s). "
        f"Generated {len(generated_figs)} figure(s) in {fig_path}; summary in {md_path}."
    )
    return {
        "n_runs": len(bundles),
        "n_slices": len(by_slice),
        "parity_all_ok": bool(parity_df["parity_ok"].all()) if not parity_df.empty else True,
        "summary_md": str(md_path),
        "figures": generated_figs,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Analyze raw GPU scheduling runs and generate figures (M6)")
    parser.add_argument("--raw-dir", default=str(_REPO_ROOT / "results" / "raw"))
    parser.add_argument("--figures-dir", default=str(_REPO_ROOT / "results" / "figures"))
    parser.add_argument("--summary-dir", default=None)
    parser.add_argument("--env", default=None, choices=["local", "cloud", "final"])
    parser.add_argument("--campaign", help="Select one campaign_id from campaign_*.json")
    parser.add_argument("--model", default=None, help="Filter by model_profile")
    parser.add_argument("--workload", default=None, help="Filter by workload_profile")
    parser.add_argument("--concurrency", type=int, default=None, help="Filter by concurrency")
    args = parser.parse_args(argv)

    run_analysis(
        raw_dir=args.raw_dir,
        figures_dir=args.figures_dir,
        summary_dir=args.summary_dir,
        env=args.env,
        model_profile=args.model,
        workload_profile=args.workload,
        concurrency=args.concurrency,
        campaign_id=args.campaign,
    )


if __name__ == "__main__":
    main()
