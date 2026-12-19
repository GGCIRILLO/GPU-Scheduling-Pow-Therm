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
    import json
    from pathlib import Path

    from scheduler.cfs import CFSPolicy
    from scheduler.eevdf import EEVDFPolicy
    from scheduler.fifo import FIFOPolicy
    from scheduler.power_shaping_rr import PowerShapingRoundRobinPolicy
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

    if key in ("ps_rr", "ps-rr", "power_shaping_rr", "power-shaping-rr"):
        rr_cfg = cfg.get("round_robin", {})
        raw_ps = dict(cfg.get("power_shaping_rr", {}) or {})
        profiles = raw_ps.get("model_profiles") or {}
        model_profile = cfg.get("model_profile")
        merged_ps = dict(raw_ps)
        if model_profile and isinstance(profiles, dict) and model_profile in profiles:
            merged_ps.update(profiles[model_profile] or {})

        rr_quantum = int(rr_cfg.get("quantum_tokens", 16))
        if "decode_quantum_tokens" in merged_ps and merged_ps["decode_quantum_tokens"] is not None:
            ps_quantum = int(merged_ps["decode_quantum_tokens"])
            if "quantum_tokens" in rr_cfg and ps_quantum != rr_quantum:
                raise ValueError(
                    f"PS-RR decode_quantum_tokens ({ps_quantum}) must equal "
                    f"round_robin.quantum_tokens ({rr_quantum})"
                )
        else:
            ps_quantum = rr_quantum

        prefill_chunk = int(
            merged_ps.get("prefill_chunk_size", cfg.get("prefill_chunk_size", 256))
        )

        cal_sha = merged_ps.get("calibration_sha256")
        cal_path_raw = merged_ps.get("calibration_path")
        if not cal_sha and cal_path_raw:
            cal_path = Path(str(cal_path_raw))
            if not cal_path.is_absolute():
                cal_path = Path(__file__).resolve().parent.parent / cal_path
            if cal_path.is_file():
                try:
                    cal_sha = json.loads(cal_path.read_text(encoding="utf-8")).get("calibration_sha256")
                except Exception:
                    cal_sha = None

        return PowerShapingRoundRobinPolicy(
            quantum_tokens=ps_quantum,
            prefill_chunk_size=prefill_chunk,
            window_ms=float(merged_ps.get("window_ms", 500.0)),
            prefill_density_threshold=float(merged_ps.get("prefill_density_threshold", 0.40)),
            bootstrap_enabled=bool(merged_ps.get("bootstrap_enabled", True)),
            bootstrap_max_prefill_burst=merged_ps.get("bootstrap_max_prefill_burst", 4),
            symmetric_round_pacing=bool(merged_ps.get("symmetric_round_pacing", True)),
            calibration_sha256=cal_sha,
        )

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

    raise ValueError(
        f"Unknown scheduling policy: {name!r}. Expected one of fifo, rr, ps_rr, cfs, eevdf."
    )
