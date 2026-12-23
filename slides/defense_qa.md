# Defense Q&A Preparation Sheet (ES & AOS)

**Project:** Request-Level GPU Scheduling for LLM Inference: Power, Thermal, and Latency Analysis and Power-Shaping Round Robin (PS-RR)  
**Author:** Luigi Cirillo (Politecnico di Milano)  
**Courses:** Embedded Systems (Prof. W. Fornaciari) & Advanced Operating Systems (Prof. V. Zaccaria)  
**Paired Deliverables:** `report/report.pdf` (10 pp. ES), `report/report_aos.pdf` (14 pp. AOS), and `slides/slides.pdf` (16 slides)

---

## 0. Rapid-Fire Cheat Sheet (Numbers to Know Cold)

| Fact | Exact Value | Slide / Report Ref |
| :--- | :--- | :--- |
| Total real RTX 4070 runs | **995** (540 V1 + 405 V2 + 50 Tier 2 on RTX 4070 `sm_89`, 200 W TDP) | Slide 1, 3 / Sec. 1, 3 |
| Output determinism | **100%** bit-for-bit greedy SHA-256 parity across V1, V2, and Tier 2 (`135/135` V1–V2 + `10/10` Tier 2) | Slide 1, 14 / Sec. 6.3, 7 |
| Primary peak power (`stress/vram_stress/C=16`) | V2: RR **199.6 W** $\to$ PS-RR **157.3 W** (**$-42.3$ W / $-21.2\%$**); Tier 2 Exp 2B: RR **199.7 W** $\to$ PS-RR **155.2 W** (**$-44.5$ W / $-22.3\%$**) | Slide 9, 15 / Table 3, Sec. 7 |
| Dwell $\ge 160$ W across all 135 V2 PS-RR runs | **0.000 s** (max single run **159.2 W**) vs. **86.18 s** RR (max **200.6 W**) | Slide 1, 10 / Sec. 6.1 |
| Joint 160 W + 30 s TTFT SLO compliance | All 405 V2 runs: PS-RR **100.0%** (33.18 tok/s) vs. RR **82.2%** / FIFO **48.9%**; `vram_stress`: **100.0%** vs. **0.0%** RR / **33.3%** FIFO | Slide 11 / Fig. 5, Sec. 6.1 |
| Campaign-wide overhead & TPOT (27 V2 configs) | Makespan **0.00%** mean; Energy **+0.05%** mean; **BH-FDR peak**: **16/27 lower, 0/27 higher**; **TPOT**: **$-4.98\%$** mean (26/27 Holm-sig.) | Slide 10 / Fig. 4, Sec. 6.1 |
| V-shaped $\tau$ sensitivity (offline replay) | Exact minimum at frozen **$\tau = 0.40$** (**251 ms**, 0 missed); $\tau=0.15 \to 466$ ms (52 missed); $\tau=0.90 \to 497$ ms | Slide 7 / Fig. 2, Sec. 5.3 |
| 2-Pole Foster Thermal RC model | Fast silicon time constant **$\tau_{\text{die}} = 0.64$ s**, **$R^2 = 0.732$, RMSE $= 0.90\,^\circ$C** (vs. lagging NVML power $R^2 = 0.320$); closed-form $\tau_{\text{analytic,p95}} = 0.43$ | Slide 13 / Fig. 6, Sec. 6.2 |
| `SwPowerCap` audit (`vram_stress/C=16`) | V2: FIFO **6.41 s**, PS-RR **6.11 s**, RR **6.21 s** ($p=0.88$); Tier 2B: RR **6.21 s** vs. PS-RR **6.21 s** ($p=0.999$); **100%** within **0.67 s** of prefill | Slide 12 / Sec. 6.2, 7 |
| Offline replay predictive fidelity (27 configs) | TTFT p95 **$R^2 = 0.9981$, MAE $= 0.25$ s**; exact `prefill_paces` on **25/27**; **0** missed promos | Slide 14 / Fig. 7, Sec. 6.3 |
| Tier 2 Exp 2B real-GPU ablation (20 runs) | RR **199.7 W** $\to$ `1-boot` **179.1 W** ($-20.6$ W, 7.39 s $\ge 160$ W) $\to$ `B=4 no pace` **171.4 W** (677.2 ms vs. 677.1 ms replay, 73.6 °C) $\to$ **Full 155.2 W** (0.00 s $\ge 160$ W, 71.6 °C, TTFT $-1.85$ s vs. no-pace) | Slide 15 / Fig. 8A, Sec. 7 |
| Tier 2 Exp 2C open-loop Poisson (30 runs) | 60/80/95% util on `stress/homogeneous`: flat **123–127 W** peaks, makespan **$-0.05$ to $-0.30\%$**, **TPOT $-3.4$ to $-7.1\%$** ($p=.035$ @ 60%, $p=.0057$ @ 80%), higher Jain fairness at all 3 rates | Slide 15 / Fig. 8B, Sec. 7 |

