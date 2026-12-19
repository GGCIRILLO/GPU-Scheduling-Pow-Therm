"""Power-Shaping Round Robin (PS-RR) user-space request scheduler.

PS-RR preserves ordinary Round Robin's exact execution granularity (same
decode quantum, same prefill chunk size, same KV-cache isolation, greedy
decoding parity, and 100% work conservation) while reordering the physical
execution order of turns *within* each logical RR round based on trailing-
window prefill density ``rho_P(t)``.

Key mechanisms (see ``docs/ps_rr.md`` for full derivation and V1 calibration):

1. **Trailing-window prefill density ``rho_P(t)``:** Fraction of wall-clock
   time over ``[t - W, t]`` occupied by completed prefill steps, always divided
   by the full window ``W`` (including during startup) so early short chunks
   do not artificially read 1.0.
2. **Density-interleaved bounded bootstrap:** At round boundaries when active
   prefill requests lack enough co-running decode requests to break up long
   prefill bursts, PS-RR finishes the fewest-remaining-chunks prompt (ties by
   arrival order), one normal chunk per decision, interleaving an RR-ordered
   decode turn whenever ``rho_P >= threshold`` so bootstrap itself cannot
   create a prolonged prefill spike. Setting ``bootstrap_max_prefill_burst=None``
   selects strict single-decoder bootstrap.
3. **Logical RR rounds:** Each round snapshots the active requests in logical
   RR order and grants every runnable request strictly one turn before the
   next round begins. Physical reordering within a round never permutes the
   logical order of subsequent rounds, and new arrivals join the next round.
4. **Density-triggered decode promotion & scarcity-guarded pacing:**
   - When the next logical turn is prefill and ``rho_P >= threshold``, PS-RR
     scans the remaining unserved turns of the current round in ``O(C)`` time
     and promotes the earliest decode-ready request (consuming its single turn
     for that round). If none exists, the prefill turn runs immediately
     (strictly work-conserving, ``promotion_unavailable=True``).
   - When ``symmetric_round_pacing=True``, ``rho_P < threshold``, the next
     logical turn is decode, and unserved prefill turns strictly outnumber
     unserved decode turns in the current round, PS-RR serves the earliest
     unserved prefill turn so scarce decode turns remain available later in
     the same round to cushion prefill bursts. When decode turns are not
     scarce, pure logical RR order is followed.
"""
from __future__ import annotations

import math
import time
from collections import deque
from typing import Any, Callable

from engine.request import InferenceRequest
from scheduler.base import SchedulingPolicy


