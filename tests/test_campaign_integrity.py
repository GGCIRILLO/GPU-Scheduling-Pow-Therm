"""Regression cases for legacy and current campaign validation."""
import json

import pytest

from analysis.load import load_raw_directory
from analysis.metrics import build_metrics_table
from analysis.stats import aggregate_by_config, paired_comparison_vs_fifo, verify_cross_policy_parity
from harness import runner
from telemetry import cpu_telemetry


@pytest.fixture
def campaign(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "collect_metadata", lambda **kw: {
        "config_hash": "cfg", "git_commit": "abc", "hostname": "test", "gpu_name": "none"
    })
    return runner.run_campaign(
        model_profile="debug", policies=["fifo", "rr"], workloads=["homogeneous"],
        concurrencies=[2], repetitions=1, num_requests=2, seed=42, output_dir=tmp_path,
        backend_override="mock", max_new_tokens_cap=4, skip_cooldown=True, verbose=False,
    )


def test_legacy_index_and_missing_file(tmp_path, campaign):
    for name in campaign["manifest_files"]:
        path = tmp_path / name
        man = json.loads(path.read_text())
        assert man.pop("campaign_id") == campaign["campaign_id"]
        man.pop("run_options")
        man["schema_version"] = "1.0"
        path.write_text(json.dumps(man))
    runs = load_raw_directory(tmp_path, campaign_id=campaign["campaign_id"])
    assert verify_cross_policy_parity(runs).parity_ok.all()
    assert not verify_cross_policy_parity(runs[:1]).parity_ok.any()
    assert not verify_cross_policy_parity(runs + runs[:1]).parity_ok.any()
    path.unlink()
    with pytest.raises(ValueError, match="indexed manifest"):
        load_raw_directory(tmp_path)


def test_reject_incomplete_incompatible_and_duplicate_runs(tmp_path, campaign):
    runs = load_raw_directory(tmp_path)
    df = build_metrics_table(runs)
    assert df.arrival_ttft_p95_s.notna().all()
    for compare in (aggregate_by_config, paired_comparison_vs_fifo):
        with pytest.raises(ValueError, match="Duplicate"):
            compare(build_metrics_table(runs + runs[:1]))
        with pytest.raises(ValueError, match="Missing"):
            compare(df.iloc[:1])
        for col in ("config_hash", "campaign_id", "workload_spec_sha256", "seed"):
            changed = df.copy()
            changed.loc[0, col] = 123 if col == "seed" else "other"
            with pytest.raises(ValueError, match="Incompatible"):
                compare(changed)
    original = runs[0].requests_df.loc[0, "output_sha256"]
    runs[0].requests_df.loc[0, "output_sha256"] = "corrupted"
    assert not verify_cross_policy_parity(runs).parity_ok.any()
    runs[0].requests_df.loc[0, "output_sha256"] = original
    runs[0].manifest["output_parity_sha256"] = None
    assert not verify_cross_policy_parity(runs).parity_ok.any()
    runs[0].requests_df.loc[0, "state"] = "failed"
    with pytest.raises(ValueError, match="Incomplete"):
        aggregate_by_config(build_metrics_table(runs))


def test_unreadable_measurements_and_disabled_throttle(tmp_path, campaign, monkeypatch):
    monkeypatch.setattr(cpu_telemetry, "_SYS_POWERCAP", tmp_path)
    assert not cpu_telemetry.rapl_available()
    runs = load_raw_directory(tmp_path)
    for run in runs:
        run.manifest["throttle_logging"] = False
        run.requests_df.loc[1, "arrival_time_s"] = 1.0
    df = build_metrics_table(runs)
    assert df.sw_power_cap_s.isna().all()
    assert df.arrival_ttft_p95_s.isna().all()


def test_final_cooldown_and_process_checks(tmp_path, monkeypatch):
    from engine.mock_backend import MockInferenceBackend
    backend = MockInferenceBackend()
    monkeypatch.setattr(backend, "model_info", lambda: {"device": "cuda"})
    monkeypatch.setattr(runner, "check_competing_gpu_processes", lambda **kw: None)
    monkeypatch.setattr(runner, "wait_for_cooldown", lambda **kw: {
        "success": False, "nvml_available": True, "final_temp_c": 80,
    })
    def attempt(strict):
        runner.run_single_experiment(backend, {}, "baseline", None, "fifo", 1, 0,
                                     tmp_path, env_label="final", strict_exclusive_gpu=strict)

    with pytest.raises(RuntimeError, match="exclusive"):
        attempt(True)
    with pytest.raises(RuntimeError, match="cooldown"):
        attempt(False)
    assert not list(tmp_path.iterdir())
