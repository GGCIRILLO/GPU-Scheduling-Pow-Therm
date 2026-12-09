"""Request-level CFS-like weighted virtual runtime scheduler (M4 / T4.4).

This is a user-space, request-level re-implementation inspired by Linux's
Completely Fair Scheduler (CFS), not the Linux kernel scheduler.
"""
from __future__ import annotations

from engine.request import InferenceRequest
from scheduler.base import SchedulingPolicy


class CFSPolicy(SchedulingPolicy):
    """Weighted virtual runtime scheduler selecting the runnable request with minimum ``vruntime``.

    For each step performing ``tokens_run`` tokens in ``phase``:

    .. math::

        \\Delta S = \\text{tokens\\_run} \\times c_{\\text{phase}}, \\qquad
        \\text{vruntime}_i \\mathrel{+}= \\Delta S \\cdot \\frac{w_0}{w_i}

    New arrivals are placed at the monotonic ``min_vruntime`` watermark so late
    arrivals neither starve existing requests nor accumulate unfair deficit.
    """

    def __init__(
        self,
        base_weight: float = 1024.0,
        min_granularity_tokens: int = 8,
        prefill_token_cost: float = 0.25,
    ) -> None:
        self.base_weight = max(1e-6, float(base_weight))
        self.min_granularity_tokens = max(1, int(min_granularity_tokens))
        self.prefill_token_cost = max(0.0, float(prefill_token_cost))

        self._active: list[InferenceRequest] = []
        self._min_vruntime: float = 0.0

    @property
    def name(self) -> str:
        return "cfs"

    @property
    def min_vruntime(self) -> float:
        return self._min_vruntime

    def _update_min_vruntime(self) -> None:
        if not self._active:
            return
        smallest = min(r.vruntime for r in self._active)
        if smallest > self._min_vruntime:
            self._min_vruntime = smallest

    def on_arrival(self, request: InferenceRequest) -> None:
        self._update_min_vruntime()
        request.vruntime = self._min_vruntime
        request.virtual_deadline = 0.0
        request.lag = 0.0
        self._active.append(request)

    def pick_next(self) -> tuple[InferenceRequest, int] | None:
        if not self._active:
            return None
        chosen = min(self._active, key=lambda r: (r.vruntime, r.arrival_seq))
        return chosen, self.min_granularity_tokens

    def on_step_done(self, request: InferenceRequest, tokens_run: int, phase: str) -> None:
        phase_scale = self.prefill_token_cost if phase == "prefill" else 1.0
        cost = float(tokens_run) * phase_scale
        weight = max(float(request.weight), 1e-6)
        request.service_units += cost
        request.vruntime += cost * (self.base_weight / weight)
        self._update_min_vruntime()

    def on_complete(self, request: InferenceRequest) -> None:
        self._active = [r for r in self._active if r is not request]
        self._update_min_vruntime()

    def active_count(self) -> int:
        return len(self._active)

    def snapshot_state(self, request: InferenceRequest | None = None) -> dict[str, float]:
        return {
            "vruntime": request.vruntime if request is not None else 0.0,
            "virtual_deadline": 0.0,
            "lag": 0.0,
            "avg_vruntime": self._min_vruntime,
        }
