"""Unit tests for request-level scheduling policies and decision logging (M4)."""
from __future__ import annotations

import math

import pytest

from engine.dispatcher import DecisionRecord, Dispatcher
from engine.mock_backend import MockInferenceBackend
from engine.request import InferenceRequest, RequestState
from scheduler import (
    CFSPolicy,
    EEVDFPolicy,
    FIFOPolicy,
    RoundRobinPolicy,
    create_policy,
    load_decisions_csv,
    write_decisions_csv,
)


def _make_req(
    rid: str,
    prompt_len: int = 8,
    max_new: int = 16,
    weight: float = 1.0,
    slice_tokens: int = 16,
    arrival_seq: int = 0,
) -> InferenceRequest:
    return InferenceRequest(
        request_id=rid,
        prompt_text="",
        prompt_token_ids=list(range(1, prompt_len + 1)),
        max_new_tokens=max_new,
        weight=weight,
        slice_tokens=slice_tokens,
        arrival_seq=arrival_seq,
    )


def test_factory_creates_all_four_policies():
    for name in ("fifo", "rr", "cfs", "eevdf"):
        p = create_policy(name)
        assert p.name == name
    with pytest.raises(ValueError):
        create_policy("nonexistent")


def test_fifo_run_to_completion_order_and_zero_preemptions():
    backend = MockInferenceBackend(vocab_size=64)
    backend.load_model({"model_id": "mock"})
    policy = FIFOPolicy(step_tokens=4)
    reqs = [_make_req(f"r{i}", prompt_len=8, max_new=12, arrival_seq=i) for i in range(3)]
    res = Dispatcher(backend, policy, prefill_chunk_size=8, max_concurrency=3).run(reqs)

    assert res.total_preemptions == 0
    order = [d.request_id for d in res.decisions]
    # All r0 steps appear before any r1 step, and all r1 before r2
    last_r0 = max(i for i, x in enumerate(order) if x == "r0")
    first_r1 = min(i for i, x in enumerate(order) if x == "r1")
    last_r1 = max(i for i, x in enumerate(order) if x == "r1")
    first_r2 = min(i for i, x in enumerate(order) if x == "r2")
    assert last_r0 < first_r1
    assert last_r1 < first_r2


def test_round_robin_hand_computed_interleaving():
    policy = RoundRobinPolicy(quantum_tokens=4)
    r0 = _make_req("r0", arrival_seq=0)
    r1 = _make_req("r1", arrival_seq=1)
    r2 = _make_req("r2", arrival_seq=2)
    for r in (r0, r1, r2):
        policy.on_arrival(r)

    picked = []
    for _ in range(6):
        req, q = policy.pick_next()
        assert q == 4
        picked.append(req.request_id)
        policy.on_step_done(req, 4, "decode")

    assert picked == ["r0", "r1", "r2", "r0", "r1", "r2"]


def test_cfs_weighted_proportional_share_and_late_arrival_placement():
    policy = CFSPolicy(base_weight=1024.0, min_granularity_tokens=4, prefill_token_cost=1.0)
    heavy = _make_req("heavy", weight=4.0, arrival_seq=0)
    light = _make_req("light", weight=1.0, arrival_seq=1)
    policy.on_arrival(heavy)
    policy.on_arrival(light)

    counts = {"heavy": 0, "light": 0}
    for _ in range(50):
        req, q = policy.pick_next()
        counts[req.request_id] += q
        policy.on_step_done(req, q, "decode")

    # 4:1 weight ratio -> heavy should receive ~4x the tokens of light
    ratio = counts["heavy"] / counts["light"]
    assert 3.5 <= ratio <= 4.5

    # Late arrival should be placed at min_vruntime (not 0), avoiding starvation of existing tasks
    late = _make_req("late", weight=1.0, arrival_seq=2)
    policy.on_arrival(late)
    assert late.vruntime == pytest.approx(policy.min_vruntime)
    assert late.vruntime > 0.0


def test_eevdf_zero_lag_conservation_and_short_slice_priority():
    policy = EEVDFPolicy(base_weight=1024.0, default_slice_tokens=16, prefill_token_cost=1.0)
    # Same weight, different slice -> short-slice request gets earlier virtual deadline
    short_slice = _make_req("short", weight=1.0, slice_tokens=4, arrival_seq=0)
    long_slice = _make_req("long", weight=1.0, slice_tokens=16, arrival_seq=1)
    policy.on_arrival(long_slice)  # arrives first, but has larger slice
    policy.on_arrival(short_slice)

    # Step 1: both eligible (lag=0), short has deadline 4*1024 < 16*1024 -> short picked first!
    chosen1, q1 = policy.pick_next()
    assert chosen1.request_id == "short"
    assert q1 == 4
    policy.on_step_done(chosen1, q1, "decode")

    # Exact zero-sum lag conservation
    assert short_slice.lag + long_slice.lag == pytest.approx(0.0, abs=1e-9)
    assert short_slice.lag < 0.0
    assert long_slice.lag > 0.0
    assert not policy.is_eligible(short_slice)
    assert policy.is_eligible(long_slice)

    # Step 2: only long_slice is eligible -> long runs its 16-token slice
    chosen2, q2 = policy.pick_next()
    assert chosen2.request_id == "long"
    assert q2 == 16
    policy.on_step_done(chosen2, q2, "decode")
    assert short_slice.lag + long_slice.lag == pytest.approx(0.0, abs=1e-9)

    # Now short_slice is strongly eligible (lag > 0) and catches up over multiple 4-token slices
    chosen3, _ = policy.pick_next()
    assert chosen3.request_id == "short"


