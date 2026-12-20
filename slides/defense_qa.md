# Defense Q&A Preparation Sheet (ES & AOS)

**Project:** Request-Level GPU Scheduling for LLM Inference: Power, Thermal, and Latency Analysis and Power-Shaping Round Robin (PS-RR)  
**Author:** Luigi Cirillo (Politecnico di Milano)  
**Courses:** Embedded Systems (Prof. W. Fornaciari) & Advanced Operating Systems (Prof. V. Zaccaria)  
**Paired Deliverables:** `report/report.pdf` (8 pp.) and `slides/slides.pdf` (14 slides)

---

## 0. Rapid-Fire Cheat Sheet (Numbers to Know Cold)

| Fact | Exact Value | Slide / Report Ref |
| :--- | :--- | :--- |
| Total GPU runs | **945** (540 V1 + 405 V2 on RTX 4070 `sm_89`, 200 W TDP) | Slide 1, 3 / Sec. 3 |
| Output determinism | **135/135** bit-for-bit greedy SHA-256 matches in V1, V2, and V1–V2 | Slide 1, 13 / Sec. 7.3 |
| Primary peak power (`stress/vram_stress/C=16`) | RR **199.6 W** $\to$ PS-RR **157.3 W** (**$-42.3$ W / $-21.2\%$**); FIFO **142.3 W** | Slide 9 / Table 3 |
| Dwell $\ge 160$ W across all 135 PS-RR runs | **0.000 s** (max single run **159.2 W**) vs. **86.18 s** RR (max **200.6 W**) | Slide 1, 10 / Sec. 7.1 |
| Primary worst prefill burst | RR **3,237 ms** $\to$ PS-RR **245 ms** (**$-92.4\%$**) | Slide 9 / Table 3 |
| Primary peak temp & campaign best | **$-2.0\,^\circ$C** (`vram_stress/C=16`, $p=0.003$); **$-4.0\,^\circ$C** (`baseline/homog./C=16`) | Slide 9, 10 / Sec. 7.1 |
| Primary TTFT p95 & Jain fairness | PS-RR **28.1 s** (**$-78.4\%$ vs. FIFO** 130.4 s; RR 12.7 s); Jain **0.990** (target $\ge 0.95$) | Slide 9 / Table 3 |
| Campaign-wide overhead (27 configs vs. RR) | Makespan **0.00%** mean; Energy **+0.05%** mean; TPOT **$-4.98\%$** mean (26/27 lower) | Slide 10 / Sec. 7.1 |
| V1 calibration fit (`stress`) | Trailing 1 s $\rho_P$ explains **$R^2 = 0.773$** ($0.844$ when $\rho_P > 0$): 121.5 W $\to$ 199.8 W p95 | Slide 5 / Sec. 4.2 |
| Offline replay predictive fidelity (27 configs) | TTFT p95 **$R^2 = 0.9981$, MAE $= 0.25$ s**; exact `prefill_paces` on **25/27**; **0** missed promos | Slide 13 / Sec. 7.3 |
| `SwPowerCap` audit (`vram_stress/C=16`) | FIFO **6.41 s**, PS-RR **6.11 s**, RR **6.21 s** ($p=0.88$); **100%** within **0.67 s** of prefill | Slide 11 / Sec. 7.2 |

---

## Section A: Embedded Systems Questions (Prof. W. Fornaciari)

### Q1. If total GPU energy is conserved within $\pm 1.5\%$, why does cutting peak power by 42 W matter in real systems?
- **Direct answer:** Power provisioning, thermal design, and reliability are sized for **peak power and power ramp rates**, not just integrated energy.
- **Concrete engineering stakes:**
  1. **Power delivery & rack oversubscription:** Data-center racks and edge/embedded PSUs trip breakers or throttle entire nodes on 1-second sustained peaks. Eliminating every $\ge 160$ W excursion (86.2 s $\to$ 0.0 s across 135 runs) cuts provisioned peak headroom on `stress` by 21% without losing throughput.
  2. **Thermal excursions & aging:** Cutting peak die temperature by 2–4 $^\circ$C and max board ramp rate by 27.4% (216.6 $\to$ 157.2 W/s on `vram_stress/C=16`) reduces thermomechanical cycling on solder joints and VRM components.
  3. **Zero efficiency tax:** Unlike hardware power capping or idle pacing, PS-RR obtains this peak reduction at **0.00% mean makespan** and **+0.05% mean energy** overhead.
