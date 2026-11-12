# TODO — GPU Scheduling Pow-Therm

Living task tracker. Update it at the end of every work session.

**How to use**

- `[ ]` todo, `[~]` in progress, `[x]` done, `[!]` blocked.
- Task IDs are stable (`T2.4`). Never renumber; add new tasks as `T2.4b`.
- Each task has: **Output** (files/artifacts) and **Done when** (verifiable check).
- Cloud GPU results are for debugging only. Final power/thermal numbers must come from the professor's machine (label every dataset with `env: cloud|final`).

---

## RESUME HERE

- **Current milestone:** M2 code complete (CUDA validation pending on GPU); M3 done; M4 done; next M5.
- **Last session:** 2026-11-12 (branch `m3`):
  - M3: `KvCachePool` (preallocated per-slot KV, clean exhaustion), `InferenceRequest`, `StepExecutor` (prefill chunk / N decode tokens), `Dispatcher` (arrivals -> FIFO admission on free KV slots -> policy -> step -> metrics), `serve` CLI writing `_requests.csv`, `_steps.csv`, `_decisions.csv`. 7 C++ tests (`engine/tests/test_m3.cpp`) + `tests/test_dispatcher.py`: interleaved outputs under all 4 policies == single-request `llm` outputs. Full suite: 121 passed, 46 skipped (CUDA), CUDA build compiles.
  - Earlier: M2 engine (CPU validated vs HF, CUDA compile-only), M4 policies (25 C++ tests).
- **Next action (on the GPU):** `cmake -S . -B build -DCMAKE_CUDA_ARCHITECTURES=89 && cmake --build build -j && ENGINE_BUILD_DIR=build pytest -q && python scripts/validate_e2e.py --weights results/weights/stories110M.bin --engine build/engine/llm --backend cuda --env final`
- **Next action (no GPU needed):** M5 — workload generator emitting the `serve` workload CSV (`docs/engine.md`) + harness around `serve` and the telemetry logger.
- **Blockers:** access to the professor's RTX 4070 pending.
- **Environment status:** local GPU? [ ] (Mac) / cloud GPU? [ ] (deferred) / final machine? [x] RTX 4070 (Ada, CC 8.9, 12 GB), access pending

---

## Milestone overview

| ID  | Milestone                              | Status | Needs final GPU?        |
| --- | -------------------------------------- | ------ | ----------------------- |
| M0  | Structure and environment              | [~]    | no                      |
| M1  | Telemetry and calibration              | [~]    | prototype no, final yes |
| M2  | Base inference engine                  | [~]    | no                      |
| M3  | Multi-request step execution           | [x]    | no                      |
| M4  | Scheduling policies                    | [x]    | no                      |
| M5  | Workload and harness                   | [ ]    | run: yes                |
| M6  | Analysis                               | [ ]    | data: yes               |
| M7  | Optimization and extensions (optional) | [ ]    | partly                  |
| M8  | Report and presentation                | [ ]    | no                      |

Core path: M0 -> M6. If M2 blocks, use PyTorch as a temporary engine so M3-M6 can proceed.

---

## M0 — Structure and environment

- [~] **T0.1 Verify repository layout**
  - Check dirs: `engine/ scheduler/ telemetry/ workload/ harness/ analysis/ tests/ docs/ results/ scripts/`; add `results/raw/` and `results/figures/` with `.gitkeep`.
  - Output: layout matches `AGENTS.md`. Done when: `git status` clean and layout documented in `README.md`.
  - Status: dirs and `.gitkeep` files present (2026-11-12). Remaining: document layout in `README.md`.
- [~] **T0.2 CUDA/C++ toolchain**
  - Install CMake, a C++17 compiler, CUDA Toolkit (`nvcc`), Nsight (`nsys`, `ncu`) if available.
  - Make `CMAKE_CUDA_ARCHITECTURES` a configurable cache variable (no hardcoded `sm_XX`).
  - Output: `CMakeLists.txt`, `engine/CMakeLists.txt`. Done when: a hello-world kernel (`vector_add`) compiles and runs.
  - Status: CMake 4.4.5 + AppleClang OK on Mac; CMake configures with `-DENABLE_CUDA=OFF`; arch is a cache variable; `vector_add` written (`engine/src/vector_add_main.cu`). Remaining: compile and run `vector_add` on a CUDA machine (deferred, see T0.7).
