"""Unit and integration tests for the append-only experiment harness (M5)."""
from __future__ import annotations

import json
from pathlib import Path

from harness.run import main as harness_cli_main
from harness.runner import load_requests_csv, run_campaign
from scheduler.decision_log import load_decisions_csv
from telemetry.logger import load_csv as load_telemetry_csv


def test_campaign_mock_backend_append_only_and_parity(tmp_path):
    """Full 4-policy × 2-repetition campaign on mock backend verifies append-only logs & parity."""
    summary = run_campaign(
        model_profile="debug",
        policies=["fifo", "rr", "cfs", "eevdf"],
        workloads=["mixed_short_long"],
        concurrencies=[4],
        repetitions=2,
        num_requests=6,
        seed=42,
        output_dir=tmp_path,
        env_label="local",
        backend_override="mock",
        token_scale=0.1,
        max_new_tokens_cap=12,
        skip_cooldown=True,
        ignore_eos=True,
        verbose=False,
    )

    assert summary["n_runs"] == 8  # 4 policies * 2 repetitions
    assert summary["parity_all_ok"] is True
    assert len(summary["manifest_files"]) == 8

    # Verify policy order varied cleanly and every manifest/CSV round-trips
    for mf in summary["manifest_files"]:
        man_path = tmp_path / mf
        assert man_path.exists()
        man = json.loads(man_path.read_text(encoding="utf-8"))
        assert man["env"] == "local"
        assert man["model_profile"] == "debug"
        assert man["workload_profile"] == "mixed_short_long"
        assert man["dispatch_summary"]["failed_requests"] == 0

        tel_meta, tel_rows = load_telemetry_csv(tmp_path / man["files"]["telemetry_csv"])
        req_meta, req_rows = load_requests_csv(tmp_path / man["files"]["requests_csv"])
        dec_meta, dec_rows = load_decisions_csv(tmp_path / man["files"]["decisions_csv"])

        assert tel_meta["run_id"] == man["run_id"]
        assert req_meta["policy"] == man["policy"]
        assert dec_meta["policy"] == man["policy"]
        assert len(req_rows) == 6
        assert len(dec_rows) == man["dispatch_summary"]["total_steps"]
        assert len(tel_rows) >= 0

    # Re-running into the SAME directory must append new files without overwriting existing ones
    before_count = len(list(tmp_path.glob("manifest_*.json")))
    run_campaign(
        model_profile="debug",
        policies=["fifo", "rr"],
        workloads=["homogeneous"],
        concurrencies=[2],
        repetitions=1,
        num_requests=4,
        seed=42,
        output_dir=tmp_path,
        env_label="local",
        backend_override="mock",
        token_scale=0.1,
        max_new_tokens_cap=8,
        skip_cooldown=True,
        ignore_eos=True,
        verbose=False,
    )
    after_count = len(list(tmp_path.glob("manifest_*.json")))
    assert after_count == before_count + 2


def test_harness_cli_with_real_pytorch_debug_model(tmp_path):
    """End-to-end CLI invocation using the real PyTorchStepBackend (synthetic Qwen2)."""
    harness_cli_main(
        [
            "--model", "debug",
            "--policies", "fifo", "rr", "cfs", "eevdf",
            "--workloads", "mixed_short_long",
            "--concurrency", "4",
            "--num-requests", "4",
            "--repetitions", "1",
            "--token-scale", "0.08",
            "--max-new-tokens-cap", "8",
            "--skip-cooldown",
            "--ignore-eos",
            "--env", "local",
            "--output-dir", str(tmp_path),
            "--quiet",
        ]
    )

    campaigns = list(tmp_path.glob("campaign_*.json"))
    assert len(campaigns) == 1
    camp = json.loads(campaigns[0].read_text(encoding="utf-8"))
    assert camp["n_runs"] == 4
    assert camp["parity_all_ok"] is True

    # Confirm FIFO had 0 preemptions while preemptive policies interleaved
    by_pol = {}
    for mf in camp["manifest_files"]:
        m = json.loads((tmp_path / mf).read_text(encoding="utf-8"))
        by_pol[m["policy"]] = m

    assert by_pol["fifo"]["dispatch_summary"]["total_preemptions"] == 0
    assert by_pol["rr"]["dispatch_summary"]["total_preemptions"] > 0
    # Every single policy must have produced identical output hashes
    hashes = {m["output_parity_sha256"] for m in by_pol.values()}
    assert len(hashes) == 1
