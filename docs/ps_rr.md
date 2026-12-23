# Power-Shaping Round Robin (PS-RR)

User-space, request-level scheduling policy designed to reduce sampled GPU peak power during multi-request LLM inference while preserving Round Robin's exact execution granularity, service conservation, output parity, and responsiveness.

> **Scope clarification:** PS-RR is a user-space, request-level scheduler implemented in `scheduler/power_shaping_rr.py` (internal ID `ps_rr`, display label `PS-RR`). It decides only *which* admitted request advances on the next engine step. It does not modify CUDA kernels, GPU hardware warp schedulers, GPU power limits, or clock frequencies.

---

## 1. Motivation & Independent V1 Empirical Evidence

Across the 540 immutable V1 RTX 4070 runs (`results/raw/`, `results/summary/per_run_metrics.csv`, 135/135 cross-policy parity cells verified), preemptive policies (`rr`, `cfs`, `eevdf`) dramatically improved responsiveness and fairness over `fifo` while introducing a pronounced sampled peak-power penalty whenever multiple long prompts entered concurrently:

| Policy (`stress / vram_stress / C=16`, V1 `n=5`) | Mean Power (W) | Sampled Peak Power (W) | Total Energy (kJ) | Makespan (s) | Admission TTFT p95 (s) | Jain Fairness (TP) | Peak KV (MiB) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **FIFO** | 125.96 | 144.16 | 34.03 | 270.17 | 126.99 | 0.366 | 217 |
| **Round Robin (RR)** | 124.89 | 199.81 | 33.83 | 270.88 | 12.55 | 0.999 | 2,984 |

