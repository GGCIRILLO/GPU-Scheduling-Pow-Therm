# AGENTS.md

Context and rules for AI coding agents working in this repository.

## Project summary

**Goal:** Study how user-space, request-level OS scheduling policies affect GPU power, energy, temperature, throttling, latency, throughput, and fairness during local LLM inference.

We build a **custom step-level LLM inference engine in Python on top of PyTorch and Hugging Face Transformers** (bypassing `model.generate()`) behind a pluggable **`InferenceBackend`** interface, paired with a **pluggable request scheduler** and an NVML telemetry/harness/analysis pipeline. Time permitting, an **optional CUDA C++ backend** implementing core kernels (e.g. RMSNorm, matvec, KV-cache attention) plugs into the same `InferenceBackend` interface for cross-backend power/thermal comparison.

**Policies under study (implemented in user space, at request/step level):**

- **FIFO** (run-to-completion, no preemption)
- **Round Robin (RR)** (configurable quantum in tokens; prefill chunk or N decode tokens)
- **CFS-like** (weighted virtual runtime, pick runnable request with minimum `vruntime`)
- **EEVDF** (virtual time, lag, eligibility `lag >= 0`, virtual deadline `vruntime + slice/weight`; pick eligible request with earliest deadline)

**Context:** University project for Embedded Systems (Prof. William Fornaciari — GPU power & thermal management) and Advanced Operating Systems (Prof. Vittorio Zaccaria — scheduling theory & implementation), with RTX 4070 access via Prof. Daniele Cattaneo.

## Key design facts (read before changing things)

- Linux/CUDA does not let us replace the GPU hardware scheduler. Our scheduler decides **which request advances next** at the granularity of one prefill chunk or one decode step of `N` tokens.
- CFS-like and EEVDF here are **request-level re-implementations**, not the Linux kernel schedulers. Never describe them as the kernel's own.
- Prefill is expected to be compute-bound (matmul) and decode memory-bound (matvec + KV-cache attention). Verify this empirically during calibration on the target GPU.
- Each active request owns an isolated KV cache. Under FIFO, only one request holds a live KV cache at a time; under preemptive policies (RR, CFS, EEVDF), all interleaved requests hold live KV caches simultaneously. Switching requests changes active memory footprint, L2/GDDR6X traffic, and prefill/decode phase interleaving.
- Every step synchronizes the GPU (`torch.cuda.synchronize()` when on CUDA) so step durations and TTFT/latency timestamps are accurate.
- Total computational work is identical across policies for a fixed workload (greedy decoding). Expect potentially small differences in total energy; power profile, temperature trajectory, throttling, and tail latency may differ more. Report honestly, including null results.

## Hardware, models, and environment

- **Target final GPU:** Desktop Linux machine with **NVIDIA GeForce RTX 4070 (12 GB GDDR6X VRAM, Ada Lovelace `sm_89`, 504.2 GB/s, 36 MB L2, 200 W TDP)** accessed over SSH.
- **Do not hardcode** GPU architecture, memory size, device index, clocks, or absolute filesystem paths. Everything must be configurable via `config.yaml` / CLI flags and auto-detected at runtime.
- **Privileges and network on target machine:** Auto-detect and degrade gracefully. Never assume `sudo`, GPU power-limit write access, CPU governor write access, RAPL readability, or NVML cumulative energy counter support; record actual capabilities in metadata and `docs/env_<hostname>.md`. Support offline/cached Hugging Face models (`local_files_only` or local directory path).
- **Selected model pair (verified in `docs/models.md`):**
  - `baseline` (comfortable fit): `Qwen/Qwen2.5-3B-Instruct` in BF16 (3.09B params, ~5.75 GiB weights, 36 KiB/tok KV cache).
  - `stress` (12 GB VRAM / KV-bandwidth / thermal stress): `Qwen/Qwen3-4B-Instruct-2507` in BF16 (4.02B params, ~7.49 GiB weights, 144 KiB/tok KV cache — 4× KV pressure).
  - `debug` (offline CPU/CI tests): Tiny synthetic `Qwen2ForCausalLM` initialized in-memory.
- **`CMAKE_CUDA_ARCHITECTURES`** remains a configurable CMake cache variable for optional CUDA C++ targets (M7).

## Repository layout

```
engine/        Python step-level PyTorch engine, InferenceBackend ABC, KV cache manager,
               dispatcher, mock backend; plus optional CUDA C++ kernels/src/include (M7)
scheduler/     Policy ABC and request-level implementations (fifo, rr, cfs, eevdf) + decision log
telemetry/     NVML sampler (power, energy, temp, clocks, throttle reasons), CPU RAPL/hwmon
workload/      Fixed prompt bank and seeded deterministic workload generator
harness/       Experiment runner (policy x workload x concurrency x repetitions), metadata
analysis/      Raw data loader, RQ1-RQ4 metrics, CIs, paired statistical tests, and plots
tests/         Unit, model.generate() parity, interleaving invariance, and pipeline tests
docs/          Decisions log, model VRAM budgets, policy spec, env reports, calibration
results/       raw/ (append-only CSVs & manifests, never edited by hand) and figures/
scripts/       check_env.sh, calibrate.py (PyTorch + CUDA stress), cooldown.py/.sh
config.yaml    Central experiment configuration
```

