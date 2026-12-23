# AGENTS.md

Context and rules for AI coding agents working in this repository.

## Project summary

**Goal:** Study how user-space, request-level OS scheduling policies affect GPU power, energy, temperature, throttling, latency, throughput, and fairness during local LLM inference.

We build a **custom step-level LLM inference engine in Python on top of PyTorch and Hugging Face Transformers** (bypassing `model.generate()`) behind a pluggable **`InferenceBackend`** interface, paired with a **pluggable request scheduler** and an NVML telemetry/harness/analysis pipeline.

**Policies under study (implemented in user space, at request/step level):**

- **FIFO** (run-to-completion, no preemption)
- **Round Robin (RR)** (configurable quantum in tokens; prefill chunk or N decode tokens)
- **Power-Shaping Round Robin (PS-RR)** (exact RR turn sizes, bounded interleaved bootstrap, trailing-window prefill density promotion, and scarcity-guarded within-round pacing)
- **CFS-like** (weighted virtual runtime, pick runnable request with minimum `vruntime`)
- **EEVDF** (virtual time, lag, eligibility `lag >= 0`, virtual deadline `vruntime + slice/weight`; pick eligible request with earliest deadline)

**Context:** University project for Embedded Systems (Prof. William Fornaciari — GPU power & thermal management) and Advanced Operating Systems (Prof. Vittorio Zaccaria — scheduling theory & implementation), with RTX 4070 access via Prof. Daniele Cattaneo.

## Key design facts (read before changing things)

- Linux/CUDA does not let us replace the GPU hardware scheduler. Our scheduler decides **which request advances next** at the granularity of one prefill chunk or one decode step of `N` tokens.
- CFS-like and EEVDF here are **request-level re-implementations**, not the Linux kernel schedulers. Never describe them as the kernel's own.
- Prefill is compute-bound (matmul) and decode is memory-bound (matvec + KV-cache attention).
- Each active request owns an isolated KV cache. Under FIFO, only one request holds a live KV cache at a time; under preemptive policies (RR, PS-RR, CFS, EEVDF), all interleaved requests hold live KV caches simultaneously. Switching requests changes active memory footprint, L2/GDDR6X traffic, and prefill/decode phase interleaving.
- Every step synchronizes the GPU (`torch.cuda.synchronize()` when on CUDA) so step durations and TTFT/latency timestamps are accurate.
- Total computational work is identical across policies for a fixed workload (greedy decoding). Report all outcomes honestly, including null results.

## Hardware, models, and environment

- **Target final GPU:** Desktop Linux machine with **NVIDIA GeForce RTX 4070 (12 GB GDDR6X VRAM, Ada Lovelace `sm_89`, 504.2 GB/s, 36 MB L2, 200 W TDP)** accessed over SSH (`liquid`).
- **Do not hardcode** GPU architecture, memory size, device index, clocks, or absolute filesystem paths. Everything must be configurable via `config.yaml` / CLI flags and auto-detected at runtime.
- **Privileges and network on target machine:** Auto-detect and degrade gracefully. Never assume `sudo`, GPU power-limit write access, CPU governor write access, RAPL readability, or NVML cumulative energy counter support; record actual capabilities in metadata and `docs/env_<hostname>.md`. Support offline/cached Hugging Face models (`local_files_only` or local directory path).
- **Selected model pair (verified in `docs/models.md`):**
  - `baseline` (comfortable fit): `Qwen/Qwen2.5-3B-Instruct` in BF16 (3.09B params, ~5.75 GiB weights, 36 KiB/tok KV cache).
  - `stress` (12 GB VRAM / KV-bandwidth / thermal stress): `Qwen/Qwen3-4B-Instruct-2507` in BF16 (4.02B params, ~7.49 GiB weights, 144 KiB/tok KV cache — 4× KV pressure).
  - `debug` (offline CPU/CI tests): Tiny synthetic `Qwen2ForCausalLM` initialized in-memory.

## Repository layout

```
engine/        Python step-level PyTorch engine, InferenceBackend ABC, KV cache manager,
               dispatcher, and deterministic mock backend
scheduler/     Policy ABC and request-level implementations (fifo, rr, ps_rr, cfs, eevdf) + decision log
telemetry/     NVML sampler (power, energy, temp, clocks, throttle reasons), CPU RAPL/hwmon
workload/      Fixed 256-prompt bank and seeded deterministic workload generator
harness/       Experiment runner (policy x workload x concurrency x repetitions), metadata
analysis/      Raw data loader, RQ1-RQ4 & PS-RR metrics, CIs, paired statistical tests, and plots
tests/         Unit, model.generate() parity, interleaving invariance, Tier 2, and pipeline tests
docs/          Decisions log, model VRAM budgets, policy & PS-RR specs, env reports, calibration
report/        Synced ES (2-col <=10p) & AOS (official template) LaTeX reports and PDFs
slides/        16:9 Beamer presentation deck and defense Q&A prep sheet
results/       Immutable campaign datasets, summaries, figures, calibration, and synthesis outputs
scripts/       check_env.sh, calibrate.py, cooldown.py, calibration/replay/Tier1/Tier2 scripts
config.yaml    Central experiment configuration
```

## Tech stack

- **Python 3.10+ (3.12 recommended):** `torch>=2.2.0`, `transformers>=4.51.0` (needed for `Qwen3`), `accelerate`, `numpy`, `pandas`, `scipy`, `matplotlib`, `nvidia-ml-py`, `pyyaml`, `pytest`.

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

Every scheduling decision must be logged with a monotonic timestamp, chosen request ID, phase, quantum, queue length, and relevant policy state (`vruntime`, `virtual_deadline`, `lag`, `avg_vruntime`, and PS-RR density/mode fields when applicable).

## Coding conventions

- Python: type hints, clean modular dataclasses/ABCs, deterministic RNG via explicit seeds (`random.Random` / `np.random.Generator` / `torch.Generator`).
- No magic numbers: pass model IDs, dtypes, chunk sizes, quanta, seeds, concurrency, and paths through `config.yaml` and CLI overrides.
- Every engine change must pass greedy output parity vs `model.generate()` AND multi-request interleaving invariance tests.

## Experimental rules (important for valid results)

- Same prompt set, seed, and greedy decoding across every policy.
- Check for other active GPU processes before starting; auto-record CPU governor and GPU power limit; lock them only when permitted and requested.
- Cooldown to a fixed starting temperature (stable window 5 s) before every run.
- Randomize or interleave policy execution order across repetitions (seeded) to prevent ambient thermal drift bias.
- At least 5 repetitions per configuration; report mean, standard deviation, and 95% confidence intervals.
- Telemetry sampling at ~10 Hz in a background thread with monotonic timestamps; energy = trapezoid integral of power over time, cross-checked against the NVML cumulative energy counter when available.
- Raw and archived campaign results in `results/` are **immutable**: never overwrite, edit, or delete them.
- Label every dataset with `env: local | cloud | final`. Final reported results come only from the target RTX 4070 desktop.

## What agents must not do

- Do not claim user-space CFS-like / EEVDF are the Linux kernel schedulers.
- Do not bypass `InferenceBackend` by calling `model.generate()` inside the serving loop (`model.generate()` is only for parity tests).
- Do not change the experimental protocol, seeds, or metric definitions without documenting the change in `docs/decisions.md`.
- Do not edit or delete files in immutable `results/` campaign directories, and never write synthetic/dry-run test data into `results/raw/` (use temporary directories for tests/dry-runs).
- Do not hardcode GPU architectures, device indices, VRAM limits, or absolute paths.
- Do not fabricate benchmark numbers; every number in docs or reports must come from a logged run.