- **Peak-power penalty across V1:** On `stress / vram_stress / C=16`, RR's sampled peak exceeded FIFO by `+55.65 ± 0.87 W` (`+38.6%`), saturating the RTX 4070's 200 W TDP ceiling already at `C=8` (`199.81 W`, `+40.6%` vs. FIFO). Even on standard medium-prompt workloads at `C=16`, RR exceeded FIFO by `+41.09 W` (`+32.2%`) on `stress / homogeneous`, `+40.53 W` (`+31.8%`) on `stress / weighted`, and `+23.57 W` (`+19.9%`) on `baseline / homogeneous`.
- **Natural experiment inside V1 (`mixed_short_long`, `C=8`):** On `stress / mixed_short_long / C=8`, RR achieved `133.71 W` peak (below FIFO's `134.64 W`), whereas CFS hit `159.29 W` and EEVDF hit `166.57 W`. Under RR, 1-chunk short prompts completed prefill in Round 1 and naturally interleaved ~524 ms decode turns between long prefill chunks; under CFS/EEVDF (`prefill_token_cost = 0.25`), long prefill chunks clustered consecutively before decode.
- **Direct causal link between consecutive prefill bursts and peak power:** Reconstructing step intervals from all 540 V1 decision logs and aligning against deduplicated active-inference NVML power updates (`scripts/calibrate_ps_rr.py`, `results/calibration_ps_rr/calibration_report.md`) shows that trailing 1,000 ms prefill density explains **77.3%** of active-inference board power variance on `stress` (**84.4%** when prefill is active; linear fit `120.9 + 67.8 · ρ_P`, rising monotonically from `121.5 W` at pure decode to `193.4 W` mean / `199.8 W` p95 at 90–100% prefill) and **28.5%** on `baseline` (where active `ρ_P` spans `[0.0, 0.58]`, rising from `112.3 W` to `132.8 W` mean / `144.6 W` p95).

---

## 2. Related Work & Differentiation

See [docs/ps_rr_related_work.md](ps_rr_related_work.md) for the full design rationale. Key prior systems that informed PS-RR:

| Prior Work | Core Mechanism | Differentiation from PS-RR |
| :--- | :--- | :--- |
| **PASCAL** (Cho et al., arXiv:2602.11530) | Phase-dependent prioritization, pacing, and migration for reasoning vs. answering stages | PS-RR requires no reasoning markers, no migration, and operates solely on chunked prefill vs. decode steps on one GPU. |
| **Sarathi-Serve** (Agrawal et al., arXiv:2403.02310) | Chunked prefill fused with decode inside continuous batches to limit generation stalls | Our engine executes one request per step (no continuous batching); PS-RR fixes chunk/quantum sizes identically to RR to isolate *sequential execution order*. |
| **VTC** (Sheng et al., OSDI '24) | Virtual Token Counter accounting for client fairness under continuous batching | PS-RR keeps turn accounting auditable via 1-turn-per-round membership; equal turns do not claim VTC's continuous-batching guarantees. |
| **TAPAS** (Microsoft Research) | Historical power/thermal traces guiding cloud placement, routing, and VM sizing | PS-RR uses historical V1 traces strictly for offline calibration; online control is purely request-level turn ordering on a single GPU. |
| **Smoothing the Ramp, Not the Peak** (Li et al., arXiv:2608.01250) | Chunked prefill reduced power ramp rates while sampled peaks remained similar | Motivates measuring sampled peak, p95/p99, threshold dwell time, and ramp rate separately in V2 analysis (`analysis/ps_rr_plots.py`). |

**Why PA-RR was abandoned:** An earlier two-queue Phase-Aware RR (PA-RR) draft shortened mixed-phase decode turns from 16 tokens to 2 tokens. That confounded scheduling order with step granularity and synchronization overhead (`8×` more GPU syncs). PS-RR strictly preserves RR's exact 16-token decode quantum and 256-token prefill chunk so every scheduling difference is attributable to *turn order alone*.

---

## 3. Algorithm Overview & Hard Design Invariants

PS-RR reorders *when* each request's normal RR turn executes within a logical round so that compute-heavy prefill chunks (~34–50 ms, ~195 W) are broken up by memory-bound decode turns (~400–524 ms, ~112–125 W) whenever trailing prefill density approaches the high-power regime.

**Mandatory invariants (verified by `tests/test_power_shaping_rr.py` and `tests/test_interleaving.py`):**
- Exact RR decode quantum (`16` tokens on `baseline`/`stress`; enforced equal to `round_robin.quantum_tokens` in `scheduler/base.py`).
- Exact prefill chunk size (`256` tokens), existing `KVCacheManager`, greedy argmax decoding, and `torch.cuda.synchronize()` step boundaries.
- **100% work-conserving:** never sleeps, never injects idle pauses, never waits for a decoder when runnable work exists.
- **Zero hardware or ML feedback loops:** no direct NVML polling inside `pick_next()`, no clock/power-limit manipulation, no ML models, no PID controllers, no future output-length knowledge, no extra forward passes.
- **Exact service conservation:** every request executes the exact same ordered sequence of `(phase, tokens_processed, tokens_generated)` steps as ordinary RR and produces bit-for-bit identical output token SHA-256 digests.

---

## 4. Controlled Bootstrap (with Section 8.5 Feasibility Refinement)

When all admitted requests start in prefill (`n_decode == 0`), ordinary RR executes all `C` requests' first prefill chunks back-to-back (`C × 4–5` chunks = `3,186 ms` on `vram_stress/C16`), saturating 200 W TDP before a single decode turn exists to interleave.

**Feasibility finding from V1 offline replay (`scripts/replay_ps_rr.py`):**
Bootstrapping only **one** decoder (`bootstrap_max_prefill_burst = None`) creates a Pigeonhole supply deficit at `C = 16`: in Rounds 1–4 of `vram_stress/C16`, 15 prefill requests share 1 decode turn per round, leaving **15 consecutive prefill chunks (782 ms, 82 missed promotions)** and projected p95 power ~184.5 W (above the ≤179.8 W target).

**Refined density-interleaved bounded bootstrap (default `bootstrap_max_prefill_burst = 4`):**
- Triggered **only at round boundaries** (never interrupts an in-progress logical round) when `n_prefill > 1` and either `n_decode == 0` or `n_prefill >= B * (n_decode + 1) - 1` (with `B = 4`: creates 1 decoder for `C ∈ [2, 6]`, 2 decoders at `C = 8`, and 3 decoders at `C = 16`).
- Selects the active prefill request with the **fewest remaining prefill chunks**, breaking ties deterministically by logical arrival order, and advances it one normal chunk per decision (`scheduling_mode = "bootstrap"`).
- **Density-interleaved cooling:** If `n_decode >= 1` already exists and trailing density `ρ_P >= τ` before the next bootstrap chunk, PS-RR runs one RR-ordered decode turn (`scheduling_mode = "bootstrap_cool"`, rotating that decoder to the back of `_logical_order`) so bootstrap itself never generates a multi-prompt prefill spike.
- Once a bootstrap target finishes prefill, it is moved to the back of `_logical_order` so it remains available late in the initial round for promotion.
- Setting `bootstrap_max_prefill_burst: null` reproduces strict single-decoder bootstrap for ablations and unit tests.

---

## 5. Logical RR Rounds & Bounded Reordering

Outside round-boundary bootstrap, PS-RR executes in explicit **logical rounds**:
1. When `_current_round` becomes empty, PS-RR increments `logical_round_id` and snapshots `_current_round = list(_logical_order)`.
2. Every request in `_current_round` receives **strictly one turn** before the next round starts.
3. Physical reordering within `_current_round` (decode promotion or prefill pacing) consumes that request's slot from `_current_round` and **never permutes `_logical_order`**, preserving deterministic logical RR order across rounds.
4. Newly admitted requests (`on_arrival`) append to `_logical_order` and join the **next** logical round without corrupting the in-progress round.
5. Completed or failed requests (`on_complete`) are cleanly removed from `_logical_order`, `_current_round`, and `_bootstrap_target`.

---

## 6. Density-Triggered Decode Promotion & Scarcity-Guarded Pacing

Inside an active logical round, let `cand = _current_round[0]` be the logical RR head, `ρ_P = current_prefill_density(now)` be the trailing prefill density, and `pending_decodes`, `pending_prefills` be the counts of unserved decode/prefill turns remaining in `_current_round`:

1. **Density-triggered decode promotion (`cand` is prefill and `ρ_P >= τ`):**
   Scan `_current_round[1:]` in order (`O(C)`) for the earliest decode-ready request `d`.
   - If found: run `d` (`scheduling_mode = "promoted_decode"`, `promoted_decode = True`, `original_rr_request_id = cand.request_id`), consuming `d`'s turn in `_current_round` while keeping all other turns' relative order intact.
   - If none exists: run `cand` immediately (`scheduling_mode = "normal"`, `promotion_unavailable = True`), preserving 100% work conservation.
2. **Scarcity-guarded symmetric within-round pacing (`symmetric_round_pacing = True`, `cand` is decode, `ρ_P < τ`, and `pending_prefills > pending_decodes`):**
   - **Motivation from V1 offline replay:** At Wave 2 of `vram_stress/C16` (`t ≈ 136 s`) and `homogeneous/C16` (`t ≈ 70 s`), older decoders sit at the front of `_logical_order` ahead of newly admitted prefillers (`[D1..D3, P1..P13]`). Without pacing, one-way promotion executes all decoders back-to-back while `ρ_P = 0`, exhausting the round's decode budget before any prefiller runs and causing a 13-chunk (672 ms) spike at the tail of the round.
   - **Rule:** Only when unserved prefill turns strictly outnumber unserved decode turns in `_current_round` (decode turns are scarce) and `ρ_P < τ`, PS-RR scans `_current_round[1:]` for the earliest prefill turn `p` and runs it (`scheduling_mode = "prefill_pace"`), keeping `cand` in `_current_round` to fire once `ρ_P >= τ` or prefill turns finish. When decode turns are not scarce (`pending_prefills <= pending_decodes`), PS-RR follows exact logical RR order with zero unnecessary reordering.
3. **Default (`normal`):** Run `cand` and consume its turn in `_current_round`.

---

## 7. Sliding-Window Prefill Density Computation

PS-RR maintains a pruned `deque` of completed prefill wall-clock intervals `(s_k, e_k)` captured via an injectable monotonic clock (`clock`, defaulting to `time.monotonic`). At decision time `t`, trailing-window prefill density over `[t - W, t]` (`W = window_ms / 1000`) is:

$$
\rho_P(t) = \operatorname{clip}_{[0, 1]}\!\left(
\frac{1}{W} \sum_{k \in \text{prefill}} \max\!\Big(0,\; \min(e_k, t) - \max(s_k, t - W)\Big)
\right)
$$

- **Full-window startup denominator:** Always divides by full `W` even when elapsed time `< W`, preventing a single early 45 ms prefill chunk from artificially reading `ρ_P = 1.0`.
- **Exact partial overlap & cleanup:** Intervals straddling `t - W` contribute their exact overlap `e_k - (t - W)`; intervals with `e_k <= t - W` are pruned from the left of the deque in amortized `O(1)`.
- **Idle decay:** Any idle gap between steps naturally lowers `ρ_P(t)` as old prefill intervals slide out of `[t - W, t]`.

---

## 8. Offline V1 Empirical Calibration Methodology

Calibration (`scripts/calibrate_ps_rr.py`) reads all 540 V1 final runs in `results/raw/` read-only and writes all derived artifacts under `results/calibration_ps_rr/` (`calibration_summary.json`, SHA `8036890ae2123697`, `calibration_report.md`, CSVs, and two calibration figures):

- **NVML sensor physics discovered on RTX 4070 (`liquid`, driver 580.196.07):**
  - 10 Hz polling produces **80.1%** identical consecutive board-power samples because hardware board power refreshes every **500.4 ms** (p10 = 500.4 ms, p90 = 500.5 ms, ~2.0 Hz).
  - First non-idle reading (`> 50 W`) arrives at median **693 ms** after the first step start because NVML averages over an internal ~1,000 ms window.
  - To prevent 5× pseudoreplication and pre-run 7.8 W idle contamination, calibration extracts **one observation per distinct sensor refresh** and restricts active-inference fitting to updates after the ~1 s startup ramp (`power >= 80 W`, lookback window inside active inference).
- **Split:** V1 repetitions `0–3` (432 runs) for parameter selection; repetition `4` (108 runs) as an exploratory stability check (same seeded prompts, so it checks run-to-run repeatability rather than prompt generalization).
- **Frozen V2 parameters (one config per model, shared across all workloads and concurrencies):**

| Model Profile | Sensor `W` / Lag (ms) | Sensor `R²` (all / `ρ_P > 0`) | Median Prefill / Decode (ms) | Frozen Control `W` (ms) | Frozen `τ` | Burst Cap `B` | Soft Target (W) |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | ---: |
| `baseline` (`Qwen2.5-3B-Instruct`) | 1000 / 100 | 0.285 / 0.286 | 34.0 / 398.1 | **500** | **0.30** | **4** | 130 |
| `stress` (`Qwen3-4B-Instruct-2507`) | 1000 / 200 | 0.773 / 0.844 | 45.6 / 504.7 | **500** | **0.40** | **4** | 160 |

- **Why `W_control = 500 ms` while `W_sensor = 1000 ms`:** One 16-token decode step takes 398 ms (`baseline`) or 505 ms (`stress`). Setting `W_control = 500 ms` ensures a single promoted decode turn flushes the trailing control window cleanly (preventing back-to-back promotions) while keeping 1,000 ms hardware-averaged prefill density below `~0.35` (`baseline`) / `~0.48` (`stress`). On `stress`, `τ = 0.40` captures **100.0%** of `≥ 165 W` excursions in both calibration (`reps 0–3`) and exploratory holdout (`rep 4`) and corresponds to `~4.4` consecutive prefill chunks (~200 ms) on `stress` and `~4.4` chunks (~150 ms) on `baseline`.

---

## 9. Configuration Parameters & Validation Rules

Configured under `scheduler.power_shaping_rr` in `config.yaml`:

```yaml
scheduler:
  power_shaping_rr:
    decode_quantum_tokens: 16
    bootstrap_enabled: true
    bootstrap_max_prefill_burst: 4
    symmetric_round_pacing: true
    window_ms: 500
    prefill_density_threshold: 0.40
    calibration_path: "results/calibration_ps_rr/calibration_summary.json"
    model_profiles:
      baseline:
        window_ms: 500
        prefill_density_threshold: 0.30
        bootstrap_max_prefill_burst: 4
        symmetric_round_pacing: true
      stress:
        window_ms: 500
        prefill_density_threshold: 0.40
        bootstrap_max_prefill_burst: 4
        symmetric_round_pacing: true
```

Validation enforced in `PowerShapingRoundRobinPolicy.__init__` and `scheduler/base.py::create_policy`:
- `quantum_tokens >= 1`, `prefill_chunk_size >= 1`, `window_ms > 0` (finite), `0 < prefill_density_threshold <= 1` (finite), `bootstrap_max_prefill_burst is None or >= 1`.
- When both `round_robin.quantum_tokens` and `power_shaping_rr.decode_quantum_tokens` are set, they must match (`ValueError` otherwise).
- Active `ps_rr_config` and `calibration_sha256` are recorded in every V2 PS-RR manifest (`harness/runner.py`).

---

## 10. Algorithmic Complexity

For active concurrency `C` (`<= 16` in V2):
- `on_arrival`, `on_complete`, `active_count`: `O(C)`.
- `current_prefill_density`: `O(K)` over prefill intervals within the last 500 ms (`K <= 15`, pruned in amortized `O(1)`).
- `pick_next`: single `O(C)` scan over `_current_round` (or `O(C)` min over prefillers at round-boundary bootstrap).
- Overhead per decision is `< 0.05 ms` in Python versus `34–524 ms` per GPU step (`< 0.1%` overhead).

---

## 11. Fairness, Progress & Service Conservation Guarantees

- **Turn fairness:** Outside bounded round-boundary bootstrap, every runnable request receives strictly 1 turn per logical round; within-round displacement of any turn is strictly `< C` steps.
- **Starvation freedom:** Bootstrap monotonically reduces remaining prefill tokens of the chosen shortest prompt and is bounded by at most `ceil(C / (B + 1))` prompts; logical rounds finish every member before starting the next round.
- **Service conservation:** `request.service_units += tokens_run` matches `RoundRobinPolicy` identically. Every request runs the exact same ordered `(phase, tokens_processed, tokens_generated)` sequence as RR.
- **Expected trade-off:** Because bounded bootstrap finishes 1–3 shortest prompts up front (`~1.5–2.5 s` on `vram_stress/C16`) and intersperses decode turns earlier, admission TTFT p95 on `vram_stress/C16` increases modestly relative to pure RR (`~12.5 s → ~27 s` in offline replay) while remaining ~78–80% faster than FIFO (`127 s`) and keeping Jain throughput fairness `≥ 0.99`.

---

## 12. Illustrative Timelines (`stress / vram_stress / C=16`)

Suppose 16 long prompts (`P0..P15`, 4–5 chunks each, ~48 ms/chunk, 520 ms decode turn) arrive at `t = 0`:

- **Ordinary RR:**
  `P0 P1 ... P15 | P0 P1 ... P15 | P0 ...` → **65 consecutive prefill chunks (3,186 ms)** before any decode step runs → `ρ_P(1000ms) = 1.00` → **199.8 W** TDP wall.
- **Vanilla 1-Boot One-Way PS-RR (`B = None, sym = False`):**
  Bootstrap `P1(4ch)` → Round 1 promotes `P1-D16`, then **14 consecutive prefills** → Rounds 2–4 each run `P1-D16` then **15 consecutive prefills (782 ms)** (`82` missed promotions).
- **Frozen V2 PS-RR (`W = 500 ms, τ = 0.40, B = 4, sym = True`):**
  - Interleaved bootstrap: `P1(4ch, 192ms)` → `P1-D16(520ms)` → `P2(4ch, 192ms)` → `P2-D16(520ms)` → `P3(4ch, 192ms)` → 3 decoders ready, max burst 4 chunks!
  - Rounds 1–4 (`13` prefillers + `3` decoders): `4 prefill chunks (~195 ms) → promoted D16 (~520 ms) → 4 prefill chunks → promoted D16 → 4 prefill chunks → promoted D16 → 1 prefill chunk`.
  - Wave 2 (`t ≈ 136 s`, `[D_old_1..3, P_new_1..13]`): scarcity-guarded pacing runs `4 P_new → D_old_1 → 4 P_new → D_old_2 → 4 P_new → D_old_3 → 1 P_new`.
  - Worst consecutive prefill burst across the entire 270 s run drops from **3,186 ms (RR)** to **251 ms (4 chunks, 0 missed promotions)**!

---

## 13. Functional Validation & Deterministic Offline Replay

- **Unit, parity, and integration tests (`python -m pytest -q`):** **148 passed, 0 failed**:
  - 34 new tests in `tests/test_power_shaping_rr.py` covering all 30+ functional invariants (bootstrap, density math, partial overlaps, expiry, idle decay, round invariance, promotions, fallbacks, symmetric pacing, config validation, 23- vs. 32-column CSV backward compatibility, mock parity, end-to-end harness + analysis + `paired_vs_rr.csv`), plus regression coverage in `tests/test_analysis_metrics.py` for empty-telemetry manifest fallback (`076a47b`).
  - Extended `tests/test_interleaving.py`: bit-for-bit greedy output parity against Hugging Face `model.generate()` AND exact per-request `(phase, tokens_processed, tokens_generated)` step-sequence equality with RR on **both synthetic Qwen2 and synthetic Qwen3**.
- **27-config offline scheduling replay (`scripts/replay_ps_rr.py`, `results/calibration_ps_rr/offline_replay_report.md`):**
  - Replayed 81 traces (`rr`, `ps_rr_1boot`, frozen `ps_rr`) across all 27 V1 `(model, workload, concurrency)` cells using real V1 step durations and the real policy classes.
  - **81/81** traces conserved exact per-request step sequences vs. RR with zero starvation.
  - On all 9 `C = 16` workloads, frozen V2 PS-RR achieved **0 missed promotions**, cutting worst prefill bursts to **167–251 ms** (vs. **538–3,186 ms** under RR) and projected p95 power on `stress/vram_stress/C16` to **~165.9 W** (vs. 199.8 W actual RR). *Offline replay is functional verification only and does not replace real GPU power/thermal measurements.*

---

## 14. Experimental Validation Protocol (V2 RTX 4070 Campaign)

- **Design:** 3 policies (`fifo`, `rr`, `ps_rr`) × 5 repetitions × 32 requests/run × seed `42` × fresh matched controls:
  - `baseline` (`Qwen/Qwen2.5-3B-Instruct`, BF16): 4 workloads (`homogeneous`, `mixed_short_long`, `bursty`, `weighted`) × 3 concurrencies (`4, 8, 16`) × 3 policies × 5 reps = **180 runs**.
  - `stress` (`Qwen/Qwen3-4B-Instruct-2507`, BF16): 5 workloads (`homogeneous`, `mixed_short_long`, `bursty`, `weighted`, `vram_stress`) × 3 concurrencies (`4, 8, 16`) × 3 policies × 5 reps = **225 runs**.
  - **Total:** **405 V2 runs** (~17–19 hours total including 56 °C cooldowns).
- **Output isolation:** All V2 artifacts write strictly to separate directories (`results/raw_ps_rr/`, `results/summary_ps_rr/`, `results/figures_ps_rr/`). V1 directories (`results/raw/`, `results/summary/`, `results/figures/`) remain immutable.
- **Thermal cooldown & CLI flags (see [D9](decisions.md#d9--power-shaping-round-robin-ps-rr-v1-calibration-and-v2-protocol)):**
  - Keep `telemetry.cooldown_target_temp_c: 56.0` (common achievable ceiling across both `baseline` and `stress` on `liquid`, documented explicitly in D9 rather than mixing 45 °C and 56 °C).
  - Pass `--ignore-eos` consistently across all V2 runs (matching V1's observed `hit_max_new = 32/32`, `eos_reached = 0` token counts) and `--strict-exclusive-gpu --local-files-only --env final`.
- **Comparative analysis:** One-command `python -m analysis.run --raw-dir results/raw_ps_rr --figures-dir results/figures_ps_rr --summary-dir results/summary_ps_rr` automatically audits cross-policy output parity, writes `paired_vs_fifo.csv` AND `paired_vs_rr.csv`, and generates all 6 original RQ1–RQ4 figures plus PS-RR comparative Figures B–G (`analysis/ps_rr_plots.py`).

---

## 15. Exact Remote RTX 4070 (`liquid`) SSH Commands

Do **not** launch these automatically from CPU; run them over SSH on `liquid` inside `tmux` / `screen` after pulling this branch and verifying tests pass locally.

### Step 0 — Pre-flight check on `liquid`
```bash
cd ~/GPU-Scheduling-Pow-Therm
source .venv/bin/activate
python -m pytest -q tests/test_power_shaping_rr.py tests/test_interleaving.py
nvidia-smi --query-gpu=name,temperature.gpu,power.draw,power.limit --format=csv
```

### Step 1 — Mandatory small GPU smoke test (~6 minutes, writes to `/tmp`!)
Verifies `Qwen3-4B` BF16 VRAM headroom, 56 °C cooldown, 100% parity across `fifo`, `rr`, `ps_rr`, and active PS-RR promotions on real GPU before launching overnight runs:
```bash
python -m harness.run \
  --model stress \
  --policies fifo rr ps_rr \
  --workloads vram_stress \
  --concurrency 16 \
  --repetitions 1 \
  --num-requests 16 \
  --ignore-eos \
  --local-files-only \
  --strict-exclusive-gpu \
  --env final \
  --output-dir /tmp/v2_ps_rr_smoke

python -m analysis.run \
  --raw-dir /tmp/v2_ps_rr_smoke \
  --figures-dir /tmp/v2_ps_rr_smoke_figs \
  --summary-dir /tmp/v2_ps_rr_smoke_sum
```
Inspect `/tmp/v2_ps_rr_smoke_sum/per_run_metrics.csv` to verify `parity_all_ok=True`, `failed_requests=0`, `ps_rr_promotions > 0`, and peak power drop vs. RR before proceeding!

### Step 2 — Multi-Night 405-Run V2 Campaign (`results/raw_ps_rr/`)

**Night 1 — All `baseline` workloads (180 runs, ~6.0 hours):**
```bash
python -m harness.run \
  --model baseline \
  --policies fifo rr ps_rr \
  --workloads homogeneous mixed_short_long bursty weighted \
  --concurrency 4 8 16 \
  --repetitions 5 \
  --num-requests 32 \
  --seed 42 \
  --ignore-eos \
  --local-files-only \
  --strict-exclusive-gpu \
  --env final \
  --output-dir results/raw_ps_rr
```

**Night 2 — Standard `stress` workloads (180 runs, ~7.5 hours):**
```bash
python -m harness.run \
  --model stress \
  --policies fifo rr ps_rr \
  --workloads homogeneous mixed_short_long bursty weighted \
  --concurrency 4 8 16 \
  --repetitions 5 \
  --num-requests 32 \
  --seed 42 \
  --ignore-eos \
  --local-files-only \
  --strict-exclusive-gpu \
  --env final \
  --output-dir results/raw_ps_rr
```

**Night 3 — Primary `stress / vram_stress` campaign (45 runs, ~4.0 hours):**
```bash
python -m harness.run \
  --model stress \
  --policies fifo rr ps_rr \
  --workloads vram_stress \
  --concurrency 4 8 16 \
  --repetitions 5 \
  --num-requests 32 \
  --seed 42 \
  --ignore-eos \
  --local-files-only \
  --strict-exclusive-gpu \
  --env final \
  --output-dir results/raw_ps_rr
```

### Step 3 — Full V2 Analysis & Figure Generation
```bash
python -m analysis.run \
  --raw-dir results/raw_ps_rr \
  --env final \
  --figures-dir results/figures_ps_rr \
  --summary-dir results/summary_ps_rr
```

---

## 16. Known Limitations & Threats to Validity

1. **NVML sensor smoothing (~500.4 ms refresh / ~1,000 ms averaging):** Sampled board power cannot resolve sub-500 ms microsecond electrical transients; V2 peak-power measurements strictly reflect NVML-reported board power under identical 10 Hz sampling.
2. **Combined treatment effect:** Bootstrap, density-triggered decode promotion, and scarcity-guarded symmetric pacing all influence turn order; the 3-policy V2 comparison (`fifo`, `rr`, `ps_rr`) measures their combined effect (optional ablations can toggle `bootstrap_max_prefill_burst: null` or `symmetric_round_pacing: false`).
3. **Closed-loop saturated admission:** V1 and V2 use saturated admission up to `concurrency` (matching V1 comparability; arrival-based p95 metrics are computed when `--real-time-arrivals` is enabled or arrivals are all zero, see [D8](decisions.md#d8--campaign-integrity-and-measurement-compatibility)).
4. **Heuristic threshold, not a hard power cap:** `prefill_density_threshold` bounds trailing prefill occupancy in software; it cannot guarantee a hardware Watt ceiling across arbitrary unseen GPUs or ambient temperatures without recalibration.
5. **Exploratory holdout reuse:** V1 holdout repetition 4 reuses the same seeded prompt workloads as repetitions 0–3, measuring repeatability rather than unseen prompt generalization.
6. **Single-GPU sequential engine:** Results apply to single-GPU request-level step execution without continuous batching.

---

## 17. Pre-Registered Hypotheses & V2 Success Criteria

**Primary target configuration (`stress / vram_stress / C=16`, compared against matched V2 FIFO & RR controls, reference V1 baselines shown):**

| Metric | V1 FIFO Reference | V1 RR Reference | Pre-Registered V2 PS-RR Target |
| :--- | ---: | ---: | :--- |
| **Sampled Peak GPU Power** | 144.16 W | 199.81 W | **≥ 10% reduction vs. V2 RR** (ref ≤ 179.83 W; offline projection ~165.9 W) |
| **Total Energy** | 34.03 kJ | 33.83 kJ | **Within +2% of V2 RR** (ref ≤ 34.51 kJ) |
| **Makespan** | 270.17 s | 270.88 s | **Within +3% of V2 RR** (ref ≤ 279.00 s) |
| **Admission TTFT p95** | 126.99 s | 12.55 s | **≥ 70% reduction vs. V2 FIFO** (ref ≤ 38.10 s; offline projection ~27.4 s) |
| **Jain Fairness (Throughput)** | 0.366 | 0.999 | **≥ 0.95** (offline projection ~0.99) |
| **Output Parity & Reliability** | 100% / 0 fail | 100% / 0 fail | **100% bit-for-bit parity, 0 failed / context-limited requests** |
| **Execution Granularity** | 256 / 16 | 256 / 16 | **Exact RR parity** (256-tok prefill, 16-tok decode, identical per-request step sequences) |

**Secondary hypotheses across all 27 V2 configurations:**
- **H1:** PS-RR reduces sampled peak power significantly vs. RR on all high-concurrency (`C=8, 16`) prefill-heavy workloads (`vram_stress`, `homogeneous`, `weighted`) and does not regress on `mixed_short_long` or `C=4`.
- **H2:** Total integrated energy and J/token remain statistically indistinguishable (within ±2%) across FIFO, RR, and PS-RR because total FLOPs and memory traffic are conserved.
- **H3:** High-power excursion dwell time (`≥ 160 / 180 / 190 W`) and `SwPowerCap` throttle duration drop substantially on `stress / vram_stress` (`C=8, 16`).
- **H4:** Short-request TTFT and completion latency on `mixed_short_long` remain close to RR and substantially lower than FIFO.

---

## 18. V2 RTX 4070 Empirical Results (405 Final Runs)

The full V2 campaign (`results/summary_ps_rr/`, `results/figures_ps_rr/`, commit `04c3dfd`) executed all **405 final RTX 4070 runs** (180 `baseline` + 225 `stress`, 27 configurations × 3 policies × 5 repetitions) on `liquid` under a single frozen code revision (`076a47b`) and config hash (`0f9f456c`).

- **Integrity and determinism:** 405/405 runs completed with **0 failed requests**. All **135/135** cross-policy parity cells matched bit-for-bit within V2 (`parity_audit.csv`), and all **135/135** `output_parity_sha256` digests matched the earlier V1 campaign identically. Mean initial GPU temperature was `52.93 °C` (`baseline`) and `52.92 °C` (`stress`) under the unified `56.0 °C` cooldown ceiling; two campaign-opening runs started cooler before thermal equilibrium (`45.0 °C` on `baseline/homogeneous/C4/r0/ps_rr`, `50.0 °C` on `stress/homogeneous/C4/r0/ps_rr`), while the remaining 403 runs started within `51–54 °C`.

### 18.1 Primary Pre-Registered Scorecard (`stress / vram_stress / C=16`, `n = 5`)

| Metric | V2 FIFO | V2 RR | V2 PS-RR | PS-RR vs. Control (Paired `t` `p`) | Pre-Registered Target | Result |
| :--- | ---: | ---: | ---: | :--- | :--- | :---: |
| **Sampled Peak GPU Power** | 142.31 W | 199.57 W | **157.26 W** | **−42.31 W (−21.20%, `p < 0.0001`)** vs. RR | ≥ 10% reduction vs. RR | **Pass** |
| **Power p99 / Max Ramp** | 141.42 W / 126.4 W/s | 194.95 W / 216.6 W/s | **152.52 W / 157.2 W/s** | **−42.42 W / −59.4 W/s (−27.4%)** vs. RR | Reduce upper tail & ramp | **Pass** |
| **Dwell ≥ 160 / 180 / 190 W** | 0.00 / 0.00 / 0.00 s | 5.91 / 4.62 / 3.94 s | **0.00 / 0.00 / 0.00 s** | **−100%** (0.000 s across all 5 reps) | Suppress excursions | **Pass** |
| **Max Consec. Prefill Burst** | 291.3 ms (6 ch) | 3,236.8 ms (65 ch) | **245.4 ms (5 ch)** | **−2,991.4 ms (−92.42%, `p < 0.0001`)** vs. RR | Break multi-s bursts | **Pass** |
| **Peak Die Temperature** | 72.4 °C | 73.8 °C | **71.8 °C** | **−2.0 °C (`p = 0.0032`)** vs. RR | Thermal reduction | **Pass** |
| **Total Integrated Energy** | 34.36 kJ | 34.08 kJ | **34.38 kJ** | **+0.87%** vs. RR (`p = 0.0069`); **+0.03%** vs. FIFO (`p = 0.81`) | Within +2% of RR | **Pass** |
| **Makespan** | 277.18 s | 275.20 s | **277.32 s** | **+0.77%** vs. RR (`p = 0.11`, n.s.); **+0.05%** vs. FIFO (`p = 0.86`) | Within +3% of RR | **Pass** |
| **Admission TTFT p95** | 130.44 s | 12.71 s | **28.14 s** | **−78.42% (`p < 0.0001`)** vs. FIFO | ≥ 70% reduction vs. FIFO | **Pass** |
| **Jain Fairness (Throughput)** | 0.366 | 0.999 | **0.990** | **+170.7%** vs. FIFO (−0.93% vs. RR) | ≥ 0.95 | **Pass** |
| **Parity / Failures / Missed Promo** | 100% / 0 / — | 100% / 0 / — | **100% / 0 / 0** | Exact step-sequence conservation | 100% / 0 / 0 | **Pass** |

### 18.2 Secondary Hypotheses (H1–H4) Across All 27 Configurations

Overview figures across all 27 configurations are generated by `scripts/v2_ps_rr_synthesis.py` into `results/v2_synthesis/` (`fig_v2_all27_peak_power_and_overhead.png`, `fig_v2_replay_vs_hardware_validation.png`), complementing the 267 per-configuration figures in `results/figures_ps_rr/`.

- **H1 (Peak power across workloads and concurrencies — Supported on all uniform/long workloads; boundary characterized on low-C heterogeneous mixes):**
  - Across all **135 PS-RR runs**, total dwell time `≥ 160 W` is **0.000 s** (versus **86.18 s** under RR, including 27.93 s `≥ 190 W`). The single highest individual PS-RR run on `stress` peaked at **159.21 W** (strictly below the 160 W soft target on 75/75 `stress` runs; RR peaked at **200.60 W**).
  - PS-RR reduced sampled peak power with `p < 0.05` on **17/27** configurations, including all **15/15** `vram_stress`, `homogeneous`, and `weighted` cells: `stress/vram_stress` `C=8` (**−43.08 W, −21.65%**), `C=16` (**−42.31 W, −21.20%**), `C=4` (**−33.56 W, −18.60%**); `stress/homogeneous/C16` (**−19.49 W, −11.59%**, `peak_temp_c −2.4 °C`); `stress/weighted/C16` (**−19.09 W, −11.54%**); `stress/bursty/C16` (**−8.48 W, −5.73%**); and `baseline/homogeneous/C16` (**−5.39 W, −3.68%**, `peak_temp_c −4.0 °C`, `69.8 → 65.8 °C`, `p = 0.0019`).
  - **Regime boundary (2/27 cells):** Only two low-concurrency heterogeneous configurations showed small statistically significant increases over RR: `stress/mixed_short_long/C4` (**+1.97 W / +1.52%**, `p = 0.044`, `130.2 → 132.2 W`) and `stress/bursty/C8` (**+2.92 W / +2.26%**, `p = 0.033`, `129.2 → 132.1 W`). Both remain **below FIFO** (`133.1 W` and `132.7 W`) and ~28 W below the 160 W target. In those mixes, 1-chunk short prompts finish prefill in Round 1 and naturally self-interleave RR's long prefill chunks, whereas PS-RR's scarcity-guarded pacing permits up to 4–5 consecutive prefill chunks on an already-warm GPU.
- **H2 (Energy and makespan conservation — Confirmed across all 27/27 configurations):**
  - Against RR, total integrated energy delta ranged from **−0.26% to +0.87%** (mean **+0.05%**, only 1/27 cell with `p < 0.05`), and makespan delta ranged from **−0.60% to +0.86%** (mean **0.00%**, 3/27 with `p < 0.05`). Against FIFO, total energy stayed within **+0.03% to +1.08%** across all 27 cells.
  - Notably, PS-RR reduced completion `latency_p95_s` relative to RR on **12/27** configurations (`p < 0.05`, mean **−1.28%**, up to **−3.82% / −2.91 s** on `stress/bursty/C16`) because finishing bootstrapped requests slightly earlier frees admission slots faster.
- **H3 (High-power dwell vs. `SwPowerCap` — Split outcome revealing two-timescale GPU physics):**
  - **Excursion dwell time (`≥ 160 / 180 / 190 W`) and ramp rate passed completely** (`86.18 s → 0.000 s` across all 135 PS-RR runs; ramp rate `−27.4%` on `vram_stress/C16`).
  - **NVML `SwPowerCap` duration did not drop** (`6.41 s` FIFO, `6.11 s` PS-RR, `6.21 s` RR on `stress/vram_stress/C16`, `p = 0.88`). Auditing V1 raw 10 Hz telemetry against step timestamps shows that **100.0%** of `SwPowerCap` samples (`365/365` in FIFO, `315/315` in RR across 5 reps) occur within **0.67 s** of a prefill chunk (`86.0%` FIFO / `98.7%` RR within `0.50 s`). Ada Lovelace GPU Boost flags `SwPowerCap` on sub-second instantaneous current/power spikes during *individual* 256-token Qwen3-4B prefill chunks (so cumulative `SwPowerCap` time scales with conserved total prefill work, ~6–7 s across all policies), whereas ~1 s averaged board-power peaks and die-temperature spikes are governed by *multi-chunk clustering* and are eliminated by PS-RR.
- **H4 (Mixed short/long responsiveness — Confirmed):**
  - On `stress/mixed_short_long/C16` (`results/figures_ps_rr/final_stress_mixed_short_long_c16_short_long_breakdown.png`), PS-RR keeps short-request admission TTFT p95 (`~8.8 s`) and completion latency p95 (`~21.2 s`) close to RR (`~6.8 s`, `~19.7 s`) and dramatically below FIFO (`~70.5 s`, `~71.5 s`), while reducing overall TTFT p95 by **−70.0%** vs. FIFO (`69.33 → 20.78 s`).

### 18.3 Power-Shoulder Redistribution and Thermal Fan-Hysteresis

Two secondary hardware effects emerged cleanly in the V2 trajectories (`results/figures_ps_rr/final_stress_vram_stress_c16_power_temp.png` and `final_stress_vram_stress_c16_sync_power_density.png`):
1. **Peak-to-shoulder redistribution:** On `stress/vram_stress/C16`, RR concentrates all prefill into two ~3.2 s spikes (`< 5%` of the 275 s run), leaving its 95th power percentile in pure decode (`125.8 W`) while peaking at `199.6 W` (`p99 = 194.9 W`). PS-RR spreads prefill across ~12 s plateaus at Wave 1 and Wave 2, cutting `peak_power_w` by **−42.3 W** and `power_p99_w` by **−42.4 W** while moving `power_p95_w` into the `139.9 W` mixed-phase shoulder (`+14.0 W` vs. RR; FIFO similarly sits at `137.5 W`).
2. **Fan-hysteresis clock boost under RR on `vram_stress/C16`:** RR's early `73.8 °C` thermal spike ramps the RTX 4070 cooling fan harder than FIFO or PS-RR, leaving RR's subsequent 260 s decode plateau **1–2 °C cooler** (`61.2 °C` vs. `62.6–64.1 °C` in V1 raw telemetry; `final_temp_c = 61.8 °C` vs. `62.4 °C` PS-RR and `63.0 °C` FIFO). That cooler decode plateau keeps RR `+6.7 MHz` higher clocked (`2825.5` vs. `2818.7 MHz` PS-RR / `2818.9 MHz` FIFO) with lower temperature-dependent leakage power, explaining why RR used `0.83–0.87%` less energy than both FIFO and PS-RR on `vram_stress/C16` while FIFO and PS-RR matched within `0.03%` (`p = 0.81`).

### 18.4 Offline Replay Fidelity and Cross-Campaign Reproducibility

- **Replay vs. real RTX 4070 hardware (`results/v2_synthesis/fig_v2_replay_vs_hardware_validation.png`):** Frozen V1 offline replay matched measured V2 hardware on exact integer `prefill_paces` in **25/27** configurations, predicted **0 missed promotions** (confirmed: **0** across all 135 PS-RR runs), predicted admission TTFT p95 with **R² = 0.9981** and **MAE = 0.25 s** across all 27 configurations (`27.4 s` predicted vs. `28.14 s` measured on `stress/vram_stress/C16`), and conservatively upper-bounded measured peak power across all 15 `stress` cells by **8–22 W** (`165.9 W` projected vs. `157.3 W` measured on `vram_stress/C16`).
- **V1 vs. V2 controls:** On `stress` (identical `56 °C` cooldown ceiling), V1 and V2 FIFO/RR controls matched within `−0.04 to −0.09 °C` starting temperature, `−1.2% to −1.5%` peak power, and `+0.5% to +0.6%` energy (with ~2.3% day-to-day makespan drift, underscoring why fresh matched controls in V2 were necessary). On `baseline`, raising the cooldown ceiling from `45 °C` (V1) to `56 °C` (V2, `start_temp_c +8.0 °C`) increased mean board power by `+4.5 W` (`+4.0%`) and total energy by `+1.8–1.9%`, directly reflecting temperature-dependent static leakage on Ada Lovelace.

---

## 19. Tier 2 Real-GPU Validation (50 Final Runs)

To test the individual mechanisms of PS-RR on real silicon and evaluate open-loop traffic beyond closed-loop saturation, we executed **50 additional final RTX 4070 runs** (`scripts/run_tier2_liquid.py`, `results/summary_tier2/`, `results/v2_synthesis/fig_tier2_ablation_and_poisson.png`, commit `a6d08c1`, 56 °C cooldown, randomized order, `n = 5` reps). All **10/10** repetition parity checks passed and matched V2 `output_parity_sha256` hashes bit-for-bit (`e7f5ba551866aa3e` on `stress/vram_stress/C=16`, `bf35918353c3a971` on `stress/homogeneous`), bringing the complete verified RTX 4070 dataset to **995 runs**.

### 19.1 Exp 2B — Real-GPU Mechanism Ablation (`stress / vram_stress / C=16`, 20 runs)

| Variant (`n = 5`) | Peak Power (W) | ΔPeak vs. Prev (Paired `t` `p`) | Max Burst (ms) | Dwell ≥ 160 W (s) | Peak Temp (°C) | TTFT p95 (s) | `SwPowerCap` (s) |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| **RR (Baseline)** | 199.69 | — | 3,277.3 | 5.50 | 73.0 | 12.84 | 6.21 |
| **PS-RR (`1-boot`, no pace)** | 179.10 | **−20.59 W** (`p = 2.7e-7`) | 792.2 | 7.39 | 73.2 | 25.00 | 6.61 |
| **PS-RR (`B=4`, no pace)** | 171.37 | **−7.73 W** (`p = 9.3e-5`) | 677.2 | 2.06 | 73.6 | 30.72 | 6.41 |
| **PS-RR (Full V2, `B=4` + pace)** | **155.24** | **−16.13 W** (`p = 8.5e-5`; **−44.46 W / −22.26% vs. RR**, `p = 9.5e-7`) | **255.1** | **0.000** | **71.6** (`−2.0 °C` vs. nopace) | **28.87** (`−1.85 s` vs. nopace) | 6.21 (`p = 0.999` vs. RR) |

- Every component is causally necessary on real silicon: 1-decoder promotion still spends 7.39 s above 160 W; bounded bootstrap (`B=4`) without wave pacing leaves a 677.2 ms Wave-2 burst (matching offline replay's 677.1 ms within 0.1 ms) and spikes die temperature to 73.6 °C; adding scarcity-guarded wave pacing drops peak power to 155.24 W, eliminates all ≥ 160 W dwell, cools the die by −2.0 °C, and *improves* TTFT p95 by −1.85 s (`p = 3.0e-7`) and mean TPOT by −6.62% vs. RR (`p = 5.3e-5`).

### 19.2 Exp 2C — Open-Loop Bursty Poisson Arrivals (`stress / homogeneous`, 30 runs)

Under real-time open-loop exponential arrivals (`--real-time-arrivals`) at 60%, 80%, and 95% utilization (`λ = 0.141, 0.188, 0.224` req/s, 32 requests, max `C = 16`, `n = 5`):
- **Flat safe peaks:** Staggered arrivals naturally prevent synchronized 16-request prefill storms, keeping both RR (123.1–126.9 W) and PS-RR (123.4–125.8 W) flat with zero excursions (`p > 0.14`).
- **Faster decode and higher fairness with zero idle-gap tax:** PS-RR matches or slightly beats RR makespan (`−0.05%` to `−0.30%`), matches energy within `−0.18%` to `+0.08%`, reduces **mean TPOT by −3.96% (`p = 0.035`), −7.07% (`p = 0.0057`), and −3.42%** at 60/80/95% utilization, improves Jain throughput fairness at all three rates (`+0.84%` to `+1.31%`), and shifts TTFT p95 by only `+0.35–0.75 s`.
- **Exp 2A (`nvidia-smi -pl 160`) status:** Implemented and mock-tested with automatic power-limit restore (`scripts/run_tier2_liquid.py --exp 2a`), but requires root privileges (`CAP_SYS_ADMIN`) unavailable on the shared university server `liquid`.