- [x] **T0.3 Python environment**
  - Create venv/uv; install `requirements.txt` (numpy, pandas, matplotlib, pynvml/nvidia-ml-py, pytest, torch, transformers).
  - Done when: `python -c "import pynvml, torch, pandas"` succeeds.
  - Status: venv on Mac (Python 3.14.4); numpy, pandas, matplotlib, pyyaml, pytest, nvidia-ml-py, torch and transformers installed.
- [~] **T0.4 `scripts/check_env.sh`**
  - Print driver, CUDA version, GPU name, compute capability, memory, NVML availability, CPU governor, kernel version.
  - Probe NVML capabilities: power, energy counter, throttle reasons, power-limit control. Write a report to `docs/env_<hostname>.md`.
  - Done when: it runs on both local and cloud environment and never crashes on missing features.
  - Status: runs on Mac without crashing (no GPU: prints warnings). Remaining: compute capability, CPU governor, kernel, NVML capability probe, `docs/env_<hostname>.md` output; run on cloud.
- [x] **T0.5 Config and metadata**
  - Review `config.yaml` (model, seed, quantum, policies, workloads, repetitions, cooldown temperature, sampling rate).
  - Add a helper that computes a config hash and the git commit.
  - Done when: a Python function returns `{config_hash, git_commit, hostname, gpu_name}`.
  - Done 2026-11-12: `harness/metadata.py::collect_metadata()`; `gpu_name` is `"none"` without NVML; covered by `tests/test_metadata.py`.
- [x] **T0.6 Testing and CI basics**
  - `pytest` runs (even with 0 tests); optional GitHub Action running lint and CPU-only tests.
  - Done 2026-11-12: `python -m pytest -q` gives 3 passed on Mac. `.github/workflows/ci.yml` added (pytest + CMake with `ENABLE_CUDA=OFF`); first CI run on GitHub still to be checked in the Actions tab.
- [!] **T0.7 Cloud GPU setup**
  - Pick an instance (consumer 24 GB class is enough), install the toolchain, run `check_env.sh`, record what NVML exposes.
  - Done when: `docs/env_cloud.md` exists.
  - Deferred by choice (no local GPU; cloud connection postponed). Also unblocks the `vector_add` run of T0.2.

---

## M1 — Telemetry and calibration

- [x] **T1.1 NVML logger** (`telemetry/logger.py`)
  - Separate thread, ~10 Hz, monotonic timestamps. Columns: `t, power_w, energy_mj (if available), temp_c, sm_clock, mem_clock, util_gpu, util_mem, throttle_mask`.
  - Graceful degradation: missing fields written as empty, capability flags saved in the CSV header/metadata.
  - Done when: logs a 60 s idle run to CSV.
  - Done 2026-11-12: `NvmlLogger` + `DeviceCapabilities.probe()` + `load_csv()`; 15 tests pass on Mac (all NaN without GPU); `to_csv()` writes metadata comment lines.
- [x] **T1.2 Energy computation** (`telemetry/energy.py`)
  - Trapezoid integral of power; cross-check with NVML cumulative energy counter if available. Unit test on synthetic power traces.
  - Done 2026-11-12: `trapezoid_energy()`, `cross_check_energy()`, `energy_summary()`; 16 tests cover constant power, ramps, NaN skipping, length mismatch, counter unavailable.
- [x] **T1.3 Throttle decoding** (`telemetry/throttle.py`)
  - Map the throttle bitmask to named reasons (SW power cap, SW/HW thermal slowdown, etc.); compute time spent per reason.
  - Done 2026-11-12: `decode_mask()`, `decode_mask_human()`, `compute_throttle_stats()`, `throttle_summary_lines()`; GpuIdle bit correctly excluded; 17 tests pass.
- [x] **T1.4 CPU telemetry (optional)** (`telemetry/cpu_telemetry.py`)
  - RAPL (`/sys/class/powercap`) and `hwmon` temperatures if readable.
  - Done 2026-11-12: `rapl_snapshot()`, `rapl_delta()`, `cpu_temperature_c()`, `cpu_governor()`, `cpu_telemetry_summary()`; all degrade gracefully on Mac/Windows (paths absent → returns None/empty dict).
