# GPU Scheduling: Power, Thermal, and Latency Analysis for LLM Inference

A research framework and custom step-level LLM inference engine built on PyTorch and Hugging Face Transformers (with an optional CUDA C++ backend extension) designed to evaluate how request-level OS scheduling policies impact GPU power consumption, energy efficiency, temperature trajectories, throttling, and serving latency.

> **Courses:** Embedded Systems (ES — Prof. William Fornaciari), Advanced Operating Systems (AOS — Prof. Vittorio Zaccaria), GPU target machine access via Prof. Daniele Cattaneo  
> **Student:** Luigi Cirillo

---

## Project Overview

Local LLM inference keeps a GPU busy for long periods while multiple requests compete for it. Although the GPU hardware warp/CTA scheduler cannot be replaced from user space, the order in which requests advance (which request executes the next prefill chunk or decode step) is controlled in user space.

Inference requests alternate between two distinct phases:
- **Prefill:** Compute-bound matrix multiplications processing prompt tokens in configurable chunks.
- **Decode:** Memory-bound matrix-vector operations and KV-cache attention generating output tokens step by step.

Even though total computational work is conserved across scheduling policies for a fixed seeded workload, changing how requests interleave alters active KV-cache residency, memory access locality, compute/memory phase transitions, power draw, thermal buildup, clock throttling, and tail latency.

### Research Questions

- **RQ1.** Do scheduling policies change total energy (J) and energy per token (J/token) for the same workload?
- **RQ2.** Do they change the power profile (average, peak, variance) and the temperature trajectory?
- **RQ3.** Do they change throttling behaviour (time under NVML throttle reasons, SM clock drops)?
- **RQ4.** What is the trade-off with latency (TTFT, p50/p95/p99), throughput, and fairness?

---

## Target Hardware & Model Pair

Final measurements target an **NVIDIA GeForce RTX 4070 (Desktop, 12 GB GDDR6X VRAM, Ada Lovelace `sm_89`, 504.2 GB/s bandwidth, 36 MB L2 cache, 200 W TDP)** accessed over SSH. All telemetry, power-limit, and CPU-governor probes auto-detect available privileges and degrade gracefully when unprivileged or on CPU-only machines.

Two ungated decoder-only models in native **BF16** (plus an offline tiny synthetic `debug` profile for CPU CI tests) are configured in `config.yaml` and detailed in [docs/models.md](docs/models.md):

| Profile | Hugging Face Model | Params | BF16 Weights | KV Cache / Token (BF16) | Est. VRAM @ 16 reqs × 1024 tok | Role |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `baseline` | `Qwen/Qwen2.5-3B-Instruct` | 3.09B | ~5.75 GiB | 36 KiB (36L, 2 KV heads) | ~7.1 GiB (~59%) | Comfortable fit (~3B class) with strong concurrency headroom |
| `stress` | `Qwen/Qwen3-4B-Instruct-2507` | 4.02B | ~7.49 GiB | 144 KiB (36L, 8 KV heads) | ~10.5–10.8 GiB (~88–90%) | Stresses 12 GB VRAM, 4× KV pressure, L2/GDDR6X bandwidth, and 200 W TDP |
| `debug` | Synthetic tiny `Qwen2ForCausalLM` | <1M | <4 MiB | <1 KiB | <50 MiB | Fast offline CPU/CI validation without network downloads |

---

## Scheduling Policies Under Study

All policies are **user-space, request-level re-implementations** deciding which request runs the next prefill chunk or $$N$$-token decode step (not Linux kernel schedulers and not GPU hardware schedulers):

| Policy | Description | Key Parameters |
| :--- | :--- | :--- |
| **FIFO** | Run-to-completion without preemption; minimizes switching at the cost of head-of-line blocking | — |
| **Round Robin (RR)** | Each request runs one prefill chunk or `quantum_tokens` decode tokens, then moves to the back of the queue | `quantum_tokens` |
| **Power-Shaping RR (PS-RR)** | Preserves exact RR turn sizes while reordering turns within logical rounds using trailing-window prefill density $$\rho_P(t)$$, bounded interleaved bootstrap, and scarcity-guarded pacing to suppress sampled GPU peak power | `window_ms`, `prefill_density_threshold`, `bootstrap_max_prefill_burst` |
| **CFS-like** | Weighted virtual runtime ($$vruntime \mathrel{+}= \Delta S \cdot w_0 / w_i$$); picks the runnable request with minimum `vruntime` | `weights`, `min_granularity_tokens` |
| **EEVDF** | System virtual time $$V$$, per-request lag, eligibility ($$\text{lag}_i \ge 0 \iff v_i \le V$$), virtual deadline $$d_i = v_i + q_i w_0 / w_i$$; picks eligible request with earliest deadline | `weights`, `default_slice_tokens` |

