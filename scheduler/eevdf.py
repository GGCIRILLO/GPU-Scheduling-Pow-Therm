"""Request-level EEVDF (Earliest Eligible Virtual Deadline First) scheduler (M4 / T4.5).

User-space, request-level re-implementation following Stoica & Abdel-Wahab (1995)
and the Linux >= 6.6 ``avg_vruntime`` zero-lag invariant (not the Linux kernel
scheduler itself).
"""
from __future__ import annotations

from engine.request import InferenceRequest
from scheduler.base import SchedulingPolicy


_ELIGIBILITY_EPS = 1e-9


class EEVDFPolicy(SchedulingPolicy):
    """Earliest Eligible Virtual Deadline First request scheduler.

    Maintains weighted system virtual time:

    .. math::

        V = \\frac{\\sum_{j \\in A} w_j v_j}{\\sum_{j \\in A} w_j}

    Per-request lag (in service units) is:

    .. math::

        \\text{lag}_i = \\frac{w_i}{w_0}(V - v_i)

    By construction, :math:`\\sum_{i \\in A} \\text{lag}_i = 0` at every step,
    which guarantees at least one active request is always eligible
    (:math:`\\text{lag}_i \\ge 0 \\iff v_i \\le V`). Each request's virtual
    deadline is :math:`d_i = v_i + q_i \\cdot w_0 / w_i`, and ``pick_next()``
    selects the eligible request with the earliest virtual deadline.
    """

    def __init__(
        self,
        base_weight: float = 1024.0,
        default_slice_tokens: int = 16,
        min_granularity_tokens: int = 1,
        prefill_token_cost: float = 0.25,
    ) -> None:
        self.base_weight = max(1e-6, float(base_weight))
        self.default_slice_tokens = max(1, int(default_slice_tokens))
        self.min_granularity_tokens = max(1, int(min_granularity_tokens))
        self.prefill_token_cost = max(0.0, float(prefill_token_cost))

        self._active: list[InferenceRequest] = []
        self._virtual_time: float = 0.0

    @property
    def name(self) -> str:
        return "eevdf"

    @property
    def virtual_time(self) -> float:
        return self._virtual_time

    def _req_weight(self, req: InferenceRequest) -> float:
        return max(float(req.weight), 1e-6)

    def _req_slice(self, req: InferenceRequest) -> int:
        requested = int(req.slice_tokens) if req.slice_tokens > 0 else self.default_slice_tokens
        return max(self.min_granularity_tokens, requested)

    def _compute_deadline(self, req: InferenceRequest) -> float:
        w = self._req_weight(req)
        q = float(self._req_slice(req))
        return req.vruntime + (q * self.base_weight / w)

    def _recompute_virtual_time_and_lags(self) -> None:
        if not self._active:
            return
        total_w = sum(self._req_weight(r) for r in self._active)
        if total_w > 0:
            self._virtual_time = sum(self._req_weight(r) * r.vruntime for r in self._active) / total_w
        for r in self._active:
            w = self._req_weight(r)
            r.lag = (w / self.base_weight) * (self._virtual_time - r.vruntime)

    def is_eligible(self, req: InferenceRequest) -> bool:
        """A request is eligible iff its lag >= 0 (equivalently vruntime <= V)."""
        return req.vruntime <= self._virtual_time + _ELIGIBILITY_EPS

    def on_arrival(self, request: InferenceRequest) -> None:
        # Place at current virtual time V -> zero initial lag -> immediately eligible
        request.vruntime = self._virtual_time
        request.virtual_deadline = self._compute_deadline(request)
        request.lag = 0.0
        self._active.append(request)
        self._recompute_virtual_time_and_lags()

    def pick_next(self) -> tuple[InferenceRequest, int] | None:
        if not self._active:
            return None
        self._recompute_virtual_time_and_lags()
        eligible = [r for r in self._active if self.is_eligible(r)]
        if not eligible:
            # Defensive fallback (cannot happen under exact avg_vruntime invariant)
            eligible = list(self._active)
        chosen = min(eligible, key=lambda r: (r.virtual_deadline, r.vruntime, r.arrival_seq))
        quantum = max(1, self._req_slice(chosen))
        return chosen, quantum

    def on_step_done(self, request: InferenceRequest, tokens_run: int, phase: str) -> None:
        phase_scale = self.prefill_token_cost if phase == "prefill" else 1.0
        cost = float(tokens_run) * phase_scale
        w = self._req_weight(request)

        request.service_units += cost
        request.vruntime += cost * (self.base_weight / w)
        request.virtual_deadline = self._compute_deadline(request)
        self._recompute_virtual_time_and_lags()

    def on_complete(self, request: InferenceRequest) -> None:
        self._active = [r for r in self._active if r is not request]
        self._recompute_virtual_time_and_lags()

    def active_count(self) -> int:
        return len(self._active)

    def snapshot_state(self, request: InferenceRequest | None = None) -> dict[str, float]:
        return {
            "vruntime": request.vruntime if request is not None else 0.0,
            "virtual_deadline": request.virtual_deadline if request is not None else 0.0,
            "lag": request.lag if request is not None else 0.0,
            "avg_vruntime": self._virtual_time,
        }
