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

- **Unit, parity, and integration tests (`python -m pytest -q`):** **147 passed, 0 failed**:
  - 34 new tests in `tests/test_power_shaping_rr.py` covering all 30+ functional invariants (bootstrap, density math, partial overlaps, expiry, idle decay, round invariance, promotions, fallbacks, symmetric pacing, config validation, 23- vs. 32-column CSV backward compatibility, mock parity, end-to-end harness + analysis + `paired_vs_rr.csv`).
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
