# TODO — GPU Scheduling Pow-Therm

Living task tracker. Update it at the end of every work session.

**How to use**

- `[ ]` todo, `[~]` in progress, `[x]` done, `[!]` blocked.
- Task IDs are stable (`T2.4`). Never renumber; add new tasks as `T2.4b`.
- Each task has: **Output** (files/artifacts) and **Done when** (verifiable check).
- Final power/thermal numbers must come from the target RTX 4070 desktop (`env: final`). Local/CPU/cloud runs are for debugging only (`env: local|cloud`).

---

## RESUME HERE

- **Current milestone:** Both RTX 4070 campaigns are complete, analyzed, and parity-verified:
  - **V1 (540 final runs, 4 policies: `fifo`, `rr`, `cfs`, `eevdf`):** `results/raw/`, `results/summary/`, `results/figures/` (immutable, 135/135 parity ok).
  - **V2 PS-RR (405 final runs, 3 policies: `fifo`, `rr`, `ps_rr`):** `results/summary_ps_rr/`, `results/figures_ps_rr/` (267 figures, 135/135 parity ok within V2 and 135/135 bit-for-bit identical to V1), plus cross-27-config overview figures in `results/v2_synthesis/` (`scripts/v2_ps_rr_synthesis.py`).
  - **Key V2 result (`stress / vram_stress / C=16`):** PS-RR passed all 7 pre-registered criteria: sampled peak power **157.26 W vs. 199.57 W (RR)** (**−42.31 W / −21.20%, p < 0.0001**), `0.000 s` total dwell `≥ 160 W` across all 135 PS-RR runs (max single run `159.21 W` vs. `200.60 W` RR), **−2.0 °C** peak temp (`−4.0 °C` on `baseline/homogeneous/C16`), **−78.42%** TTFT p95 vs. FIFO, **0.990** Jain fairness, **+0.87%** energy / **+0.77%** makespan vs. RR, and **0** missed promotions. Full V2 findings and the two-timescale `SwPowerCap` discovery are documented in `docs/ps_rr.md` (Section 18).
- **Target GPU:** NVIDIA GeForce RTX 4070 (Desktop, 12 GB VRAM, `sm_89`, 504.2 GB/s, 36 MB L2, 200 W TDP) accessed via SSH (`liquid`, Prof. Cattaneo)
- **Selected model pair (BF16, ungated, verified in `docs/models.md`):**
  - `baseline` (comfortable fit): `Qwen/Qwen2.5-3B-Instruct` (3.09B, ~5.75 GiB weights, 36 KiB/tok KV cache)
  - `stress` (VRAM/bandwidth/thermal stress): `Qwen/Qwen3-4B-Instruct-2507` (4.02B, ~7.49 GiB weights, 144 KiB/tok KV cache — 4× KV pressure)
  - `debug` (offline CI/CPU): synthetic tiny `Qwen2ForCausalLM`
- **Next action:** Draft the final course report (`T8.2`) and presentation/demo deck (`T8.3`) combining V1 (540 runs) and V2 PS-RR (405 runs) evidence, figures, and threats to validity.
- **Environment status:** workspace CPU dev/tests [x] (148 tests passing) / V1 RTX 4070 campaign (540 runs) [x] / V2 PS-RR RTX 4070 campaign (405 runs) [x]

---

## Milestone overview

| ID  | Milestone                                        | Status | Needs RTX 4070?         |
| --- | ------------------------------------------------ | ------ | ----------------------- |
| M0  | Structure, config, and environment               | [x]    | done (`env_liquid.md`)  |
| M1  | Telemetry and calibration (NVML + PyTorch)       | [x]    | done (`calibration.md`) |
| M2  | PyTorch step-level inference engine              | [x]    | done                    |
| M3  | Multi-request step execution & KV cache manager  | [x]    | done                    |
| M4  | Request-level scheduling policies                | [x]    | done (+ PS-RR)          |
| M5  | Workload generator and experiment harness        | [x]    | done (945 final runs)   |
| M6  | Analysis, statistics, and plotting               | [x]    | done (V1 + V2 audited)  |
| M7  | Optional extension: custom CUDA C++ backend      | [ ]    | yes (optional)          |
| M8  | Final RTX 4070 experiments, report, presentation | [~]    | data done; writeup next |