---

## Section A: Embedded Systems Questions (Prof. W. Fornaciari)

### Q1. If total GPU energy is conserved within $\pm 1.5\%$, why does cutting peak power by 42–44 W matter in real systems?
- **Direct answer:** Power delivery, rack provisioning, and silicon reliability are governed by **peak power, ramp rates, and thermal excursions**, not just integrated energy.
- **Concrete engineering stakes:**
  1. **Joint power-cap & latency SLO compliance:** Under a realistic 160 W power cap and 30 s TTFT SLO across all 405 V2 runs, PS-RR reaches **100.0% compliance** (33.18 tok/s compliant goodput), whereas RR drops to **82.2%** overall and **0.0%** on heavy `vram_stress`, and FIFO sits at **48.9%**.
  2. **Thermal cycling & ramp rate:** Cutting peak die temperature by 2–4 °C and max board ramp rate by 27.4% (216.6 $\to$ 157.2 W/s) reduces thermomechanical stress on solder joints and VRMs.
  3. **Zero throughput tax:** Unlike hardware power capping or artificial idle pauses, PS-RR achieves this with **0.00% mean makespan** and **+0.05% mean energy** overhead.
- **Slide / Report ref:** Slides 8, 9, 11 / ES Sec. 1, 6.1.

### Q2. Why didn't you run a head-to-head comparison against a hardware power cap (`nvidia-smi -pl 160`)?
- **Direct answer:** First, in Campaigns V1 and V2 we intentionally froze the 200 W TDP limit to **isolate pure user-space turn ordering** from hardware frequency scaling. Second, we *did* implement and mock-test a full hardware power-cap experiment (`scripts/run_tier2_liquid.py --exp 2a`, comparing RR and PS-RR at 200 W vs. 160 W with automatic NVML/`nvidia-smi` restore), but running `nvidia-smi -pl 160` requires Linux `CAP_SYS_ADMIN` / root privileges that are not granted to student accounts on the shared university server `liquid`.
- **Technical intuition:** A hardware 160 W power cap acts *reactively* by throttling SM clocks on every prefill chunk, slowing down prefill compute and stretching makespan/TTFT. PS-RR is **orthogonal**: it spaces prefill turns in user space so 1 s board power stays below 160 W without throttling clocks, and both mechanisms can be combined if root access is available.
- **Slide / Report ref:** Slides 2, 16 / ES Sec. 8, AOS Sec. 3.1–3.2.

### Q3. Explain the `SwPowerCap` paradox: how can dwell $\ge 160$ W drop to 0.000 s while NVML `SwPowerCap` stays flat around 6.1–6.4 s?
- **Direct answer:** It is a **two-timescale hardware split** between Ada Lovelace's millisecond GPU Boost controller and NVML's 1-second board-power telemetry window—confirmed independently in both Campaign V2 (6.11 vs. 6.21 s, $p=0.88$) and Tier 2 Exp 2B (6.21 vs. 6.21 s, $p=0.999$).
- **Proof from raw 10 Hz V1 traces:** 100.0% of `SwPowerCap` samples (365/365 FIFO, 315/315 RR) occur within **0.67 s** of a prefill chunk, with **zero** events during pure decode.
- **Mechanism:**
  - *Timescale 1 (ms):* Every single 256-token Qwen3-4B prefill chunk (~46–48 ms of dense BF16 GEMM) instantaneously touches the 200 W Boost ceiling on its own. Because total prefill time (~7.1 s) is conserved across all schedulers, cumulative millisecond `SwPowerCap` time stays conserved.
  - *Timescale 2 (~1 s):* Board-averaged power, ramp rates, and die temperature integrate over ~0.6–1.0 s. Clustering 65 prefill chunks (3.24 s under RR) saturates 200 W and spikes silicon to 73.8 °C; spacing them with 505 ms decode turns keeps board power flat below 158 W and cools the die by 2–4 °C.
