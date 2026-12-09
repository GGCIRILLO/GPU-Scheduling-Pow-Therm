"""Abstract request-level scheduling policy interface and factory (M4).

All policies in this package are **user-space, request-level re-implementations**
that decide which inference request runs the next prefill chunk or decode step.
They are not Linux kernel schedulers and do not replace the GPU hardware
warp/CTA scheduler.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from engine.request import InferenceRequest


class SchedulingPolicy(ABC):
    """Pluggable request-level scheduling policy."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Canonical short policy name (e.g. 'fifo', 'rr', 'cfs', 'eevdf')."""

    @abstractmethod
    def on_arrival(self, request: InferenceRequest) -> None:
        """Register a newly admitted request with the scheduler."""

    @abstractmethod
    def pick_next(self) -> tuple[InferenceRequest, int] | None:
        """Select the next request to execute and its decode quantum (tokens).

        Returns ``None`` when no active requests are runnable.
        """

    @abstractmethod
    def on_step_done(self, request: InferenceRequest, tokens_run: int, phase: str) -> None:
        """Update scheduler state after ``request`` completes one step."""

    @abstractmethod
    def on_complete(self, request: InferenceRequest) -> None:
        """Remove a completed or failed request from scheduler state."""

    @abstractmethod
    def active_count(self) -> int:
        """Return the number of requests currently managed by the policy."""

    def snapshot_state(self, request: InferenceRequest | None = None) -> dict[str, float]:
        """Return policy-level and per-request scheduling state for decision logging."""
        return {
            "vruntime": request.vruntime if request is not None else 0.0,
            "virtual_deadline": request.virtual_deadline if request is not None else 0.0,
            "lag": request.lag if request is not None else 0.0,
            "avg_vruntime": 0.0,
        }


def create_policy(name: str, scheduler_cfg: dict[str, Any] | None = None) -> SchedulingPolicy:
    """Instantiate a scheduling policy by name using ``config.yaml`` scheduler settings."""
    from scheduler.cfs import CFSPolicy
    from scheduler.eevdf import EEVDFPolicy
    from scheduler.fifo import FIFOPolicy
    from scheduler.round_robin import RoundRobinPolicy

    cfg = scheduler_cfg or {}
    key = name.strip().lower()

    if key == "fifo":
        rr_cfg = cfg.get("round_robin", {})
        step_tokens = int(cfg.get("fifo", {}).get("step_tokens", rr_cfg.get("quantum_tokens", 16)))
        return FIFOPolicy(step_tokens=step_tokens)

    if key in ("rr", "round_robin", "round-robin"):
        rr_cfg = cfg.get("round_robin", {})
        return RoundRobinPolicy(quantum_tokens=int(rr_cfg.get("quantum_tokens", 16)))

    if key in ("cfs", "cfs-like", "cfs_like"):
        cfs_cfg = cfg.get("cfs", {})
        return CFSPolicy(
            base_weight=float(cfs_cfg.get("base_weight", 1024.0)),
            min_granularity_tokens=int(cfs_cfg.get("min_granularity_tokens", 8)),
            prefill_token_cost=float(cfs_cfg.get("prefill_token_cost", 0.25)),
        )

    if key == "eevdf":
        eevdf_cfg = cfg.get("eevdf", {})
        return EEVDFPolicy(
            base_weight=float(eevdf_cfg.get("base_weight", 1024.0)),
            default_slice_tokens=int(eevdf_cfg.get("default_slice_tokens", 16)),
            min_granularity_tokens=int(eevdf_cfg.get("min_granularity_tokens", 8)),
            prefill_token_cost=float(eevdf_cfg.get("prefill_token_cost", 0.25)),
        )

    raise ValueError(f"Unknown scheduling policy: {name!r}. Expected one of fifo, rr, cfs, eevdf.")
