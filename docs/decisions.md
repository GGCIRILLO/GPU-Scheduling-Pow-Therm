# Decisions

Design and protocol decisions (AGENTS.md: protocol or metric changes must be recorded here).

| Date | Decision | Reason |
| --- | --- | --- |
| 2026-11-12 | T2.7: no fallback to PyTorch; the custom engine is the engine for M3-M6 | CPU reference matches HF on the 20 validation prompts; CUDA kernels compile (nvcc 13.5, sm_89) and share the same tests. Revisit only if the CUDA tests fail on the GPU machine. |
| 2026-11-12 | Forward pass written once against an abstract `Backend` (CPU reference + CUDA) | Development machine has no NVIDIA GPU; the CPU backend validates the full pipeline against PyTorch, the CUDA backend reuses the same graph and tests. |
| 2026-11-12 | RoPE follows the HF "rotate_half" convention | The exported HF checkpoint has q/k weights permuted for it; using the interleaved llama2.c layout would be wrong. |
| 2026-11-12 | Validation criterion: per-step logits within 1e-4 (scaled by max(1, abs(logit))) and identical greedy tokens | FP32 everywhere; a divergence is tolerated only at an HF near-tie (< 1e-3). |
| 2026-11-12 | Scheduler service accounted in tokens (prefill + generated), not wall time | Deterministic schedules identical across repetitions; power differences cannot come from scheduler timing noise. |
| 2026-11-12 | `config.yaml`: `cfs.latency_target_ms` replaced by `cfs.sched_latency_tokens` (32); added `eevdf.run_to_parity` (true) | Consistent with token accounting; no experiment had used the old key. |
| 2026-11-12 | CFS arrivals placed at `min_vruntime` without START_DEBIT; EEVDF arrivals with zero lag (`v = V`) | Requests never sleep and re-join, so lag preservation for sleepers is not needed. |
| 2026-11-12 | M3 admission: arrivals wait in a FIFO admission queue and enter the policy only when a KV slot is free (`--max-concurrent` slots, preallocated) | Bounded memory, fails up front instead of mid-run; the policy only ever sees requests it can run. Queue wait before admission is reported separately (`queue_wait_s`). |
| 2026-11-12 | One step at a time, synchronised (no batching across requests); a step is one prefill chunk (`--prefill-chunk`, default 64) or `--decode-tokens` decode tokens (default 1) | Matches the project framing (the policy picks which request advances); per-step timing is exact. Batching is out of scope (M7 at most). |
| 2026-11-12 | Service charged to the policy = tokens processed by the step (prefill chunk length, or decode tokens) | Consistent with the M4 token accounting. Requests whose `prompt + max_new - 1 > max_ctx` are rejected before the run. |
| 2026-11-12 | Metric definitions: `ttft_s = first_token_s - arrival_s`, `latency_s = complete_s - arrival_s`, `decode_tok_s = (generated-1)/(complete_s-first_token_s)`; times are seconds since run start (steady_clock) | Defined once here so M6 analysis uses the same definitions. |
| 2026-11-12 | M5 workloads use the fixed prompt set (`prompts_v1.jsonl`) with two classes (short 10-13 tok + 32 new, long 118-131 tok + 256 new) instead of the `config.yaml` length distributions | Identical prompts across policies and repetitions; length mix controlled only by `--p-long`. `config.yaml` `workload.*` length keys are not used by the generator. |
