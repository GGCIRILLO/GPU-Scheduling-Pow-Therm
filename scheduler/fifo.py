"""Non-preemptive FIFO (run-to-completion) request scheduler (M4 / T4.2)."""
from __future__ import annotations

from collections import deque

from engine.request import InferenceRequest
from scheduler.base import SchedulingPolicy


class FIFOPolicy(SchedulingPolicy):
    """First-In, First-Out run-to-completion policy with zero preemption.

    Always selects the earliest-arrived incomplete request until it finishes.
    Uses the same ``step_tokens`` granularity as preemptive policies so GPU
    synchronization overhead stays matched across policies (isolating scheduling
    order from sync frequency).
    """

    def __init__(self, step_tokens: int = 16) -> None:
        self.step_tokens = max(1, int(step_tokens))
        self._queue: deque[InferenceRequest] = deque()

    @property
    def name(self) -> str:
        return "fifo"

    def on_arrival(self, request: InferenceRequest) -> None:
        self._queue.append(request)

    def pick_next(self) -> tuple[InferenceRequest, int] | None:
        if not self._queue:
            return None
        return self._queue[0], self.step_tokens

    def on_step_done(self, request: InferenceRequest, tokens_run: int, phase: str) -> None:
        request.service_units += float(tokens_run)

    def on_complete(self, request: InferenceRequest) -> None:
        try:
            self._queue.remove(request)
        except ValueError:
            pass

    def active_count(self) -> int:
        return len(self._queue)
