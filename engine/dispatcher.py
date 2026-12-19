"""Multi-request step-level dispatcher loop (M3).

Drives request arrivals, concurrency admission, policy selection, backend
execution (chunked prefill or N-token decode), GPU synchronization, preemption
tracking, KV-cache lifecycle management, and scheduling decision logging.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from engine.backend import InferenceBackend, StepResult
from engine.request import InferenceRequest, RequestState


class SchedulerProtocol(Protocol):
    """Structural interface implemented by all policies in ``scheduler/``."""

    @property
    def name(self) -> str: ...

    def on_arrival(self, request: InferenceRequest) -> None: ...

    def pick_next(self) -> tuple[InferenceRequest, int] | None: ...

    def on_step_done(self, request: InferenceRequest, tokens_run: int, phase: str) -> None: ...

    def on_complete(self, request: InferenceRequest) -> None: ...

    def snapshot_state(self, request: InferenceRequest | None = None) -> dict[str, Any]: ...


@dataclass
class DecisionRecord:
    """One scheduling decision recorded at step granularity."""

    t_ns: int
    rel_t_s: float
    step_idx: int
    policy: str
    request_id: str
    phase: str
    quantum_tokens: int
    tokens_processed: int
    tokens_generated: int
    step_elapsed_s: float
    queue_len: int
    vruntime: float
    virtual_deadline: float
    lag: float
    avg_vruntime: float
    vram_allocated_mb: float
    kv_cache_mb: float
    preempted_prev: bool
    completed: bool
    vruntime_after: float = 0.0
    virtual_deadline_after: float = 0.0
    lag_after: float = 0.0
    avg_vruntime_after: float = 0.0
    # Optional additive PS-RR decision fields (omitted from non-PS-RR CSVs for V1 compatibility)
    logical_round_id: int | None = None
    scheduling_mode: str = ""
    prefill_density: float | None = None
    density_threshold: float | None = None
    window_ms: float | None = None
    promoted_decode: bool | None = None
    original_rr_request_id: str = ""
    pending_decode_turns: int | None = None
    promotion_unavailable: bool | None = None


@dataclass
class DispatchResult:
    """Aggregated outcome of running a full request batch through the dispatcher."""

    policy: str
    requests: list[InferenceRequest]
    decisions: list[DecisionRecord] = field(default_factory=list)
    makespan_s: float = 0.0
    total_steps: int = 0
    total_prefill_steps: int = 0
    total_decode_steps: int = 0
    total_preemptions: int = 0
    peak_vram_allocated_mb: float = 0.0
    peak_vram_reserved_mb: float = 0.0
    peak_kv_cache_mb: float = 0.0
    peak_active_requests: int = 0
    failed_requests: int = 0


class Dispatcher:
    """Coordinates arrivals, policy decisions, and step-level backend execution.

    Parameters
    ----------
    backend:
        Loaded :class:`InferenceBackend` instance.
    policy:
        Request-level scheduling policy conforming to :class:`SchedulerProtocol`.
    prefill_chunk_size:
        Maximum prompt tokens processed per prefill step.
    max_concurrency:
        Maximum number of active (admitted) requests simultaneously in the
        scheduler queue. ``None`` means unlimited.
    real_time_arrivals:
        If True, requests with ``arrival_time_s > 0`` wait until elapsed wall
        time reaches their scheduled arrival before admission. If False,
        requests are admitted immediately up to ``max_concurrency`` in arrival
        order (useful for closed-loop saturation sweeps and fast CPU tests).
    detokenize_outputs:
        If True, populate ``request.output_text`` via ``backend.detokenize()``
        upon completion.
    """

    def __init__(
        self,
        backend: InferenceBackend,
        policy: SchedulerProtocol,
        prefill_chunk_size: int = 256,
        max_concurrency: int | None = None,
        real_time_arrivals: bool = False,
        detokenize_outputs: bool = True,
    ) -> None:
        self.backend = backend
        self.policy = policy
        self.prefill_chunk_size = max(1, int(prefill_chunk_size))
        if max_concurrency is not None and max_concurrency < 1:
            raise ValueError("max_concurrency must be positive")
        self.max_concurrency = max_concurrency
        self.real_time_arrivals = real_time_arrivals
        self.detokenize_outputs = detokenize_outputs

    def run(self, requests: list[InferenceRequest]) -> DispatchResult:
        """Execute all requests until completion (or failure) and return metrics."""
        # Tokenize any request that does not already carry prompt_token_ids
        for seq_idx, req in enumerate(requests):
            req.arrival_seq = seq_idx
            if not req.prompt_token_ids:
                req.prompt_token_ids = self.backend.tokenize(req.prompt_text)

        if len({r.request_id for r in requests}) != len(requests):
            raise ValueError("Duplicate request ID")
        pending = sorted(requests, key=lambda r: (r.arrival_time_s, r.arrival_seq))
        active: dict[str, InferenceRequest] = {}
        decisions: list[DecisionRecord] = []

        t_run_start = time.perf_counter()
        step_idx = 0
        total_prefill_steps = 0
        total_decode_steps = 0
        total_preemptions = 0
        peak_vram_alloc = 0.0
        peak_vram_res = 0.0
        peak_kv_mb = 0.0
        peak_active = 0
        last_req_id: str | None = None

        def admit_ready(now_s: float) -> None:
            nonlocal peak_active
            while pending:
                if self.max_concurrency is not None and len(active) >= self.max_concurrency:
                    break
                nxt = pending[0]
                if self.real_time_arrivals and nxt.arrival_time_s > now_s:
                    break
                pending.pop(0)
                nxt.enqueued_at_s = time.perf_counter() - t_run_start
                active[nxt.request_id] = nxt
                self.policy.on_arrival(nxt)
                if len(active) > peak_active:
                    peak_active = len(active)

        while pending or active:
            now_s = time.perf_counter() - t_run_start
            admit_ready(now_s)

            if not active:
                if pending and self.real_time_arrivals:
                    wait_s = pending[0].arrival_time_s - (time.perf_counter() - t_run_start)
                    if wait_s > 0:
                        time.sleep(min(wait_s, 0.05))
                    continue
                break

            pick = self.policy.pick_next()
            if pick is None:
                raise RuntimeError("Scheduler returned no work with active requests")

            req, quantum_tokens = pick
            phase_before = req.current_phase

            preempted_prev = False
            if last_req_id is not None and last_req_id != req.request_id:
                prev_req = active.get(last_req_id)
                if prev_req is not None and not prev_req.is_finished:
                    prev_req.preemptions += 1
                    total_preemptions += 1
                    preempted_prev = True

            step_start_rel = time.perf_counter() - t_run_start
            if req.first_step_at_s is None:
                req.first_step_at_s = step_start_rel

            t_decision_ns = time.monotonic_ns()
            snap_before = self.policy.snapshot_state(req)
            queue_len = len(active)

            try:
                step_res: StepResult = self.backend.run_step(
                    request=req,
                    prefill_chunk_size=self.prefill_chunk_size,
                    decode_tokens=quantum_tokens,
                )
            except MemoryError as exc:
                req.state = RequestState.FAILED
                req.error = f"{type(exc).__name__}: {exc}"
                req.completed_at_s = time.perf_counter() - t_run_start
                self.backend.free_kv_cache(req)
                self.policy.on_complete(req)
                active.pop(req.request_id, None)
                last_req_id = None
                continue

            step_end_rel = time.perf_counter() - t_run_start
            if req.first_token_at_s is None and req.num_generated > 0:
                req.first_token_at_s = step_end_rel

            step_idx += 1
            if step_res.phase == "prefill":
                total_prefill_steps += 1
            else:
                total_decode_steps += 1

            peak_vram_alloc = max(peak_vram_alloc, step_res.vram_allocated_mb)
            peak_vram_res = max(peak_vram_res, step_res.vram_reserved_mb)
            peak_kv_mb = max(peak_kv_mb, step_res.kv_cache_mb)

            self.policy.on_step_done(req, step_res.tokens_processed, step_res.phase)
            snap_after = self.policy.snapshot_state(req)

            decisions.append(
                DecisionRecord(
                    t_ns=t_decision_ns,
                    rel_t_s=step_start_rel,
                    step_idx=step_idx,
                    policy=self.policy.name,
                    request_id=req.request_id,
                    phase=phase_before,
                    quantum_tokens=quantum_tokens if phase_before == "decode" else self.prefill_chunk_size,
                    tokens_processed=step_res.tokens_processed,
                    tokens_generated=step_res.tokens_generated,
                    step_elapsed_s=step_res.elapsed_s,
                    queue_len=queue_len,
                    vruntime=float(snap_before["vruntime"]),
                    virtual_deadline=float(snap_before["virtual_deadline"]),
                    lag=float(snap_before["lag"]),
                    vruntime_after=float(snap_after["vruntime"]),
                    virtual_deadline_after=float(snap_after["virtual_deadline"]),
                    lag_after=float(snap_after["lag"]),
                    avg_vruntime_after=float(snap_after["avg_vruntime"]),
                    avg_vruntime=float(snap_before.get("avg_vruntime", 0.0)),
                    vram_allocated_mb=step_res.vram_allocated_mb,
                    kv_cache_mb=step_res.kv_cache_mb,
                    preempted_prev=preempted_prev,
                    completed=step_res.completed,
                    logical_round_id=snap_before.get("logical_round_id"),
                    scheduling_mode=str(snap_before.get("scheduling_mode", "")),
                    prefill_density=snap_before.get("prefill_density"),
                    density_threshold=snap_before.get("density_threshold"),
                    window_ms=snap_before.get("window_ms"),
                    promoted_decode=snap_before.get("promoted_decode"),
                    original_rr_request_id=str(snap_before.get("original_rr_request_id", "")),
                    pending_decode_turns=snap_before.get("pending_decode_turns"),
                    promotion_unavailable=snap_before.get("promotion_unavailable"),
                )
            )

            if step_res.completed or req.is_finished:
                req.completed_at_s = step_end_rel
                if self.detokenize_outputs and req.generated_token_ids:
                    req.output_text = self.backend.detokenize(req.generated_token_ids)
                self.backend.free_kv_cache(req)
                self.policy.on_complete(req)
                active.pop(req.request_id, None)
                last_req_id = None
            else:
                last_req_id = req.request_id

        self.backend.synchronize()
        makespan_s = time.perf_counter() - t_run_start
        failed = sum(1 for r in requests if r.state == RequestState.FAILED)

        return DispatchResult(
            policy=self.policy.name,
            requests=requests,
            decisions=decisions,
            makespan_s=makespan_s,
            total_steps=step_idx,
            total_prefill_steps=total_prefill_steps,
            total_decode_steps=total_decode_steps,
            total_preemptions=total_preemptions,
            peak_vram_allocated_mb=peak_vram_alloc,
            peak_vram_reserved_mb=peak_vram_res,
            peak_kv_cache_mb=peak_kv_mb,
            peak_active_requests=peak_active,
            failed_requests=failed,
        )
