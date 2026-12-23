# Request-Level GPU Scheduling for LLM Inference: Power, Thermal, and Latency Analysis and Power-Shaping Round Robin (PS-RR)

A deterministic, custom step-level LLM inference engine and experimental framework built on PyTorch and Hugging Face Transformers (bypassing `model.generate()`) to study how user-space, request-level OS scheduling policies impact GPU energy, peak power, temperature trajectories, throttling, latency, and fairness across **995 parity-verified runs on an NVIDIA GeForce RTX 4070 (12 GB, 200 W TDP)**.

> **Courses:** Embedded Systems (Prof. William Fornaciari) & Advanced Operating Systems (Prof. Vittorio Zaccaria), Politecnico di Milano  
> **Hardware Access:** Dedicated RTX 4070 (`liquid`) provided by Prof. Daniele Cattaneo  
> **Author:** Luigi Cirillo

### Deliverables & Key Documents

- **Embedded Systems Report (10 pp., 2-column A4):** [`report/report.pdf`](report/report.pdf) ([source](report/report.tex))
- **Advanced Operating Systems Report (14 pp., official template):** [`report/report_aos.pdf`](report/report_aos.pdf) ([source](report/report_aos.tex))
- **Defense Presentation (16 slides, 16:9 Beamer):** [`slides/slides.pdf`](slides/slides.pdf) ([source](slides/slides.tex)) & [Defense Q&A Prep Sheet](slides/defense_qa.md)
- **Technical Specifications:** [PS-RR Design & Full V2/Tier 2 Results](docs/ps_rr.md) · [Scheduler Math](docs/policies.md) · [Model & VRAM Budgets](docs/models.md) · [Decisions Log](docs/decisions.md)

---

## Project Overview

When a single local or edge GPU serves concurrent Large Language Model (LLM) requests, each request alternates between two sharply different hardware phases:
- **Prefill (prompt processing):** Compute-bound BF16 matrix multiplications (`~34–46 ms` per 256-token chunk) driving the RTX 4070 near its **200 W TDP** limit.
- **Decode (token generation):** Memory-bandwidth-bound reads of model weights and the Key-Value (KV) cache (`~400–505 ms` per 16-token turn) running at **115–125 W**.

Although deterministic greedy decoding conserves total computational work across scheduling policies, changing *which* request executes the next step alters live KV-cache residency (`13.7×` growth under preemption), temporal clustering of high-power prefill chunks, 1-second board power peaks, silicon die temperature, and user latency.

### Research Questions

- **RQ1 (Energy):** Do request-level schedulers change total GPU energy (J) or J/token when total math is conserved?
- **RQ2 (Power & Thermals):** Does turn order change mean power, peak power, power ramp rate, or chip temperature?
- **RQ3 (Throttling):** How do NVML throttle flags (`SwPowerCap`, thermal throttling) and SM clock speeds respond?
- **RQ4 (Latency & Fairness):** What is the trade-off between peak power, Time to First Token (TTFT), Time Per Output Token (TPOT), and Jain's fairness index?

---

## Key Empirical Results (995 RTX 4070 Runs, 100% Bit-for-Bit Parity)

All final experiments executed on an **NVIDIA GeForce RTX 4070 (Desktop, Ada Lovelace `sm_89`, 12 GB GDDR6X, 504.2 GB/s, 36 MB L2, 200 W TDP)** serving `Qwen/Qwen2.5-3B-Instruct` (`baseline`, BF16) and `Qwen/Qwen3-4B-Instruct-2507` (`stress`, BF16, 4× KV cache pressure) with **100% bit-for-bit greedy SHA-256 output parity** verified within and across all three campaigns (`540 V1 + 405 V2 + 50 Tier 2 = 995 runs`, zero failed requests).

### 1. Campaign V1 (540 Runs): Energy Is Conserved, Preemption Triggers 200 W Spikes

