"""Tests for the versioned prompt bank and seeded workload generator (M5)."""
from __future__ import annotations

import pytest

from workload import WorkloadSpec, generate_workload, load_prompt_bank


def test_prompt_bank_has_all_length_buckets_and_increasing_lengths():
    version, digest, by_bucket = load_prompt_bank()
    assert version == "1.0.0"
    assert len(digest) == 16
    assert len(by_bucket["short"]) >= 8
    assert len(by_bucket["medium"]) >= 8
    assert len(by_bucket["long"]) >= 8

    mean_short = sum(len(p["text"]) for p in by_bucket["short"]) / len(by_bucket["short"])
    mean_med = sum(len(p["text"]) for p in by_bucket["medium"]) / len(by_bucket["medium"])
    mean_long = sum(len(p["text"]) for p in by_bucket["long"]) / len(by_bucket["long"])
    assert mean_short < mean_med < mean_long


@pytest.mark.parametrize("profile", ["homogeneous", "mixed_short_long", "bursty", "weighted"])
def test_workload_generation_is_strictly_deterministic(profile: str):
    w1 = generate_workload(profile=profile, num_requests=16, seed=42)
    w2 = generate_workload(profile=profile, num_requests=16, seed=42)
    w3 = generate_workload(profile=profile, num_requests=16, seed=99)

    assert w1.to_dict() == w2.to_dict()
    assert w1.spec_sha256 == w2.spec_sha256
    assert len(w1.requests) == 16
    # Different seed should alter ordering or values
    assert w1.to_dict() != w3.to_dict()


def test_mixed_short_long_places_long_request_first_and_has_both_classes():
    w = generate_workload("mixed_short_long", num_requests=10, seed=7)
    classes = [r.priority_class for r in w.requests]
    assert classes[0] == "long"
    assert "short" in classes and "long" in classes
    short_lens = [r.max_new_tokens for r in w.requests if r.priority_class == "short"]
    long_lens = [r.max_new_tokens for r in w.requests if r.priority_class == "long"]
    assert max(short_lens) < min(long_lens)


def test_bursty_has_discrete_burst_timestamps():
    w = generate_workload(
        "bursty",
        num_requests=12,
        seed=42,
        workload_cfg={"bursty": {"burst_size": 4, "inter_burst_s": 3.0, "max_new_tokens_range": [32, 64]}},
    )
    arrivals = [r.arrival_time_s for r in w.requests]
    assert arrivals == [0.0] * 4 + [3.0] * 4 + [6.0] * 4


def test_weighted_profile_assigns_heterogeneous_weights_and_slices():
    w = generate_workload("weighted", num_requests=12, seed=42)
    weights = {r.weight for r in w.requests}
    slices = {r.slice_tokens for r in w.requests}
    assert weights == {1.0, 2.0, 4.0}
    assert slices == {8, 16, 32}


def test_workload_json_roundtrip_and_fresh_requests(tmp_path):
    w = generate_workload("mixed_short_long", num_requests=8, seed=42)
    saved = w.save(tmp_path / "wl.json")
    loaded = WorkloadSpec.load(saved)
    assert loaded.to_dict() == w.to_dict()

    reqs_a = loaded.to_inference_requests()
    reqs_b = loaded.to_inference_requests()
    reqs_a[0].generated_token_ids.append(99)
    assert reqs_b[0].generated_token_ids == []


def test_unknown_profile_raises():
    with pytest.raises(ValueError, match="Unknown workload profile"):
        generate_workload("does_not_exist", num_requests=4, seed=1)