Core path: M0 → M6 → M8 (on RTX 4070). M7 (custom CUDA C++ backend behind `InferenceBackend`) is optional, time permitting.

---

## M0 — Structure and environment

- [x] **T0.1 Verify repository layout**
  - Output: layout matches `AGENTS.md` and documented in `README.md`.
- [x] **T0.2 Optional CUDA/C++ toolchain skeleton**
  - Output: `CMakeLists.txt`, `engine/CMakeLists.txt` with configurable `CMAKE_CUDA_ARCHITECTURES` (`89` for RTX 4070); skipped cleanly when `nvcc` is absent.
- [x] **T0.3 Python environment**
  - Output: `requirements.txt` (`torch`, `transformers>=4.51.0`, `accelerate`, `numpy`, `pandas`, `scipy`, `matplotlib`, `nvidia-ml-py`, `pyyaml`, `pytest`).
- [x] **T0.4 `scripts/check_env.sh`**
  - Output: probes OS/kernel, CPU governor, RAPL, `nvidia-smi`, active GPU compute processes, PyTorch CUDA/BF16, NVML capabilities, HF cache/token, and optional `nvcc`/CMake; writes `docs/env_<hostname>.md` without crashing when unprivileged.
  - Remaining: run on the RTX 4070 desktop over SSH to generate `docs/env_<rtx4070_host>.md`.
- [x] **T0.5 Config and metadata**
  - Output: `config.yaml` (RTX 4070 model profiles + scheduler + workload + calibration + telemetry), `harness/metadata.py::collect_metadata()`, `tests/test_metadata.py`.
- [x] **T0.6 Testing and CI basics**
  - Output: `pytest` suite + `.github/workflows/ci.yml`.
- [x] **T0.7 Target GPU & model documentation**
  - Output: `docs/models.md` and `docs/decisions.md` with exact RTX 4070 12 GB VRAM and KV-cache sizing for `Qwen2.5-3B-Instruct` and `Qwen3-4B-Instruct-2507`.

---

## M1 — Telemetry and calibration

- [x] **T1.1 NVML logger** (`telemetry/logger.py`) — 10 Hz background thread, capability probe, metadata CSV writer, graceful NaN degradation.
- [x] **T1.2 Energy computation** (`telemetry/energy.py`) — trapezoidal integration, NVML counter cross-check, summary helper.
- [x] **T1.3 Throttle decoding** (`telemetry/throttle.py`) — bitmask decoder, per-reason durations, GpuIdle excluded.
- [x] **T1.4 CPU telemetry (optional)** (`telemetry/cpu_telemetry.py`) — RAPL, hwmon temperature, CPU governors (gracefully skipped when unreadable).
- [x] **T1.5 Synthetic stress workloads** — PyTorch compute-bound (BF16/FP32 matmul) & memory-bound (large streaming triad) workloads in `scripts/calibrate.py`, plus optional CUDA kernels (`engine/kernels/stress_*.cu`).
- [x] **T1.6 Calibration script** (`scripts/calibrate.py`) — idle/compute/memory phases, append-only CSVs, `docs/calibration.md` report.
- [x] **T1.7 Cooldown procedure** (`scripts/cooldown.py`) — target temperature with stable-window guard and JSON output.
- [x] **T1.8 Final RTX 4070 calibration run** — completed on `liquid` (`docs/calibration.md`, `docs/env_liquid.md`).

---

## M2 — PyTorch step-level inference engine

- [x] **T2.1 Backend interface** (`engine/backend.py`)
  - Abstract `InferenceBackend` ABC (`load_model`, `tokenize`, `detokenize`, `allocate_kv_cache`, `free_kv_cache`, `prefill_chunk`, `decode_step`, `synchronize`, `memory_stats`) + `StepResult`.