- **Slide / Report ref:** Slides 8, 9, 10 / Report Sec. 1, 7.1.

### Q2. Why didn't you compare PS-RR against a simple hardware power cap (`nvidia-smi -pl 160`) or GPU DVFS?
- **Direct answer:** We intentionally froze hardware clocks and the 200 W TDP limit to **isolate the pure scheduling effect** without confounding software turn order with hardware frequency scaling.
- **Honest comparison:** A 160 W hardware power cap (`nvidia-smi -pl`) is a valuable complementary baseline, but it acts *reactively* by throttling SM clocks during every prefill chunk—slowing down prefill compute and increasing makespan/TTFT even when decode turns are available to interleave. PS-RR is **orthogonal** to DVFS/TDP caps: it shapes the workload stream in user space so the GPU rarely needs to hit the cap in the first place, and the two can be stacked together.
- **Honest acknowledgment:** Adding a head-to-head `RR + nvidia-smi -pl 160` experiment is our #1 recommended next hardware test.
- **Slide / Report ref:** Slide 2, 6 / Report Sec. 1, 8.

### Q3. Explain the `SwPowerCap` paradox: how can dwell $\ge 160$ W drop to 0.000 s while NVML `SwPowerCap` stays flat around 6.1–6.4 s?
- **Direct answer:** It is a **two-timescale hardware phenomenon** between NVIDIA GPU Boost's millisecond controller and NVML's 1-second board-power telemetry window.
- **Proof from raw 10 Hz V1 traces:** 100.0% of `SwPowerCap` samples (365/365 FIFO, 315/315 RR) occur within **0.67 s** of a prefill chunk, with **zero** events during pure decode.
- **Mechanism:**
  - *Timescale 1 (ms):* Every single 256-token Qwen3-4B prefill chunk (~46–48 ms of dense BF16 GEMM) pushes instantaneous SM power to the 200 W Boost ceiling on its own. Because all policies execute the exact same total prefill time (~7.1 s across 32 requests), cumulative millisecond `SwPowerCap` duration is work-conserved (~6.1–6.4 s).
  - *Timescale 2 (~1 s):* Board-averaged power, ramp rates, and die temperature integrate over ~1 s. When RR clusters 65 prefill chunks back-to-back (3.24 s), board power saturates at 200 W and die temp spikes to 73.8 $^\circ$C. When PS-RR spaces chunks with 505 ms decode turns, the 1 s thermal/board average stays flat below 158 W.
- **Slide / Report ref:** Slide 11 / Report Sec. 7.2.

### Q4. NVML refreshes only every 500.4 ms with ~1 s averaging. Doesn't that mean your peak power reduction could just be a sensor-averaging artifact?
- **Direct answer:** No—two independent physical measurements confirm real silicon-level power shaping, even while we remain transparent about what NVML cannot see.
- **Evidence:**
  1. **Die temperature (`peak_temp_c`):** Silicon temperature is a physical thermal RC integrator independent of NVML's power averaging filter, and it drops by **$-2.0\,^\circ$C** on `stress/vram_stress/C=16` ($p=0.003$) and **$-4.0\,^\circ$C** on `baseline/homogeneous/C=16`.
  2. **Board power vs. sub-millisecond transients:** We explicitly distinguish the two timescales: PS-RR genuinely flattens ~1 s board power and thermal spikes (what PSUs, VRMs, and heatsinks feel), while millisecond GPU Boost `SwPowerCap` inside a single 48 ms prefill chunk is *not* altered—and we state that honestly as a partial falsification of H3 rather than hiding it.
  3. **What we cannot observe:** Microsecond $di/dt$ inductive spikes on the 12V rail would require an external shunt/oscilloscope (e.g., PCAT/Powenetics).
