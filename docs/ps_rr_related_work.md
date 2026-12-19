# Why investigate Power-Shaping Round Robin?

**Design note · 17 December 2026 · Proposed experiment**

Can a single GPU serve the same requests with the same per-request turn sizes as Round Robin (RR), yet draw less peak power by changing the order of those turns?

## What we observed

The [V1 run table](../results/summary/per_run_metrics.csv) contains five repetitions per policy for Qwen3-4B, `vram_stress`, concurrency 16. The table below reports means of run-level statistics. TTFT starts at admission to the scheduler.

| Policy | Mean power | Sampled peak power | Integrated energy | Makespan | TTFT p95 |
|---|---:|---:|---:|---:|---:|
| FIFO | 125.96 W | 144.16 W | 34.03 kJ | 270.17 s | 126.99 s |
| RR | 124.89 W | 199.81 W | 33.83 kJ | 270.88 s | 12.55 s |

RR reduced the admission-based TTFT p95 by about 90% while raising the sampled peak by about 39%. The [paired comparisons](../results/summary/paired_vs_fifo.csv) give an RR minus FIFO peak difference of 55.65 ± 0.87 W and an energy difference of −193.76 ± 331.34 J (paired 95% confidence intervals). The energy interval includes zero. This does not establish equivalence.

The [stress campaign index](../results/raw/campaign_20261216T050452Z_stress_4eed7f.json) identifies the underlying traces. Aligning the decision and telemetry timestamps showed 19–20 prefill starts in the second preceding the sampled maximum in each of the 15 preemptive runs, versus 0–5 under FIFO. This association motivated a test of prefill timing. Start counts alone do not measure GPU occupancy or establish causality.

## How prior work shaped the design

| Work | What we learned | Consequence for this project |
|---|---|---|
| Cho et al., [PASCAL](https://arxiv.org/abs/2602.11530) | Reasoning and answering have different user-visible latency requirements. PASCAL uses phase-dependent prioritization, pacing and migration. | Phase awareness already has precedent. Our controller observes prefill and decode steps on one GPU and needs no reasoning markers. |
| Agrawal et al., [Sarathi-Serve](https://arxiv.org/abs/2403.02310) | Chunking long prompts permits mixing prefill with decode in batches while limiting generation stalls. | Our engine executes one request per step. Keep the existing chunk and quantum sizes fixed to study sequential order. |
| Sheng et al., [Fairness in Serving Large Language Models](https://www.usenix.org/conference/osdi24/presentation/sheng) | Virtual Token Counter accounts for the service clients receive under continuous batching. | Make the service rule auditable. A promoted decode consumes its existing turn. Equal turns do not imply equal GPU time or VTC's fairness guarantees. |
| [TAPAS](https://www.microsoft.com/en-us/research/publication/tapas-thermal-and-power-aware-scheduling-for-llm-inference-in-cloud-platforms/) | Historical power and temperature data can guide cloud placement, routing and VM configuration. | Use measured traces for offline calibration. At runtime the only control is which admitted request advances next. |
| Li et al., [Smoothing the Ramp, Not the Peak](https://arxiv.org/abs/2608.01250) | In their setting, chunked prefill reduced power ramp rates while sampled peaks stayed similar. | Measure peak and ramp separately. A smoother trace can still reach the original peak. |

## Proposed design

The earlier two-queue proposal shortened mixed-phase decode turns from 16 tokens to 2. That would change both execution order and the number of scheduling and synchronization points. **PS-RR keeps the RR turn sizes and permits a bounded change of order within a round.**

1. When a new round would start with only prefill requests, finish the prompt with the fewest remaining chunks, breaking ties by arrival order. Execute one normal chunk per decision. This bootstrap is an explicit exception to round fairness. Keep the new decoder available late in the first round so it can be promoted when useful.
2. Freeze the runnable membership and logical order of the round. Each member has one turn. New arrivals wait for the next round. Preserve logical order across rounds independently of the physical execution order.
3. Measure the fraction of a trailing time window occupied by prefill steps. When the next ordinary turn is prefill and the fraction exceeds a calibrated threshold, promote the earliest unused decode turn in this round, if one exists. Remove its original slot. Otherwise continue in order. Never idle waiting for a decoder.
4. Calibrate offline from V1, freeze the selected parameters before V2, and log every promotion and missed opportunity. The threshold is a scheduling heuristic. It cannot enforce a hardware power limit.

The design combines established techniques for this specific dispatcher. We make no claim of being the first to use them. A separate ramp-rate controller would optimize a secondary metric. A KV-residency policy remains a useful future experiment, especially for memory-constrained serving, but it answers a different question from the observed power peaks.

## What would count as evidence?

Compare PS-RR with fresh FIFO and RR controls under the same V2 conditions. Check per-request output hashes and the sequence of phase, tokens processed and tokens generated against RR. Report prefill density, promotion counts, sampled peak, energy, TTFT, completion latency and fairness. Include arrival-based latency where the arrival model permits it. The bootstrap and the promotion rule both affect ordering, so a three-policy comparison estimates their combined effect.

The proposed full matrix has 12 baseline and 15 stress workload/concurrency combinations, with five repetitions each. This yields 135 observations per policy and 405 V2 runs with both controls. Preserve V1 separately. See [D8](decisions.md#d8--campaign-integrity-and-measurement-compatibility) for timing, telemetry and compatibility limitations.

## Implementation, calibration & feasibility status (updated 2026-12-17)

- **Full technical specification & V2 SSH runbook:** [docs/ps_rr.md](ps_rr.md)
- **Implementation:** `scheduler/power_shaping_rr.py` (`ps_rr`, display label `PS-RR`), validated by 147 passing tests (`tests/test_power_shaping_rr.py`, `tests/test_interleaving.py` on Qwen2 & Qwen3) and exact per-request `(phase, tokens_processed, tokens_generated)` conservation vs. RR.
- **Offline V1 calibration:** `scripts/calibrate_ps_rr.py` → `results/calibration_ps_rr/calibration_report.md` (SHA `8036890ae2123697`): confirmed `R² = 0.773` (`0.844` on active prefill) on `stress` at `W_sensor = 1000 ms`, `500.4 ms` NVML refresh cadence, freezing control parameters `W = 500 ms`, `tau = 0.30` (`baseline`) / `0.40` (`stress`).
- **Feasibility refinements from 27-config offline replay (`scripts/replay_ps_rr.py`):** Added two configurable, strictly constraint-preserving refinements to eliminate the C=16 Pigeonhole decoder deficit and Wave-2 front-loaded decoder spike observed under strict 1-decoder one-way PS-RR: density-interleaved bounded bootstrap (`bootstrap_max_prefill_burst = 4`; `null` reproduces 1-decoder mode) and scarcity-guarded symmetric within-round pacing (`symmetric_round_pacing = true`). See [D9](decisions.md#d9--power-shaping-round-robin-ps-rr-v1-calibration-and-v2-protocol).