- **Slide / Report ref:** Slides 12, 15 / ES Sec. 6.2, 7.

### Q4. NVML refreshes only every 500.4 ms with ~1 s averaging. How do we know your peak power reduction isn't just a sensor-averaging artifact?
- **Direct answer:** Our **two-pole Foster silicon thermal RC model** (Slide 13) provides direct physical proof independent of NVML's power filter:
  1. Driving the thermal RC model with true step-level phase power (196 W prefill, 122 W decode) predicts holdout RTX 4070 die temperature with **$R^2 = 0.732$, RMSE $= 0.90\,^\circ$C** and extracts a fast silicon die time constant of **$\tau_{\text{die}} = 0.64$ s** (plus a 40 s heatsink pole)—dramatically beating a 1-pole model driven by lagging NVML board power ($R^2 = 0.320$, RMSE $= 1.44\,^\circ$C).
  2. That proves the physical silicon thermal diode reacts *faster* than NVML's 1 s power filter—and directly explains why a 0.25 s PS-RR burst ($\sim 0.4\,\tau_{\text{die}}$) avoids the thermal saturation hit by a 3.24 s RR burst ($\sim 5.1\,\tau_{\text{die}}$, $>99\%$ saturation), cutting real die temperature by **$-2.0$ to $-4.0\,^\circ$C**.
  3. **Honest boundary:** Microsecond 12 V rail $di/dt$ transients still require an external hardware shunt/oscilloscope (e.g., Powenetics/PCAT), and millisecond `SwPowerCap` inside a single 48 ms chunk is unchanged.
- **Slide / Report ref:** Slides 5, 12, 13 / ES Sec. 4.2, 6.2.

### Q5. On `stress/vram_stress/C=16`, why did Round Robin use ~0.8% *less* energy (34.08 kJ) than FIFO (34.36 kJ) and PS-RR (34.38 kJ)?
- **Direct answer:** **Cooling-fan hysteresis coupled with GPU Boost's temperature-frequency table**—verified both in raw traces and by our thermal RC cross-check.
- **Measured chain of causality:**
  1. RR's early 73.8 °C spike ramps the RTX 4070 fan harder than FIFO (72.4 °C) or PS-RR (71.8 °C).
  2. Downward fan hysteresis keeps RR's fan faster through the 260 s decode plateau, holding RR **1–2 °C cooler** (61.2 vs. 62.6–64.1 °C). Applying the RR-fitted 1-pole thermal RC model to holdout FIFO rep 4 under-predicts FIFO's temperature by **$+1.72\,^\circ$C**, independently confirming weaker fan cooling on FIFO.
  3. Cooler silicon has lower leakage current and a **+6.7 MHz** higher SM clock (2825.5 vs. 2818.7 MHz), finishing ~2 s faster (~0.8% less energy). Static leakage is also confirmed by V1-vs-V2 `baseline`: starting +8 °C warmer in V2 (56 vs. 45 °C ceiling) raised mean power by +4.5 W (+4.0%).
- **Slide / Report ref:** Slides 13, 14 / ES Sec. 6.2, 6.3.

---

## Section B: Advanced Operating Systems Questions (Prof. V. Zaccaria)

### Q6. How does PS-RR relate to classic OS schedulers (RR, CFS, EEVDF), and what formal guarantees does it keep?
- **Direct answer:** PS-RR executes in **frozen logical Round-Robin rounds** ($\mathcal{R} = \text{copy}(\mathcal{L})$) and only reorders turns *within* a round—never changing per-round turn counts or turn sizes.
- **Formal invariants:**
  1. **100% work conservation:** Zero sleeps or idle pauses; whenever a request is runnable, a step launches immediately.
  2. **Starvation freedom & fairness:** Every request in $\mathcal{R}$ gets strictly 1 turn per logical round; Jain throughput fairness stays $\ge 0.777$ across all 135 V2 PS-RR runs (**0.990** on `vram_stress/C=16`) and beats RR on all three open-loop Poisson rates.
  3. **Exact step-sequence conservation:** Every request runs the exact same 256-tok prefill chunks and 16-tok decode turns as RR—verified by **100% bit-for-bit SHA-256 parity across all 995 runs**.
  4. **$O(C)$ overhead:** $<0.05$ ms per decision vs. 34–505 ms GPU step time.
- **Why CFS and EEVDF spiked in V1:** Both use virtual runtime $v_i$ initialized equally at batch admission (with discounted prefill weight 0.25), so all newly admitted prompts run prefill together before any enters decode.
- **Slide / Report ref:** Slides 4, 6 / ES Sec. 3.3, 5.

