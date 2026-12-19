# PS-RR Offline Empirical Calibration Report (V1 RTX 4070 Dataset)

- **Generated (UTC):** `2026-12-17T10:33:27+00:00`
- **Calibration SHA-256:** `8036890ae2123697`
- **V1 runs analyzed:** `540` (calibration: reps 0-3, exploratory holdout: rep 4)
- **Input V1 campaign IDs:** `20261215T001135Z_baseline_d63477, 20261216T050452Z_stress_4eed7f, 20261217T070142Z_stress_8df6f6`
- **Input V1 config hashes:** `0549e2b1eb6acd014e007f700cc8af295edf50049bb6c294864de0f30fc1f5b0, d8b4da13c53c375dd92a0d25b08768a8c8cbfc8058dfbb0a46901c7323e173bd`
- **NVML power repeat rate (10 Hz polling):** `80.1%`
- **Measured NVML sensor refresh period:** median `500.4 ms` (p90 `500.4 ms`, ~2.0 Hz)
- **Startup sensor step-response latency (>50 W after first step):** median `693 ms` (p90 `1193 ms`)
- **Median inter-step Python dispatch gap:** `0.40 ms`

> **Methodological note:** On the RTX 4070, 10 Hz NVML polling returns 80.1% identical consecutive readings because the hardware board-power reading refreshes every ~500.4 ms and averages over an internal ~1,000 ms window (first non-idle reading arrives ~693 ms after run start). Calibration therefore (1) extracts one observation per distinct sensor refresh to avoid 5x pseudoreplication, and (2) restricts active-inference calibration to updates after the ~1 s pre-run idle ramp (`power >= 80 W`, lookback window inside active inference). Holdout repetition 4 reuses the same seeded prompt workloads and serves as an exploratory stability check, not independent prompt generalization.

## Frozen Online Control Parameters Selected for V2

| Model Profile | Control W (ms) | Threshold tau | Bootstrap Burst Cap (chunks) | Symmetric Pacing | Sensor W / Lag (ms) | Sensor R^2 (all / rho>0) | Linear Fit (W) |
| :--- | ---: | ---: | ---: | :---: | :---: | :---: | :--- |
| `baseline` | 500 | 0.30 | 4 | `True` | 1000 / 100 | 0.285 / 0.286 | `111.9 + 43.3 * rho_P` |
| `stress` | 500 | 0.40 | 4 | `True` | 1000 / 200 | 0.773 / 0.844 | `120.9 + 67.8 * rho_P` |

### Selection Rationale

- **`baseline`** (prefill chunk median `34.0 ms`, 16-token decode median `398.1 ms`): V1 calibration p95 power crosses soft target (130 W) at density bin 20-30% (W_sensor=1000 ms, R^2=0.285). Control window W=500 ms matches one 16-token decode turn (398 ms) so one promoted decode flushes the window; threshold tau=0.30 triggers after ~4.4 consecutive prefill chunks (150 ms).
- **`stress`** (prefill chunk median `45.6 ms`, 16-token decode median `504.7 ms`): V1 calibration p95 power crosses soft target (160 W) at density bin 40-50% (W_sensor=1000 ms, R^2=0.773). Control window W=500 ms matches one 16-token decode turn (505 ms) so one promoted decode flushes the window; threshold tau=0.40 triggers after ~4.4 consecutive prefill chunks (200 ms).

## Empirical Binned Power vs. Prefill Density - `baseline` (W_sensor=1000 ms, Calibration reps 0-3)

| Density Bin | Distinct Obs | Runs | Mean (W) | Median (W) | p90 (W) | p95 (W) | Max (W) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0-10% | 38865 | 192 | 112.3 | 112.2 | 115.9 | 117.0 | 125.1 |
| 10-20% | 1157 | 164 | 118.5 | 119.2 | 123.2 | 124.2 | 130.9 |
| 20-30% | 166 | 72 | 123.1 | 124.5 | 129.3 | 130.6 | 135.4 |
| 30-40% | 52 | 34 | 122.1 | 128.2 | 133.8 | 134.3 | 138.4 |
| 40-50% | 54 | 48 | 126.2 | 126.5 | 140.4 | 141.1 | 143.7 |
| 50-60% | 21 | 17 | 132.8 | 138.1 | 144.5 | 144.6 | 145.1 |
| 60-70% | 0 | 0 | N/A | N/A | N/A | N/A | N/A |
| 70-80% | 0 | 0 | N/A | N/A | N/A | N/A | N/A |
| 80-90% | 0 | 0 | N/A | N/A | N/A | N/A | N/A |
| 90-100% | 0 | 0 | N/A | N/A | N/A | N/A | N/A |