See [docs/policies.md](docs/policies.md) for mathematical definitions and [docs/ps_rr.md](docs/ps_rr.md) for the PS-RR algorithm, V1 empirical calibration, and V2 RTX 4070 protocol.

---

## Repository Layout

```
.
├── engine/              # Inference engine (PyTorch primary + optional CUDA C++ extension)
│   ├── backend.py       # Abstract InferenceBackend interface & StepResult
│   ├── request.py       # InferenceRequest state machine & timing fields
│   ├── kv_cache.py      # Per-request KV cache manager with byte accounting & VRAM budget
│   ├── pytorch_backend.py # Custom step-level PyTorch/HF engine (bypasses model.generate())
│   ├── mock_backend.py  # Fast deterministic mock backend for harness/pipeline tests
│   ├── dispatcher.py    # Multi-request arrival & scheduling execution loop
│   ├── include/         # Optional CUDA C++ backend headers (M7)
│   ├── src/             # Optional CUDA C++ backend sources (M7)
│   └── kernels/         # Optional CUDA stress & inference kernels (M7)
├── scheduler/           # Request-level scheduling policies & decision logger
│   ├── base.py          # SchedulingPolicy ABC, ScheduleDecision, factory
│   ├── fifo.py          # Non-preemptive FIFO policy
│   ├── round_robin.py   # Quantum-based Round Robin policy
│   ├── power_shaping_rr.py # Power-Shaping Round Robin (PS-RR) policy
│   ├── cfs.py           # Weighted virtual-runtime CFS-like policy
│   ├── eevdf.py         # Zero-lag EEVDF policy (virtual time, lag, eligibility, deadline)
│   └── decision_log.py  # Append-only CSV decision logger (additive PS-RR fields)
├── telemetry/           # NVML sampler (10 Hz), trapezoid energy, throttle decoder, CPU RAPL
├── workload/            # Versioned prompt bank and seeded deterministic workload generator
├── harness/             # Experiment runner, cooldown control, metadata & append-only logging
├── analysis/            # Raw data loader, metrics, paired statistics (vs FIFO & RR), plots & PS-RR plots
├── scripts/             # check_env.sh, calibrate.py, calibrate_ps_rr.py, replay_ps_rr.py, cooldown.py/.sh
├── tests/               # Unit, parity (vs model.generate()), interleaving, and pipeline tests
├── docs/                # Architecture decisions, model VRAM budgets, policy spec, calibration
├── results/
│   ├── raw/             # Append-only telemetry, request, decision CSVs & run manifests
│   └── figures/         # Generated plots
├── config.yaml          # Central experiment, model, scheduler, and telemetry configuration
├── CMakeLists.txt       # Optional CUDA C++ build configuration
├── requirements.txt     # Python dependencies
├── AGENTS.md            # Guidelines and rules for coding agents
└── todo.md              # Living milestone and task tracker
```

---

## Experimental Methodology & Metrics

- **Thermal Cooldown:** The recorded baseline campaign used a 45 °C ceiling and the stress campaigns used 56 °C, both with a five-second stability window. Compare thermal results within a campaign and report the actual initial temperatures.
- **Identical Seeded Workloads:** All policies use the same prompts, token budgets, nominal arrivals and greedy decoding. The 540 final runs used saturated admission in arrival order. Only `--real-time-arrivals` enforces scheduled timestamps. Output digests check interleaving parity. CPU tests compare synthetic models to `model.generate()`.
- **Repetitions & Order Randomization:** At least 5 repetitions per configuration with seeded per-repetition policy order randomization to cancel ambient thermal drift.
- **High-Frequency Telemetry:** Dedicated background thread polling NVML at ~10 Hz with monotonic timestamps, cross-checking trapezoidal power integration against the NVML cumulative energy counter when available.
- **Environment Labelling:** Every output CSV and manifest records `env: final|cloud|local`, git commit, config SHA-256 hash, hostname, GPU name, and starting temperature. Final reported numbers come exclusively from the target RTX 4070 machine.
- **Append-Only Logs:** Files in `results/raw/` are immutable and never overwritten.

