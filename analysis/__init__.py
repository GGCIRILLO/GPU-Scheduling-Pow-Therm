"""Post-processing analysis, statistics, and publication plotting package (M6)."""
from analysis.load import RunBundle, load_raw_directory, load_run_bundle
from analysis.metrics import build_metrics_table, compute_run_metrics, jain_fairness_index
from analysis.stats import (
    aggregate_by_config,
    mean_std_ci95,
    paired_comparison_vs_fifo,
    verify_cross_policy_parity,
)

__all__ = [
    "RunBundle",
    "aggregate_by_config",
    "build_metrics_table",
    "compute_run_metrics",
    "jain_fairness_index",
    "load_raw_directory",
    "load_run_bundle",
    "mean_std_ci95",
    "paired_comparison_vs_fifo",
    "verify_cross_policy_parity",
]
