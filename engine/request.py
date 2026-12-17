"""Request state representation and per-request timing/metrics (M3)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class RequestState(str, Enum):
    """Lifecycle states of an inference request."""

    WAITING = "waiting"
    PREFILLING = "prefilling"
    DECODING = "decoding"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class InferenceRequest:
    """Mutable state of a single LLM inference request across scheduling steps."""

    request_id: str
    prompt_text: str
    prompt_token_ids: list[int] = field(default_factory=list)
    max_new_tokens: int = 64

    # Workload / scheduler parameters
    arrival_time_s: float = 0.0
    weight: float = 1.0
    slice_tokens: int = 16
    priority_class: str = "normal"

    # Execution progress
    state: RequestState = RequestState.WAITING
    prompt_pos: int = 0
    generated_token_ids: list[int] = field(default_factory=list)
    kv_cache: Any = None
    eos_reached: bool = False
    context_limit_reached: bool = False
    output_text: str = ""
    error: str | None = None

    # Scheduler accounting (managed by SchedulingPolicy)
    vruntime: float = 0.0
    virtual_deadline: float = 0.0
    lag: float = 0.0
    service_units: float = 0.0
    arrival_seq: int = 0

    # Monotonic timing relative to run start (seconds)
    enqueued_at_s: float | None = None
    first_step_at_s: float | None = None
    first_token_at_s: float | None = None
    completed_at_s: float | None = None

    # Step & preemption counters
    preemptions: int = 0
    prefill_steps: int = 0
    decode_steps: int = 0
    total_gpu_time_s: float = 0.0
    prefill_gpu_time_s: float = 0.0
    decode_gpu_time_s: float = 0.0

    # ------------------------------------------------------------------
    # Progress helpers
    # ------------------------------------------------------------------

    @property
    def prompt_len(self) -> int:
        return len(self.prompt_token_ids)

    @property
    def remaining_prefill_tokens(self) -> int:
        return max(0, self.prompt_len - self.prompt_pos)

    @property
    def is_prefill_done(self) -> bool:
        return self.prompt_pos >= self.prompt_len and self.prompt_len > 0

    @property
    def num_generated(self) -> int:
        return len(self.generated_token_ids)

    @property
    def remaining_decode_tokens(self) -> int:
        if self.eos_reached or self.context_limit_reached:
            return 0
        return max(0, self.max_new_tokens - self.num_generated)

    @property
    def is_finished(self) -> bool:
        return self.state in (RequestState.COMPLETED, RequestState.FAILED)

    @property
    def current_phase(self) -> str:
        """Return 'prefill' while prompt tokens remain, otherwise 'decode'."""
        return "prefill" if not self.is_prefill_done else "decode"

    @property
    def total_tokens(self) -> int:
        return self.prompt_pos + self.num_generated

    # ------------------------------------------------------------------
    # Derived latency metrics
    # ------------------------------------------------------------------

    @property
    def ttft_s(self) -> float | None:
        if self.enqueued_at_s is None or self.first_token_at_s is None:
            return None
        return self.first_token_at_s - self.enqueued_at_s

    @property
    def latency_s(self) -> float | None:
        if self.enqueued_at_s is None or self.completed_at_s is None:
            return None
        return self.completed_at_s - self.enqueued_at_s

    @property
    def tpot_s(self) -> float | None:
        """Mean Time Per Output Token after the first token."""
        if self.first_token_at_s is None or self.completed_at_s is None:
            return None
        if self.num_generated <= 1:
            return 0.0
        return (self.completed_at_s - self.first_token_at_s) / (self.num_generated - 1)

    @property
    def throughput_tok_s(self) -> float | None:
        lat = self.latency_s
        if lat is None or lat <= 0:
            return None
        return self.num_generated / lat

    @property
    def normalized_turnaround(self) -> float | None:
        """Request slowdown: total latency divided by actual GPU service time."""
        lat = self.latency_s
        if lat is None or self.total_gpu_time_s <= 0:
            return None
        return lat / self.total_gpu_time_s

    @property
    def output_sha256(self) -> str:
        """Deterministic digest of generated token IDs for cross-policy parity audits."""
        payload = json.dumps(self.generated_token_ids, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()[:16]

    def to_record(self) -> dict[str, Any]:
        """Serialize per-request metrics to a flat dict suitable for CSV export."""
        return {
            "request_id": self.request_id,
            "state": self.state.value,
            "priority_class": self.priority_class,
            "weight": self.weight,
            "slice_tokens": self.slice_tokens,
            "arrival_time_s": self.arrival_time_s,
            "prompt_tokens": self.prompt_len,
            "max_new_tokens": self.max_new_tokens,
            "generated_tokens": self.num_generated,
            "eos_reached": self.eos_reached,
            "context_limit_reached": self.context_limit_reached,
            "enqueued_at_s": self.enqueued_at_s,
            "first_step_at_s": self.first_step_at_s,
            "first_token_at_s": self.first_token_at_s,
            "completed_at_s": self.completed_at_s,
            "ttft_s": self.ttft_s,
            "latency_s": self.latency_s,
            "tpot_s": self.tpot_s,
            "throughput_tok_s": self.throughput_tok_s,
            "normalized_turnaround": self.normalized_turnaround,
            "prefill_steps": self.prefill_steps,
            "decode_steps": self.decode_steps,
            "preemptions": self.preemptions,
            "total_gpu_time_s": self.total_gpu_time_s,
            "prefill_gpu_time_s": self.prefill_gpu_time_s,
            "decode_gpu_time_s": self.decode_gpu_time_s,
            "final_vruntime": self.vruntime,
            "final_service_units": self.service_units,
            "output_sha256": self.output_sha256,
            "error": self.error or "",
        }
