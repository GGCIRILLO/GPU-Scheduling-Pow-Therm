# AGENTS.md

Context and rules for AI coding agents working in this repository.

## Project summary

**Goal:** Study how CPU/request-level scheduling policies affect GPU power, energy, and temperature during local LLM inference.

We build a **mini LLM inference engine in CUDA C++** with a **pluggable request scheduler**. The same set of prompts is run under each policy, and we measure GPU power, energy, temperature, throttling, and latency.

**Policies under study (implemented in user space, at request/step level):**

- FIFO (no preemption)
- Round Robin (configurable quantum in tokens)
- CFS-like (weighted virtual runtime, pick minimum)
- EEVDF (virtual time, lag, eligibility, virtual deadline = vruntime + slice/weight; pick the eligible request with the earliest deadline)

**Context:** university project for Embedded Systems (GPU power/thermal management) combined with Advanced Operating Systems (scheduling). Primary deliverables: working code, reproducible experiments.

## Key design facts (read before changing things)

- Linux/CUDA does not let us replace the GPU hardware scheduler. Our scheduler decides **which request advances next** (granularity: one decode step of N tokens, or one prefill chunk).
- CFS and EEVDF here are **re-implementations at request level**, not the kernel schedulers. Never describe them as the kernel's own.
- Prefill is compute-bound (matmul); decode is memory-bound (matvec + attention over the KV cache). This difference matters for power analysis.
- Each request owns its KV cache. Switching requests changes memory access patterns; this is a hypothesized source of energy differences.
- Total work is identical across policies. Expect small differences in total energy; power profile, temperature, and tail latency may differ more. Report honestly, including null results.

## Hardware and environment

- OS: Linux (to be confirmed). GPU: **TBD** (provided by the professor). Do not hardcode architecture, memory size, or clocks.
- `CMAKE_CUDA_ARCHITECTURES` must be a configurable CMake variable.
- Model size and max context length must be configurable and sized to available GPU memory.
- Telemetry via NVML. Some counters (cumulative energy, throttle reasons) may be unavailable on some GPUs; code must detect this and degrade gracefully.

## Repository layout

```
engine/        CUDA/C++ inference engine (kernels/, src/, include/)
scheduler/     Policy interface and implementations (fifo, rr, cfs, eevdf)
telemetry/     NVML sampler (power, energy, temp, clocks, throttle reasons)
workload/      Request/workload generator (seeded)
harness/       Experiment runner (policy x workload x concurrency x repetitions)
analysis/      Notebooks and scripts for metrics and plots
tests/         Unit and numerical tests
docs/          Design notes, report drafts
results/       raw/ (CSV, never edited by hand) and figures/
scripts/       check_env.sh, cooldown, helpers
config.yaml    Experiment configuration (model, seed, quantum, policies, repetitions)
```

## Tech stack

- **CUDA C++ / C++17** for the engine and host loop. Build with **CMake**.
- **Python 3.12** for tokenizer, workload generation, orchestration, analysis: `numpy`, `pandas`, `matplotlib`, `pynvml` (`nvidia-ml-py`), `pytest`. PyTorch/Transformers are used **only as a numerical reference**, not as the final engine.
- Profiling: Nsight Systems (`nsys`), Nsight Compute (`ncu`).
- Kernel-side tools for baselines: `chrt`, `sched_setattr`, `perf sched`, `taskset`.

## Roadmap (milestones)

M0 project structure and environment; M1 telemetry and calibration; M2 base inference engine; M3 multi-request step execution; M4 scheduling policies; M5 workload and harness; M6 analysis; M7 optimization and extensions (tiled matmul, fused attention, stream priorities, persistent-kernel device-side queue, adaptive thermal control); M8 report and presentation.

Core path: M0 to M6. M7 is optional. If M2 blocks progress, PyTorch can temporarily act as the engine so M3 to M6 can proceed; replace it with custom kernels afterward.

## Scheduler interface

```
Policy:
  on_arrival(request)
  pick_next() -> request | none
  on_step_done(request, tokens_run)
  on_complete(request)
```

Request state: id, prompt tokens, generated tokens, position, KV cache handle, arrival time, weight, slice, vruntime, deadline, state. Every scheduling decision must be logged with a timestamp.

## Coding conventions

- Check CUDA errors after every API call and kernel launch (`cudaGetLastError()`); use a single error-check macro.
- Kernels start simple and correct (FP32), are validated, then optimized. Keep the naive version for reference tests.
- Every kernel needs a numerical test against PyTorch/NumPy (FP32 tolerance about 1e-4; state the tolerance if different).
- Add short comments explaining the thread/block mapping and any `__syncthreads()` or shuffle logic. The author is learning CUDA, so prefer readable code over clever code.
- No magic numbers: pass dimensions, quantum, seeds, and paths through config.
- Python: type hints, `black`-style formatting. C++/CUDA: consistent `clang-format`.

## Experimental rules (important for valid results)

- Same prompt set and seed for every policy.
- Fixed CPU governor, no other GPU/CPU load, fixed GPU power limit when possible.
- Cooldown to a fixed starting temperature before each run.
- At least 5 repetitions per configuration; report mean, standard deviation, and confidence intervals.
- Telemetry sampling about 10 Hz in a separate thread, monotonic timestamps; energy = integral of power over time (trapezoid), cross-checked with the NVML energy counter if available.
- Metrics: energy (J), J/token, average and peak power, final temperature, time in throttling, makespan, latency p50/p95/p99, TTFT, token/s, Jain fairness index.
- Raw results in `results/raw/` are append-only; never overwrite or edit them. Record metadata (policy, seed, start temperature, config hash, git commit).

## What agents should do

- Read this file and `docs/` before making changes; keep changes small and scoped to one task or milestone.
- Explain non-obvious CUDA decisions in comments or the PR description.
- Add or update tests with every behavior change.
- Ask the human when GPU-specific information, model choice, or experiment parameters are unknown; do not guess.

## What agents must not do

- Do not claim the user-space CFS/EEVDF are the Linux kernel schedulers.
- Do not change the experimental protocol, seeds, or metrics definitions without recording it in `docs/`.
- Do not edit or delete files in `results/raw/`.
- Do not add heavy dependencies (e.g., replacing the custom engine with a full framework) without discussion.
- Do not hardcode GPU architecture, device index, memory sizes, or paths.
- Do not fabricate benchmark numbers; every number in docs must come from a logged run.

## Definition of done (per task)

Builds cleanly, tests pass, kernel results match the reference, configuration is documented, and any new experiment writes reproducible output with metadata.