- [x] **T1.5 Stress kernels** (`engine/kernels/stress_*.cu`)
  - Compute-bound kernel (FMA loop) and memory-bound kernel (streaming copy); duration and intensity as CLI args.
  - Done 2026-11-12: `stress_compute.cu` (8-register FMA chain), `stress_memory.cu` (float4 streaming copy), `stress_runner.cu` (CLI driver with launch loop, prints live progress). Commented thread/block mapping. Deferred: compile + run on CUDA machine (blocked on T0.7).
- [x] **T1.6 Calibration runs** (`scripts/calibrate.py`)
  - Idle, compute-bound, memory-bound, each long enough to reach steady-state temperature. Plot power/temp/clock vs time.
  - Output: `results/raw/calibration_*.csv`, `docs/calibration.md`. Mark `env`.
  - Done 2026-11-12: three-phase runner (idle/compute/memory); uses `NvmlLogger` + `energy_summary` + `compute_throttle_stats`; writes per-phase CSV and `docs/calibration.md` Markdown report. Deferred: real run on GPU machine (needs T0.7/T1.5 binary).
- [x] **T1.7 Cooldown procedure** (`scripts/cooldown.py`)
  - Wait until temp <= target for N seconds, with timeout; log the wait time.
  - Done 2026-11-12: `wait_for_cooldown()` with stable-window guard (`--stable-s`), timeout, `--json` summary output, exit codes 0/1/2; gracefully skips when NVML unavailable.
- [!] **T1.8 Final-machine repeat** blocked until GPU assigned
  - Repeat T1.6 on the professor's machine and keep it as the reference.

---

## M2 — Base inference engine (single request)

- [x] **T2.1 Choose model and export weights**
  - Small decoder (GPT-2 small or minimal Llama-style). Export script `scripts/export_weights.py` to a simple binary with a header (dims, dtype).
  - Make model size and max context configurable.
  - Done 2026-11-12: Selected `Xenova/llama2.c-stories110M`; implemented `scripts/export_weights.py` (Llama binary layout with `<12i2f` header, FP32 row-major tensors); verified with `tests/test_export_weights.py` (deserialization, magic/dims check, `np.array_equal` with PyTorch state_dict, and exact file size check against header formula).
- [x] **T2.2 Tokenizer bridge**
  - Tokenize in Python, pass ids via file/stdin to the engine; detokenize output.
  - Done 2026-11-12: `scripts/tokenizer_bridge.py` (`encode` / `decode` / `run`); engine accepts `--ids` or `--ids-file`, prints JSON.
- [x] **T2.3 CUDA utilities** (`engine/include/cuda_utils.h`)
  - Error-check macro, device buffer RAII wrapper, timing with `cudaEvent`.
  - Done 2026-11-12: `CUDA_CHECK` (throws), `CUDA_CHECK_LAST` (+ optional sync with `-DENGINE_DEBUG_SYNC=ON`), `DeviceBuffer<T>`, `CudaTimer`.
- [~] **T2.4 Kernels, one by one, each with a test** (`engine/kernels/`, `tests/test_kernels.py`)
  - [x] embedding lookup
  - [x] RMSNorm (block reduction with warp shuffles)
  - [x] matmul tiled (prefill) + naive reference kernel
  - [x] matvec warp-per-row (decode)
  - [x] RoPE (HF rotate_half convention)
  - [x] attention with KV cache (decode), causal attention (prefill), GQA
  - [x] softmax, activation (SiLU, SwiGLU product), residual add
  - [x] greedy sampling (argmax reduction, first index on ties)
  - Done when: each kernel passes `tests/` against PyTorch/NumPy (FP32 tol ~1e-4).
  - Status 2026-11-12: CPU reference backend passes all 35 operator tests vs PyTorch; all CUDA files compile with nvcc 13.5 for sm_89 and the full CMake CUDA build links. **Remaining: run `ENGINE_BUILD_DIR=build pytest tests/test_kernels.py` on a GPU (35 CUDA cases, currently skipped).**
- [~] **T2.5 Forward pass** (`engine/src/model.cpp`, `engine/include/model.h`)
  - Wire layers into prefill and decode paths; load weights into device memory.
  - Status 2026-11-12: written once against the `Backend` interface (CPU + CUDA); prefill (matmul) / decode (matvec), chunked prefill, KV cache `[layers, max_ctx, kv_dim]`, memory check before allocation. `tests/test_engine_e2e.py` (tiny random GQA Llama, tied/untied): logits of every step within 1e-4 of HF, identical greedy tokens — passes on CPU. Remaining: same tests on CUDA.