| Category | Metrics |
| :--- | :--- |
| **Energy & Power** | Total Energy (J, trapezoid & NVML counter), Energy/Token (J/tok), Mean/Peak/Variance Power (W) |
| **Thermals** | Start/Peak/Final Temperature (°C), Time & Fraction under NVML Throttle Reasons (s, %), SM Clock behaviour (MHz) |
| **Performance** | Makespan (s), System Throughput (gen tok/s, total tok/s) |
| **Latency** | TTFT (mean, p50, p95, p99), Request Completion Latency (p50, p95, p99), TPOT, Normalized Turnaround |
| **Fairness** | Jain's Fairness Index across requests |

---

## Getting Started

### 1. Environment Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Verify hardware, PyTorch CUDA/BF16 support, NVML capabilities, and generate `docs/env_<hostname>.md`:

```bash
./scripts/check_env.sh
```

### 2. Run Calibration (PyTorch Compute vs. Memory Stress)

```bash
python scripts/calibrate.py --mode pytorch --duration-s 60 --env final
```

*(Pass `--mode cuda --binary build/stress_runner` if using the optional compiled CUDA stress kernels.)*

### 3. Run Unit & Parity Tests (CPU-safe)

```bash
python -m pytest -q
```

### 4. Run Experiments

Quick dry-run on CPU with the offline tiny synthetic model:

```bash
python -m harness.run --model debug --workloads mixed_short_long --concurrency 4 --repetitions 2 --output-dir /tmp/dry_run --env local
```

Full benchmark on the RTX 4070 (baseline or stress model):

```bash
python -m harness.run --model baseline --env final
python -m harness.run --model stress --env final
```

### 5. Analyze Results & Generate Plots

```bash
python -m analysis.run --raw-dir results/raw --env final --figures-dir results/figures
```

Use `--campaign <campaign_id>` to select an individual campaign when configurations overlap. Keep the campaign index beside the raw manifests. Analysis stops on incomplete comparisons, duplicate trials or inconsistent inputs. If the output directories contain previous results, a fresh matching subdirectory is created under each. See [decisions D8](docs/decisions.md#d8--campaign-integrity-and-measurement-compatibility) for the schema and timing conventions.

### 6. Optional CUDA C++ Extension Build (M7)

```bash
cmake -S . -B build -DCMAKE_CUDA_ARCHITECTURES="89"
cmake --build build -j"$(nproc)"
```

---

## Roadmap & Milestones

- [x] **M0: Project Structure & Environment** (Directory layout, config, metadata helper, `check_env.sh`, RTX 4070 probe in `docs/env_liquid.md`)
- [x] **M1: Telemetry & Calibration** (NVML 10 Hz logger, energy integrator, throttle decoder, optional CPU RAPL/hwmon telemetry, cooldown monitor, RTX 4070 calibration in `docs/calibration.md`)
- [x] **M2: PyTorch Step-Level Inference Engine** (`InferenceBackend` ABC, `PyTorchStepBackend` with chunked prefill & step decode bypassing `model.generate()`, parity validated against `model.generate()`)
- [x] **M3: Multi-Request Step Execution** (`InferenceRequest`, `KVCacheManager` with byte accounting & VRAM budget, `Dispatcher` loop, multi-request interleaving invariance test)
- [x] **M4: Request-Level Scheduling Policies** (FIFO, Round Robin, Power-Shaping RR, CFS-like, EEVDF with zero-lag virtual time, CSV decision logger, unit tests, `docs/policies.md`, `docs/ps_rr.md`)
- [x] **M5: Workload Generator & Experiment Harness** (Fixed prompt bank, seeded profiles, append-only runner; **945 final RTX 4070 runs** completed across V1 540 runs + V2 PS-RR 405 runs, 100% output parity)
- [x] **M6: Analysis & Visualization Pipeline** (Data loader, RQ1–RQ4 & PS-RR metrics, 95% CIs & paired tests vs. FIFO and RR, publication figures in `results/figures/`, `results/figures_ps_rr/`, and `results/v2_synthesis/`)
- [ ] **M7: Optional Extension — Custom CUDA C++ Backend** (RMSNorm, matvec, KV-cache attention behind `InferenceBackend`, validated against PyTorch backend)
- [~] **M8: Final RTX 4070 Results, Report & Presentation** (V1 + V2 datasets archived and analyzed in `docs/ps_rr.md` Section 18; final course report & presentation next)

---

## Agent & Coding Guidelines

Consult [AGENTS.md](AGENTS.md) before modifying the engine, schedulers, or experiment harness. Key rules:
- Keep all inference backends behind `engine/backend.py::InferenceBackend`.
- Validate every backend change against `model.generate()` and multi-request interleaving invariance.
- Never hardcode GPU architectures, memory limits, device indices, or absolute local paths.
- Never edit or delete files in `results/raw/`.