- **Slide / Report ref:** Slides 5, 11, 14 / Report Sec. 4.2, 7.2, 9.

### Q5. On `stress/vram_stress/C=16`, why did Round Robin actually use ~0.8% *less* energy (34.08 kJ) and run slightly faster than both FIFO (34.36 kJ) and PS-RR (34.38 kJ)?
- **Direct answer:** **Cooling-fan hysteresis combined with GPU Boost's temperature-frequency table.**
- **Measured chain of causality:**
  1. RR's early 3.24 s prefill cluster pushes die temp to **73.8 $^\circ$C** (vs. 71.8 $^\circ$C PS-RR, 72.4 $^\circ$C FIFO), triggering a sharper fan ramp-up.
  2. Because GPU fans have downward hysteresis, RR's fan stays faster throughout the remaining 260 s decode plateau, holding RR's mean die temperature **1–2 $^\circ$C cooler** (61.2 $^\circ$C vs. 62.6–64.1 $^\circ$C).
  3. Cooler silicon has both slightly lower static leakage current and a **+6.7 MHz higher mean SM clock** (2825.5 vs. 2818.7 MHz), finishing the 275 s run ~2 s faster (~0.8% energy reduction).
- **Why this is a great Embedded Systems insight:** It shows closed-loop thermal-fan-clock coupling on real hardware—also corroborated independently by the V1-vs-V2 `baseline` cooldown shift (+8 $^\circ$C higher start temp in V2 increased baseline mean power by ~4.5 W via thermal leakage).
- **Slide / Report ref:** Slides 12, 13 / Report Sec. 7.2, 7.3.

### Q6. Why did PS-RR *increase* `power_p95_w` on `stress/vram_stress/C=16` by +14.0 W while slashing peak and p99 power by 42 W?
- **Direct answer:** **Energy conservation forces a peak-to-shoulder redistribution.**
- **Mechanism:** Under RR, all 3.24 s of prefill happen in two narrow ~3.5 s spikes (covering only ~2.5% of the 275 s run), so RR's 95th percentile falls inside the flat 125.9 W decode plateau while p99 (194.9 W) and peak (199.6 W) hit TDP. PS-RR stretches the same prefill energy across interleaved ~12–15 s shoulders at ~140–155 W, covering >5% of the run—moving p95 onto the 139.9 W shoulder while eliminating the 160–200 W tail entirely.
- **Slide / Report ref:** Slide 12 / Report Sec. 7.2.

---

## Section B: Advanced Operating Systems Questions (Prof. V. Zaccaria)

### Q7. How does PS-RR relate to classic OS schedulers (RR, CFS, EEVDF), and what formal guarantees does it preserve?
- **Direct answer:** PS-RR operates in **logical Round-Robin epochs** ($\mathcal{R} = \text{copy}(\mathcal{L})$) and only permutes turn order *within* a frozen round—never changing how many turns each request gets per round or the turn sizes themselves.
- **Formal invariants:**
  1. **Work conservation (100%):** Whenever any request is runnable, a GPU step runs immediately; zero idle sleeps or artificial delays.
  2. **Starvation freedom & bounded fairness:** Every request in $\mathcal{R}$ receives strictly 1 turn per logical round (identical turn count to RR). Across all 135 PS-RR runs, Jain throughput fairness stays $\ge 0.777$ (and **0.990** on `vram_stress/C=16`, passing the $\ge 0.95$ target).
  3. **Exact step-sequence conservation:** Every request executes the exact same 256-tok prefill chunks and 16-tok decode steps as RR—verified by **135/135** bit-for-bit greedy SHA-256 parity.
  4. **Scheduling overhead:** $O(C)$ per step ($<0.05$ ms for $C=16$) vs. 34–505 ms GPU step time ($<0.15\%$ CPU overhead).
- **Why CFS and EEVDF failed on peak power in V1:** Both use work-based virtual runtime ($v_i$) with smaller prefill weights or equal initial $v_i=0$ at batch admission, causing all newly admitted prompts to execute prefill chunks together before any request transitions to decode—recreating RR's 200 W prefill storm.
- **Slide / Report ref:** Slides 4, 6 / Report Sec. 3.3, 4.1, 5.

