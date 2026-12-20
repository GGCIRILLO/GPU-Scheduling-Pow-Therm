# Architecture & Experimental Decisions Log

This document records major technical and methodological decisions per `AGENTS.md`.

---

## D1 — Primary Inference Engine: Step-Level PyTorch + Pluggable Backend Interface

- **Date:** 2026-12-09
- **Decision:** Build the primary step-level LLM inference engine in Python on top of PyTorch and Hugging Face Transformers (bypassing `model.generate()`), placed behind an abstract `engine/backend.py::InferenceBackend` interface. Defer custom CUDA C++ inference kernels (RMSNorm, matvec, KV-cache attention) to optional Milestone M7 behind the same interface.
- **Rationale:**
  - Directly aligns with the approved course proposal (Embedded Systems + Advanced Operating Systems).
  - Unblocks M2–M6 end-to-end experimentation on the RTX 4070 without risking schedule slip in low-level kernel bring-up.
  - Preserves exact numerical parity against standard `model.generate()` and allows apples-to-apples comparison if a custom CUDA C++ backend is added later in M7.
- **Consequences:**
  - Request state, KV-cache lifecycle management, scheduling policies (`FIFO`, `RR`, `CFS`, `EEVDF`), and dispatcher run in Python.
  - Every engine step (`prefill_chunk` or `decode_step`) synchronizes the GPU (`torch.cuda.synchronize()`) so step latency, TTFT, and NVML telemetry boundaries are accurate.
  - `CMakeLists.txt` and `engine/kernels/` remain intact for optional M7 CUDA work.

---

## D2 — Target GPU & Model Pair Selection (RTX 4070, 12 GB VRAM)

- **Date:** 2026-12-09
- **Decision:** Target desktop **NVIDIA GeForce RTX 4070 (12 GB GDDR6X VRAM, Ada Lovelace `sm_89`, 504.2 GB/s bandwidth, 36 MB L2, 200 W TDP)** accessed over SSH. Use two ungated native-BF16 decoder-only models plus an offline synthetic debug model:
  1. **Baseline (comfortable fit):** `Qwen/Qwen2.5-3B-Instruct` (BF16, 3.09B params, ~5.75 GiB weights, 36 KiB/token KV cache).
  2. **Stress model:** `Qwen/Qwen3-4B-Instruct-2507` (BF16, 4.02B params, ~7.49 GiB weights, 144 KiB/token KV cache — 4× KV cache per token).
  3. **Debug/CI model:** Offline tiny synthetic `Qwen2ForCausalLM` initialized in-memory (`models.debug` in `config.yaml`).
- **Rationale:**
  - Both real models are **ungated** (no Hugging Face license gate or token required on the SSH machine) and use standard built-in `transformers` architectures (`Qwen2ForCausalLM` and `Qwen3ForCausalLM`, no `trust_remote_code`).
  - Staying in pure native **BF16** for both models avoids `bitsandbytes` INT8/NF4 dequantization overhead, preserving clean compute-bound prefill vs. memory-bound decode behaviour. Note that a 7B 4-bit model (~4.5 GiB) actually uses *less* VRAM and memory bandwidth per token than a 3B BF16 model, whereas `Qwen3-4B-Instruct-2507` in BF16 pushes total VRAM to ~10.5–10.8 GiB (~90% of 12 GB) at 16 concurrent requests × 1024 tokens and exerts 4× higher per-token KV-cache pressure.
  - See `docs/models.md` for full byte-level derivations and concurrency limits.

---

## D3 — Deterministic Greedy Decoding & Interleaving Parity

- **Date:** 2026-12-09
- **Decision:** Use deterministic greedy decoding (`argmax`, `do_sample=False`) for all scheduling benchmarks and require:
  1. Single-request chunked prefill + step-level decode matches `model.generate(do_sample=False)` token-for-token.
  2. Multi-request interleaved execution under FIFO, RR, CFS, and EEVDF produces identical per-request token sequences to sequential execution.
- **Rationale:** Guarantees that total computational work (exact token counts per prompt and generation) is conserved across policies (RQ1–RQ4), isolating scheduling effects from stochastic output-length variance.

---

## D4 — Auto-Detection & Graceful Degradation on Target SSH Machine

- **Date:** 2026-12-09
- **Decision:** Auto-detect GPU capabilities, NVML counters (power, cumulative energy, throttle reasons, power-limit control), Linux RAPL/hwmon telemetry, CPU scaling governors, and Hugging Face network/cache availability at runtime. Never crash when unprivileged or on CPU-only development machines.
- **Rationale:** Final SSH privilege level (e.g. `sudo` for `nvidia-smi -pl` or `cpupower`) is not assumed in advance. Every capability flag and system state (governor, power limit, competing GPU processes) is logged in `docs/env_<hostname>.md` and run metadata so experimental conditions remain auditable.

---

## D5 — Calibration via PyTorch Synthetic Workloads (Primary) + Optional CUDA Kernels

