# GPU Scheduling: Power, Thermal, and Latency Analysis for LLM Inference

A research framework and custom mini LLM inference engine in CUDA C++ designed to evaluate how CPU/request-level scheduling policies impact GPU power consumption, energy efficiency, operating temperature, thermal throttling, and serving latency.

---

## 📌 Project Overview

In local Large Language Model (LLM) serving, inference requests cycle through two distinct computational phases:
- **Prefill:** Compute-bound matrix multiplications processing prompt tokens.
- **Decode:** Memory-bound matrix-vector operations and KV cache lookups generating output tokens one by one.

While total computational work is conserved across policies for a given workload, the interleaving of requests, switching granularity, and memory locality across KV caches can significantly alter GPU power profiles, thermal buildup, throttling frequency, and tail latency.

This project investigates these effects under identical workloads, reproducible hardware configurations, and rigorous thermal baseline conditions.

> **Context:** University project for **Embedded Systems** (GPU power & thermal management) in conjunction with **Advanced Operating Systems** (scheduling theory & implementation).

---

## ⚖️ Scheduling Policies Under Study

All scheduling policies are implemented in user space at the **request/step level** (deciding which request executes the next decode step of $N$ tokens or prefill chunk):

1. **FIFO (First-In, First-Out):** Run-to-completion without preemption. Minimizes context switching at the cost of head-of-line blocking and high tail latency.
2. **Round Robin (RR):** Preemptive time-slicing with a configurable quantum (in generated tokens). Interleaves requests fairly.
3. **CFS-like (Completely Fair Scheduler):** Proportional-share scheduling based on weighted virtual runtime ($vruntime = runtime \times \frac{w_0}{w_i}$), always selecting the eligible request with the minimum $vruntime$.
4. **EEVDF (Earliest Eligible Virtual Deadline First):** Advanced proportional-share scheduler tracking system virtual time, request lag, eligibility, and virtual deadlines ($deadline = vruntime + \frac{slice}{weight}$). Selects the eligible request with the earliest deadline.

> [!NOTE]
> These policies are implemented at the application/request level and do not modify the Linux kernel scheduler or GPU hardware warp/CTA scheduler.

---

## 📂 Repository Layout

```
.
├── engine/              # CUDA C++ inference engine
│   ├── include/         # Engine headers (model architecture, KV cache, context)
│   ├── src/             # Engine implementation
│   └── kernels/         # Custom CUDA kernels (matmul, attention, activations)
├── scheduler/           # Request scheduling policy interface & implementations
│   ├── include/         # Policy interface (FIFO, RR, CFS, EEVDF)
│   └── src/             # Scheduler implementations and priority queues
├── telemetry/           # NVML telemetry sampler (power, energy, temp, clocks, throttling)
├── workload/            # Request & workload generator (Poisson/burst arrival, prompt distributions)
├── harness/             # Experiment runner (policy × workload × concurrency × repetitions)
├── analysis/            # Post-processing scripts and visualization notebooks
├── tests/               # Unit, numerical reference, and integration tests
├── docs/                # Architectural design notes, specifications, and report drafts
├── results/             # Experimental outputs
│   ├── raw/             # Append-only raw telemetry CSVs and run metadata
│   └── figures/         # Rendered plots, charts, and figures
├── scripts/             # Utility scripts (environment check, cooldown, helpers)
│   ├── check_env.sh     # System and toolchain validation script
│   └── cooldown.sh      # GPU temperature cooldown monitor
├── config.yaml          # Central experiment configuration
├── CMakeLists.txt       # Root CMake build configuration
├── requirements.txt     # Python dependencies
├── AGENTS.md            # Guidelines, constraints, and rules for coding agents
└── README.md            # Project documentation
```

---

## 🔬 Experimental Methodology & Metrics

To ensure scientific validity and reproducibility, every benchmark adheres to a strict protocol:

