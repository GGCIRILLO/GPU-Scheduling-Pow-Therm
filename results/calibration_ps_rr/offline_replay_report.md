# PS-RR Offline Scheduling Replay Report (All 27 V1 Configurations)

> **Scope notice:** This offline replay executes the real `PowerShapingRoundRobinPolicy` and `RoundRobinPolicy` classes against historical V1 RTX 4070 per-step durations using a deterministic virtual clock. It verifies functional behavior, step-sequence conservation, starvation freedom, bootstrap counts, promotion behavior, and consecutive prefill bursts. Projected power values are empirical interpolations from the V1 power-vs-density curve and are **NOT** a substitute for real V2 GPU power/thermal experiments.

- **Configurations replayed:** `27` (all 12 `baseline` + 15 `stress` V1 cells × 3 variants = `81` traces)
- **Exact per-request step-sequence conservation vs RR:** `True` (`81/81`)
- **Starvation-free completion (all 32 reqs):** `True` (`81/81`)

## C=16 Headline Comparison (RR vs. 1-Boot One-Way PS-RR vs. Frozen V2 PS-RR)

| Model | Workload | Policy | V1 RR Peak (W) | Max Prefill Burst | Max rho_1000ms | Projected p95 P (W) | Boot | Prom | Pace | Missed | Approx TTFT p95 (s) | Approx Jain |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | `bursty` | `rr` | 130.2 | 17ch (555 ms) | 0.555 | 144.6 | 0 | 0 | 0 | 0 | 16.13 | 0.960 |
| `baseline` | `bursty` | `ps_rr_1boot` | 130.2 | 11ch (342 ms) | 0.518 | 143.5 | 1 | 2 | 0 | 6 | 18.69 | 0.961 |
| `baseline` | `bursty` | `ps_rr` | 130.2 | 5ch (168 ms) | 0.334 | 133.7 | 3 | 3 | 14 | 0 | 18.95 | 0.960 |
| `baseline` | `homogeneous` | `rr` | 142.9 | 18ch (630 ms) | 0.630 | 144.6 | 0 | 0 | 0 | 0 | 6.89 | 0.996 |
| `baseline` | `homogeneous` | `ps_rr_1boot` | 142.9 | 15ch (499 ms) | 0.589 | 144.6 | 1 | 3 | 0 | 17 | 7.65 | 0.996 |
| `baseline` | `homogeneous` | `ps_rr` | 142.9 | 5ch (181 ms) | 0.351 | 134.4 | 3 | 5 | 21 | 0 | 8.74 | 0.995 |
| `baseline` | `mixed_short_long` | `rr` | 124.9 | 17ch (538 ms) | 0.538 | 144.2 | 0 | 0 | 0 | 0 | 15.00 | 0.885 |
| `baseline` | `mixed_short_long` | `ps_rr_1boot` | 124.9 | 11ch (335 ms) | 0.502 | 142.9 | 1 | 3 | 0 | 10 | 15.85 | 0.869 |
| `baseline` | `mixed_short_long` | `ps_rr` | 124.9 | 5ch (167 ms) | 0.318 | 133.1 | 3 | 3 | 20 | 0 | 16.20 | 0.877 |
| `baseline` | `weighted` | `rr` | 144.4 | 18ch (642 ms) | 0.642 | 144.6 | 0 | 0 | 0 | 0 | 7.23 | 0.996 |
| `baseline` | `weighted` | `ps_rr_1boot` | 144.4 | 15ch (504 ms) | 0.573 | 144.6 | 1 | 4 | 0 | 17 | 8.00 | 0.996 |
| `baseline` | `weighted` | `ps_rr` | 144.4 | 5ch (172 ms) | 0.339 | 133.9 | 3 | 5 | 21 | 0 | 9.15 | 0.995 |
| `stress` | `bursty` | `rr` | 150.0 | 17ch (711 ms) | 0.711 | 179.6 | 0 | 0 | 0 | 0 | 20.68 | 0.960 |
| `stress` | `bursty` | `ps_rr_1boot` | 150.0 | 11ch (446 ms) | 0.469 | 165.3 | 1 | 2 | 0 | 6 | 23.96 | 0.961 |
| `stress` | `bursty` | `ps_rr` | 150.0 | 5ch (216 ms) | 0.423 | 161.4 | 3 | 3 | 14 | 0 | 24.30 | 0.960 |
| `stress` | `homogeneous` | `rr` | 167.1 | 18ch (820 ms) | 0.820 | 187.8 | 0 | 0 | 0 | 0 | 8.78 | 0.996 |
| `stress` | `homogeneous` | `ps_rr_1boot` | 167.1 | 15ch (658 ms) | 0.658 | 176.8 | 1 | 3 | 0 | 16 | 9.78 | 0.996 |
| `stress` | `homogeneous` | `ps_rr` | 167.1 | 5ch (242 ms) | 0.473 | 165.5 | 3 | 5 | 21 | 0 | 11.17 | 0.995 |
| `stress` | `mixed_short_long` | `rr` | 142.7 | 17ch (679 ms) | 0.679 | 177.9 | 0 | 0 | 0 | 0 | 18.43 | 0.894 |
| `stress` | `mixed_short_long` | `ps_rr_1boot` | 142.7 | 11ch (429 ms) | 0.482 | 165.9 | 1 | 3 | 0 | 9 | 19.47 | 0.878 |
| `stress` | `mixed_short_long` | `ps_rr` | 142.7 | 6ch (228 ms) | 0.429 | 162.1 | 3 | 2 | 20 | 0 | 19.92 | 0.885 |
| `stress` | `vram_stress` | `rr` | 199.6 | 65ch (3186 ms) | 1.000 | 199.8 | 0 | 0 | 0 | 0 | 12.41 | 0.999 |
| `stress` | `vram_stress` | `ps_rr_1boot` | 199.6 | 15ch (782 ms) | 0.782 | 184.5 | 4 | 5 | 0 | 82 | 14.43 | 0.996 |
| `stress` | `vram_stress` | `ps_rr` | 199.6 | 4ch (251 ms) | 0.482 | 165.9 | 12 | 13 | 61 | 0 | 27.35 | 0.989 |
| `stress` | `weighted` | `rr` | 170.5 | 18ch (814 ms) | 0.814 | 187.3 | 0 | 0 | 0 | 0 | 8.82 | 0.996 |
| `stress` | `weighted` | `ps_rr_1boot` | 170.5 | 15ch (656 ms) | 0.656 | 176.7 | 1 | 3 | 0 | 16 | 9.81 | 0.996 |
| `stress` | `weighted` | `ps_rr` | 170.5 | 5ch (238 ms) | 0.467 | 165.2 | 3 | 5 | 21 | 0 | 11.21 | 0.995 |