- [x] **T2.2 PyTorch step backend** (`engine/pytorch_backend.py`)
  - Bypasses `model.generate()`; explicit chunked prefill and `N`-token decode using Hugging Face `AutoModelForCausalLM` + per-request `DynamicCache` + `torch.cuda.synchronize()` after each step.
  - Supports `baseline` (`Qwen/Qwen2.5-3B-Instruct`), `stress` (`Qwen/Qwen3-4B-Instruct-2507`), `debug` (offline synthetic `Qwen2ForCausalLM` / `Qwen3ForCausalLM`), and `local_files_only`.
- [x] **T2.3 Mock backend** (`engine/mock_backend.py`)
  - Fast deterministic backend for unit-testing dispatcher, schedulers, and harness without large model loads.
- [x] **T2.4 End-to-end greedy parity validation** (`tests/test_pytorch_engine.py`)
  - Verify single-request chunked prefill (multiple chunk sizes) + step decode (multiple step sizes) matches `model.generate(do_sample=False)` token-for-token on both `Qwen2` and `Qwen3` architectures.

---

## M3 — Multi-request execution

- [x] **T3.1 `InferenceRequest` state model** (`engine/request.py`)
  - Fields: id, prompt text/tokens, generated tokens, prompt progress, max_new_tokens, arrival time, weight, slice, vruntime, virtual_deadline, lag, state, timestamps (submitted, first_step, first_token, completed), preemption counter, step counters.
- [x] **T3.2 KV cache manager** (`engine/kv_cache.py`)
  - Isolated per-request KV cache storage, exact byte-level accounting, configurable `max_kv_cache_gb` guard, clean free on completion.
- [x] **T3.3 Multi-request `Dispatcher`** (`engine/dispatcher.py`)
  - Handles arrival scheduling (immediate/burst or timed), concurrency admission window, invokes `policy.pick_next()`, executes `prefill_chunk` or `decode_step`, synchronizes GPU, logs decisions, updates policy state, computes per-request metrics.
- [x] **T3.4 Interleaving correctness test** (`tests/test_interleaving.py`)
  - Run 8 concurrent requests under FIFO, RR, CFS, and EEVDF; assert generated tokens are bit-for-bit identical across all policies and match sequential `model.generate()`.

---

## M4 — Request-level scheduling policies

- [x] **T4.1 Policy interface & factory** (`scheduler/base.py`)
  - `SchedulingPolicy` ABC (`on_arrival`, `pick_next`, `on_step_done`, `on_complete`, `snapshot_state`), `ScheduleDecision`, `create_policy(name, cfg)`.
- [x] **T4.2 FIFO** (`scheduler/fifo.py`) — run-to-completion, no preemption.
- [x] **T4.3 Round Robin** (`scheduler/round_robin.py`) — configurable `quantum_tokens`, rotates request after each prefill chunk or decode quantum.
- [x] **T4.4 CFS-like** (`scheduler/cfs.py`) — weighted `vruntime`, `min_vruntime` arrival placement, configurable `min_granularity_tokens` and `prefill_token_cost`.
- [x] **T4.5 EEVDF** (`scheduler/eevdf.py`) — exact zero-lag system virtual time `V`, per-request `lag`, eligibility (`v_i <= V`), virtual deadline `d_i = v_i + slice * w0 / w_i`, earliest eligible deadline selection.
- [x] **T4.6 Decision logger** (`scheduler/decision_log.py`) — append-only CSV logging every decision with monotonic timestamp and policy state.
- [x] **T4.7 Policy unit tests** (`tests/test_policies.py`) — hand-computed traces, lag conservation, weighted share fairness, short-slice responsiveness, starvation freedom.
- [x] **T4.8 Policy documentation** (`docs/policies.md`) — mathematical formulation and explicit statement that these are user-space request-level re-implementations.

---

## M5 — Workload and harness

