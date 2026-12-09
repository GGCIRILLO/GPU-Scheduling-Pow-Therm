"""Experiment orchestration harness and metadata collection (M5)."""
from harness.metadata import collect_metadata, config_hash, git_commit, gpu_name
from harness.runner import (
    build_backend,
    check_competing_gpu_processes,
    load_config,
    load_requests_csv,
    run_campaign,
    run_single_experiment,
    write_requests_csv,
)

__all__ = [
    "build_backend",
    "check_competing_gpu_processes",
    "collect_metadata",
    "config_hash",
    "git_commit",
    "gpu_name",
    "load_config",
    "load_requests_csv",
    "run_campaign",
    "run_single_experiment",
    "write_requests_csv",
]