- **Date:** 2026-12-09
- **Decision:** Add native PyTorch synthetic compute-bound (BF16/FP32 GEMM matmul) and memory-bound (large-buffer streaming copy/elementwise) stress workloads directly to `scripts/calibrate.py --mode pytorch`, while preserving `--mode cuda` for the optional `stress_runner` CUDA binary.
- **Rationale:** Matches Section 6 of the proposal ("two synthetic PyTorch stress workloads (compute-bound matmul and memory-bound memory/elementwise operations) for telemetry calibration") and removes the requirement to compile CUDA binaries before running GPU calibration on the RTX 4070.

---

## D6 — Scheduling Cost Model & EEVDF Zero-Lag Invariant

- **Date:** 2026-12-09
- **Decision:**
  - All four policies (`fifo`, `rr`, `cfs`, `eevdf`) operate on request-level steps (one prefill chunk of up to `prefill_chunk_size` tokens or one decode turn of up to `quantum` tokens).
  - For CFS-like and EEVDF accounting, prefill tokens can be weighted relative to decode tokens (`prefill_token_cost`, configurable in `config.yaml`, default `0.25` to reflect that chunked prefill amortizes weight reads across many tokens vs. 1 token/read in decode; setting `1.0` reverts to raw token counts).
  - EEVDF maintains system virtual time $$V$$ as the exact weight-averaged virtual runtime of active requests ($$V = \frac{\sum w_j v_j}{\sum w_j}$$, matching Linux 6.6 `avg_vruntime`), guaranteeing exact zero-sum lag conservation and that at least one active request is always eligible ($$v_i \le V$$).
- **Rationale:** Prevents floating-point eligibility deadlocks, ensures late arrivals enter with zero lag (immediately eligible without starving running requests), and accurately models the cost difference between chunked prefill and autoregressive decode. See `docs/policies.md`.

---

## D7 — Stratified 256-Prompt Bank from Dolly-15k & CNN/DailyMail

- **Date:** 2026-12-09
- **Decision:** Replace the initial 24 hand-written prompts with a frozen, versioned **256-prompt benchmark bank** (`workload/prompts.json`, v2.0.0) generated reproducibly via `scripts/build_prompt_bank.py --seed 42` from two ungated public datasets, with exact token lengths measured by the `Qwen/Qwen2.5-3B-Instruct` tokenizer:
  - `short` (64 prompts, 24–80 tokens, median 33): `databricks/databricks-dolly-15k` (CC-BY-SA-3.0, stratified across categories)
  - `medium` (64 prompts, 198–378 tokens, median 273): `databricks/databricks-dolly-15k` (CC-BY-SA-3.0, instruction + context passages)
  - `long` (64 prompts, 512–887 tokens, median 650): `abisee/cnn_dailymail` (`3.0.0/test`, Apache-2.0, news summarization)
  - `xlong` (64 prompts, 902–1372 tokens, median 1053): `abisee/cnn_dailymail` (`3.0.0/test`, Apache-2.0, long-article VRAM stress)
- **Rationale:** Eliminates prompt repetition up to `num_requests = 64` per bucket (avoiding small-sample natural-EOS bias), replaces self-referential prompts with standard real-world NLP/serving corpora with row-level provenance (`source_dataset`, `source_row_idx`), adds `xlong` prompts (`vram_stress` workload profile) capable of pushing `Qwen/Qwen3-4B-Instruct-2507` close to the RTX 4070's 12 GB VRAM limit, and keeps SSH execution offline-safe by freezing the sampled JSON in the repository.

---

## D8 — Campaign integrity and measurement compatibility

**2026-12-17.** Preserve the published schema 1.0 artifacts and their metric definitions. The original 540 final runs used closed-loop admission, fixed seed 42, and distinct cooldown ceilings of 45 °C for baseline and 56 °C for stress. Nominal staggered arrivals affected order only. The prefill service cost of 0.25 is a virtual accounting assumption. The four schedulers can take different numbers of steps.

