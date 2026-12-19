# Request-Level Scheduling Policies

> **Important Scope Clarification:** All five policies implemented in `scheduler/` (`fifo`, `rr`, `ps_rr`, `cfs`, `eevdf`) are **user-space, request-level re-implementations** that choose which LLM inference request executes the next step (one prefill chunk or one decode step of `N` tokens). They are **not** the Linux kernel CPU schedulers and do **not** replace or modify the GPU hardware warp/CTA scheduler.

---

## 1. Execution Granularity & Step Parity

Every policy implements `scheduler/base.py::SchedulingPolicy`:
- `on_arrival(request)` — register an admitted request
- `pick_next() -> (request, decode_quantum_tokens) | None` — select the next request to advance
- `on_step_done(request, tokens_run, phase)` — update policy state after GPU-synchronized step completion
- `on_complete(request)` — release scheduler state when a request finishes or fails

Each PyTorch step synchronizes on CUDA. The final campaigns used prefill chunks of up to 256 tokens. FIFO and RR used 16-token decode turns, CFS-like used 8, and EEVDF used request slices of 8, 16 or 32. The number of synchronization points therefore depends on the policy and workload. Model `decode_step_tokens` supplies the FIFO/RR fallback when the scheduler has no explicit quantum. EEVDF applies its configured minimum to both the deadline and the decode quantum.

---

## 2. Service Cost Model (Prefill vs. Decode)

During a step that processes `tokens_run` tokens in phase `phase ∈ {"prefill", "decode"}`, CFS-like and EEVDF account service units as:

$$
\Delta S = \text{tokens\_run} \times c_{\text{phase}}, \qquad
c_{\text{decode}} = 1.0, \quad c_{\text{prefill}} = \texttt{prefill\_token\_cost} \;(\text{default } 0.25)
$$

Because a 256-token prefill chunk reads model weights once and amortizes them across 256 tokens (compute-bound GEMM), whereas decode reads model weights once per generated token (memory-bound GEMV), weighting prefill tokens by `prefill_token_cost` prevents a single prefill chunk from penalizing a request's virtual runtime as heavily as 256 autoregressive decode tokens. Setting `prefill_token_cost: 1.0` reverts to unweighted raw token accounting.

---

## 3. Policy Specifications

### 3.1 FIFO (`scheduler/fifo.py`)
- **Rule:** Non-preemptive run-to-completion in arrival order. Always returns the head request until `on_complete()`.
- **Preemptions:** 0.
- **Peak live KV caches:** 1 active request at any instant (frees KV cache on completion before starting the next request).
- **Expected trade-off:** Minimizes context switching and active KV footprint, but suffers from head-of-line blocking when short requests arrive behind long generations.

### 3.2 Round Robin (`scheduler/round_robin.py`)
- **Rule:** Preemptive FIFO queue with configurable `quantum_tokens` (default 16). After each prefill chunk or `quantum_tokens` decode step, an unfinished request rotates to the tail of the queue.
- **Expected trade-off:** Equal token-turn sharing across all active requests regardless of weights; lowers short-request TTFT and completion latency at the expense of up to `max_concurrency` simultaneously live KV caches.

### 3.2b Power-Shaping Round Robin (`scheduler/power_shaping_rr.py`, ID `ps_rr`)
- **Rule:** Preserves RR's exact decode quantum (16 tokens) and prefill chunk size (256 tokens), organizing execution into explicit logical RR rounds (one turn per runnable request, logical order preserved across rounds, new arrivals join the next round) with a trailing-window prefill density estimator $$\rho_P(t)$$ (`W = 500 ms`, full-window startup denominator).
- **Mechanisms:**
  1. **Density-interleaved bounded bootstrap** at round boundaries when active prefillers lack sufficient co-running decoders (`bootstrap_max_prefill_burst = 4`; `null` selects strict single-decoder bootstrap), advancing the fewest-remaining-chunks prompt and interleaving an RR-ordered decode turn whenever $$\rho_P \ge \tau$$.
  2. **Density-triggered decode promotion:** When the logical candidate is prefill and $$\rho_P \ge \tau$$ (`0.30` baseline, `0.40` stress), promotes the earliest unserved decode turn in the current round in $$O(C)$$ time (falling back immediately to prefill if none exists — strictly work-conserving).
  3. **Scarcity-guarded symmetric within-round pacing:** When $$\rho_P < \tau$$, the logical head is decode, and unserved prefill turns strictly outnumber unserved decode turns in the current round, serves the earliest unserved prefill turn so scarce decode turns remain available later in the same round.