def test_eevdf_weighted_share_and_no_starvation():
    policy = EEVDFPolicy(base_weight=1024.0, default_slice_tokens=8, prefill_token_cost=1.0)
    reqs = [
        _make_req("w1", weight=1.0, slice_tokens=8, arrival_seq=0),
        _make_req("w2", weight=2.0, slice_tokens=8, arrival_seq=1),
        _make_req("w4", weight=4.0, slice_tokens=8, arrival_seq=2),
    ]
    for r in reqs:
        policy.on_arrival(r)

    served = {r.request_id: 0 for r in reqs}
    for _ in range(70):
        req, q = policy.pick_next()
        served[req.request_id] += q
        policy.on_step_done(req, q, "decode")
        # Lag sum must stay zero at every single step
        assert sum(r.lag for r in reqs) == pytest.approx(0.0, abs=1e-6)

    assert all(v > 0 for v in served.values())  # no starvation
    assert served["w4"] > served["w2"] > served["w1"]
    assert 1.7 <= served["w2"] / served["w1"] <= 2.4
    assert 3.4 <= served["w4"] / served["w1"] <= 4.6


def test_eevdf_departure_preserves_eligibility():
    policy = EEVDFPolicy(base_weight=1024.0, default_slice_tokens=8, prefill_token_cost=1.0)
    r0 = _make_req("r0", weight=1.0, slice_tokens=8, arrival_seq=0)
    r1 = _make_req("r1", weight=1.0, slice_tokens=8, arrival_seq=1)
    r2 = _make_req("r2", weight=1.0, slice_tokens=8, arrival_seq=2)
    for r in (r0, r1, r2):
        policy.on_arrival(r)

    chosen, q = policy.pick_next()
    policy.on_step_done(chosen, q, "decode")
    # Complete one of the requests that still had positive lag
    policy.on_complete(r2)
    # Remaining active requests must stay zero-lag balanced and have an eligible candidate
    remaining = [r for r in (r0, r1) if r is not r2]
    assert sum(r.lag for r in remaining) == pytest.approx(0.0, abs=1e-9)
    assert any(policy.is_eligible(r) for r in remaining)
    nxt = policy.pick_next()
    assert nxt is not None


def test_decision_log_csv_roundtrip(tmp_path):
    decisions = [
        DecisionRecord(
            t_ns=1_000_000,
            rel_t_s=0.001,
            step_idx=1,
            policy="eevdf",
            request_id="req_0",
            phase="prefill",
            quantum_tokens=16,
            tokens_processed=16,
            tokens_generated=1,
            step_elapsed_s=0.012,
            queue_len=4,
            vruntime=4096.0,
            virtual_deadline=20480.0,
            lag=-3.0,
            avg_vruntime=1024.0,
            vram_allocated_mb=512.5,
            kv_cache_mb=12.25,
            preempted_prev=False,
            completed=False,
        )
    ]
    out = tmp_path / "decisions.csv"
    write_decisions_csv(decisions, out, metadata={"policy": "eevdf", "seed": 42})
    meta, rows = load_decisions_csv(out)

    assert meta["policy"] == "eevdf"
    assert meta["seed"] == "42"
    assert meta["n_decisions"] == "1"
    assert len(rows) == 1
    assert rows[0]["request_id"] == "req_0"
    assert rows[0]["phase"] == "prefill"
    assert math.isclose(float(rows[0]["lag"]), -3.0, abs_tol=1e-6)


def test_eevdf_logs_coherent_before_and_after_state(tmp_path):
    backend = MockInferenceBackend()
    policy = EEVDFPolicy(min_granularity_tokens=4)
    result = Dispatcher(backend, policy).run([_make_req("a", slice_tokens=1), _make_req("b")])
    path = write_decisions_csv(result.decisions, tmp_path / "decisions.csv")
    _, rows = load_decisions_csv(path)
    first = rows[0]
    assert float(first["lag"]) == float(first["vruntime"]) == 0
    assert float(first["virtual_deadline"]) == 4 * policy.base_weight
    assert float(first["lag_after"]) < 0
    assert float(first["avg_vruntime_after"]) == float(rows[1]["avg_vruntime"])
    assert all(float(row["lag"]) >= -1e-6 for row in rows)
    with pytest.raises(FileExistsError):
        write_decisions_csv(result.decisions, path)
