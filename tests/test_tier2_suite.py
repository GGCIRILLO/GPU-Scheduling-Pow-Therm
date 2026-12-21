"""Unit and MockBackend integration tests for the Tier 2 liquid validation suite."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from harness.runner import build_backend, load_config
from scripts.analyze_tier2 import analyze_tier2
from scripts.run_tier2_liquid import (
    GpuPowerLimitGuard,
    build_poisson_workload,
    run_exp_2a,
    run_exp_2b,
    run_exp_2c,
)
from workload.generate import generate_workload


def test_gpu_power_limit_guard_restores_on_normal_and_exception() -> None:
    with GpuPowerLimitGuard(device_id=0, default_watts=200, dry_run=True) as guard:
        assert guard.query_current_watts() == 200
        assert guard.set_limit_watts(160) == "dry_run"
        assert guard.query_current_watts() == 160
    assert guard.history == [160, 200]

    guard2 = GpuPowerLimitGuard(device_id=0, default_watts=200, dry_run=True)
    with pytest.raises(RuntimeError, match="boom"):
        with guard2:
            guard2.set_limit_watts(160)
            raise RuntimeError("boom")
    assert guard2.history == [160, 200]


def test_build_poisson_workload_monotonic_arrivals() -> None:
    base = generate_workload("homogeneous", num_requests=12, seed=42)
    pois = build_poisson_workload(base, arrival_rate_rps=5.0, seed=99, label_suffix="poisson_u80")
    assert pois.profile == "homogeneous_poisson_u80"
    assert len(pois.requests) == 12
    times = [r.arrival_time_s for r in pois.requests]
    assert times[0] == 0.0
    assert times[-1] > 0.0
    assert times == sorted(times)


def test_tier2_end_to_end_mock_suite_and_analyzer(tmp_path: Path) -> None:
    cfg = load_config()
    cfg["models"]["debug"]["max_kv_cache_gb"] = 4.0
    model_cfg = dict(cfg["models"]["debug"])
    model_cfg["mock_prefill_ms_per_token"] = 0.0
    model_cfg["mock_decode_ms_per_token"] = 0.0
    backend = build_backend(cfg["engine"], model_cfg, backend_override="mock")

    raw_root = tmp_path / "raw_tier2"
    sum_dir = tmp_path / "summary_tier2"
    fig_dir = tmp_path / "figures_tier2"

    # 2A: Hardware power cap head-to-head (dry-run power guard)
    m2a = run_exp_2a(
        backend, cfg, raw_root, "debug", reps=2, seed=42,
        env_label="local", skip_cooldown=True, cooldown_target_c=None,
        power_cap_w=160, default_tdp_w=200, dry_run_power=True,
        num_requests=8, token_scale=0.1,
    )
    assert len(m2a) == 8  # 2 reps x 4 conditions
    assert len({m["output_parity_sha256"] for m in m2a}) == 1
    assert {m["run_options"]["hardware_power_limit_w"] for m in m2a} == {160, 200}

    # 2B: Mechanism ablation (check exact PS-RR config flags propagated to manifests)
    m2b = run_exp_2b(
        backend, cfg, raw_root, "debug", reps=2, seed=42,
        env_label="local", skip_cooldown=True, cooldown_target_c=None,
        num_requests=8, token_scale=0.1,
    )
    assert len(m2b) == 8
    assert len({m["output_parity_sha256"] for m in m2b}) == 1
    by_var = {m["run_options"]["ablation_variant"]: m for m in m2b}
    assert by_var["ps_rr_1boot"]["ps_rr_config"]["bootstrap_max_prefill_burst"] is None
    assert by_var["ps_rr_1boot"]["ps_rr_config"]["symmetric_round_pacing"] is False
    assert by_var["ps_rr_nopace"]["ps_rr_config"]["bootstrap_max_prefill_burst"] == 4
    assert by_var["ps_rr_nopace"]["ps_rr_config"]["symmetric_round_pacing"] is False
    assert by_var["ps_rr_full"]["ps_rr_config"]["bootstrap_max_prefill_burst"] == 4
    assert by_var["ps_rr_full"]["ps_rr_config"]["symmetric_round_pacing"] is True

    # 2C: Open-loop Poisson arrival sweep (fast mock rate)
    m2c = run_exp_2c(
        backend, cfg, raw_root, "debug", reps=1, seed=42,
        env_label="local", skip_cooldown=True, cooldown_target_c=None,
        util_targets=[0.80], mean_service_s=0.01,
        num_requests=6, token_scale=0.1,
    )
    assert len(m2c) == 2
    assert all(m["real_time_arrivals"] is True for m in m2c)
    assert len({m["output_parity_sha256"] for m in m2c}) == 1

    # Analyzer runs cleanly across all three subdirectories
    df = analyze_tier2(raw_root, sum_dir, fig_dir)
    assert len(df) == 18
    assert (sum_dir / "per_run_metrics.csv").is_file()
    assert (sum_dir / "summary_by_condition.csv").is_file()
    parity = pd.read_csv(sum_dir / "parity_audit.csv")
    assert parity["parity_ok"].all()