### Q8. Why did you need *all three* mechanisms in PS-RR (bounded bootstrap, decode promotion, scarcity-guarded pacing)? Wouldn't simple decode promotion be enough?
- **Direct answer:** Offline replay on V1 traces proved that simpler variants fail on two distinct structural hazards at $C=16$:
  1. **Why bounded bootstrap ($B=4$, not 1 decoder):** On `vram_stress/C=16`, all 16 requests start in prefill. With only 1 bootstrapped decoder (1-boot ablation), 1 decoder must cool 15 prefillers—creating **82 missed promotions** and a **782 ms** prefill burst (projected 184 W). Bootstrapping $n_D=3$ decoders at $C=16$ ($n_P \ge B(n_D+1)-1$) guarantees sufficient decode supply to cool every round (**0 missed promotions**, 251 ms burst).
  2. **Why scarcity-guarded pacing (Wave 2 hazard):** When Wave 2 arrives at $t \approx 140$ s, the few surviving decoders sit at the front of $\mathcal{R}$: $[D_1, D_2, D_3, P_1, \dots, P_{13}]$. Without pacing, RR consumes all 3 decoders consecutively while $\rho_P = 0$, leaving 13 uncoolable prefill chunks in a row (672 ms burst). Pacing holds back scarce decoders when $\rho_P < \tau$ and unserved prefillers exceed decoders, keeping Wave 2 just as flat as Wave 1.
- **Honest caveat:** V2 validated the combined frozen configuration on real hardware; individual per-mechanism ablations were quantified in offline replay (which matched hardware TTFT to $R^2=0.9981$), not separately re-run on the GPU.
- **Slide / Report ref:** Slides 6, 7, 12 / Report Sec. 5.2, 6.

### Q9. What is the real latency cost of PS-RR? You highlight $-78.4\%$ TTFT vs. FIFO, but vs. RR your TTFT p95 more than doubled (12.7 s $\to$ 28.1 s)!
- **Direct answer:** Yes—and that is the fundamental **peak-power vs. TTFT Pareto trade-off** (Slide 9), not a hidden defect.
- **Quantitative nuance (3 facts):**
  1. **Why TTFT increases vs. RR:** RR gives every admitted request its first token as fast as possible by front-loading all 16 prefills back-to-back—which is *precisely* what creates the 3.24 s / 200 W spike. Spacing those prefills with decode turns necessarily delays the last prompt's first token from 12.7 s to 28.1 s on `vram_stress/C=16`.
  2. **Pareto knee:** PS-RR still eliminates **78.4%** of FIFO's 130.4 s TTFT while cutting **73.8%** of RR's 57.3 W peak-power penalty over FIFO.
  3. **Hidden bonus on TPOT and end-to-end latency:** Once generation starts, PS-RR actually **improves mean TPOT on 26/27 configurations** (mean **$-4.98\%$**, surviving strict Holm-Bonferroni) and lowers end-to-end `latency_p95` on **12/27 configurations** (mean $-1.28\%$), because bootstrapped short requests finish sooner and reduce queue crowding.
- **Slide / Report ref:** Slides 9, 10 / Report Sec. 7.1.