## Tech stack

- **Python 3.10+ (3.12 recommended):** `torch>=2.2.0`, `transformers>=4.51.0` (needed for `Qwen3`), `accelerate`, `numpy`, `pandas`, `scipy`, `matplotlib`, `nvidia-ml-py`, `pyyaml`, `pytest`.
- **Optional CUDA C++ / C++17 (M7):** Built with CMake when `nvcc` is available; skipped cleanly otherwise.
- **Profiling (optional, M7):** Nsight Systems (`nsys`), Nsight Compute (`ncu`).

## Roadmap (milestones)

- **M0** Project structure and environment
- **M1** Telemetry and calibration (NVML logger + PyTorch compute/memory synthetic calibration + cooldown)
- **M2** PyTorch step-level inference engine behind `InferenceBackend`, validated against `model.generate()`
- **M3** Multi-request step execution (isolated KV cache manager + dispatcher + interleaving invariance test)
- **M4** Request-level scheduling policies (FIFO, RR, CFS-like, EEVDF) + decision log
- **M5** Workload generator and append-only experiment harness
- **M6** Analysis, statistics (mean/SD/95% CI, paired comparisons vs FIFO), and plots
- **M7 (Optional)** Custom CUDA C++ backend behind `InferenceBackend` + kernel validation & cross-backend study
- **M8** Final RTX 4070 runs, report, and presentation

## Core interfaces

### Backend interface (`engine/backend.py`)

```python
class InferenceBackend(ABC):
    def load_model(self, model_cfg: dict) -> None: ...
    def tokenize(self, text: str) -> list[int]: ...
    def detokenize(self, token_ids: list[int]) -> str: ...
    def allocate_kv_cache(self, request: InferenceRequest) -> None: ...
    def free_kv_cache(self, request: InferenceRequest) -> None: ...
    def prefill_chunk(self, request: InferenceRequest, chunk_size: int) -> StepResult: ...
    def decode_step(self, request: InferenceRequest, n_tokens: int) -> StepResult: ...
    def synchronize(self) -> None: ...
    def memory_stats(self) -> dict[str, float]: ...
```

### Scheduler interface (`scheduler/base.py`)

```python
class SchedulingPolicy(ABC):
    def on_arrival(self, request: InferenceRequest) -> None: ...
    def pick_next(self) -> tuple[InferenceRequest, int] | None: ...
    def on_step_done(self, request: InferenceRequest, tokens_run: int, phase: str) -> None: ...
    def on_complete(self, request: InferenceRequest) -> None: ...
```

Every scheduling decision must be logged with a monotonic timestamp, chosen request ID, phase, quantum, queue length, and relevant policy state (`vruntime`, `virtual_deadline`, `lag`, `avg_vruntime`).

## Coding conventions

- Python: type hints, clean modular dataclasses/ABCs, deterministic RNG via explicit seeds (`random.Random` / `np.random.Generator` / `torch.Generator`).
- No magic numbers: pass model IDs, dtypes, chunk sizes, quanta, seeds, concurrency, and paths through `config.yaml` and CLI overrides.
- Every engine change must pass greedy output parity vs `model.generate()` AND multi-request interleaving invariance tests.
- For optional CUDA C++ kernels (M7): check CUDA errors after every API call and kernel launch (`cudaGetLastError()`), validate against PyTorch/NumPy (FP32 tol ~1e-4), and comment thread/block mapping clearly.

## Experimental rules (important for valid results)

- Same prompt set, seed, and greedy decoding across every policy.
- Check for other active GPU processes before starting; auto-record CPU governor and GPU power limit; lock them only when permitted and requested.
- Cooldown to a fixed starting temperature (default 45 °C, stable window 5 s) before every run.
- Randomize or interleave policy execution order across repetitions (seeded) to prevent ambient thermal drift bias.
- At least 5 repetitions per configuration; report mean, standard deviation, and 95% confidence intervals.
- Telemetry sampling at ~10 Hz in a background thread with monotonic timestamps; energy = trapezoid integral of power over time, cross-checked against the NVML cumulative energy counter when available.
- Raw results in `results/raw/` are **append-only**: never overwrite, edit, or delete them. Record full metadata (`policy`, `model_profile`, `model_id`, `dtype`, `seed`, `repetition`, `start_temp_c`, `config_hash`, `git_commit`, `hostname`, `gpu_name`, `env`).
- Label every dataset with `env: local | cloud | final`. Final reported results come only from the target RTX 4070 desktop.

## What agents must not do

- Do not claim user-space CFS-like / EEVDF are the Linux kernel schedulers.
- Do not bypass `InferenceBackend` by calling `model.generate()` inside the serving loop (`model.generate()` is only for parity tests).
- Do not change the experimental protocol, seeds, or metric definitions without documenting the change in `docs/decisions.md`.
- Do not edit or delete files in `results/raw/`, and never write synthetic/dry-run test data into `results/raw/` (use temporary directories for tests/dry-runs).
- Do not hardcode GPU architectures, device indices, VRAM limits, or absolute paths.
- Do not fabricate benchmark numbers; every number in docs or reports must come from a logged run.