- [~] **T2.6 End-to-end validation** (`scripts/validate_e2e.py`, `workload/prompts/validation_20.txt`)
  - Compare logits for the first token and greedy text for 20 prompts against PyTorch.
  - Done when: identical greedy output (or documented tolerance-level divergence).
  - Status 2026-11-12: CPU backend PASS on stories110M, 20/20 prompts, 32/32 identical greedy tokens, max scaled logit error ~2e-5 (`docs/validation_cpu.md`). Remaining: `--backend cuda` on the GPU machine -> `docs/validation_cuda.md`.
- [x] **T2.7 Fallback decision**
  - Decision 2026-11-12: no PyTorch fallback needed (see `docs/decisions.md`); revisit only if CUDA tests fail on the GPU.

---

## M3 — Multi-request execution

- [x] **T3.1 `Request` struct** (`engine/include/request.h`)
  - Fields: id, prompt tokens, generated tokens, position, KV cache handle, arrival, weight, slice, vruntime, deadline, state, timestamps.
- [x] **T3.2 KV cache manager**
  - Preallocate per request up to configured max context; free on completion; fail cleanly when memory is exhausted.
- [x] **T3.3 Step API**
  - `run_step(request, n_tokens)` for a prefill chunk or N decode tokens; returns tokens produced and elapsed time.
- [x] **T3.4 Dispatcher loop**
  - Queue of arrivals, calls `policy.pick_next()`, runs the step, synchronizes, calls `on_step_done`.
- [x] **T3.5 Per-request metrics**
  - Arrival, first-token time (TTFT), completion, tokens/s, number of preemptions.
- [x] **T3.6 Interleaving correctness test**
  - Run 8 requests interleaved and sequentially; outputs must be identical.
  - Done 2026-11-12: `engine/tests/test_m3.cpp` (ctest `engine_m3`) and `tests/test_dispatcher.py` (cpu; cuda cases run on the GPU machine). See `docs/engine.md` "Multi-request serving".

---

## M4 — Scheduling policies

- [x] **T4.1 Policy interface** (`scheduler/include/policy.h`)
  - `on_arrival`, `pick_next`, `on_step_done`, `on_complete`; plus a factory by name from `config.yaml`.
  - Done 2026-11-12: `Policy`, `Request`, `PolicyConfig`, `make_policy()`; C++17 static library `scheduler`.
- [x] **T4.2 FIFO** — no preemption, runs a request to completion. (`fifo.h/.cpp`)
- [x] **T4.3 Round Robin** — configurable quantum in tokens. (`rr.h/.cpp`)
- [x] **T4.4 CFS-like** — weighted vruntime (`vruntime += tokens/weight`), pick minimum; handle new arrivals (min_vruntime placement). (`cfs.h/.cpp`, plus min granularity / sched latency preemption rule)
- [x] **T4.5 EEVDF** — virtual time, per-request lag, eligibility (lag >= 0), virtual deadline = vruntime + slice/weight, pick eligible with earliest deadline. (`eevdf.h/.cpp`, run-to-parity option)
- [x] **T4.6 Unit tests on synthetic queues** (`scheduler/tests/`, deterministic simulator `scheduler/include/sim.h`)
  - Expected service order for each policy on hand-computed cases; no starvation; weighted share approximates weights.
  - Done 2026-11-12: 25 tests pass (ctest + `tests/test_scheduler_cpp.py`).
- [x] **T4.7 Decision log**
  - Every decision logged: time, chosen request, policy state, queue length. Output CSV in `results/raw/`.
  - Status: `DecisionLog` (`scheduler/include/decision_log.h`) done and tested; wired into the M3 dispatcher; `serve` writes `<run_id>_decisions.csv`.
- [x] **T4.8 Document the policies** in `docs/policies.md` (and state they are request-level re-implementations, not the kernel schedulers).

---

## M5 — Workload and harness

- [x] **T5.1 Prompt set** — fixed, versioned prompt files; token lengths recorded.
  - Done 2026-11-12: `workload/prompts/{short,long}_v1.txt` -> `prompts_v1.jsonl` (12 short 10-13 tok, 12 long 118-131 tok) via `workload/build_prompts.py`; `docs/workload.md`.