### Q10. Why did PS-RR show slightly *higher* peak power (+2.0 to +2.9 W) on 2 of 27 configs (`stress/bursty/C=8` and `stress/mixed_s/l/C=4`)?
- **Direct answer:** That defines the exact **regime boundary** of PS-RR—and neither difference survives multiple-testing correction (BH-FDR $q < 0.05$: **0/27 higher, 16/27 lower**).
- **Physical reason:** On low-concurrency heterogeneous workloads, 1-chunk short prompts already finish prefill in Round 1 and naturally interleave decode turns under vanilla RR (our V1 natural experiment on `mixed_short_long/C=8` where RR was already 133.7 W, below FIFO's 134.6 W). When RR has no prefill clustering to fix, PS-RR's bootstrap slightly shifts short-prompt order, producing tiny +2–3 W fluctuations that still stay well below FIFO and ~40 W below the 160 W target.
- **Slide / Report ref:** Slides 4, 10 / Report Sec. 4.1, 7.1.

### Q11. Your engine processes one request step at a time with closed-loop admission—not continuous batching (vLLM / Sarathi-Serve) with Poisson arrivals. Does PS-RR still apply to production LLM serving?
- **Direct answer:** Our sequential step engine was chosen deliberately for **experimental causality**: it guarantees exact step-sequence and FLOP conservation across policies (zero batch-size padding or kernel-fusion confounds) so any power difference comes 100% from scheduling order.
- **How the core principle transfers to production engines:** In continuous-batching engines like Sarathi-Serve or vLLM with chunked prefill, each iteration mixes a configurable **prefill token budget** with active decode tokens. The exact same trailing prefill-density controller $\rho_P(t) \ge \tau$ maps directly to **adaptive per-iteration prefill-token throttling**: cap prefill tokens per batch whenever trailing prefill density approaches $\tau$, letting memory-bound decode iterations cool the 1 s power envelope without dropping GPU utilization to zero.
- **Honest scope limit:** Open-loop Poisson arrivals and batched prefill-decode co-execution remain explicit future work.
- **Slide / Report ref:** Slides 3, 14 / Report Sec. 3.2, 8, 9.

---

## Section C: Experimental Design & Statistical Rigor Questions

### Q12. You ran 27 paired $t$-tests across configurations with $n=5$ repetitions. What happens under multiple-testing correction, and why not rely solely on Wilcoxon?
- **Direct answer:**
  - **Wilcoxon mathematical floor at $n=5$:** A two-sided exact Wilcoxon signed-rank test on $n=5$ pairs has a minimum possible $p$-value of $2 / 2^5 = \mathbf{0.0625}$—it can *never* fall below 0.05 even when all 5 pairs move identically by $-42$ W! We still report `p_wilcoxon` alongside paired $t$-tests and 95% CIs for full transparency.
  - **Multiple-testing correction across 27 configs (audited on `paired_vs_rr.csv`):**
    - `peak_power_w`: Raw $p<0.05$ = 17 lower / 2 higher $\to$ **BH-FDR ($q<0.05$) = 16 lower / 0 higher** $\to$ **Holm-Bonferroni = 9 lower / 0 higher** (all `vram_stress`, `stress/homog./C=16`, `stress/weighted/C=16`, etc. survive).
    - `tpot_mean_s`: **26/27 lower** even under strict Holm-Bonferroni.
    - `total_energy_j` & `mean_power_w`: **0/27** significant under BH-FDR or Holm (reinforcing work conservation).
- **Pre-registration protection against $p$-hacking:** Our primary endpoint (`stress/vram_stress/C=16`, 7 criteria) and all PS-RR parameters ($W=500$ ms, $B=4$, $\tau=0.30/0.40$) were frozen from V1 offline replay *before* running a single V2 hardware experiment, and all 7/7 primary criteria passed on the first shot ($p = 3.4 \times 10^{-7}$ on peak power).
- **Slide / Report ref:** Slides 7, 9, 13 / Report Sec. 6, 7.1, 7.3.

### Q13. How does $\tau$ generalize to another GPU or model without manual tuning?
- **Direct answer:** $\tau$ is currently an **offline-calibrated heuristic** derived from a short profiling sweep (measuring decode steady power $P_D$, prefill peak power $P_P$, and the power-vs-density curve $\hat{P}(\rho_P)$ on the target GPU+model, then picking $\tau$ where the 95th percentile intersects the operator's soft power target $P_{\text{target}}$).
- **Analytical closed-form approximation:** Because board power scales roughly linearly with active prefill duty cycle ($\hat{P}(\rho_P) \approx P_D + \rho_P (P_P - P_D)$), an operator can estimate $\tau \approx (P_{\text{target}} - P_D)/(P_P - P_D)$ from just two 30-second microbenchmarks (pure prefill + pure decode)—zero full-campaign traces required. Validating this closed-form auto-calibration across a second GPU (e.g., L4 or A100) is a clean next step.
- **Slide / Report ref:** Slides 5, 14 / Report Sec. 4.2, 5.1, 9.