- **Expected trade-off:** Cuts sustained multi-second prefill clustering and sampled peak GPU power while preserving exact per-request step sequences, output parity, high Jain fairness, and strong TTFT reduction vs. FIFO. See [docs/ps_rr.md](ps_rr.md) for full specification, V1 calibration, and V2 validation protocol.

### 3.3 CFS-like (`scheduler/cfs.py`)
- **Rule:** Weighted proportional-share scheduler modeled after Linux's Completely Fair Scheduler.
- **Virtual runtime update:**

$$
v_i \mathrel{+}= \Delta S \cdot \frac{w_0}{w_i}
$$

  where $$w_0 = \texttt{base\_weight}$$ (default 1024.0) and $$w_i > 0$$ is request $$i$$'s weight.
- **Selection:** Picks the active request minimizing $$(v_i, \text{arrival\_seq}_i)$$ for `min_granularity_tokens` decode tokens (or one prefill chunk).
- **New arrivals:** Placed at the monotonic watermark `min_vruntime` (updated as $$\max(\text{min\_vruntime}, \min_{j \in A} v_j)$$) so newly arriving requests neither starve active requests nor lose fairness.

### 3.4 EEVDF (`scheduler/eevdf.py`)
- **Rule:** Request-level re-implementation of **Earliest Eligible Virtual Deadline First** (Stoica & Abdel-Wahab, 1995; default Linux CPU scheduler since kernel 6.6).
- **System virtual time (Linux `avg_vruntime` invariant):**

$$
V = \frac{\sum_{j \in A} w_j v_j}{\sum_{j \in A} w_j}
$$

- **Lag (in service units):**

$$
\text{lag}_i = \frac{w_i}{w_0}(V - v_i)
$$

  Notice that $$\sum_{i \in A} \text{lag}_i = 0$$ holds identically at every step, guaranteeing that at least one active request is always eligible.
- **Eligibility:** Request $$i$$ is eligible iff $$\text{lag}_i \ge 0$$ (equivalently $$v_i \le V + \epsilon$$, $$\epsilon = 10^{-9}$$).
- **Virtual deadline:**

$$
d_i = v_i + \frac{q_i \cdot w_0}{w_i}
$$

  where $$q_i = \texttt{slice\_tokens}_i$$ expresses the request's desired slice length (smaller $$q_i$$ signals higher latency sensitivity).
- **Selection:** Among all eligible active requests, selects the request with the earliest virtual deadline $$(d_i, v_i, \text{arrival\_seq}_i)$$ and grants it a decode quantum of $$q_i$$ tokens (or one prefill chunk).
- **New arrivals & departures:** A newly admitted request enters at $$v_i = V$$ (zero lag → immediately eligible without shifting $$V$$). Upon completion, $$V$$ is recomputed over remaining active requests so the zero-sum lag invariant continues to hold.

---

## 4. Decision Logging (`scheduler/decision_log.py`)

Every scheduling step appends a row to `results/raw/decisions_<run_id>.csv` recording monotonic timestamp (`t_ns`), relative run time (`rel_t_s`), `step_idx`, `policy`, `request_id`, `phase`, `quantum_tokens`, `tokens_processed`, `tokens_generated`, GPU-synchronized `step_elapsed_s`, `queue_len`, `vruntime`, `virtual_deadline`, `lag`, `avg_vruntime`, `vram_allocated_mb`, `kv_cache_mb`, `preempted_prev`, and `completed`.

For manifest schema 1.1 the four scheduling fields refer to the instant of selection. Their `_after` counterparts refer to the state after accounting for the step, before removal of a completed request. CFS-like stores its minimum in the average field. In schema 1.0, only `avg_vruntime` is pre-step. The other three fields refer to the state after the step. A negative historical lag alone cannot establish that an ineligible request was selected.

For `ps_rr` runs, `write_decisions_csv` appends 9 additive diagnostic columns (`logical_round_id`, `scheduling_mode`, `prefill_density`, `density_threshold`, `window_ms`, `promoted_decode`, `original_rr_request_id`, `pending_decode_turns`, `promotion_unavailable`) while preserving the exact 23-column V1 schema for `fifo`, `rr`, `cfs`, and `eevdf`. Existing V1 CSV files remain fully loadable without modification.