class PowerShapingRoundRobinPolicy(SchedulingPolicy):
    """Power-Shaping Round Robin (PS-RR) request-level scheduler."""

    def __init__(
        self,
        quantum_tokens: int = 16,
        prefill_chunk_size: int = 256,
        window_ms: float = 500.0,
        prefill_density_threshold: float = 0.40,
        bootstrap_enabled: bool = True,
        bootstrap_max_prefill_burst: int | None = 4,
        symmetric_round_pacing: bool = True,
        clock: Callable[[], float] | None = None,
        calibration_sha256: str | None = None,
    ) -> None:
        if int(quantum_tokens) < 1:
            raise ValueError(f"quantum_tokens must be >= 1, got {quantum_tokens!r}")
        if int(prefill_chunk_size) < 1:
            raise ValueError(f"prefill_chunk_size must be >= 1, got {prefill_chunk_size!r}")
        if not math.isfinite(float(window_ms)) or float(window_ms) <= 0.0:
            raise ValueError(f"window_ms must be finite and > 0, got {window_ms!r}")
        if (
            not math.isfinite(float(prefill_density_threshold))
            or float(prefill_density_threshold) <= 0.0
            or float(prefill_density_threshold) > 1.0
        ):
            raise ValueError(
                "prefill_density_threshold must be in (0, 1], "
                f"got {prefill_density_threshold!r}"
            )
        if bootstrap_max_prefill_burst is not None and int(bootstrap_max_prefill_burst) < 1:
            raise ValueError(
                "bootstrap_max_prefill_burst must be None or >= 1, "
                f"got {bootstrap_max_prefill_burst!r}"
            )

        self.quantum_tokens: int = int(quantum_tokens)
        self.prefill_chunk_size: int = int(prefill_chunk_size)
        self.window_ms: float = float(window_ms)
        self.window_s: float = self.window_ms / 1000.0
        self.prefill_density_threshold: float = float(prefill_density_threshold)
        self.bootstrap_enabled: bool = bool(bootstrap_enabled)
        self.bootstrap_max_prefill_burst: int | None = (
            None if bootstrap_max_prefill_burst is None else int(bootstrap_max_prefill_burst)
        )
        self.symmetric_round_pacing: bool = bool(symmetric_round_pacing)
        self._clock: Callable[[], float] = clock or time.monotonic
        self.calibration_sha256: str | None = calibration_sha256

        # Logical round-robin order preserved across rounds (independent of within-round promotions)
        self._logical_order: list[InferenceRequest] = []
        self._current_round: list[InferenceRequest] = []
        self._logical_round_id: int = 0
        self._bootstrap_target: InferenceRequest | None = None

        # Sliding-window history of completed prefill intervals (start_s, end_s)
        self._prefill_intervals: deque[tuple[float, float]] = deque()

        # In-flight decision bookkeeping (for snapshot_state and on_step_done)
        self._pending_start_s: float | None = None
        self._pending_req: InferenceRequest | None = None
        self._pending_mode: str = "normal"
        self._last_decision_meta: dict[str, Any] = self._empty_meta()

        # Observable runtime counters for diagnostics & validation
        self.bootstrap_steps: int = 0
        self.bootstrap_cool_steps: int = 0
        self.bootstrap_service_s: float = 0.0
        self.total_promotions: int = 0
        self.total_prefill_paces: int = 0
        self.total_promotion_unavailable: int = 0
        self.max_observed_density: float = 0.0

    def _empty_meta(self) -> dict[str, Any]:
        return {
            "logical_round_id": self._logical_round_id,
            "scheduling_mode": "",
            "prefill_density": 0.0,
            "density_threshold": self.prefill_density_threshold,
            "window_ms": self.window_ms,
            "promoted_decode": False,
            "original_rr_request_id": "",
            "pending_decode_turns": 0,
            "promotion_unavailable": False,
        }

    @property
    def name(self) -> str:
        return "ps_rr"

    # ------------------------------------------------------------------
    # Sliding-window prefill density
    # ------------------------------------------------------------------

    def _prune_expired(self, now_s: float) -> None:
        cutoff = now_s - self.window_s
        while self._prefill_intervals and self._prefill_intervals[0][1] <= cutoff:
            self._prefill_intervals.popleft()

    def current_prefill_density(self, now_s: float | None = None) -> float:
        """Compute exact trailing-window prefill density ``rho_P(now_s)`` in ``[0, 1]``.

        Always uses the full window ``W`` as denominator (including during
        startup before ``W`` seconds have elapsed).
        """
        t = self._clock() if now_s is None else float(now_s)
        self._prune_expired(t)
        window_start = t - self.window_s
        overlap = 0.0
        for s, e in self._prefill_intervals:
            if e <= window_start or s >= t:
                continue
            hi = e if e < t else t
            lo = s if s > window_start else window_start
            if hi > lo:
                overlap += hi - lo
        rho = overlap / self.window_s
        if rho < 0.0:
            return 0.0
        if rho > 1.0:
            return 1.0
        return rho

    def _remaining_prefill_chunks(self, req: InferenceRequest) -> int:
        rem_tokens = req.remaining_prefill_tokens
        if rem_tokens <= 0:
            return 0
        return (rem_tokens + self.prefill_chunk_size - 1) // self.prefill_chunk_size

    def _needs_bootstrap(
        self,
        pref_ready: list[InferenceRequest],
        dec_ready: list[InferenceRequest],
    ) -> bool:
        """Determine whether a round-boundary bootstrap prompt is needed."""
        if not self.bootstrap_enabled:
            return False
        n_pref = len(pref_ready)
        n_dec = len(dec_ready)
        # Never bootstrap with <= 1 prefiller (single request runs normally)
        if n_pref <= 1:
            return False
        if n_dec == 0:
            return True
        if self.bootstrap_max_prefill_burst is None:
            return False
        # Ensure enough co-running decoders to keep within-round prefill runs <= B chunks
        return n_pref >= self.bootstrap_max_prefill_burst * (n_dec + 1) - 1

    def _move_to_back_of_logical_order(self, req: InferenceRequest) -> None:
        if req in self._logical_order:
            self._logical_order.remove(req)
            self._logical_order.append(req)

    # ------------------------------------------------------------------
    # SchedulingPolicy interface
    # ------------------------------------------------------------------

    def on_arrival(self, request: InferenceRequest) -> None:
        """Register a newly admitted request. Joins the *next* logical round."""
        if request not in self._logical_order:
            self._logical_order.append(request)

    def pick_next(self) -> tuple[InferenceRequest, int] | None:
        if not self._logical_order:
            return None

        now_s = self._clock()
        rho = self.current_prefill_density(now_s)
        if rho > self.max_observed_density:
            self.max_observed_density = rho

        # Prune any stale completed requests from current_round defensively
        if self._current_round:
            active_ids = {id(r) for r in self._logical_order}
            self._current_round = [r for r in self._current_round if id(r) in active_ids]

        # --------------------------------------------------------------
        # 1. Round-boundary controlled bootstrap (never interrupts an active round)
        # --------------------------------------------------------------
        if not self._current_round and self.bootstrap_enabled:
            # Clean up bootstrap target if it already finished prefill or exited
            if self._bootstrap_target is not None and (
                self._bootstrap_target not in self._logical_order
                or self._bootstrap_target.current_phase != "prefill"
            ):
                if self._bootstrap_target in self._logical_order:
                    self._move_to_back_of_logical_order(self._bootstrap_target)
                self._bootstrap_target = None

            dec_ready = [r for r in self._logical_order if r.current_phase == "decode"]
            pref_ready = [r for r in self._logical_order if r.current_phase == "prefill"]

            if self._bootstrap_target is None and self._needs_bootstrap(pref_ready, dec_ready):
                # Density-interleaved cooling during multi-decoder bootstrap
                if dec_ready and rho >= self.prefill_density_threshold:
                    chosen = dec_ready[0]
                    return self._finalize_pick(
                        chosen=chosen,
                        original_cand=pref_ready[0],
                        mode="bootstrap_cool",
                        rho=rho,
                        promoted=True,
                        unavailable=False,
                        pending_decodes=len(dec_ready),
                        now_s=now_s,
                    )
                # Select shortest remaining prefill prompt, ties by arrival/logical order
                self._bootstrap_target = min(
                    pref_ready,
                    key=lambda r: (self._remaining_prefill_chunks(r), self._logical_order.index(r)),
                )

            if self._bootstrap_target is not None:
                # If a co-running decoder already exists and density crossed threshold mid-bootstrap,
                # interleave one cooling decode turn before continuing the bootstrap prompt.
                if (
                    self.bootstrap_max_prefill_burst is not None
                    and dec_ready
                    and rho >= self.prefill_density_threshold
                ):
                    chosen = dec_ready[0]
                    return self._finalize_pick(
                        chosen=chosen,
                        original_cand=self._bootstrap_target,
                        mode="bootstrap_cool",
                        rho=rho,
                        promoted=True,
                        unavailable=False,
                        pending_decodes=len(dec_ready),
                        now_s=now_s,
                    )
                return self._finalize_pick(
                    chosen=self._bootstrap_target,
                    original_cand=self._bootstrap_target,
                    mode="bootstrap",
                    rho=rho,
                    promoted=False,
                    unavailable=False,
                    pending_decodes=len(dec_ready),
                    now_s=now_s,
                )

        # --------------------------------------------------------------
        # 2. Logical Round Robin round snapshot & within-round selection
        # --------------------------------------------------------------
        if not self._current_round:
            self._logical_round_id += 1
            self._current_round = list(self._logical_order)

        cand = self._current_round[0]
        pending_decodes = sum(1 for r in self._current_round if r.current_phase == "decode")
        pending_prefills = len(self._current_round) - pending_decodes

        # Case A: prefill density at or above threshold -> promote earliest unserved decode turn
        if cand.current_phase == "prefill" and rho >= self.prefill_density_threshold:
            promoted_req: InferenceRequest | None = None
            for r in self._current_round[1:]:
                if r.current_phase == "decode":
                    promoted_req = r
                    break
            if promoted_req is not None:
                return self._finalize_pick(
                    chosen=promoted_req,
                    original_cand=cand,
                    mode="promoted_decode",
                    rho=rho,
                    promoted=True,
                    unavailable=False,
                    pending_decodes=pending_decodes,
                    now_s=now_s,
                )
            # Work-conserving fallback: no decode turn available in current round
            return self._finalize_pick(
                chosen=cand,
                original_cand=cand,
                mode="normal",
                rho=rho,
                promoted=False,
                unavailable=True,
                pending_decodes=pending_decodes,
                now_s=now_s,
            )

        # Case B: scarcity-guarded symmetric pacing when density is low and prefillers outnumber decoders
        if (
            self.symmetric_round_pacing
            and cand.current_phase == "decode"
            and rho < self.prefill_density_threshold
            and pending_prefills > pending_decodes
        ):
            paced_prefill: InferenceRequest | None = None
            for r in self._current_round[1:]:
                if r.current_phase == "prefill":
                    paced_prefill = r
                    break
            if paced_prefill is not None:
                return self._finalize_pick(
                    chosen=paced_prefill,
                    original_cand=cand,
                    mode="prefill_pace",
                    rho=rho,
                    promoted=False,
                    unavailable=False,
                    pending_decodes=pending_decodes,
                    now_s=now_s,
                )

        # Case C: ordinary logical RR turn
        return self._finalize_pick(
            chosen=cand,
            original_cand=cand,
            mode="normal",
            rho=rho,
            promoted=False,
            unavailable=False,
            pending_decodes=pending_decodes,
            now_s=now_s,
        )

    def _finalize_pick(
        self,
        chosen: InferenceRequest,
        original_cand: InferenceRequest,
        mode: str,
        rho: float,
        promoted: bool,
        unavailable: bool,
        pending_decodes: int,
        now_s: float,
    ) -> tuple[InferenceRequest, int]:
        self._pending_start_s = now_s
        self._pending_req = chosen
        self._pending_mode = mode
        self._last_decision_meta = {
            "logical_round_id": self._logical_round_id,
            "scheduling_mode": mode,
            "prefill_density": rho,
            "density_threshold": self.prefill_density_threshold,
            "window_ms": self.window_ms,
            "promoted_decode": promoted,
            "original_rr_request_id": original_cand.request_id,
            "pending_decode_turns": pending_decodes,
            "promotion_unavailable": unavailable,
        }
        return chosen, self.quantum_tokens

    def on_step_done(self, request: InferenceRequest, tokens_run: int, phase: str) -> None:
        end_s = self._clock()
        start_s = self._pending_start_s if self._pending_start_s is not None else end_s
        if end_s < start_s:
            end_s = start_s
        elapsed_s = end_s - start_s

        # Service-unit accounting consistent with RoundRobinPolicy
        request.service_units += float(tokens_run)

        if phase == "prefill" and elapsed_s > 0.0:
            self._prefill_intervals.append((start_s, end_s))
            self._prune_expired(end_s)

        mode = self._pending_mode
        if mode == "bootstrap":
            self.bootstrap_steps += 1
            self.bootstrap_service_s += elapsed_s
            if request.is_finished or request.current_phase != "prefill":
                if not request.is_finished:
                    self._move_to_back_of_logical_order(request)
                if self._bootstrap_target is request:
                    self._bootstrap_target = None
        elif mode == "bootstrap_cool":
            self.bootstrap_cool_steps += 1
            self.total_promotions += 1
            if not request.is_finished:
                self._move_to_back_of_logical_order(request)
        else:
            if mode == "promoted_decode":
                self.total_promotions += 1
            elif mode == "prefill_pace":
                self.total_prefill_paces += 1
            if self._last_decision_meta.get("promotion_unavailable"):
                self.total_promotion_unavailable += 1
            # Consume this request's single turn in the current logical round
            if request in self._current_round:
                self._current_round.remove(request)

        self._pending_start_s = None
        self._pending_req = None
        self._pending_mode = "normal"

    def on_complete(self, request: InferenceRequest) -> None:
        if request in self._logical_order:
            self._logical_order.remove(request)
        if request in self._current_round:
            self._current_round.remove(request)
        if self._bootstrap_target is request:
            self._bootstrap_target = None
        if self._pending_req is request:
            self._pending_req = None
            self._pending_start_s = None
            self._pending_mode = "normal"

    def active_count(self) -> int:
        return len(self._logical_order)

    def snapshot_state(self, request: InferenceRequest | None = None) -> dict[str, Any]:
        base = super().snapshot_state(request)
        base.update(self._last_decision_meta)
        return base

    def config_summary(self) -> dict[str, Any]:
        """Return a JSON-serializable summary of this policy's frozen parameters."""
        return {
            "policy": self.name,
            "decode_quantum_tokens": self.quantum_tokens,
            "prefill_chunk_size": self.prefill_chunk_size,
            "window_ms": self.window_ms,
            "prefill_density_threshold": self.prefill_density_threshold,
            "bootstrap_enabled": self.bootstrap_enabled,
            "bootstrap_max_prefill_burst": self.bootstrap_max_prefill_burst,
            "symmetric_round_pacing": self.symmetric_round_pacing,
            "calibration_sha256": self.calibration_sha256,
        }