- [x] **T5.2 Workload generator** (`workload/generate.py`)
  - Seeded profiles: homogeneous, mixed short/long, bursty. Output JSON/CSV: arrival time, prompt, max new tokens, weight.
  - Done 2026-11-12: emits the `serve` CSV with `#` metadata; deterministic per seed; tests in `tests/test_workload.py`; `docs/workload.md`.
- [ ] **T5.3 Experiment runner** (`harness/run.py`)
  - Loop policy x workload x concurrency x repetitions; cooldown; start logger; run engine; stop logger; save CSV with metadata (policy, seed, start temp, config hash, git commit, env).
  - Raw results append-only; never overwrite.
- [ ] **T5.4 Experiment control**
  - Fix CPU governor, set GPU power limit if permitted, check no other GPU processes, randomize or interleave policy order across repetitions to avoid thermal drift bias.
- [ ] **T5.5 Pilot run on cloud** — small matrix to validate the pipeline end to end (label `env: cloud`).
- [ ] **T5.6 Kernel baseline (optional)** — same workloads as separate processes under `SCHED_OTHER/FIFO/RR` via `chrt`.
- [!] **T5.7 Final run on the professor's machine** blocked — full matrix, >= 5 repetitions.

---

## M6 — Analysis

- [ ] **T6.1 Loader** (`analysis/load.py`) — merge telemetry, request metrics, metadata.
- [ ] **T6.2 Metrics** — energy (J), J/token, average and peak power, final temperature, time in throttling, makespan, tokens/s, TTFT, latency p50/p95/p99, Jain fairness index.
- [ ] **T6.3 Statistics** — mean, std, 95% CI per configuration; paired comparisons vs FIFO.
- [ ] **T6.4 Plots** — power and temperature vs time per policy, energy bars with CI, energy vs p95 latency scatter, throttling time.
- [ ] **T6.5 Interpretation** — link differences to mechanisms (KV cache switching, prefill/decode mix, idle gaps, clocks); report null results honestly.
- [ ] **T6.6 Threats to validity** — thermal drift, ambient temperature, cloud vs final, sampling rate, run order.

---

## M7 — Optimization and extensions (optional)

- [ ] **T7.1 Profile with Nsight** (`nsys`, `ncu`); identify compute-bound vs memory-bound kernels.
- [ ] **T7.2 Optimize matmul** — larger tiles, register blocking, optionally Tensor Cores; keep the naive version as reference.
- [ ] **T7.3 Faster attention decode** — warp-cooperative scores, longer contexts beyond shared-memory limit.
- [ ] **T7.4 CUDA stream priorities** — experiment comparing with user-space policies.
- [ ] **T7.5 Persistent kernel with device-side queue** — blocks pull tasks via atomics; implement FIFO and RR on device.
- [ ] **T7.6 Adaptive thermal control** — reduce concurrency or power limit near throttling; compare against static policies.

---

## M8 — Report and presentation

- [ ] **T8.1 README** — setup, commands, reproducibility steps.
- [ ] **T8.2 Report** — introduction, background (scheduling, GPU power/thermal), design, methodology, results, limits.
- [ ] **T8.3 Figures and tables** regenerated from raw data by one script.
- [ ] **T8.4 Presentation and demo** — slides plus a short live or recorded demo.
- [ ] **T8.5 Final checklist** — raw data archived, config hashes and commits recorded, `env` labels correct.

---

## Decisions log

| Date       | Decision                                                                                                     | Reason                                                                 |
| ---------- | ------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------- |
| 2026-11-12 | Develop M0-M1 prototypes on Mac (arm64, no NVIDIA GPU); defer cloud GPU setup (T0.7)                         | No local GPU; CUDA targets are skipped by CMake when `nvcc` is missing |
| 2026-11-12 | Warning flags applied to host C++ only via `$<COMPILE_LANGUAGE:CXX>`                                         | `nvcc` does not accept `-Wall -Wextra -Wpedantic` directly             |
| 2026-11-12 | M2 model = Xenova/llama2.c-stories110M (MHA, 12 layers, dim 768); engine keeps n_kv_heads parametric for GQA |                                                                        |
| 2026-11-12 | Final machine = professor's RTX 4070                                                                         |                                                                        |

## Open questions

- Which GPU will the professor provide (model, architecture, memory, root access, power-limit control)?
- Project deadline and exam dates?
- Final model size (depends on GPU memory)?
- Python 3.14 on the Mac: confirm `torch` wheels are available before M2 (otherwise use a 3.12/3.13 venv).