- [x] **T5.1 Fixed versioned prompt bank** (`workload/prompts.json`, built via `scripts/build_prompt_bank.py`) — 256 unique real prompts (64 each across `short`, `medium`, `long`, `xlong` buckets) from `databricks/databricks-dolly-15k` and `abisee/cnn_dailymail` with exact Qwen token lengths.
- [x] **T5.2 Seeded workload generator** (`workload/generate.py`) — profiles: `homogeneous`, `mixed_short_long`, `bursty`, `weighted`, `vram_stress`; JSON export/import.
- [x] **T5.3 Append-only experiment harness** (`harness/run.py`, `harness/runner.py`) — loops `model × workload × concurrency × repetition × policy`, runs cooldown, checks competing GPU processes, randomizes policy order per repetition, logs telemetry + requests + decisions + manifest.
- [x] **T5.4 Dry-run pipeline validation** — end-to-end execution with `debug` synthetic PyTorch model into a temp directory.
- [x] **T5.5 Final RTX 4070 benchmark sweeps** — completed V1 (540 runs) and V2 PS-RR (405 runs) on `liquid` (`env: final`, 135/135 parity verified).

---

## M6 — Analysis

- [x] **T6.1 Loader** (`analysis/load.py`) — merges manifests, telemetry CSVs, request CSVs, and decision logs.
- [x] **T6.2 Metrics** (`analysis/metrics.py`) — energy (J, J/tok), power (mean/peak/std), thermal (peak/final temp, SM clock, throttle durations), performance (makespan, tok/s), latency (TTFT, p50/p95/p99, TPOT, normalized turnaround), Jain fairness index.
- [x] **T6.3 Statistics** (`analysis/stats.py`) — mean, std, 95% t-CI per configuration; paired t-test & Wilcoxon vs. FIFO; cross-policy parity audit.
- [x] **T6.4 Plots & CLI** (`analysis/style.py`, `analysis/plots.py`, `analysis/run.py`) — power & temp trajectories, energy bars with 95% CI, energy vs. p95 latency Pareto scatter, throttle breakdown & SM clocks, latency CDF & Jain fairness, scheduling Gantt timeline.
- [x] **T6.5 Final interpretation & threats to validity** — V1 + V2 analysis, pre-registered scorecard, two-timescale `SwPowerCap` audit, fan-hysteresis explanation, and replay-vs-hardware validation documented in `docs/ps_rr.md` (Sections 16–18) and `results/v2_synthesis/`.

---

## M7 — Optional Extension: Custom CUDA C++ Backend

- [ ] **T7.1 Core CUDA kernels** (`engine/kernels/`): RMSNorm, FP16/FP32 matvec, KV-cache attention behind `InferenceBackend` (pybind11/ctypes bridge).
- [ ] **T7.2 Numerical validation** against `PyTorchStepBackend` (FP32 tol ~1e-4).
- [ ] **T7.3 Cross-backend power/thermal/latency evaluation** on RTX 4070 under the same policies and telemetry pipeline.

---

## M8 — Report and presentation

- [x] **T8.1 V1 RTX 4070 datasets archived** (`results/raw/` 540 final runs, `results/summary/`, `results/figures/`).
- [x] **T8.1b PS-RR design, V1 offline calibration, implementation, tests, offline replay & analysis suite** (`scheduler/power_shaping_rr.py`, `scripts/calibrate_ps_rr.py`, `scripts/replay_ps_rr.py`, `analysis/ps_rr_plots.py`, `tests/test_power_shaping_rr.py`, `docs/ps_rr.md`, `results/calibration_ps_rr/`).
- [x] **T8.1c V2 PS-RR RTX 4070 campaign** (405 runs: `fifo`, `rr`, `ps_rr` analyzed in `results/summary_ps_rr/`, 267 figures in `results/figures_ps_rr/`, cross-27-config synthesis in `results/v2_synthesis/`, results documented in `docs/ps_rr.md` Section 18).
- [ ] **T8.2 Final course report** authored from V1 (540 runs) + V2 (405 runs) verified datasets.
- [ ] **T8.3 Presentation and demo.**

---

## Decisions log

See [`docs/decisions.md`](docs/decisions.md) for full records (D1–D9).