- **Thermal Cooldown:** Before each run, [`scripts/cooldown.sh`](file:///Users/luigicirillo/Desktop/Uni/GPU Scheduling Pow-Therm/scripts/cooldown.sh) monitors the GPU until its temperature drops below the configured baseline ($45^\circ\text{C}$).
- **Identical Workloads:** Workloads are deterministically generated from fixed random seeds across all scheduling policies.
- **Statistical Significance:** At least 5 repetitions per configuration; results report mean, standard deviation, and confidence intervals.
- **High-Frequency Telemetry:** Sampled at $\sim 10\text{ Hz}$ in a dedicated background thread via NVML with monotonic timestamps.
- **Append-Only Logs:** Raw results in `results/raw/` are immutable and paired with complete run metadata (git commit, config hash, device info, starting temperature).

### Evaluated Metrics

| Category | Metrics |
| :--- | :--- |
| **Energy & Power** | Total Energy ($J$, trapezoidal integration & hardware counter), Energy per Token ($J/\text{token}$), Average Power ($W$), Peak Power ($W$) |
| **Thermals** | Peak Temperature ($^\circ\text{C}$), Final Temperature ($^\circ\text{C}$), Duration in Thermal/Power/Frequency Throttling ($s$) |
| **Performance** | Makespan ($s$), Throughput ($\text{tokens}/s$), Time to First Token (TTFT) |
| **Latency & SLA** | Request Latency ($p50, p95, p99$), Normalized Turnaround Time |
| **Fairness** | Jain's Fairness Index across requests |

---

## 🚀 Getting Started

### Prerequisites

- **OS:** Linux (NVIDIA driver installed)
- **GPU:** NVIDIA GPU with NVML support (architecture configurable via CMake)
- **Compilers & Build Tools:**
  - `nvcc` (CUDA Toolkit $\ge 12.0$)
  - `g++` or `clang++` with C++17 support
  - `cmake` ($\ge 3.20$)
- **Python:** Python 3.10+ (tested on Python 3.12)

### 1. Environment Verification

Run the environment checker to verify installed drivers, compilers, and dependencies:

```bash
./scripts/check_env.sh
```

### 2. Python Environment Setup

Create and activate a virtual environment, then install required packages:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Building the C++/CUDA Engine

```bash
mkdir -p build && cd build
cmake -DCMAKE_CUDA_ARCHITECTURES="native" ..
cmake --build . -j$(nproc)
```

*(Note: Target architectures can be explicitly set, e.g., `-DCMAKE_CUDA_ARCHITECTURES="80;86;89"`).*

### 4. Running a Pre-Experiment Cooldown

Ensure the GPU is at or below the idle baseline temperature:

```bash
./scripts/cooldown.sh 45 0
```

---

## 🗺️ Roadmap & Milestones

- [x] **M0: Project Structure & Environment** (Directory layout, config, verification scripts, CMake skeleton)
- [x] **M1: Telemetry & Calibration** (NVML background sampler `telemetry/logger.py`, energy integration `telemetry/energy.py`, throttle decoder `telemetry/throttle.py`, optional CPU telemetry `telemetry/cpu_telemetry.py`, stress kernels `engine/kernels/stress_*.cu`, calibration script `scripts/calibrate.py`, Python cooldown `scripts/cooldown.py`; real GPU calibration run deferred until professor's machine is available)
- [~] **M2: Base Inference Engine** (CUDA kernels + CPU reference backend, KV cache, tokenizer bridge; CPU path validated against PyTorch, CUDA validation pending on GPU — see [`docs/engine.md`](docs/engine.md))
- [ ] **M3: Multi-Request Step Execution** (Interleaved prefill/decode stepping, request state tracking)
- [x] **M4: Scheduling Policies** (Pluggable interface with FIFO, Round Robin, CFS-like, and EEVDF; decision log; unit tests — see [`docs/policies.md`](docs/policies.md))
- [ ] **M5: Workload Generator & Experiment Harness** (Reproducible synthetic arrival traces, benchmark matrix execution)
- [ ] **M6: Analysis & Visualization** (Metric aggregation, power/thermal time-series plots, statistical testing)
- [ ] **M7: Optimizations & Extensions (Optional)** (Tiled matmul, stream priorities, fused attention, adaptive thermal controls)
- [ ] **M8: Final Report & Presentation**

---

## 📋 Agent & Coding Guidelines

Contributors and AI coding agents must consult [AGENTS.md](file:///Users/luigicirillo/Desktop/Uni/GPU Scheduling Pow-Therm/AGENTS.md) before modifying kernels or experiment pipelines. Key rules:
- Kernels must include numerical validation tests against PyTorch/NumPy.
- Never hardcode GPU architectures, memory limits, or device indices.
- Never edit or delete files in `results/raw/`.
- Maintain clean error checking on all CUDA runtime API calls.