- New schema 1.1 manifests identify their campaign and record run options, cooldown ceiling, process probe status, enforced power limit when readable and separate CUDA allocator peaks. Unknown write privileges remain unset. Final runs require verified cooldown and CUDA. Synthetic and mock experiments belong in temporary directories.
- The analysis loader recovers schema 1.0 membership from campaign indexes. Comparisons require one complete observation per expected policy and repetition, matching workload, seed, configuration, model and output digests. Select overlapping campaigns separately. A failed or context-limited run stays on disk for diagnosis. Comparative reporting stops before writing any tables on invalid inputs.
- The original TTFT and latency use admission time. Additional arrival-based p95 metrics subtract scheduled arrivals only for enforced arrivals or all-zero timestamps. The active clock range uses positive SM clock and GPU utilization samples. Neither clock range establishes throttling by itself. The original VRAM peak samples step boundaries. CUDA allocator peaks include temporary allocations and are unavailable for historical runs.
- Energy continues to use trapezoidal integration. New summaries also expose cumulative NVML energy and the symmetric gap, with the original 5% warning threshold. No correction factor is applied. Polling at 10 Hz can return repeated sensor values.
- See [decision logs](policies.md#4-decision-logging-schedulerdecision_logpy) for the historical EEVDF timestamp convention. Future changes to logging and accounting overhead warrant fresh controls within each new benchmark campaign.

---

## D9 — Power-Shaping Round Robin (PS-RR), V1 Offline Calibration, and V2 Protocol

- **Date:** 2026-12-17
- **Decision:** Implement **Power-Shaping Round Robin (`ps_rr` / `PowerShapingRoundRobinPolicy`)** as a fifth request-level scheduling policy (replacing the abandoned PA-RR concept), calibrate its model-specific control parameters offline strictly from the immutable 540-run V1 dataset (`results/calibration_ps_rr/calibration_summary.json`, SHA `8036890ae2123697`), and run the 405-run V2 RTX 4070 validation campaign (`fifo`, `rr`, `ps_rr`) into separate output directories (`results/raw_ps_rr/`, `results/summary_ps_rr/`, `results/figures_ps_rr/`) using a common `56.0 °C` cooldown ceiling across both `baseline` and `stress` with explicit `--ignore-eos`.
- **Rationale:**
  - **Empirical V1 evidence:** Aligning V1 step intervals against deduplicated active-inference NVML power updates (500.4 ms sensor refresh, ~1,000 ms averaging window) confirmed that trailing 1,000 ms prefill density explains 77.3% of active board-power variance on `stress` (84.4% when prefill is active) and 28.5% on `baseline`, with holdout repetition 4 tracking calibration repetitions 0–3 closely.
  - **Why PA-RR was rejected:** Shortening mixed-phase decode turns from 16 tokens to 2 confounded turn ordering with step granularity and synchronization overhead. PS-RR strictly preserves RR's 16-token decode quantum and 256-token prefill chunk.
  - **Feasibility refinements (Spec Section 8.5):** Deterministic offline replay on V1 step durations showed that strict 1-decoder, one-way PS-RR still suffered 15-chunk (782 ms) prefill bursts on `stress/vram_stress/C16` (Pigeonhole decoder deficit) and 13-chunk bursts at Wave 2 when older decoders sat ahead of newly admitted prefillers. Two minimal, configurable, strictly constraint-preserving refinements — **density-interleaved bounded bootstrap** (`bootstrap_max_prefill_burst = 4`) and **scarcity-guarded symmetric within-round pacing** (`symmetric_round_pacing = true`, active only when `n_prefill > n_decode` within the current round) — cut the worst consecutive prefill burst on `vram_stress/C16` from 3,186 ms (RR) and 782 ms (1-boot) down to 251 ms (0 missed promotions) while conserving exact per-request `(phase, tokens_processed, tokens_generated)` sequences across all 27 V1 configs.
  - **Common V2 cooldown (`56.0 °C`):** V1 used 45 °C for `baseline` and 56 °C for `stress` (see D8). V2 uses a single achievable `56.0 °C` target across both models with fresh matched `fifo` and `rr` controls so thermal baselines remain consistent within and across V2 campaigns without silently changing conditions mid-campaign.
- **Consequences:**
  - `config.yaml` freezes `window_ms = 500` (matching one 16-token decode step so one promoted decode flushes the control window), `prefill_density_threshold = 0.30` (`baseline`) / `0.40` (`stress`), `bootstrap_max_prefill_burst = 4`, and `symmetric_round_pacing = true`.
  - `scheduler/decision_log.py` preserves exact 23-column V1 CSV formatting for `fifo`/`rr`/`cfs`/`eevdf` and appends 9 additive PS-RR columns only for `ps_rr` runs; all V1 raw/summary/figure artifacts remain untouched.
  - Full technical specification, calibration tables, offline replay results, and exact multi-night RTX 4070 SSH commands live in [docs/ps_rr.md](ps_rr.md).
  - **V2 Empirical Outcome (2026-12-20, 405 final RTX 4070 runs, `results/summary_ps_rr/`, commit `04c3dfd`):** All 405 runs completed with 0 failures and 135/135 bit-for-bit parity (both within V2 and against V1). PS-RR passed all 7 pre-registered criteria on `stress/vram_stress/C=16` (`peak_power_w` `157.26` vs. `199.57 W` RR, −21.20%, `p < 0.0001`; `0.000 s` total dwell `≥ 160 W` across all 135 PS-RR runs vs. `86.18 s` RR; max single `stress` PS-RR run `159.21 W`; peak temp `−2.0 °C`; TTFT p95 `−78.42%` vs. FIFO; Jain `0.990`; energy `+0.87%` / makespan `+0.77%` vs. RR; `0` missed promotions). The campaign also established a two-timescale split: NVML `SwPowerCap` duration remained conserved (`6.11–6.41 s`, `p = 0.88`) because 100% of `SwPowerCap` events occur within `0.67 s` of individual prefill chunks, whereas ~1 s board peaks and thermal spikes are driven by multi-chunk clustering and are suppressed by PS-RR (full tables and analysis in [docs/ps_rr.md](ps_rr.md#18-v2-rtx-4070-empirical-results-405-final-runs)).
