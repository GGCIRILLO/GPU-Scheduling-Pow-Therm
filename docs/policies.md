# Scheduling policies (M4)

All four policies are **user-space, request-level** schedulers. They decide which
inference request the engine advances next (one prefill chunk or one decode step).
They do not replace the GPU hardware scheduler. The CFS-like and EEVDF policies are
re-implementations of the ideas of the Linux schedulers at request level; they are
**not** the kernel schedulers (on Linux 6.6+ the kernel's own fair class is EEVDF).

Code: `scheduler/include/*.h`, `scheduler/src/*.cpp`. Tests: `scheduler/tests/`
(`ctest --test-dir build` or `pytest tests/test_scheduler_cpp.py`).

## Interface

```
on_arrival(r, now)            r becomes runnable
pick_next(now) -> r | null    called before EVERY step; returning another request = preemption
on_step_done(r, service, now) r received `service` units (tokens of the prefill chunk / decode step)
on_complete(r, now)           r leaves the runnable set
```

Service unit: **tokens processed** (prefill tokens + generated tokens). Token-based
accounting keeps the schedule deterministic and identical across repetitions, so
measured power/thermal differences are not caused by timing noise in the
scheduler itself. Steps are atomic: a policy can only switch between steps.

`make_policy(name, PolicyConfig)` builds a policy by name (`fifo`, `rr`, `cfs`,
`eevdf`). Every decision can be recorded with `DecisionLog` (CSV: `t, policy,
chosen_id, prev_id, switch, runnable, chosen_service, chosen_vruntime,
chosen_deadline, state`); the log refuses to overwrite an existing file
(`results/raw/` is append-only).

## FIFO (`fifo`)

Oldest runnable request first, run to completion, never preempted. Minimum number
of switches, maximum head-of-line blocking.

## Round Robin (`rr`, `scheduler.round_robin.quantum_tokens`)

FIFO queue; the front request runs until it has received at least `quantum`
tokens in the current turn, then moves to the tail. Steps are atomic, so a turn can
exceed the quantum by less than one step. New arrivals are appended to the tail
before the expired request is re-queued.

## CFS-like (`cfs`, `scheduler.cfs.*`)

- `vruntime_i += service / weight_i` (weight 1.0 = default share).
- Pick the smallest vruntime (ties: earlier arrival).
- `min_vruntime` is a monotonic lower bound of the runnable vruntimes. A new request
  is placed at `max(vruntime, min_vruntime)` (no START_DEBIT), so it cannot
  monopolise the GPU by starting from 0.
- Preemption (as in `check_preempt_tick`): `ideal = max(min_granularity,
  sched_latency * w_cur / sum(w))`; the current request keeps running while it has
  received less than `min_granularity` tokens since it was picked; after `ideal`
  tokens the smallest vruntime is re-picked; in between it is preempted only if its
  vruntime exceeds the smallest other vruntime by more than `ideal`.

## EEVDF (`eevdf`, `scheduler.eevdf.*`)

- `v_i += service / w_i`; virtual time `V = sum(w_i v_i) / sum(w_i)` over runnable
  requests (kept at its last value when the queue empties).
- `lag_i = w_i (V - v_i)`, eligible iff `lag_i >= 0` (`v_i <= V`).
- Virtual deadline `d_i = v_i + slice_i / w_i`, renewed when `v_i >= d_i`.
- Pick the eligible request with the earliest deadline (ties: earlier arrival).
- Arrival with zero lag: `v_i = V`.
- `run_to_parity` (default on, like Linux `RUN_TO_PARITY`): the current request
  keeps running until its slice is consumed (deadline renewed).
- A per-request `slice` (default `default_slice_tokens`) trades latency for
  switches: a smaller slice gives earlier deadlines and lower waiting time, with the
  same long-run share. Burst length is bounded by lag, not by the slice.

## What the unit tests verify

| Policy | Hand-computed cases and properties |
| --- | --- |
| all | complete all work, no starvation, work conserved, empty queue at the end, one log row per decision |
| FIFO | arrival order, no preemption, head-of-line blocking, idle gap |
| RR | rotation every quantum, overshoot < one step, arrival before expired request, no self-preemption |
| CFS | alternation every ideal slice, weighted vruntime, shares 1:2:3 within 1%, arrival at min_vruntime, min granularity, monotonic min_vruntime |
| EEVDF | hand-computed order, eligibility overriding an earlier deadline, short slice = lower latency with equal share, shares 1:2:3 within 1%, zero-lag placement, sum of lags = 0, V across an empty queue |