### Q7. Did you prove on *real GPU hardware* that all three mechanisms of PS-RR (bootstrap, decode promotion, wave pacing) are individually necessary?
- **Direct answer:** **Yes—both in offline replay (Slide 7) AND directly on real RTX 4070 silicon in Tier 2 Exp 2B (Slide 15, 20 runs, $n=5$)!**
- **Exact real-GPU causal ladder on `stress/vram_stress/C=16`:**
  1. **RR baseline:** **199.69 W** peak, 3,277 ms burst, 5.50 s $\ge 160$ W, 73.0 °C.
  2. **+ 1-decoder decode promotion (`ps_rr_1boot`):** **179.10 W** ($-20.59$ W, $p<10^{-6}$), 792 ms burst (replay predicted 782 ms), but 1 decoder cooling 15 prefillers still spends **7.39 s $\ge 160$ W** (even longer than RR!) and peaks at 73.2 °C.
  3. **+ Bounded bootstrap (`ps_rr_nopace`, $B=4$, no pacing):** **171.37 W** ($-7.73$ W vs. `1-boot`, $p<10^{-4}$), 2.06 s $\ge 160$ W, but leaves a **677.2 ms Wave-2 burst** (matching offline replay's 677.1 ms within 0.1 ms!), spikes peak temp to **73.6 °C**, and pushes TTFT p95 to **30.72 s**.
  4. **+ Scarcity-guarded wave pacing (`ps_rr_full` = Frozen V2):** **155.24 W** ($-16.13$ W vs. `nopace`, $p<10^{-4}$; **$-44.46$ W / $-22.26\%$ vs. RR**, $p<10^{-6}$), **255.1 ms** burst, **0.000 s $\ge 160$ W**, **71.6 °C** ($-2.0\,^\circ$C vs. `nopace`, $p=0.0032$), and **improves TTFT p95 by $-1.85$ s** (28.87 vs. 30.72 s, $p<10^{-6}$) plus **$-6.62\%$ faster TPOT** vs. RR!
- **Slide / Report ref:** Slides 7, 15 / ES Sec. 5.3, 7.

### Q8. What happens under realistic open-loop bursty Poisson arrivals instead of closed-loop saturated batches?
- **Direct answer:** We tested this directly on the RTX 4070 in **Tier 2 Exp 2C** (Slide 15, 30 runs, `stress/homogeneous` with `real_time_arrivals=True` at 60%, 80%, and 95% utilization, $\lambda = 0.141, 0.188, 0.224$ req/s, $n=5$):
  1. **Safe flat power:** Staggered arrivals prevent synchronized 16-request prefill storms, so both RR (123.1–126.9 W) and PS-RR (123.4–125.8 W) stay flat with zero excursions ($p > 0.14$).
  2. **Zero idle-gap penalty and faster token streaming:** PS-RR matches or slightly beats RR makespan ($-0.05\%$ to $-0.30\%$), matches energy within $\pm 0.2\%$, reduces **mean TPOT by $-3.96\%$ ($p=0.035$), $-7.07\%$ ($p=0.0057$), and $-3.42\%$**, increases Jain throughput fairness at all three rates ($+0.84\%$ to $+1.31\%$), and shifts TTFT p95 by only $+0.35$–$0.75$ s.
  3. **Takeaway:** PS-RR is completely benign during smooth open-loop traffic and engages automatically the instant a synchronized arrival burst hits.
- **Slide / Report ref:** Slide 15 / ES Sec. 7.

### Q9. What is the real latency cost of PS-RR? Your TTFT p95 more than doubled vs. RR on `vram_stress/C=16` (12.7 s $\to$ 28.1 s)!
- **Direct answer:** Yes—and that is the **fundamental peak-power vs. TTFT Pareto trade-off** (Slide 9).
- **Three concrete facts:**
  1. **Why TTFT rises vs. RR:** RR gives all 16 prompts their first token quickly by running all 65 prefill chunks back-to-back—which is *exactly* what creates the 3.24 s / 200 W spike. Spacing those prefills with decode turns necessarily delays the last prompt's first token to 28.1 s.
  2. **Pareto knee & SLO win:** PS-RR still eliminates **78.4%** of FIFO's 130.4 s TTFT while cutting **73.8%** of RR's peak-power penalty—making it the **only** policy that meets a 160 W + 30 s TTFT SLO (100% vs. 0% RR, 33% FIFO on `vram_stress`).
  3. **Faster streaming after token 1:** PS-RR **reduces mean TPOT on 26/27 closed-loop configs (mean $-4.98\%$, Holm-significant)** and by **3.4–7.1%** under open-loop Poisson arrivals, and lowers completion `latency_p95` on 12/27 configs because early-finished requests free concurrency slots sooner.
- **Slide / Report ref:** Slides 9, 10, 11, 15 / ES Sec. 6.1, 7.

### Q10. Your engine runs one step at a time (no continuous batching like vLLM / Sarathi-Serve). Does the idea transfer to production engines?
- **Direct answer:** Sequential step execution was chosen deliberately for **causal isolation**: it guarantees exact FLOP and step-sequence conservation across policies without batch-padding or kernel-fusion confounds.
- **Direct transfer to continuous batching:** In vLLM or Sarathi-Serve with chunked prefill, each iteration mixes a configurable **prefill token budget** with active decode tokens. Our exact trailing prefill-density rule ($\rho_P(t) \ge \tau$) translates directly to **adaptive per-iteration prefill-token throttling**: cap prefill tokens in a batch whenever trailing prefill density reaches $\tau$, letting memory-bound decode iterations cool the 1 s power envelope while keeping GPU utilization high.
- **Slide / Report ref:** Slides 3, 16 / ES Sec. 3.2, 8.

---

## Section C: Experimental Design, Parameter Selection & Statistical Rigor

### Q11. You ran 27 paired $t$-tests with $n=5$ reps. What survives multiple-testing correction, and why not use Wilcoxon alone?
- **Direct answer:**
  - **Wilcoxon floor at $n=5$:** Two-sided exact Wilcoxon signed-rank on $n=5$ pairs has a minimum possible $p$-value of $2 / 2^5 = \mathbf{0.0625}$—it can *never* reach $p < 0.05$ even when all 5 pairs drop identically by $-42$ W.
  - **Multiple-testing audit across 27 V2 configs (`paired_vs_rr.csv`):**
    - `peak_power_w`: Raw $p<0.05$ = 17 lower / 2 higher $\to$ **BH-FDR ($q<0.05$) = 16 lower / 0 higher** $\to$ **Holm-Bonferroni = 9 lower / 0 higher**. The two low-$C$ heterogeneous $+2$–$3$ W cells vanish under BH-FDR and stay below FIFO anyway.
    - `tpot_mean_s`: **26/27 lower** even under strict Holm-Bonferroni!
    - `total_energy_j` & `mean_power_w`: **0/27** significant under BH-FDR or Holm (confirming conservation).
  - **Pre-registration against $p$-hacking:** All PS-RR parameters ($W=500$ ms, $B=4$, $\tau=0.30/0.40$) and the 7 primary criteria were frozen from V1 offline replay *before* running V2 hardware, and passed 7/7 on the first try ($p < 10^{-4}$).
- **Slide / Report ref:** Slides 7, 9, 10 / ES Sec. 6.1.

### Q12. Why is $\tau = 0.40$ optimal, and how do you port $\tau$ to a new GPU without running 540 profiling runs?
- **Direct answer:**
  1. **V-shaped optimum (Slide 7):** Sweeping $\tau \in [0.15, 0.90]$ in offline replay proves $\tau$ has a non-monotonic V-shaped burst curve whose exact global minimum sits at our frozen **$\tau = 0.40$** (251 ms, 0 missed): lower $\tau$ burns scarce decode turns too early (466 ms, 52 missed at 0.15), while higher $\tau$ lets prefill bursts grow before triggering promotion (497 ms at 0.90).
  2. **Closed-form porting formula (Slide 13):** Because 1 s board power scales linearly with active prefill duty cycle ($\hat{P}(\rho_P) = P_D + \rho_P(P_P - P_D)$), an operator needs only two quick microbenchmarks (pure decode power $P_D$ and pure prefill power $P_P$) plus the p95 margin $\Delta_{95}$:
     $$\tau_{\text{analytic,p95}} = \frac{P_{\text{target}} - \Delta_{95} - P_D}{P_P - P_D} = \mathbf{0.43} \quad (\text{vs.\ frozen } \mathbf{0.40} \text{ on } \texttt{stress}).$$
- **Slide / Report ref:** Slides 7, 13 / ES Sec. 5.3, 6.2.