Across four classic user-space policies (**FIFO**, **Round Robin**, **CFS-like**, **EEVDF**) over 27 `(model, workload, concurrency)` configurations (`n = 5` reps):
- **RQ1 (Energy conservation):** Total energy stayed within **±1.5%** across all policies (mean `+0.66%` vs. FIFO).
- **RQ2 (Preemptive peak-power penalty):** Round Robin, CFS-like, and EEVDF cut admission TTFT p95 by **66–90%** and raised Jain fairness from **0.37 to ~1.00**, but clustered prefill chunks back-to-back (`3.24 s` / 65 chunks on `stress/vram_stress/C=16`), pushing sampled peak power to **199.8–199.9 W** (**+55.7 W / +38.6% over FIFO's 144.2 W**).
- **Root-cause calibration:** Deduplicating RTX 4070 NVML board-power updates (500.4 ms refresh period, ~1 s internal averaging) showed that trailing 1,000 ms prefill density $\rho_P$ explains **77.3%** of active board-power variance on `stress` (**84.4%** when prefill is active), rising monotonically from **121.5 W** (pure decode) to **199.8 W p95** (90–100% prefill).

### 2. Power-Shaping Round Robin (PS-RR) & Campaign V2 (405 Runs)

We designed **PS-RR** (`scheduler/power_shaping_rr.py`), a 100% work-conserving, $O(C)$ (`<0.05 ms`) user-space scheduler that preserves RR's exact 256-token prefill chunk and 16-token decode quantum with **zero live NVML polling** and **zero hardware clock/TDP modifications**. Calibrated and frozen offline from V1 traces (`W = 500 ms`, `B = 4`, `τ = 0.30` baseline / `0.40` stress), PS-RR combines **bounded interleaved bootstrap**, **frozen logical RR rounds with density-triggered decode promotion**, and **scarcity-guarded wave pacing**.

**Primary pre-registered benchmark (`stress / vram_stress / C=16`, `n = 5`) — 7/7 criteria passed:**

| Metric | FIFO | Round Robin (RR) | PS-RR (Frozen V2) | PS-RR vs. Control (Paired `t` `p`) |
| :--- | ---: | ---: | ---: | :--- |
| **Sampled Peak GPU Power (W)** | 142.31 | 199.57 | **157.26** | **−42.31 W (−21.20%, `p < 1e-4`)** vs. RR |
| **Power p99 / Max Ramp Rate** | 141.4 W / 126.4 W/s | 194.9 W / 216.6 W/s | **152.5 W / 157.2 W/s** | **−42.4 W / −27.4%** vs. RR |
| **Dwell ≥ 160 / 180 / 190 W (s)** | 0.00 / 0.00 / 0.00 | 5.91 / 4.62 / 3.94 | **0.00 / 0.00 / 0.00** | **−100%** (0.000 s across all 135 V2 PS-RR runs) |
| **Max Prefill Burst (ms)** | 291.3 (6 ch) | 3,236.8 (65 ch) | **245.4 (5 ch)** | **−92.42% (`p < 1e-4`)** vs. RR |
| **Peak Die Temperature (°C)** | 72.4 | 73.8 | **71.8** | **−2.0 °C (`p = 0.0032`)** vs. RR (`−4.0 °C` on `baseline/homog./C=16`) |
| **Total Energy / Makespan** | 34.36 kJ / 277.2 s | 34.08 kJ / 275.2 s | **34.38 kJ / 277.3 s** | `+0.87%` E / `+0.77%` Mk vs. RR (`p = 0.11`) |
| **Admission TTFT p95 (s)** | 130.44 | 12.71 | **28.14** | **−78.42% (`p < 1e-4`)** vs. FIFO |
| **Jain Fairness (Throughput)** | 0.366 | 0.999 | **0.990** | Target `≥ 0.95` (Pass) |

**Campaign-wide V2 highlights (all 27 configurations, 405 runs):**
- **Zero ≥ 160 W excursions** across all **135 PS-RR runs** (single-run max **159.21 W** vs. **200.60 W** RR; cumulative dwell `≥ 160 W` dropped from **86.18 s → 0.000 s**).
- **Multiple-testing rigor & faster TPOT:** Under Benjamini-Hochberg FDR (`q < 0.05`), PS-RR lowers peak power on **16/27** configurations with **0/27** higher-peak cells, keeps **0.00%** mean makespan and **+0.05%** mean energy overhead vs. RR, and reduces **mean TPOT by −4.98% across 26/27 configurations** (all 26 Holm-Bonferroni significant).
- **Power-constrained SLO compliance:** Measuring joint compliance (`peak power ≤ 160 W` AND `TTFT p95 ≤ 30 s`) across all 405 real V2 runs, PS-RR achieves **100.0% compliance** (135/135 runs, `33.18 tok/s` compliant goodput) vs. **82.2%** for RR (`27.96 tok/s`) and **48.9%** for FIFO (`17.26 tok/s`), rising to **100.0% vs. 0.0% (RR) and 33.3% (FIFO)** on heavy `stress/vram_stress`.

![V2 RTX 4070 All-27-Config Peak Power Reduction and Overhead](results/v2_synthesis/fig_v2_all27_peak_power_and_overhead.png)

![Power-Constrained 160 W + 30 s TTFT SLO Compliance Across Real V2 Runs](results/v2_synthesis/fig_tier1_power_slo_compliance.png)

### 3. Hardware Physics Discoveries & Offline Replay Fidelity

- **Two-timescale `SwPowerCap` boundary:** Even when PS-RR eliminates every `≥ 160 W` board-power spike, NVML `SwPowerCap` duration stays conserved across FIFO (`6.41 s`), PS-RR (`6.11 s`), and RR (`6.21 s`, `p = 0.88`; replicated in Tier 2B at `6.21 vs. 6.21 s`, `p = 0.999`). Raw 10 Hz alignment proves **100.0%** of `SwPowerCap` samples occur within `0.67 s` of an individual 48 ms prefill chunk, separating millisecond GPU Boost capping (per chunk, work-conserved) from ~1 s board power and die heating (multi-chunk clustering, eliminated by PS-RR).
- **Silicon die thermal RC model & closed-form $\tau$:** A two-pole Foster thermal RC model driven by true step-level phase power (`196 W` prefill, `122 W` decode) predicts holdout die temperature with **$R^2 = 0.732$, RMSE $= 0.90\,^\circ\text{C}$** and extracts a fast silicon time constant **$\tau_{\text{die}} = 0.64\text{ s}$** (outperforming lagging NVML board power at $R^2 = 0.320$). Thus a `0.25 s` PS-RR burst (`0.4 τ_die`) avoids the thermal saturation hit by RR's `3.24 s` burst (`5.1 τ_die`). A closed-form duty-cycle formula estimates $\tau_{\text{analytic,p95}} = 0.43$ on `stress` vs. our frozen $\tau = 0.40$ (the exact global minimum of the V-shaped $\tau$ sensitivity curve).
- **Pre-registered offline replay fidelity:** Frozen V1 offline replay predicted real V2 hardware admission TTFT p95 across all 27 configurations with **$R^2 = 0.9981$, MAE $= 0.25\text{ s}$**, matched exact integer `prefill_paces` on **25/27** configs, and predicted **0 missed promotions** (observed: **0** across all 135 PS-RR runs).

### 4. Tier 2 Real-GPU Validation (50 Runs): Mechanism Ablation & Open-Loop Poisson Arrivals

To verify every PS-RR mechanism causally on real silicon and test non-saturated traffic (`scripts/run_tier2_liquid.py`, `results/summary_tier2/`, 10/10 parity matching V2 hashes bit-for-bit):

| Exp 2B Real-GPU Ablation (`stress/vram_stress/C=16`, `n = 5`) | Peak Power (W) | ΔPeak vs. Prev (Paired `t` `p`) | Max Burst (ms) | Dwell ≥ 160 W (s) | Peak Temp (°C) | TTFT p95 (s) |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: |
| **Round Robin (Baseline)** | 199.69 | — | 3,277.3 | 5.50 | 73.0 | 12.84 |
| **PS-RR (`1-boot`, no pace)** | 179.10 | **−20.59 W** (`p = 2.7e-7`) | 792.2 | 7.39 | 73.2 | 25.00 |
| **PS-RR (`B=4`, no pace)** | 171.37 | **−7.73 W** (`p = 9.3e-5`) | 677.2 | 2.06 | 73.6 | 30.72 |
| **PS-RR (Full V2, `B=4` + pace)** | **155.24** | **−16.13 W** (`p = 8.5e-5`; **−44.46 W / −22.26% vs. RR**) | **255.1** | **0.000** | **71.6** (`−2.0 °C`) | **28.87** (`−1.85 s`) |

- **Exp 2C open-loop bursty Poisson arrivals (`stress/homogeneous`, 60%/80%/95% utilization, `n = 5`, 30 runs):** Staggered real-time arrivals keep both RR (`123.1–126.9 W`) and PS-RR (`123.4–125.8 W`) flat with zero excursions (`p > 0.14`). PS-RR adds zero idle-gap penalty (makespan `−0.05%` to `−0.30%`), reduces **mean TPOT by −3.96% (`p = 0.035`), −7.07% (`p = 0.0057`), and −3.42%**, and improves Jain throughput fairness at all three utilization levels (`+0.84%` to `+1.31%`) with only `+0.35–0.75 s` TTFT shift.
- *(Note: Exp 2A comparing against hardware `nvidia-smi -pl 160` is implemented and mock-tested in `scripts/run_tier2_liquid.py --exp 2a`, but changing GPU TDP requires root privileges unavailable on the shared university server `liquid`.)*

![Tier 2 RTX 4070 Real-GPU Ablation and Open-Loop Poisson Validation](results/v2_synthesis/fig_tier2_ablation_and_poisson.png)

---

## Target Hardware, Models & Scheduling Policies

| Profile | Hugging Face Model | Params | BF16 Weights | KV Cache / Token (BF16) | Est. VRAM @ 16 reqs × 1024 tok |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `baseline` | `Qwen/Qwen2.5-3B-Instruct` | 3.09B | ~5.75 GiB | 36 KiB (36L, 2 KV heads) | ~7.1 GiB (~59%) |
| `stress` | `Qwen/Qwen3-4B-Instruct-2507` | 4.02B | ~7.49 GiB | 144 KiB (36L, 8 KV heads) | ~10.5–10.8 GiB (~88–90%) |
| `debug` | Synthetic tiny `Qwen2ForCausalLM` | <1M | <4 MiB | <1 KiB | <50 MiB (CPU/CI tests) |

All five policies are **user-space, request-level schedulers** deciding which admitted request executes the next prefill chunk (`256` tokens) or decode step (`16` tokens for RR/PS-RR, `8` tokens min granularity for CFS/EEVDF):
- **FIFO** (`scheduler/fifo.py`): Run-to-completion without preemption.
- **Round Robin** (`scheduler/round_robin.py`): Equal turns rotating after one prefill chunk or `quantum_tokens` decode tokens.
- **Power-Shaping RR** (`scheduler/power_shaping_rr.py`): Exact RR turn sizes with bounded interleaved bootstrap (`B = 4`), trailing-window prefill density $\rho_P(t)$ decode promotion (`W = 500 ms`), and scarcity-guarded wave pacing.
- **CFS-like** (`scheduler/cfs.py`): Weighted virtual runtime (`vruntime += ΔS · w0 / wi`, `prefill_token_cost = 0.25`).
- **EEVDF** (`scheduler/eevdf.py`): Zero-lag system virtual time $V$, eligibility ($v_i \le V$), and earliest virtual deadline ($d_i = v_i + q_i w_0 / w_i$).

---

## Repository Layout

```
.
├── engine/              # Step-level PyTorch LLM backend (bypasses model.generate()), KV cache, dispatcher, mock backend
├── scheduler/           # User-space request schedulers (FIFO, RR, PS-RR, CFS, EEVDF) & CSV decision logger
├── telemetry/           # 10 Hz NVML power/temp/throttle logger, trapezoid energy integrator, optional CPU RAPL
├── workload/            # Frozen 256-prompt bank (Dolly-15k + CNN/DailyMail) and seeded workload generator
├── harness/             # Append-only experiment runner, cooldown control, metadata & parity auditing
├── analysis/            # Raw data loader, RQ1-RQ4 & PS-RR metrics, paired statistics, and publication plots
├── scripts/             # Environment check, calibration, cooldown, PS-RR calibration/replay, Tier 1 & Tier 2 scripts
├── tests/               # 151 automated unit, model.generate() parity, interleaving, Tier 2, and pipeline tests
├── docs/                # Decisions log, models, policies, PS-RR spec & results, RTX 4070 env & calibration reports
├── report/              # Synced ES (10p) & AOS (14p) LaTeX reports, bibliography, Makefile, and compiled PDFs
├── slides/              # 16:9 Beamer defense presentation (slides.pdf) and defense Q&A prep sheet
├── results/             # Immutable V1 (540), V2 (405), Tier 2 (50) summaries, figures, calibration & synthesis outputs
├── config.yaml          # Central experiment, model, scheduler, and telemetry configuration
├── requirements.txt     # Python dependencies
└── AGENTS.md            # Guidelines for coding agents
```

---

## Getting Started & Reproduction

### 1. Environment Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
./scripts/check_env.sh
```

### 2. Run Automated Tests (151 CPU-safe tests)
```bash
python -m pytest -q
```

### 3. Dry-Run & GPU Campaigns
```bash
# Quick CPU dry-run with offline synthetic debug model
python -m harness.run --model debug --workloads mixed_short_long --concurrency 4 --repetitions 2 --output-dir /tmp/dry_run --env local

# GPU calibration (60 s idle / compute GEMM / memory triad)
python scripts/calibrate.py --duration-s 60 --env final

# Reproduce offline Tier 1 & Tier 2 synthesis figures and tables
python scripts/tier1_analysis.py
python scripts/tier2_synthesis.py
```