### Threshold Trade-off - `baseline` (Calibration reps 0-3 vs. Exploratory Holdout rep 4)

| Split | tau | Trigger Frac | Mean P (< tau) | p95 P (< tau) | Mean P (>= tau) | p95 P (>= tau) | High-P Recall |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| calibration | 0.30 | 0.32% | 112.6 W | 117.8 W | 125.6 W | 143.4 W | 80.5% |
| calibration | 0.40 | 0.19% | 112.6 W | 117.8 W | 128.1 W | 144.0 W | 57.1% |
| calibration | 0.50 | 0.05% | 112.6 W | 117.9 W | 132.8 W | 144.6 W | 23.4% |
| calibration | 0.60 | 0.00% | 112.6 W | 117.9 W | nan W | nan W | 0.0% |
| calibration | 0.70 | 0.00% | 112.6 W | 117.9 W | nan W | nan W | 0.0% |
| holdout_rep4 | 0.30 | 0.29% | 112.5 W | 117.2 W | 127.3 W | 140.7 W | 83.3% |
| holdout_rep4 | 0.40 | 0.18% | 112.5 W | 117.2 W | 131.2 W | 141.6 W | 66.7% |
| holdout_rep4 | 0.50 | 0.04% | 112.5 W | 117.2 W | 130.1 W | 144.0 W | 16.7% |
| holdout_rep4 | 0.60 | 0.00% | 112.5 W | 117.3 W | nan W | nan W | 0.0% |
| holdout_rep4 | 0.70 | 0.00% | 112.5 W | 117.3 W | nan W | nan W | 0.0% |

## Empirical Binned Power vs. Prefill Density - `stress` (W_sensor=1000 ms, Calibration reps 0-3)

| Density Bin | Distinct Obs | Runs | Mean (W) | Median (W) | p90 (W) | p95 (W) | Max (W) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0-10% | 72978 | 240 | 121.5 | 121.2 | 124.8 | 125.6 | 139.6 |
| 10-20% | 2261 | 216 | 130.8 | 131.1 | 137.6 | 138.7 | 147.5 |
| 20-30% | 711 | 140 | 137.3 | 138.9 | 143.4 | 144.3 | 152.8 |
| 30-40% | 194 | 111 | 140.3 | 143.3 | 151.7 | 153.2 | 157.3 |
| 40-50% | 137 | 72 | 150.3 | 152.6 | 162.1 | 164.4 | 166.4 |
| 50-60% | 56 | 37 | 161.0 | 163.6 | 168.3 | 169.2 | 171.9 |
| 60-70% | 69 | 48 | 163.3 | 168.3 | 175.0 | 176.3 | 179.2 |
| 70-80% | 62 | 49 | 171.3 | 174.5 | 180.9 | 181.6 | 186.2 |
| 80-90% | 35 | 26 | 175.2 | 180.6 | 189.9 | 190.5 | 192.4 |
| 90-100% | 141 | 25 | 193.4 | 198.3 | 199.7 | 199.8 | 200.3 |

### Threshold Trade-off - `stress` (Calibration reps 0-3 vs. Exploratory Holdout rep 4)

| Split | tau | Trigger Frac | Mean P (< tau) | p95 P (< tau) | Mean P (>= tau) | p95 P (>= tau) | High-P Recall |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| calibration | 0.30 | 0.91% | 122.0 W | 127.2 W | 161.6 W | 199.5 W | 100.0% |
| calibration | 0.40 | 0.65% | 122.0 W | 127.5 W | 169.8 W | 199.6 W | 100.0% |
| calibration | 0.50 | 0.47% | 122.1 W | 127.6 W | 177.2 W | 199.6 W | 91.9% |
| calibration | 0.60 | 0.40% | 122.1 W | 127.7 W | 180.1 W | 199.7 W | 80.0% |
| calibration | 0.70 | 0.31% | 122.1 W | 127.8 W | 185.0 W | 199.7 W | 65.4% |
| holdout_rep4 | 0.30 | 0.91% | 122.7 W | 128.2 W | 161.1 W | 199.4 W | 100.0% |
| holdout_rep4 | 0.40 | 0.61% | 122.7 W | 128.4 W | 170.9 W | 199.6 W | 100.0% |
| holdout_rep4 | 0.50 | 0.46% | 122.8 W | 128.5 W | 177.0 W | 199.7 W | 91.6% |
| holdout_rep4 | 0.60 | 0.41% | 122.8 W | 128.6 W | 178.9 W | 199.7 W | 80.7% |
| holdout_rep4 | 0.70 | 0.31% | 122.8 W | 128.7 W | 183.8 W | 199.7 W | 66.3% |
