"""Comprehensive deterministic unit, parity, and end-to-end tests for PS-RR (Spec Section 12).

Covers all 30+ functional invariants:
- Bootstrap selection, tie-breaking, round-boundary gating, density-interleaved cooling
- Exact sliding-window prefill density (full-window startup denominator, partial overlaps,
  interval expiry, idle decay, zero-duration/monotonic edge cases)
- Logical RR rounds (strictly one turn per runnable request, order preservation across
  rounds independent of physical promotions, new arrivals joining next round)
- Density-triggered decode promotion & work-conserving fallback (promotion_unavailable)
- Scarcity-guarded symmetric within-round pacing (Wave-2 / front-loaded decoder handling)
- All-decode & bootstrap-disabled degeneracies matching ordinary RR
- Exact RR decode quantum preservation, service-unit accounting, invalid config rejection
- Per-request (phase, tokens_processed, tokens_generated) step-sequence conservation vs RR
- Additive PS-RR decision-log CSV serialization & V1 23-column backward compatibility
- MockInferenceBackend output parity + KV cleanup + end-to-end harness & analysis pipeline
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from analysis.load import load_raw_directory
from analysis.metrics import build_metrics_table
from analysis.run import run_analysis
from analysis.stats import paired_comparison_vs_fifo, verify_cross_policy_parity
from engine.dispatcher import Dispatcher
from engine.mock_backend import MockInferenceBackend
from engine.request import InferenceRequest, RequestState
from harness.runner import run_campaign
from scheduler import (
    PowerShapingRoundRobinPolicy,
    RoundRobinPolicy,
    create_policy,
    load_decisions_csv,
    write_decisions_csv,
)


class FakeClock:
    """Deterministic controllable monotonic clock (seconds) for unit tests."""

    def __init__(self, start: float = 0.0) -> None:
        self.t = float(start)

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> float:
        self.t += float(dt)
        return self.t


def _make_req(
    rid: str,
    prompt_len: int = 20,
    max_new: int = 8,
    prefill_pos: int = 0,
    generated: int = 0,
    arrival_seq: int = 0,
) -> InferenceRequest:
    req = InferenceRequest(
        request_id=rid,
        prompt_text="",
        prompt_token_ids=[((i * 7 + 3) % 100) + 1 for i in range(prompt_len)],
        max_new_tokens=max_new,
        arrival_seq=arrival_seq,
    )
    req.prompt_pos = prefill_pos
    if generated > 0:
        req.generated_token_ids = [1] * generated
    if prefill_pos >= prompt_len:
        req.state = RequestState.DECODING
    elif prefill_pos > 0:
        req.state = RequestState.PREFILLING
    return req


def _step_fake(
    policy: PowerShapingRoundRobinPolicy,
    clock: FakeClock,
    prefill_chunk: int,
    prefill_dt: float = 0.050,
    decode_dt: float = 0.500,
) -> tuple[InferenceRequest, str, dict]:
    """Execute one deterministic synthetic step on ``policy`` with controlled clock."""
    pick = policy.pick_next()
    assert pick is not None
    req, quantum = pick
    meta = dict(policy.snapshot_state(req))
    phase = req.current_phase
    if phase == "prefill":
        toks = min(prefill_chunk, req.remaining_prefill_tokens)
        req.prompt_pos += toks
        if req.prompt_pos >= req.prompt_len:
            req.generated_token_ids.append(1)
            if len(req.generated_token_ids) >= req.max_new_tokens:
                req.state = RequestState.COMPLETED
            else:
                req.state = RequestState.DECODING
        else:
            req.state = RequestState.PREFILLING
        clock.advance(prefill_dt)
        policy.on_step_done(req, toks, "prefill")
    else:
        rem = req.max_new_tokens - len(req.generated_token_ids)
        toks = min(quantum, rem)
        req.generated_token_ids.extend([1] * toks)
        if len(req.generated_token_ids) >= req.max_new_tokens:
            req.state = RequestState.COMPLETED
        clock.advance(decode_dt)
        policy.on_step_done(req, toks, "decode")
    if req.is_finished:
        policy.on_complete(req)
    return req, phase, meta


# ---------------------------------------------------------------------------
# 1-4: Empty queue, single request, bootstrap selection & gating
# ---------------------------------------------------------------------------

def test_01_empty_queue_returns_none():
    pol = PowerShapingRoundRobinPolicy()
    assert pol.active_count() == 0
    assert pol.pick_next() is None


def test_02_single_request_runs_to_completion_without_bootstrap():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4, prefill_chunk_size=10, window_ms=500, prefill_density_threshold=0.40, clock=clk
    )
    r = _make_req("r0", prompt_len=25, max_new=6)
    pol.on_arrival(r)

    modes = []
    while pol.active_count() > 0:
        _, _, meta = _step_fake(pol, clk, prefill_chunk=10)
        modes.append(meta["scheduling_mode"])

    assert r.is_finished
    assert pol.bootstrap_steps == 0
    assert all(m == "normal" for m in modes)


def test_03_bootstrap_selects_fewest_chunks_and_breaks_ties_by_arrival():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500,
        prefill_density_threshold=0.40,
        bootstrap_enabled=True,
        bootstrap_max_prefill_burst=None,
        clock=clk,
    )
    r_long = _make_req("long", prompt_len=35, max_new=8, arrival_seq=0)    # 4 chunks
    r_short_a = _make_req("short_a", prompt_len=15, max_new=8, arrival_seq=1)  # 2 chunks (arrived earlier)
    r_short_b = _make_req("short_b", prompt_len=18, max_new=8, arrival_seq=2)  # 2 chunks (arrived later)
    for r in (r_long, r_short_a, r_short_b):
        pol.on_arrival(r)

    # First two steps must bootstrap short_a (2 chunks, earlier arrival than short_b)
    req1, ph1, m1 = _step_fake(pol, clk, prefill_chunk=10)
    req2, ph2, m2 = _step_fake(pol, clk, prefill_chunk=10)
    assert (req1.request_id, ph1, m1["scheduling_mode"]) == ("short_a", "prefill", "bootstrap")
    assert (req2.request_id, ph2, m2["scheduling_mode"]) == ("short_a", "prefill", "bootstrap")
    assert r_short_a.current_phase == "decode"
    assert pol.bootstrap_steps == 2

    # Bootstrap decoder must be placed late (at the back) in the initial logical round
    req3, ph3, m3 = _step_fake(pol, clk, prefill_chunk=10)
    assert req3.request_id == "long"
    assert m3["scheduling_mode"] == "normal"


def test_04_bootstrap_does_not_trigger_when_decoder_exists_in_single_mode():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500,
        prefill_density_threshold=0.50,
        bootstrap_enabled=True,
        bootstrap_max_prefill_burst=None,
        symmetric_round_pacing=False,
        clock=clk,
    )
    dec = _make_req("dec", prompt_len=10, max_new=8, prefill_pos=10, generated=1)
    p1 = _make_req("p1", prompt_len=20, max_new=8)
    p2 = _make_req("p2", prompt_len=20, max_new=8)
    for r in (dec, p1, p2):
        pol.on_arrival(r)

    chosen, phase, meta = _step_fake(pol, clk, prefill_chunk=10)
    assert chosen.request_id == "dec"
    assert phase == "decode"
    assert meta["scheduling_mode"] == "normal"
    assert pol.bootstrap_steps == 0


# ---------------------------------------------------------------------------
# 5-9: Sliding-window prefill density mathematical properties
# ---------------------------------------------------------------------------

def test_05_density_uses_full_window_denominator_during_startup():
    clk = FakeClock(start=0.0)
    pol = PowerShapingRoundRobinPolicy(window_ms=500.0, prefill_density_threshold=0.50, clock=clk)
    r = _make_req("r0", prompt_len=40, max_new=8)
    pol.on_arrival(r)

    # Run a 50 ms prefill chunk starting at t=0.0 -> rho must be 50/500 = 0.10, NOT 1.0!
    _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.050)
    assert pol.current_prefill_density() == pytest.approx(0.10, abs=1e-9)


def test_06_partial_overlap_across_window_boundary():
    clk = FakeClock(start=0.0)
    pol = PowerShapingRoundRobinPolicy(window_ms=500.0, prefill_density_threshold=0.50, clock=clk)
    r = _make_req("r0", prompt_len=100, max_new=8)
    pol.on_arrival(r)

    # Prefill interval [0.000, 0.200] (200 ms)
    _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.200)
    assert pol.current_prefill_density(0.200) == pytest.approx(0.40, abs=1e-9)
    # At t=0.600, window is [0.100, 0.600] -> overlap with [0.000, 0.200] is 0.100s -> 0.100/0.500 = 0.20
    assert pol.current_prefill_density(0.600) == pytest.approx(0.20, abs=1e-9)


def test_07_expired_prefill_intervals_leave_window_cleanly():
    clk = FakeClock(start=10.0)
    pol = PowerShapingRoundRobinPolicy(window_ms=500.0, prefill_density_threshold=0.50, clock=clk)
    r = _make_req("r0", prompt_len=100, max_new=8)
    pol.on_arrival(r)

    _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.250)  # [10.0, 10.25]
    assert pol.current_prefill_density(10.25) == pytest.approx(0.50, abs=1e-9)
    # At t=10.75, window is [10.25, 10.75] -> fully expired
    assert pol.current_prefill_density(10.75) == pytest.approx(0.0, abs=1e-9)
    assert len(pol._prefill_intervals) == 0


def test_08_idle_time_reduces_prefill_density():
    clk = FakeClock(start=0.0)
    pol = PowerShapingRoundRobinPolicy(window_ms=1000.0, prefill_density_threshold=0.50, clock=clk)
    r = _make_req("r0", prompt_len=100, max_new=8)
    pol.on_arrival(r)

    _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.400)  # [0.0, 0.4] -> rho=0.40
    assert pol.current_prefill_density() == pytest.approx(0.40, abs=1e-9)
    clk.advance(0.800)  # t=1.2, window [0.2, 1.2], overlap [0.2, 0.4] = 0.2s -> rho=0.20
    assert pol.current_prefill_density() == pytest.approx(0.20, abs=1e-9)
    clk.advance(0.500)  # t=1.7, fully decayed
    assert pol.current_prefill_density() == pytest.approx(0.0, abs=1e-9)


def test_09_zero_duration_and_monotonic_edge_cases():
    clk = FakeClock(start=5.0)
    pol = PowerShapingRoundRobinPolicy(window_ms=500.0, prefill_density_threshold=0.40, clock=clk)
    r = _make_req("r0", prompt_len=20, max_new=8)
    pol.on_arrival(r)

    # Zero-duration prefill step must never produce NaN, negative, or >1 density
    _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.0)
    rho = pol.current_prefill_density()
    assert 0.0 <= rho <= 1.0
    assert rho == 0.0


# ---------------------------------------------------------------------------
# 10-18: Logical rounds, decode promotion, fallback, turn & order invariants
# ---------------------------------------------------------------------------

def test_10_below_threshold_follows_logical_rr_order():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500.0,
        prefill_density_threshold=0.50,
        bootstrap_enabled=False,
        symmetric_round_pacing=False,
        clock=clk,
    )
    reqs = [
        _make_req("p0", prompt_len=30, max_new=8),
        _make_req("p1", prompt_len=30, max_new=8),
        _make_req("d0", prompt_len=10, max_new=8, prefill_pos=10, generated=1),
    ]
    for r in reqs:
        pol.on_arrival(r)

    # Prefill chunks are 50 ms each -> after 2 chunks rho = 0.20 < 0.50, exact RR order!
    order = []
    for _ in range(3):
        r, _, meta = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.050, decode_dt=0.100)
        order.append((r.request_id, meta["promoted_decode"]))
    assert order == [("p0", False), ("p1", False), ("d0", False)]


def test_11_above_threshold_promotes_earliest_unserved_decode_in_round():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500.0,
        prefill_density_threshold=0.40,
        bootstrap_enabled=False,
        symmetric_round_pacing=False,
        clock=clk,
    )
    p0 = _make_req("p0", prompt_len=30, max_new=8)
    p1 = _make_req("p1", prompt_len=30, max_new=8)
    p2 = _make_req("p2", prompt_len=30, max_new=8)
    d0 = _make_req("d0", prompt_len=10, max_new=16, prefill_pos=10, generated=1)
    d1 = _make_req("d1", prompt_len=10, max_new=16, prefill_pos=10, generated=1)
    for r in (p0, p1, p2, d0, d1):
        pol.on_arrival(r)

    # Step 1: p0 runs 200 ms -> rho reaches 200/500 = 0.40 >= 0.40!
    r1, _, m1 = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.200)
    assert r1.request_id == "p0" and not m1["promoted_decode"]

    # Step 2: logical candidate is p1 (prefill), rho=0.40 >= 0.40 -> promotes earliest decoder d0!
    r2, _, m2 = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.200, decode_dt=0.500)
    assert r2.request_id == "d0"
    assert m2["promoted_decode"] is True
    assert m2["scheduling_mode"] == "promoted_decode"
    assert m2["original_rr_request_id"] == "p1"
    assert m2["promotion_unavailable"] is False

    # After 500 ms decode, rho dropped to 0.0 -> p1 runs next, then p2, then d1 (exact relative order!)
    r3, _, m3 = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.050)
    r4, _, m4 = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.050)
    r5, _, m5 = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.050)
    assert [r3.request_id, r4.request_id, r5.request_id] == ["p1", "p2", "d1"]
    assert all(not m["promoted_decode"] for m in (m3, m4, m5))


def test_12_candidate_already_decode_no_unnecessary_promotion():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500.0,
        prefill_density_threshold=0.30,
        bootstrap_enabled=False,
        symmetric_round_pacing=True,  # Even with symmetric pacing: 1 pref <= 2 dec -> no reorder!
        clock=clk,
    )
    d0 = _make_req("d0", prompt_len=10, max_new=12, prefill_pos=10, generated=1)
    d1 = _make_req("d1", prompt_len=10, max_new=12, prefill_pos=10, generated=1)
    p0 = _make_req("p0", prompt_len=30, max_new=12)
    for r in (d0, d1, p0):
        pol.on_arrival(r)

    r1, ph1, m1 = _step_fake(pol, clk, prefill_chunk=10)
    assert r1.request_id == "d0" and ph1 == "decode"
    assert m1["scheduling_mode"] == "normal"
    assert m1["promoted_decode"] is False


def test_13_density_high_but_no_decoder_runs_prefill_work_conserving():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500.0,
        prefill_density_threshold=0.30,
        bootstrap_enabled=False,
        clock=clk,
    )
    p0 = _make_req("p0", prompt_len=30, max_new=8)
    p1 = _make_req("p1", prompt_len=30, max_new=8)
    pol.on_arrival(p0)
    pol.on_arrival(p1)

    _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.200)  # rho = 0.40 >= 0.30
    r2, ph2, m2 = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.200)
    assert r2.request_id == "p1" and ph2 == "prefill"
    assert m2["promoted_decode"] is False
    assert m2["promotion_unavailable"] is True
    assert pol.total_promotion_unavailable == 1


def test_14_15_16_17_promoted_once_per_round_relative_and_cross_round_order_preserved():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500.0,
        prefill_density_threshold=0.30,
        bootstrap_enabled=False,
        symmetric_round_pacing=False,
        clock=clk,
    )
    # 4 requests: p0, p1, p2 (all multi-chunk), d0 (decode)
    reqs = [
        _make_req("p0", prompt_len=40, max_new=16),
        _make_req("p1", prompt_len=40, max_new=16),
        _make_req("p2", prompt_len=40, max_new=16),
        _make_req("d0", prompt_len=10, max_new=32, prefill_pos=10, generated=1),
    ]
    for r in reqs:
        pol.on_arrival(r)

    # Round 1: p0 (200ms -> rho=0.40) -> d0 promoted (500ms -> rho=0) -> p1 (50ms) -> p2 (50ms)
    r1_seq = []
    for _ in range(4):
        r, _, m = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.200 if not r1_seq else 0.050, decode_dt=0.500)
        r1_seq.append((r.request_id, m["logical_round_id"]))
    assert [x[0] for x in r1_seq] == ["p0", "d0", "p1", "p2"]
    assert all(x[1] == 1 for x in r1_seq)
    assert len({x[0] for x in r1_seq}) == 4  # Every runnable request exactly once

    # Round 2 must start again with p0 (logical order [p0, p1, p2, d0] preserved despite promotion of d0!)
    r_next, _, m_next = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.050, decode_dt=0.500)
    assert r_next.request_id == "p0"
    assert m_next["logical_round_id"] == 2


def test_18_new_arrivals_join_next_logical_round():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500.0,
        prefill_density_threshold=0.80,
        bootstrap_enabled=False,
        symmetric_round_pacing=False,
        clock=clk,
    )
    r0 = _make_req("r0", prompt_len=30, max_new=12)
    r1 = _make_req("r1", prompt_len=30, max_new=12)
    pol.on_arrival(r0)
    pol.on_arrival(r1)

    # Start Round 1 with r0
    got1, _, m1 = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.020)
    assert got1.request_id == "r0" and m1["logical_round_id"] == 1

    # New arrival r2 arrives mid-Round 1 -> must NOT run in Round 1
    r2 = _make_req("r2", prompt_len=30, max_new=12)
    pol.on_arrival(r2)

    got2, _, m2 = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.020)
    assert got2.request_id == "r1" and m2["logical_round_id"] == 1

    # Round 2 now includes [r0, r1, r2]
    r2_ids = []
    for _ in range(3):
        got, _, m = _step_fake(pol, clk, prefill_chunk=10, prefill_dt=0.020)
        assert m["logical_round_id"] == 2
        r2_ids.append(got.request_id)
    assert r2_ids == ["r0", "r1", "r2"]


def test_19_20_mid_round_completions_failures_and_no_mid_round_bootstrap():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500.0,
        prefill_density_threshold=0.40,
        bootstrap_enabled=True,
        bootstrap_max_prefill_burst=None,
        symmetric_round_pacing=False,
        clock=clk,
    )
    d0 = _make_req("d0", prompt_len=10, max_new=5, prefill_pos=10, generated=1)  # finishes in 1 decode step!
    p0 = _make_req("p0", prompt_len=30, max_new=8)
    p1 = _make_req("p1", prompt_len=30, max_new=8)
    for r in (d0, p0, p1):
        pol.on_arrival(r)

    # Round 1 begins: d0 runs & completes -> 0 decoders remain mid-round, but bootstrap must NOT fire mid-round!
    got1, _, m1 = _step_fake(pol, clk, prefill_chunk=10)
    assert got1.request_id == "d0" and d0.is_finished and m1["logical_round_id"] == 1

    # Simulate p0 failing externally (removed via on_complete)
    p0.state = RequestState.FAILED
    pol.on_complete(p0)

    # Remaining turn in Round 1 is p1 (normal mode, NOT mid-round bootstrap)
    got2, _, m2 = _step_fake(pol, clk, prefill_chunk=10)
    assert got2.request_id == "p1"
    assert m2["logical_round_id"] == 1
    assert m2["scheduling_mode"] == "normal"

    # Run p1 to completion (no infinite loop / starvation)
    steps = 0
    while pol.active_count() > 0:
        _step_fake(pol, clk, prefill_chunk=10)
        steps += 1
        assert steps < 50
    assert p1.is_finished


# ---------------------------------------------------------------------------
# 21-24: Degeneracies (all-decode, no-bootstrap), quantum & service accounting
# ---------------------------------------------------------------------------

def test_21_all_decode_matches_ordinary_rr():
    clk = FakeClock()
    ps = PowerShapingRoundRobinPolicy(quantum_tokens=4, prefill_chunk_size=10, window_ms=500.0, clock=clk)
    rr = RoundRobinPolicy(quantum_tokens=4)

    ps_reqs = [_make_req(f"r{i}", prompt_len=10, max_new=13, prefill_pos=10, generated=1) for i in range(4)]
    rr_reqs = [_make_req(f"r{i}", prompt_len=10, max_new=13, prefill_pos=10, generated=1) for i in range(4)]
    for r in ps_reqs:
        ps.on_arrival(r)
    for r in rr_reqs:
        rr.on_arrival(r)

    ps_trace, rr_trace = [], []
    while ps.active_count() > 0:
        r, ph, _ = _step_fake(ps, clk, prefill_chunk=10)
        ps_trace.append((r.request_id, ph))
    while rr.active_count() > 0:
        req, q = rr.pick_next()
        toks = min(q, req.max_new_tokens - len(req.generated_token_ids))
        req.generated_token_ids.extend([1] * toks)
        if len(req.generated_token_ids) >= req.max_new_tokens:
            req.state = RequestState.COMPLETED
        rr.on_step_done(req, toks, "decode")
        rr_trace.append((req.request_id, "decode"))
        if req.is_finished:
            rr.on_complete(req)

    assert ps_trace == rr_trace


def test_22_all_prefill_without_bootstrap_matches_ordinary_rr():
    clk = FakeClock()
    ps = PowerShapingRoundRobinPolicy(
        quantum_tokens=4,
        prefill_chunk_size=10,
        window_ms=500.0,
        prefill_density_threshold=0.20,
        bootstrap_enabled=False,
        symmetric_round_pacing=False,
        clock=clk,
    )
    rr = RoundRobinPolicy(quantum_tokens=4)

    ps_reqs = [_make_req(f"r{i}", prompt_len=30, max_new=1) for i in range(4)]
    rr_reqs = [_make_req(f"r{i}", prompt_len=30, max_new=1) for i in range(4)]
    for r in ps_reqs:
        ps.on_arrival(r)
    for r in rr_reqs:
        rr.on_arrival(r)

    ps_trace, rr_trace = [], []
    while ps.active_count() > 0:
        r, ph, _ = _step_fake(ps, clk, prefill_chunk=10, prefill_dt=0.200)
        ps_trace.append((r.request_id, ph))
    while rr.active_count() > 0:
        req, _ = rr.pick_next()
        toks = min(10, req.remaining_prefill_tokens)
        req.prompt_pos += toks
        if req.prompt_pos >= req.prompt_len:
            req.generated_token_ids.append(1)
            req.state = RequestState.COMPLETED
        rr.on_step_done(req, toks, "prefill")
        rr_trace.append((req.request_id, "prefill"))
        if req.is_finished:
            rr.on_complete(req)

    assert ps_trace == rr_trace


def test_23_24_decode_quantum_and_service_units_match_rr():
    backend = MockInferenceBackend(vocab_size=64, eos_token_id=None)
    backend.load_model({"model_id": "mock"})

    def _build_reqs():
        return [_make_req(f"req_{i}", prompt_len=30 + i * 11, max_new=25) for i in range(6)]

    rr_res = Dispatcher(backend, RoundRobinPolicy(quantum_tokens=7), prefill_chunk_size=12, max_concurrency=6).run(
        _build_reqs()
    )
    ps_res = Dispatcher(
        backend,
        PowerShapingRoundRobinPolicy(quantum_tokens=7, prefill_chunk_size=12, window_ms=500.0, prefill_density_threshold=0.30),
        prefill_chunk_size=12,
        max_concurrency=6,
    ).run(_build_reqs())

    # Every decode decision under PS-RR must carry exact RR quantum_tokens == 7
    assert all(d.quantum_tokens == 7 for d in ps_res.decisions if d.phase == "decode")
    # Per-request service units and output tokens must match RR identically
    rr_by_id = {r.request_id: r for r in rr_res.requests}
    ps_by_id = {r.request_id: r for r in ps_res.requests}
    for rid in rr_by_id:
        assert ps_by_id[rid].service_units == pytest.approx(rr_by_id[rid].service_units)
        assert ps_by_id[rid].generated_token_ids == rr_by_id[rid].generated_token_ids

    # Exact per-request ordered (phase, tokens_processed, tokens_generated) conservation!
    for rid in rr_by_id:
        rr_seq = [(d.phase, d.tokens_processed, d.tokens_generated) for d in rr_res.decisions if d.request_id == rid]
        ps_seq = [(d.phase, d.tokens_processed, d.tokens_generated) for d in ps_res.decisions if d.request_id == rid]
        assert ps_seq == rr_seq


# ---------------------------------------------------------------------------
# 25-27: Validation, factory registration, decision CSV backward compatibility
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "kwargs",
    [
        {"window_ms": 0.0},
        {"window_ms": -100.0},
        {"window_ms": float("nan")},
        {"prefill_density_threshold": 0.0},
        {"prefill_density_threshold": -0.1},
        {"prefill_density_threshold": 1.01},
        {"quantum_tokens": 0},
        {"prefill_chunk_size": 0},
        {"bootstrap_max_prefill_burst": 0},
    ],
)
def test_25_invalid_config_values_rejected(kwargs):
    with pytest.raises(ValueError):
        PowerShapingRoundRobinPolicy(**kwargs)


def test_25b_factory_rejects_mismatched_decode_quantum():
    with pytest.raises(ValueError, match="decode_quantum_tokens"):
        create_policy(
            "ps_rr",
            {
                "round_robin": {"quantum_tokens": 16},
                "power_shaping_rr": {"decode_quantum_tokens": 8},
            },
        )


def test_26_factory_registration_and_model_profile_resolution():
    for alias in ("ps_rr", "PS-RR", "power_shaping_rr"):
        pol = create_policy(alias)
        assert pol.name == "ps_rr"
        assert isinstance(pol, PowerShapingRoundRobinPolicy)

    # Existing policies untouched
    for existing in ("fifo", "rr", "cfs", "eevdf"):
        assert create_policy(existing).name == existing

    # Model-specific profile resolution
    sched_cfg = {
        "round_robin": {"quantum_tokens": 16},
        "model_profile": "baseline",
        "power_shaping_rr": {
            "window_ms": 500,
            "prefill_density_threshold": 0.40,
            "model_profiles": {
                "baseline": {"window_ms": 500, "prefill_density_threshold": 0.30},
                "stress": {"window_ms": 500, "prefill_density_threshold": 0.40},
            },
        },
    }
    p_base = create_policy("ps_rr", sched_cfg)
    assert p_base.prefill_density_threshold == pytest.approx(0.30)
    p_stress = create_policy("ps_rr", {**sched_cfg, "model_profile": "stress"})
    assert p_stress.prefill_density_threshold == pytest.approx(0.40)


def test_27_decision_log_csv_optional_fields_and_v1_backward_compat(tmp_path):
    backend = MockInferenceBackend(vocab_size=64, eos_token_id=None)
    backend.load_model({"model_id": "mock"})

    rr_res = Dispatcher(backend, RoundRobinPolicy(quantum_tokens=4), prefill_chunk_size=10, max_concurrency=4).run(
        [_make_req(f"r{i}", prompt_len=25, max_new=8) for i in range(4)]
    )
    ps_res = Dispatcher(
        backend,
        PowerShapingRoundRobinPolicy(quantum_tokens=4, prefill_chunk_size=10, window_ms=500.0),
        prefill_chunk_size=10,
        max_concurrency=4,
    ).run([_make_req(f"r{i}", prompt_len=25, max_new=8) for i in range(4)])

    rr_csv = write_decisions_csv(rr_res.decisions, tmp_path / "dec_rr.csv", metadata={"policy": "rr"})
    ps_csv = write_decisions_csv(ps_res.decisions, tmp_path / "dec_ps.csv", metadata={"policy": "ps_rr"})

    _, rr_rows = load_decisions_csv(rr_csv)
    _, ps_rows = load_decisions_csv(ps_csv)

    # Non-PS-RR CSV preserves exact 23 V1 columns
    assert len(rr_rows[0]) == 23
    assert "scheduling_mode" not in rr_rows[0]

    # PS-RR CSV appends all 9 optional diagnostic columns (32 total)
    assert len(ps_rows[0]) == 32
    for col in (
        "logical_round_id",
        "scheduling_mode",
        "prefill_density",
        "density_threshold",
        "window_ms",
        "promoted_decode",
        "original_rr_request_id",
        "pending_decode_turns",
        "promotion_unavailable",
    ):
        assert col in ps_rows[0]


# ---------------------------------------------------------------------------
# 28-29: Refined bounded interleaved bootstrap & scarcity-guarded symmetric pacing
# ---------------------------------------------------------------------------

def test_28_bounded_bootstrap_interleaves_cooling_decode_on_c16():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=16,
        prefill_chunk_size=256,
        window_ms=500.0,
        prefill_density_threshold=0.40,
        bootstrap_enabled=True,
        bootstrap_max_prefill_burst=4,
        symmetric_round_pacing=True,
        clock=clk,
    )
    # 16 long prompts (4 chunks each, 45ms/chunk, 500ms decode) mimicking vram_stress C16
    for i in range(16):
        pol.on_arrival(_make_req(f"req_{i:02d}", prompt_len=1024, max_new=32, arrival_seq=i))

    max_consec_prefill = 0
    cur_prefill = 0
    steps = 0
    while pol.active_count() > 0 and steps < 120:
        _, ph, _ = _step_fake(pol, clk, prefill_chunk=256, prefill_dt=0.048, decode_dt=0.520)
        if ph == "prefill":
            cur_prefill += 1
            max_consec_prefill = max(max_consec_prefill, cur_prefill)
        else:
            cur_prefill = 0
        steps += 1

    # Bounded interleaved bootstrap + symmetric pacing caps prefill bursts at <= 5 chunks (vs 64 in RR / 15 in 1-boot!)
    assert max_consec_prefill <= 5
    assert pol.bootstrap_steps > 4
    assert pol.bootstrap_cool_steps >= 1
    assert pol.total_promotions >= 1


def test_29_symmetric_round_pacing_prevents_wave2_front_loaded_decoder_spike():
    clk = FakeClock()
    pol = PowerShapingRoundRobinPolicy(
        quantum_tokens=16,
        prefill_chunk_size=256,
        window_ms=500.0,
        prefill_density_threshold=0.40,
        bootstrap_enabled=False,
        symmetric_round_pacing=True,
        clock=clk,
    )
    # Simulate Wave 2: 3 older decoders at the FRONT of logical order, 13 new prefillers behind them!
    for i in range(3):
        pol.on_arrival(_make_req(f"dec_{i}", prompt_len=1024, max_new=64, prefill_pos=1024, generated=16, arrival_seq=i))
    for i in range(13):
        pol.on_arrival(_make_req(f"pref_{i:02d}", prompt_len=1024, max_new=64, arrival_seq=10 + i))

    # Execute 1 full logical round (16 steps)
    round_rids = []
    max_consec_p = 0
    cur_p = 0
    for _ in range(16):
        r, ph, m = _step_fake(pol, clk, prefill_chunk=256, prefill_dt=0.048, decode_dt=0.520)
        assert m["logical_round_id"] == 1
        round_rids.append(r.request_id)
        if ph == "prefill":
            cur_p += 1
            max_consec_p = max(max_consec_p, cur_p)
        else:
            cur_p = 0

    # Strictly 1 turn per runnable request AND max consecutive prefill burst <= 5 (not 13!)
    assert len(set(round_rids)) == 16
    assert max_consec_p <= 5
    assert pol.total_prefill_paces >= 1
    # Decoders were paced to fire between prefill chunks rather than all back-to-back at index 0..2
    dec_positions = [idx for idx, rid in enumerate(round_rids) if rid.startswith("dec_")]
    assert dec_positions != [0, 1, 2]


# ---------------------------------------------------------------------------
# 30: End-to-end harness & analysis integration (FIFO, RR, PS-RR) in tmp_path
# ---------------------------------------------------------------------------

def test_30_end_to_end_harness_and_analysis_with_ps_rr(tmp_path):
    raw_dir = tmp_path / "raw_ps_rr"
    fig_dir = tmp_path / "figures_ps_rr"
    sum_dir = tmp_path / "summary_ps_rr"

    camp = run_campaign(
        model_profile="debug",
        policies=["fifo", "rr", "ps_rr"],
        workloads=["mixed_short_long"],
        concurrencies=[4],
        repetitions=2,
        num_requests=6,
        seed=42,
        output_dir=raw_dir,
        env_label="local",
        backend_override="mock",
        token_scale=0.1,
        max_new_tokens_cap=12,
        skip_cooldown=True,
        ignore_eos=True,
        verbose=False,
    )

    assert camp["n_runs"] == 6
    assert camp["parity_all_ok"] is True

    # Verify PS-RR manifest records frozen config & calibration SHA
    ps_mans = [
        json.loads((raw_dir / mf).read_text(encoding="utf-8"))
        for mf in camp["manifest_files"]
        if "_ps_rr_" in mf
    ]
    assert len(ps_mans) == 2
    for m in ps_mans:
        assert "ps_rr_config" in m
        assert m["ps_rr_config"]["decode_quantum_tokens"] == 16

    # Full analysis pipeline loads, validates parity, aggregates, pairs vs FIFO and vs RR, and plots!
    res = run_analysis(raw_dir=raw_dir, figures_dir=fig_dir, summary_dir=sum_dir)
    assert res["n_runs"] == 6
    assert res["parity_all_ok"] is True
    # On CPU-only hosts without NVML, non-NVML plots (latency/fairness + Gantt) render; GPU hosts render all 6
    assert len(res["figures"]) >= 2
    assert any("scheduling_gantt" in p for p in res["figures"])
    assert any("latency_fairness" in p for p in res["figures"])

    bundles = load_raw_directory(raw_dir)
    assert verify_cross_policy_parity(bundles)["parity_ok"].all()
    metrics_df = build_metrics_table(bundles)
    vs_fifo = paired_comparison_vs_fifo(metrics_df, baseline_policy="fifo")
    vs_rr = paired_comparison_vs_fifo(metrics_df, baseline_policy="rr")
    assert "ps_rr" in set(vs_fifo["policy"])
    assert "ps_rr" in set(vs_rr["policy"])
    assert (sum_dir / "paired_vs_fifo.csv").is_file()
    assert (sum_dir / "paired_vs_rr.csv").is_file()
    assert any("sync_power_density" in p for p in res["figures"])
    assert any("ps_rr_behavior" in p for p in res["figures"])
    assert any("short_long_breakdown" in p for p in res["figures"])
