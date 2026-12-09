"""Preemptive quantum-based Round Robin request scheduler (M4 / T4.3)."""
from __future__ import annotations

from collections import deque

from engine.request import InferenceRequest
from scheduler.base import SchedulingPolicy


class RoundRobinPolicy(SchedulingPolicy):
    """Round Robin policy: each request advances one prefill chunk or ``quantum_tokens``
    decode tokens, then rotates to the back of the ready queue.
    """

    def __init__(self, quantum_tokens: int = 16) -> None:
        self.quantum_tokens = max(1, int(quantum_tokens))
        self._queue: deque[InferenceRequest] = deque()

    @property
    def name(self) -> str:
        return "rr"

    def on_arrival(self, request: InferenceRequest) -> None:
        self._queue.append(request)

    def pick_next(self) -> tuple[InferenceRequest, int] | None:
        if not self._queue:
            return None
        return self._queue[0], self.quantum_tokens

    def on_step_done(self, request: InferenceRequest, tokens_run: int, phase: str) -> None:
        request.service_units += float(tokens_run)
        if self._queue and self._queue[0] is request and not request.is_finished:
            self._queue.rotate(-1)

    def on_complete(self, request: InferenceRequest) -> None:
        try:
            self._queue.remove(request)
        except ValueError:
            pass

    def active_count(self) -> int:
        return len(self._queue)
