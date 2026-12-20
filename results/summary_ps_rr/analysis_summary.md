# Experiment Analysis Summary

- **Configurations aggregated:** 81
- **Cross-policy parity cells verified:** 135 (all ok: `True`)

TTFT and latency start at admission. Arrival-based p95 values are available in the per-run CSV when arrivals were enforced or all requests arrived at zero.

## Energy cross-check and initial temperature

| Environment | Model | Runs | Start (°C) | Integrated (J) | NVML (J) | Mean symmetric gap (%) | Above 5% / valid |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| final | baseline | 180 | 52.93 | 12033.49 | 10906.72 | 9.82 | 180 / 180 |
| final | stress | 225 | 52.92 | 19702.70 | 17802.29 | 10.09 | 225 / 225 |

Energy means use runs with both readings and include all selected workloads.

## `baseline` | `bursty` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11356.2 ± 56.9 | 3.011 ± 0.015 | 118.2 ± 1.6 | 67.8 ± 1.6 | 0.20 ± 0.56 | 96.129 ± 1.704 | 11.997 ± 0.210 | 16.000 ± 0.282 | 0.760 ± 0.002 |
| Round Robin | 5 | 11451.4 ± 57.8 | 3.036 ± 0.015 | 116.2 ± 1.8 | 66.6 ± 2.4 | 0.10 ± 0.28 | 98.537 ± 1.927 | 4.041 ± 0.079 | 17.772 ± 0.344 | 0.966 ± 0.000 |
| PS-RR | 5 | 11445.2 ± 78.0 | 3.034 ± 0.021 | 116.8 ± 1.5 | 66.4 ± 1.4 | 0.10 ± 0.28 | 98.005 ± 1.901 | 4.472 ± 0.087 | 17.243 ± 0.337 | 0.958 ± 0.000 |

## `baseline` | `bursty` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11354.2 ± 73.7 | 3.010 ± 0.020 | 118.2 ± 1.3 | 68.6 ± 0.7 | 0.50 ± 0.62 | 96.079 ± 1.677 | 26.020 ± 0.474 | 29.632 ± 0.543 | 0.491 ± 0.000 |
| Round Robin | 5 | 11464.7 ± 79.2 | 3.039 ± 0.021 | 116.5 ± 1.5 | 66.6 ± 1.9 | 0.10 ± 0.28 | 98.429 ± 1.941 | 8.233 ± 0.163 | 36.502 ± 0.722 | 0.950 ± 0.000 |
| PS-RR | 5 | 11469.8 ± 86.8 | 3.041 ± 0.023 | 116.1 ± 1.3 | 66.8 ± 1.0 | 0.00 ± 0.00 | 98.833 ± 1.755 | 9.968 ± 0.177 | 35.322 ± 0.617 | 0.953 ± 0.000 |

## `baseline` | `bursty` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11345.6 ± 45.4 | 3.008 ± 0.012 | 118.3 ± 1.4 | 67.2 ± 2.7 | 0.30 ± 0.34 | 95.891 ± 1.508 | 54.005 ± 0.856 | 57.298 ± 0.905 | 0.332 ± 0.002 |
| Round Robin | 5 | 11459.0 ± 49.4 | 3.038 ± 0.013 | 116.5 ± 1.2 | 67.0 ± 2.0 | 0.00 ± 0.00 | 98.323 ± 1.254 | 15.683 ± 0.249 | 68.418 ± 1.040 | 0.961 ± 0.001 |
| PS-RR | 5 | 11468.4 ± 53.2 | 3.040 ± 0.014 | 116.1 ± 1.6 | 66.6 ± 0.7 | 0.00 ± 0.00 | 98.810 ± 1.790 | 18.635 ± 0.373 | 66.886 ± 1.191 | 0.960 ± 0.000 |

## `baseline` | `homogeneous` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12288.2 ± 104.6 | 3.000 ± 0.026 | 117.1 ± 1.7 | 67.0 ± 1.8 | 0.10 ± 0.28 | 104.950 ± 2.334 | 9.924 ± 0.218 | 13.148 ± 0.292 | 0.814 ± 0.000 |
| Round Robin | 5 | 12369.8 ± 120.5 | 3.020 ± 0.029 | 114.8 ± 1.5 | 66.6 ± 1.9 | 0.10 ± 0.28 | 107.746 ± 2.248 | 2.134 ± 0.043 | 14.239 ± 0.291 | 0.998 ± 0.000 |
| PS-RR | 5 | 12362.7 ± 209.0 | 3.018 ± 0.051 | 114.8 ± 1.3 | 65.6 ± 1.9 | 0.00 ± 0.00 | 107.644 ± 1.424 | 2.974 ± 0.035 | 14.268 ± 0.145 | 0.997 ± 0.000 |

## `baseline` | `homogeneous` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12337.2 ± 84.6 | 3.012 ± 0.021 | 116.8 ± 1.7 | 67.0 ± 0.9 | 0.00 ± 0.00 | 105.674 ± 2.088 | 23.191 ± 0.462 | 26.438 ± 0.527 | 0.539 ± 0.001 |
| Round Robin | 5 | 12442.7 ± 77.3 | 3.038 ± 0.019 | 114.5 ± 0.8 | 67.2 ± 2.7 | 0.50 ± 0.62 | 108.654 ± 1.312 | 4.383 ± 0.046 | 28.164 ± 0.319 | 0.997 ± 0.000 |
| PS-RR | 5 | 12437.8 ± 73.2 | 3.037 ± 0.018 | 115.0 ± 1.7 | 65.8 ± 3.0 | 0.10 ± 0.28 | 108.151 ± 2.140 | 6.568 ± 0.131 | 28.056 ± 0.561 | 0.995 ± 0.000 |

## `baseline` | `homogeneous` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12321.9 ± 66.6 | 3.008 ± 0.016 | 116.8 ± 1.6 | 66.8 ± 1.4 | 0.30 ± 0.56 | 105.499 ± 1.986 | 49.633 ± 0.915 | 52.882 ± 0.975 | 0.365 ± 0.002 |
| Round Robin | 5 | 12394.6 ± 118.0 | 3.026 ± 0.029 | 115.5 ± 1.7 | 69.8 ± 1.0 | 0.30 ± 0.34 | 107.383 ± 2.556 | 6.947 ± 0.164 | 55.638 ± 1.332 | 0.996 ± 0.000 |
| PS-RR | 5 | 12387.8 ± 91.5 | 3.024 ± 0.022 | 115.1 ± 1.6 | 65.8 ± 1.6 | 0.20 ± 0.34 | 107.592 ± 2.309 | 8.816 ± 0.219 | 54.749 ± 1.254 | 0.995 ± 0.000 |

## `baseline` | `mixed_short_long` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11926.3 ± 87.0 | 3.030 ± 0.022 | 117.0 ± 1.5 | 68.4 ± 1.9 | 0.40 ± 0.52 | 101.939 ± 2.041 | 14.194 ± 0.284 | 20.717 ± 0.412 | 0.536 ± 0.000 |
| Round Robin | 5 | 11991.9 ± 42.5 | 3.047 ± 0.011 | 116.1 ± 1.5 | 65.2 ± 1.6 | 0.20 ± 0.56 | 103.321 ± 1.466 | 3.265 ± 0.046 | 27.690 ± 0.391 | 0.913 ± 0.000 |
| PS-RR | 5 | 11975.0 ± 66.2 | 3.042 ± 0.017 | 116.0 ± 1.7 | 66.6 ± 2.1 | 0.00 ± 0.00 | 103.229 ± 2.089 | 3.699 ± 0.073 | 26.905 ± 0.538 | 0.909 ± 0.000 |

## `baseline` | `mixed_short_long` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11934.1 ± 38.7 | 3.032 ± 0.010 | 117.2 ± 1.6 | 67.6 ± 1.9 | 0.30 ± 0.34 | 101.815 ± 1.664 | 28.987 ± 0.478 | 29.792 ± 0.492 | 0.416 ± 0.000 |
| Round Robin | 5 | 12033.1 ± 33.3 | 3.057 ± 0.008 | 115.8 ± 1.4 | 67.0 ± 0.9 | 0.20 ± 0.34 | 103.899 ± 1.488 | 7.092 ± 0.096 | 55.183 ± 0.790 | 0.918 ± 0.000 |
| PS-RR | 5 | 12033.6 ± 29.1 | 3.057 ± 0.007 | 115.8 ± 1.5 | 66.0 ± 1.2 | 0.10 ± 0.28 | 103.882 ± 1.482 | 7.307 ± 0.109 | 53.838 ± 0.746 | 0.891 ± 0.000 |

## `baseline` | `mixed_short_long` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11897.5 ± 38.0 | 3.023 ± 0.010 | 117.7 ± 1.6 | 67.8 ± 2.8 | 0.10 ± 0.28 | 101.065 ± 1.633 | 52.649 ± 0.885 | 56.016 ± 0.913 | 0.294 ± 0.002 |
| Round Robin | 5 | 11996.8 ± 57.4 | 3.048 ± 0.015 | 116.4 ± 1.5 | 66.2 ± 2.7 | 0.20 ± 0.34 | 103.123 ± 1.675 | 14.607 ± 0.274 | 92.829 ± 1.569 | 0.887 ± 0.000 |
| PS-RR | 5 | 12022.6 ± 60.5 | 3.055 ± 0.015 | 115.6 ± 1.3 | 64.6 ± 3.4 | 0.00 ± 0.00 | 104.006 ± 1.603 | 15.893 ± 0.335 | 93.166 ± 1.462 | 0.878 ± 0.001 |

## `baseline` | `weighted` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12288.8 ± 83.4 | 3.000 ± 0.020 | 117.9 ± 1.1 | 67.2 ± 1.6 | 0.10 ± 0.28 | 104.286 ± 1.617 | 9.865 ± 0.151 | 13.068 ± 0.202 | 0.689 ± 0.000 |
| Round Robin | 5 | 12402.8 ± 79.8 | 3.028 ± 0.019 | 115.7 ± 1.3 | 66.8 ± 3.3 | 0.40 ± 0.52 | 107.188 ± 1.886 | 2.125 ± 0.038 | 14.161 ± 0.255 | 0.785 ± 0.000 |
| PS-RR | 5 | 12381.6 ± 66.6 | 3.023 ± 0.016 | 116.1 ± 1.3 | 66.8 ± 1.4 | 0.10 ± 0.28 | 106.639 ± 1.713 | 2.954 ± 0.047 | 14.134 ± 0.228 | 0.782 ± 0.000 |

## `baseline` | `weighted` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12287.6 ± 76.3 | 3.000 ± 0.019 | 117.4 ± 2.2 | 66.8 ± 1.0 | 0.40 ± 0.68 | 104.685 ± 2.587 | 22.975 ± 0.566 | 26.192 ± 0.646 | 0.481 ± 0.000 |
| Round Robin | 5 | 12416.6 ± 118.2 | 3.031 ± 0.029 | 115.3 ± 1.8 | 68.2 ± 2.0 | 0.30 ± 0.34 | 107.687 ± 2.673 | 4.349 ± 0.103 | 27.869 ± 0.706 | 0.783 ± 0.000 |
| PS-RR | 5 | 12384.4 ± 62.7 | 3.024 ± 0.015 | 115.7 ± 1.4 | 67.6 ± 1.7 | 0.20 ± 0.34 | 107.114 ± 1.822 | 6.513 ± 0.118 | 27.839 ± 0.482 | 0.778 ± 0.000 |

## `baseline` | `weighted` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12278.8 ± 78.8 | 2.998 ± 0.019 | 117.4 ± 2.2 | 67.2 ± 1.0 | 0.20 ± 0.56 | 104.649 ± 2.630 | 49.110 ± 1.253 | 52.355 ± 1.303 | 0.345 ± 0.000 |
| Round Robin | 5 | 12393.8 ± 66.9 | 3.026 ± 0.016 | 115.0 ± 1.8 | 69.2 ± 2.0 | 0.20 ± 0.56 | 107.780 ± 2.184 | 6.968 ± 0.137 | 55.871 ± 1.129 | 0.782 ± 0.000 |
| PS-RR | 5 | 12403.4 ± 112.1 | 3.028 ± 0.027 | 115.0 ± 2.1 | 66.6 ± 3.2 | 0.00 ± 0.00 | 107.872 ± 2.931 | 8.828 ± 0.233 | 54.873 ± 1.494 | 0.783 ± 0.000 |

## `stress` | `bursty` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15177.1 ± 90.7 | 4.024 ± 0.024 | 119.2 ± 1.7 | 69.6 ± 1.1 | 1.70 ± 1.13 | 127.394 ± 2.633 | 15.865 ± 0.338 | 21.207 ± 0.444 | 0.757 ± 0.001 |
| Round Robin | 5 | 15211.1 ± 58.4 | 4.033 ± 0.015 | 118.4 ± 1.2 | 68.2 ± 0.6 | 1.10 ± 1.20 | 128.515 ± 1.669 | 5.269 ± 0.068 | 23.167 ± 0.308 | 0.966 ± 0.000 |
| PS-RR | 5 | 15225.0 ± 98.6 | 4.036 ± 0.026 | 118.2 ± 1.8 | 68.4 ± 1.1 | 0.90 ± 0.52 | 128.795 ± 2.761 | 5.875 ± 0.121 | 22.666 ± 0.486 | 0.958 ± 0.000 |

## `stress` | `bursty` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15134.2 ± 101.9 | 4.012 ± 0.027 | 119.6 ± 1.1 | 70.0 ± 0.9 | 1.20 ± 0.56 | 126.602 ± 1.869 | 34.264 ± 0.511 | 39.021 ± 0.584 | 0.490 ± 0.001 |
| Round Robin | 5 | 15250.4 ± 89.4 | 4.043 ± 0.024 | 117.9 ± 1.1 | 68.4 ± 1.1 | 1.50 ± 1.16 | 129.375 ± 1.727 | 10.785 ± 0.149 | 48.000 ± 0.631 | 0.950 ± 0.000 |
| PS-RR | 5 | 15229.9 ± 71.0 | 4.038 ± 0.019 | 118.1 ± 1.1 | 68.4 ± 1.1 | 1.40 ± 0.52 | 128.943 ± 1.759 | 12.949 ± 0.179 | 46.168 ± 0.612 | 0.952 ± 0.000 |

## `stress` | `bursty` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15140.9 ± 87.9 | 4.014 ± 0.023 | 119.5 ± 1.1 | 69.0 ± 2.3 | 1.00 ± 0.62 | 126.715 ± 1.773 | 71.334 ± 0.998 | 75.698 ± 1.059 | 0.330 ± 0.000 |
| Round Robin | 5 | 15289.0 ± 101.5 | 4.053 ± 0.027 | 117.5 ± 1.6 | 68.0 ± 0.9 | 1.90 ± 0.92 | 130.177 ± 2.633 | 20.850 ± 0.433 | 90.944 ± 1.735 | 0.960 ± 0.000 |
| PS-RR | 5 | 15267.4 ± 71.6 | 4.048 ± 0.019 | 117.7 ± 1.2 | 68.0 ± 1.5 | 1.10 ± 1.20 | 129.726 ± 1.849 | 24.458 ± 0.332 | 88.031 ± 1.222 | 0.959 ± 0.000 |

## `stress` | `homogeneous` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16443.2 ± 22.1 | 4.014 ± 0.005 | 118.0 ± 2.5 | 68.2 ± 1.0 | 1.40 ± 0.81 | 139.446 ± 3.013 | 13.192 ± 0.286 | 17.477 ± 0.380 | 0.814 ± 0.000 |
| Round Robin | 5 | 16500.0 ± 52.0 | 4.028 ± 0.013 | 116.9 ± 2.0 | 68.6 ± 2.1 | 1.20 ± 0.71 | 141.170 ± 2.448 | 2.793 ± 0.049 | 18.683 ± 0.343 | 0.998 ± 0.000 |
| PS-RR | 5 | 16488.6 ± 123.6 | 4.026 ± 0.030 | 116.8 ± 2.3 | 68.0 ± 1.5 | 1.00 ± 0.62 | 141.156 ± 2.520 | 3.907 ± 0.069 | 18.700 ± 0.340 | 0.997 ± 0.000 |

## `stress` | `homogeneous` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16406.3 ± 81.7 | 4.005 ± 0.020 | 118.9 ± 2.2 | 68.8 ± 1.0 | 1.20 ± 0.56 | 137.990 ± 2.894 | 30.290 ± 0.630 | 34.530 ± 0.719 | 0.539 ± 0.001 |
| Round Robin | 5 | 16478.0 ± 52.6 | 4.023 ± 0.013 | 117.5 ± 2.0 | 70.2 ± 1.0 | 1.10 ± 0.68 | 140.301 ± 2.430 | 5.659 ± 0.094 | 36.345 ± 0.673 | 0.997 ± 0.000 |
| PS-RR | 5 | 16551.2 ± 50.9 | 4.041 ± 0.012 | 117.1 ± 2.0 | 69.2 ± 1.0 | 1.10 ± 0.52 | 141.378 ± 2.838 | 8.588 ± 0.170 | 36.683 ± 0.728 | 0.995 ± 0.000 |

## `stress` | `homogeneous` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16389.5 ± 73.0 | 4.001 ± 0.018 | 118.7 ± 1.9 | 67.6 ± 1.4 | 1.50 ± 0.76 | 138.039 ± 2.687 | 64.800 ± 1.265 | 69.060 ± 1.346 | 0.365 ± 0.000 |
| Round Robin | 5 | 16526.2 ± 77.9 | 4.035 ± 0.019 | 116.9 ± 1.9 | 70.2 ± 1.4 | 1.10 ± 0.52 | 141.428 ± 3.040 | 9.149 ± 0.177 | 73.292 ± 1.591 | 0.996 ± 0.000 |
| PS-RR | 5 | 16537.5 ± 55.1 | 4.037 ± 0.013 | 116.7 ± 1.6 | 67.8 ± 2.2 | 1.20 ± 0.34 | 141.752 ± 2.442 | 11.589 ± 0.193 | 72.235 ± 1.304 | 0.995 ± 0.000 |

## `stress` | `mixed_short_long` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15974.5 ± 74.3 | 4.059 ± 0.019 | 120.2 ± 1.6 | 69.4 ± 1.7 | 1.40 ± 0.52 | 132.892 ± 2.398 | 18.492 ± 0.334 | 27.003 ± 0.496 | 0.535 ± 0.000 |
| Round Robin | 5 | 16011.0 ± 72.5 | 4.068 ± 0.018 | 119.5 ± 1.7 | 68.2 ± 1.6 | 1.10 ± 1.02 | 134.032 ± 2.355 | 4.243 ± 0.079 | 35.862 ± 0.622 | 0.914 ± 0.000 |
| PS-RR | 5 | 16007.8 ± 43.0 | 4.067 ± 0.011 | 119.4 ± 1.6 | 69.0 ± 0.9 | 2.00 ± 0.76 | 134.082 ± 2.238 | 4.783 ± 0.076 | 34.775 ± 0.562 | 0.911 ± 0.000 |

## `stress` | `mixed_short_long` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15957.1 ± 93.0 | 4.054 ± 0.024 | 120.3 ± 1.5 | 69.8 ± 0.6 | 1.20 ± 0.94 | 132.719 ± 2.443 | 37.770 ± 0.704 | 38.817 ± 0.717 | 0.416 ± 0.000 |
| Round Robin | 5 | 16022.3 ± 75.2 | 4.071 ± 0.019 | 119.2 ± 1.5 | 68.2 ± 0.6 | 1.00 ± 0.76 | 134.398 ± 2.320 | 9.214 ± 0.156 | 71.258 ± 1.246 | 0.921 ± 0.001 |
| PS-RR | 5 | 16031.5 ± 82.2 | 4.073 ± 0.021 | 119.3 ± 1.7 | 68.2 ± 1.4 | 1.20 ± 0.94 | 134.349 ± 2.565 | 9.464 ± 0.220 | 69.430 ± 1.372 | 0.896 ± 0.001 |

## `stress` | `mixed_short_long` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15988.4 ± 71.6 | 4.062 ± 0.018 | 120.2 ± 1.7 | 69.4 ± 1.1 | 1.80 ± 0.94 | 133.080 ± 2.481 | 69.325 ± 1.287 | 73.724 ± 1.375 | 0.293 ± 0.000 |
| Round Robin | 5 | 16068.0 ± 104.9 | 4.082 ± 0.027 | 119.1 ± 2.0 | 68.0 ± 1.2 | 1.70 ± 0.94 | 134.970 ± 3.171 | 19.241 ± 0.412 | 121.421 ± 2.865 | 0.893 ± 0.002 |
| PS-RR | 5 | 16059.2 ± 66.8 | 4.080 ± 0.017 | 119.2 ± 1.7 | 68.4 ± 1.4 | 1.30 ± 0.56 | 134.704 ± 2.491 | 20.784 ± 0.391 | 120.727 ± 2.206 | 0.884 ± 0.001 |

## `stress` | `vram_stress` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 34367.1 ± 159.2 | 4.195 ± 0.019 | 124.0 ± 1.1 | 72.0 ± 0.0 | 6.01 ± 0.44 | 277.124 ± 3.004 | 26.322 ± 0.287 | 34.763 ± 0.382 | 0.814 ± 0.001 |
| Round Robin | 5 | 34269.2 ± 214.6 | 4.183 ± 0.026 | 123.7 ± 1.0 | 72.8 ± 0.6 | 6.41 ± 1.02 | 277.072 ± 3.361 | 4.444 ± 0.048 | 35.163 ± 0.424 | 1.000 ± 0.000 |
| PS-RR | 5 | 34381.2 ± 207.6 | 4.197 ± 0.025 | 124.3 ± 0.9 | 71.6 ± 0.7 | 6.31 ± 2.31 | 276.583 ± 3.475 | 8.829 ± 0.108 | 35.368 ± 0.468 | 0.998 ± 0.000 |

## `stress` | `vram_stress` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 34367.7 ± 89.8 | 4.195 ± 0.011 | 124.4 ± 0.8 | 72.2 ± 0.6 | 5.91 ± 0.92 | 276.324 ± 2.226 | 60.889 ± 0.550 | 69.299 ± 0.619 | 0.539 ± 0.001 |
| Round Robin | 5 | 34319.2 ± 81.2 | 4.189 ± 0.010 | 123.2 ± 0.8 | 73.0 ± 0.0 | 6.31 ± 0.71 | 278.504 ± 2.116 | 7.522 ± 0.044 | 71.641 ± 0.501 | 0.999 ± 0.000 |
| PS-RR | 5 | 34377.1 ± 58.8 | 4.196 ± 0.007 | 123.8 ± 0.8 | 72.0 ± 0.9 | 5.91 ± 1.20 | 277.672 ± 1.846 | 18.740 ± 0.124 | 70.745 ± 0.462 | 0.994 ± 0.000 |

## `stress` | `vram_stress` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 34364.6 ± 125.1 | 4.195 ± 0.015 | 124.0 ± 0.6 | 72.4 ± 0.7 | 6.41 ± 0.68 | 277.181 ± 2.367 | 130.436 ± 1.220 | 138.890 ± 1.304 | 0.366 ± 0.001 |
| Round Robin | 5 | 34078.1 ± 97.6 | 4.160 ± 0.012 | 123.8 ± 0.8 | 73.8 ± 0.6 | 6.21 ± 0.34 | 275.199 ± 2.437 | 12.711 ± 0.102 | 138.840 ± 1.150 | 0.999 ± 0.000 |
| PS-RR | 5 | 34376.2 ± 156.6 | 4.196 ± 0.019 | 123.9 ± 0.6 | 71.8 ± 1.0 | 6.11 ± 1.61 | 277.321 ± 2.319 | 28.143 ± 0.305 | 139.719 ± 0.990 | 0.990 ± 0.001 |

## `stress` | `weighted` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16420.1 ± 107.1 | 4.009 ± 0.026 | 119.1 ± 1.9 | 68.0 ± 1.8 | 1.30 ± 0.56 | 137.854 ± 3.052 | 13.040 ± 0.289 | 17.276 ± 0.385 | 0.689 ± 0.000 |
| Round Robin | 5 | 16502.9 ± 95.6 | 4.029 ± 0.023 | 117.9 ± 1.9 | 69.0 ± 0.9 | 0.80 ± 0.71 | 139.967 ± 3.044 | 2.770 ± 0.057 | 18.523 ± 0.399 | 0.785 ± 0.000 |
| PS-RR | 5 | 16505.6 ± 99.9 | 4.030 ± 0.024 | 117.9 ± 1.9 | 68.8 ± 1.4 | 1.70 ± 0.94 | 140.019 ± 3.055 | 3.873 ± 0.087 | 18.550 ± 0.417 | 0.783 ± 0.000 |

## `stress` | `weighted` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16431.6 ± 105.1 | 4.012 ± 0.026 | 118.6 ± 2.1 | 67.4 ± 1.9 | 1.30 ± 1.04 | 138.562 ± 3.281 | 30.414 ± 0.717 | 34.673 ± 0.820 | 0.482 ± 0.000 |
| Round Robin | 5 | 16505.2 ± 101.9 | 4.030 ± 0.025 | 117.5 ± 1.9 | 69.8 ± 0.6 | 1.40 ± 0.52 | 140.535 ± 3.108 | 5.667 ± 0.125 | 36.388 ± 0.816 | 0.783 ± 0.000 |
| PS-RR | 5 | 16529.6 ± 100.0 | 4.036 ± 0.024 | 117.4 ± 1.9 | 68.8 ± 0.6 | 0.50 ± 0.00 | 140.857 ± 3.088 | 8.562 ± 0.195 | 36.555 ± 0.795 | 0.777 ± 0.000 |

## `stress` | `weighted` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16371.9 ± 101.7 | 3.997 ± 0.025 | 119.0 ± 1.1 | 67.4 ± 1.4 | 1.30 ± 0.94 | 137.628 ± 2.033 | 64.607 ± 0.955 | 68.835 ± 1.018 | 0.346 ± 0.002 |
| Round Robin | 5 | 16548.1 ± 104.1 | 4.040 ± 0.025 | 116.4 ± 2.1 | 70.6 ± 1.1 | 1.30 ± 0.34 | 142.176 ± 3.376 | 9.198 ± 0.216 | 73.673 ± 1.758 | 0.782 ± 0.000 |
| PS-RR | 5 | 16540.8 ± 86.6 | 4.038 ± 0.021 | 117.0 ± 1.1 | 70.2 ± 1.0 | 1.20 ± 0.56 | 141.324 ± 2.018 | 11.553 ± 0.182 | 72.031 ± 1.034 | 0.783 ± 0.000 |

## Paired Comparisons vs. FIFO (Key Metrics)

| Model | Workload | C | Policy | Metric | % vs FIFO | Paired t p-val | Wilcoxon p-val |
| :--- | :--- | -: | :--- | :--- | -: | -: | -: |
| baseline | bursty | 4 | PS-RR | `total_energy_j` | +0.78% | 0.0013 | 0.0625 |
| baseline | bursty | 4 | PS-RR | `makespan_s` | +1.95% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | PS-RR | `ttft_p95_s` | -62.73% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | PS-RR | `latency_p95_s` | +7.77% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | PS-RR | `jain_throughput` | +26.03% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | PS-RR | `total_energy_j` | +1.02% | 0.0100 | 0.0625 |
| baseline | bursty | 8 | PS-RR | `makespan_s` | +2.87% | 0.0051 | 0.0625 |
| baseline | bursty | 8 | PS-RR | `ttft_p95_s` | -61.69% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | PS-RR | `latency_p95_s` | +19.20% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | PS-RR | `jain_throughput` | +94.03% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | PS-RR | `total_energy_j` | +1.08% | 0.0055 | 0.0625 |
| baseline | bursty | 16 | PS-RR | `makespan_s` | +3.04% | 0.0135 | 0.0625 |
| baseline | bursty | 16 | PS-RR | `ttft_p95_s` | -65.49% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | PS-RR | `latency_p95_s` | +16.73% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | PS-RR | `jain_throughput` | +189.49% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | PS-RR | `total_energy_j` | +0.61% | 0.3614 | 0.4375 |
| baseline | homogeneous | 4 | PS-RR | `makespan_s` | +2.57% | 0.0208 | 0.0625 |
| baseline | homogeneous | 4 | PS-RR | `ttft_p95_s` | -70.03% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | PS-RR | `latency_p95_s` | +8.51% | 0.0012 | 0.0625 |
| baseline | homogeneous | 4 | PS-RR | `jain_throughput` | +22.45% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | PS-RR | `total_energy_j` | +0.82% | 0.0019 | 0.0625 |
| baseline | homogeneous | 8 | PS-RR | `makespan_s` | +2.34% | 0.0001 | 0.0625 |
| baseline | homogeneous | 8 | PS-RR | `ttft_p95_s` | -71.68% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | PS-RR | `latency_p95_s` | +6.12% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | PS-RR | `jain_throughput` | +84.73% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `total_energy_j` | +0.54% | 0.0745 | 0.1250 |
| baseline | homogeneous | 16 | PS-RR | `makespan_s` | +1.98% | 0.0170 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `ttft_p95_s` | -82.24% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `latency_p95_s` | +3.53% | 0.0053 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `jain_throughput` | +173.00% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `total_energy_j` | +0.41% | 0.0121 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `makespan_s` | +1.26% | 0.0047 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `ttft_p95_s` | -73.94% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `latency_p95_s` | +29.87% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `jain_throughput` | +69.68% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | PS-RR | `total_energy_j` | +0.83% | 0.0004 | 0.0625 |
| baseline | mixed_short_long | 8 | PS-RR | `makespan_s` | +2.03% | 0.0005 | 0.0625 |
| baseline | mixed_short_long | 8 | PS-RR | `ttft_p95_s` | -74.79% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | PS-RR | `latency_p95_s` | +80.71% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | PS-RR | `jain_throughput` | +114.23% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | PS-RR | `total_energy_j` | +1.05% | 0.0084 | 0.0625 |
| baseline | mixed_short_long | 16 | PS-RR | `makespan_s` | +2.91% | 0.0064 | 0.0625 |
| baseline | mixed_short_long | 16 | PS-RR | `ttft_p95_s` | -69.81% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | PS-RR | `latency_p95_s` | +66.32% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | PS-RR | `jain_throughput` | +198.12% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | PS-RR | `total_energy_j` | +0.75% | 0.0013 | 0.0625 |
| baseline | weighted | 4 | PS-RR | `makespan_s` | +2.26% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | PS-RR | `ttft_p95_s` | -70.06% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | PS-RR | `latency_p95_s` | +8.16% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | PS-RR | `jain_throughput` | +13.55% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | PS-RR | `total_energy_j` | +0.79% | 0.0124 | 0.0625 |
| baseline | weighted | 8 | PS-RR | `makespan_s` | +2.32% | 0.0544 | 0.1250 |
| baseline | weighted | 8 | PS-RR | `ttft_p95_s` | -71.65% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | PS-RR | `latency_p95_s` | +6.29% | 0.0009 | 0.0625 |
| baseline | weighted | 8 | PS-RR | `jain_throughput` | +61.51% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `total_energy_j` | +1.02% | 0.0033 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `makespan_s` | +3.08% | 0.0001 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `ttft_p95_s` | -82.02% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `latency_p95_s` | +4.81% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `jain_throughput` | +127.19% | 0.0000 | 0.0625 |
| stress | bursty | 4 | PS-RR | `total_energy_j` | +0.32% | 0.0343 | 0.1250 |
| stress | bursty | 4 | PS-RR | `makespan_s` | +1.10% | 0.0009 | 0.0625 |
| stress | bursty | 4 | PS-RR | `ttft_p95_s` | -62.97% | 0.0000 | 0.0625 |
| stress | bursty | 4 | PS-RR | `latency_p95_s` | +6.88% | 0.0000 | 0.0625 |
| stress | bursty | 4 | PS-RR | `jain_throughput` | +26.46% | 0.0000 | 0.0625 |
| stress | bursty | 8 | PS-RR | `total_energy_j` | +0.63% | 0.0015 | 0.0625 |
| stress | bursty | 8 | PS-RR | `makespan_s` | +1.85% | 0.0000 | 0.0625 |
| stress | bursty | 8 | PS-RR | `ttft_p95_s` | -62.21% | 0.0000 | 0.0625 |
| stress | bursty | 8 | PS-RR | `latency_p95_s` | +18.32% | 0.0000 | 0.0625 |
| stress | bursty | 8 | PS-RR | `jain_throughput` | +94.39% | 0.0000 | 0.0625 |
| stress | bursty | 16 | PS-RR | `total_energy_j` | +0.84% | 0.0001 | 0.0625 |
| stress | bursty | 16 | PS-RR | `makespan_s` | +2.38% | 0.0000 | 0.0625 |
| stress | bursty | 16 | PS-RR | `ttft_p95_s` | -65.71% | 0.0000 | 0.0625 |
| stress | bursty | 16 | PS-RR | `latency_p95_s` | +16.29% | 0.0000 | 0.0625 |
| stress | bursty | 16 | PS-RR | `jain_throughput` | +190.57% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | PS-RR | `total_energy_j` | +0.28% | 0.3983 | 0.6250 |
| stress | homogeneous | 4 | PS-RR | `makespan_s` | +1.23% | 0.0181 | 0.1250 |
| stress | homogeneous | 4 | PS-RR | `ttft_p95_s` | -70.38% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | PS-RR | `latency_p95_s` | +7.00% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | PS-RR | `jain_throughput` | +22.46% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `total_energy_j` | +0.88% | 0.0148 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `makespan_s` | +2.46% | 0.0139 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `ttft_p95_s` | -71.65% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `latency_p95_s` | +6.23% | 0.0005 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `jain_throughput` | +84.53% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | PS-RR | `total_energy_j` | +0.90% | 0.0082 | 0.0625 |
| stress | homogeneous | 16 | PS-RR | `makespan_s` | +2.69% | 0.0065 | 0.0625 |
| stress | homogeneous | 16 | PS-RR | `ttft_p95_s` | -82.12% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | PS-RR | `latency_p95_s` | +4.60% | 0.0007 | 0.0625 |
| stress | homogeneous | 16 | PS-RR | `jain_throughput` | +172.42% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `total_energy_j` | +0.21% | 0.0696 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `makespan_s` | +0.90% | 0.0015 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `ttft_p95_s` | -74.13% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `latency_p95_s` | +28.78% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `jain_throughput` | +70.11% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | PS-RR | `total_energy_j` | +0.47% | 0.0001 | 0.0625 |
| stress | mixed_short_long | 8 | PS-RR | `makespan_s` | +1.23% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | PS-RR | `ttft_p95_s` | -74.94% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | PS-RR | `latency_p95_s` | +78.86% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | PS-RR | `jain_throughput` | +115.50% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `total_energy_j` | +0.44% | 0.0028 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `makespan_s` | +1.22% | 0.0030 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `ttft_p95_s` | -70.02% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `latency_p95_s` | +63.75% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `jain_throughput` | +201.31% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | PS-RR | `total_energy_j` | +0.04% | 0.7561 | 0.8125 |
| stress | vram_stress | 4 | PS-RR | `makespan_s` | -0.20% | 0.5065 | 0.4375 |
| stress | vram_stress | 4 | PS-RR | `ttft_p95_s` | -66.46% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | PS-RR | `latency_p95_s` | +1.74% | 0.0045 | 0.0625 |
| stress | vram_stress | 4 | PS-RR | `jain_throughput` | +22.61% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `total_energy_j` | +0.03% | 0.6886 | 0.6250 |
| stress | vram_stress | 8 | PS-RR | `makespan_s` | +0.49% | 0.0679 | 0.1250 |
| stress | vram_stress | 8 | PS-RR | `ttft_p95_s` | -69.22% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `latency_p95_s` | +2.09% | 0.0008 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `jain_throughput` | +84.30% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | PS-RR | `total_energy_j` | +0.03% | 0.8106 | 1.0000 |
| stress | vram_stress | 16 | PS-RR | `makespan_s` | +0.05% | 0.8561 | 1.0000 |
| stress | vram_stress | 16 | PS-RR | `ttft_p95_s` | -78.42% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | PS-RR | `latency_p95_s` | +0.60% | 0.0795 | 0.1250 |
| stress | vram_stress | 16 | PS-RR | `jain_throughput` | +170.68% | 0.0000 | 0.0625 |
| stress | weighted | 4 | PS-RR | `total_energy_j` | +0.52% | 0.0100 | 0.0625 |
| stress | weighted | 4 | PS-RR | `makespan_s` | +1.57% | 0.0000 | 0.0625 |
| stress | weighted | 4 | PS-RR | `ttft_p95_s` | -70.30% | 0.0000 | 0.0625 |
| stress | weighted | 4 | PS-RR | `latency_p95_s` | +7.37% | 0.0000 | 0.0625 |
| stress | weighted | 4 | PS-RR | `jain_throughput` | +13.56% | 0.0000 | 0.0625 |
| stress | weighted | 8 | PS-RR | `total_energy_j` | +0.60% | 0.0373 | 0.1250 |
| stress | weighted | 8 | PS-RR | `makespan_s` | +1.66% | 0.0350 | 0.1250 |
| stress | weighted | 8 | PS-RR | `ttft_p95_s` | -71.85% | 0.0000 | 0.0625 |
| stress | weighted | 8 | PS-RR | `latency_p95_s` | +5.43% | 0.0005 | 0.0625 |
| stress | weighted | 8 | PS-RR | `jain_throughput` | +61.33% | 0.0000 | 0.0625 |
| stress | weighted | 16 | PS-RR | `total_energy_j` | +1.03% | 0.0007 | 0.0625 |
| stress | weighted | 16 | PS-RR | `makespan_s` | +2.69% | 0.0000 | 0.0625 |
| stress | weighted | 16 | PS-RR | `ttft_p95_s` | -82.12% | 0.0000 | 0.0625 |
| stress | weighted | 16 | PS-RR | `latency_p95_s` | +4.64% | 0.0000 | 0.0625 |
| stress | weighted | 16 | PS-RR | `jain_throughput` | +126.54% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `total_energy_j` | +0.84% | 0.0055 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `makespan_s` | +2.51% | 0.0134 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `ttft_p95_s` | -66.31% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `latency_p95_s` | +11.08% | 0.0001 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `jain_throughput` | +27.13% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `total_energy_j` | +0.97% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `makespan_s` | +2.45% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `ttft_p95_s` | -68.36% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `latency_p95_s` | +23.18% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `jain_throughput` | +93.59% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `total_energy_j` | +1.00% | 0.0011 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `makespan_s` | +2.54% | 0.0006 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `ttft_p95_s` | -70.96% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `latency_p95_s` | +19.41% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `jain_throughput` | +189.77% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | Round Robin | `total_energy_j` | +0.66% | 0.0636 | 0.1250 |
| baseline | homogeneous | 4 | Round Robin | `makespan_s` | +2.66% | 0.0131 | 0.0625 |
| baseline | homogeneous | 4 | Round Robin | `ttft_p95_s` | -78.49% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | Round Robin | `latency_p95_s` | +8.30% | 0.0002 | 0.0625 |
| baseline | homogeneous | 4 | Round Robin | `jain_throughput` | +22.58% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `total_energy_j` | +0.85% | 0.0074 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `makespan_s` | +2.82% | 0.0045 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `ttft_p95_s` | -81.10% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `latency_p95_s` | +6.53% | 0.0002 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `jain_throughput` | +85.16% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | Round Robin | `total_energy_j` | +0.59% | 0.0780 | 0.1250 |
| baseline | homogeneous | 16 | Round Robin | `makespan_s` | +1.79% | 0.0307 | 0.1250 |
| baseline | homogeneous | 16 | Round Robin | `ttft_p95_s` | -86.00% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | Round Robin | `latency_p95_s` | +5.21% | 0.0014 | 0.0625 |
| baseline | homogeneous | 16 | Round Robin | `jain_throughput` | +173.34% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | Round Robin | `total_energy_j` | +0.55% | 0.0834 | 0.1875 |
| baseline | mixed_short_long | 4 | Round Robin | `makespan_s` | +1.36% | 0.0188 | 0.0625 |
| baseline | mixed_short_long | 4 | Round Robin | `ttft_p95_s` | -76.99% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | Round Robin | `latency_p95_s` | +33.66% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | Round Robin | `jain_throughput` | +70.35% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `total_energy_j` | +0.83% | 0.0004 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `makespan_s` | +2.05% | 0.0003 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `ttft_p95_s` | -75.53% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `latency_p95_s` | +85.23% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `jain_throughput` | +120.60% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | Round Robin | `total_energy_j` | +0.83% | 0.0234 | 0.1250 |
| baseline | mixed_short_long | 16 | Round Robin | `makespan_s` | +2.04% | 0.0236 | 0.1250 |
| baseline | mixed_short_long | 16 | Round Robin | `ttft_p95_s` | -72.26% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | Round Robin | `latency_p95_s` | +65.72% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | Round Robin | `jain_throughput` | +201.34% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `total_energy_j` | +0.93% | 0.0094 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `makespan_s` | +2.78% | 0.0043 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `ttft_p95_s` | -78.46% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `latency_p95_s` | +8.36% | 0.0001 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `jain_throughput` | +13.87% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | Round Robin | `total_energy_j` | +1.05% | 0.0025 | 0.0625 |
| baseline | weighted | 8 | Round Robin | `makespan_s` | +2.87% | 0.0008 | 0.0625 |
| baseline | weighted | 8 | Round Robin | `ttft_p95_s` | -81.07% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | Round Robin | `latency_p95_s` | +6.40% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | Round Robin | `jain_throughput` | +62.70% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `total_energy_j` | +0.94% | 0.0133 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `makespan_s` | +2.99% | 0.0114 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `ttft_p95_s` | -85.81% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `latency_p95_s` | +6.72% | 0.0005 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `jain_throughput` | +126.82% | 0.0000 | 0.0625 |
| stress | bursty | 4 | Round Robin | `total_energy_j` | +0.22% | 0.0676 | 0.1250 |
| stress | bursty | 4 | Round Robin | `makespan_s` | +0.88% | 0.0383 | 0.1250 |
| stress | bursty | 4 | Round Robin | `ttft_p95_s` | -66.79% | 0.0000 | 0.0625 |
| stress | bursty | 4 | Round Robin | `latency_p95_s` | +9.24% | 0.0000 | 0.0625 |
| stress | bursty | 4 | Round Robin | `jain_throughput` | +27.57% | 0.0000 | 0.0625 |
| stress | bursty | 8 | Round Robin | `total_energy_j` | +0.77% | 0.0008 | 0.0625 |
| stress | bursty | 8 | Round Robin | `makespan_s` | +2.19% | 0.0000 | 0.0625 |
| stress | bursty | 8 | Round Robin | `ttft_p95_s` | -68.52% | 0.0000 | 0.0625 |
| stress | bursty | 8 | Round Robin | `latency_p95_s` | +23.01% | 0.0000 | 0.0625 |
| stress | bursty | 8 | Round Robin | `jain_throughput` | +93.89% | 0.0000 | 0.0625 |
| stress | bursty | 16 | Round Robin | `total_energy_j` | +0.98% | 0.0000 | 0.0625 |
| stress | bursty | 16 | Round Robin | `makespan_s` | +2.73% | 0.0004 | 0.0625 |
| stress | bursty | 16 | Round Robin | `ttft_p95_s` | -70.77% | 0.0000 | 0.0625 |
| stress | bursty | 16 | Round Robin | `latency_p95_s` | +20.14% | 0.0000 | 0.0625 |
| stress | bursty | 16 | Round Robin | `jain_throughput` | +190.69% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | Round Robin | `total_energy_j` | +0.35% | 0.0862 | 0.1250 |
| stress | homogeneous | 4 | Round Robin | `makespan_s` | +1.24% | 0.0175 | 0.1250 |
| stress | homogeneous | 4 | Round Robin | `ttft_p95_s` | -78.83% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | Round Robin | `latency_p95_s` | +6.90% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | Round Robin | `jain_throughput` | +22.58% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `total_energy_j` | +0.44% | 0.0484 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `makespan_s` | +1.67% | 0.0003 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `ttft_p95_s` | -81.32% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `latency_p95_s` | +5.25% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `jain_throughput` | +84.96% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `total_energy_j` | +0.83% | 0.0001 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `makespan_s` | +2.46% | 0.0002 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `ttft_p95_s` | -85.88% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `latency_p95_s` | +6.13% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `jain_throughput` | +172.78% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | Round Robin | `total_energy_j` | +0.23% | 0.1050 | 0.1875 |
| stress | mixed_short_long | 4 | Round Robin | `makespan_s` | +0.86% | 0.0004 | 0.0625 |
| stress | mixed_short_long | 4 | Round Robin | `ttft_p95_s` | -77.06% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | Round Robin | `latency_p95_s` | +32.81% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | Round Robin | `jain_throughput` | +70.71% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `total_energy_j` | +0.41% | 0.0173 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `makespan_s` | +1.27% | 0.0004 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `ttft_p95_s` | -75.60% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `latency_p95_s` | +83.57% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `jain_throughput` | +121.45% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `total_energy_j` | +0.50% | 0.0066 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `makespan_s` | +1.42% | 0.0051 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `ttft_p95_s` | -72.24% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `latency_p95_s` | +64.70% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `jain_throughput` | +204.51% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | Round Robin | `total_energy_j` | -0.28% | 0.0211 | 0.0625 |
| stress | vram_stress | 4 | Round Robin | `makespan_s` | -0.02% | 0.9334 | 1.0000 |
| stress | vram_stress | 4 | Round Robin | `ttft_p95_s` | -83.12% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | Round Robin | `latency_p95_s` | +1.15% | 0.0066 | 0.0625 |
| stress | vram_stress | 4 | Round Robin | `jain_throughput` | +22.85% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | Round Robin | `total_energy_j` | -0.14% | 0.0032 | 0.0625 |
| stress | vram_stress | 8 | Round Robin | `makespan_s` | +0.79% | 0.0093 | 0.0625 |
| stress | vram_stress | 8 | Round Robin | `ttft_p95_s` | -87.65% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | Round Robin | `latency_p95_s` | +3.38% | 0.0001 | 0.0625 |
| stress | vram_stress | 8 | Round Robin | `jain_throughput` | +85.25% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | Round Robin | `total_energy_j` | -0.83% | 0.0111 | 0.0625 |
| stress | vram_stress | 16 | Round Robin | `makespan_s` | -0.72% | 0.2423 | 0.3125 |
| stress | vram_stress | 16 | Round Robin | `ttft_p95_s` | -90.26% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | Round Robin | `latency_p95_s` | -0.04% | 0.9480 | 1.0000 |
| stress | vram_stress | 16 | Round Robin | `jain_throughput` | +173.21% | 0.0000 | 0.0625 |
| stress | weighted | 4 | Round Robin | `total_energy_j` | +0.50% | 0.0037 | 0.0625 |
| stress | weighted | 4 | Round Robin | `makespan_s` | +1.53% | 0.0000 | 0.0625 |
| stress | weighted | 4 | Round Robin | `ttft_p95_s` | -78.76% | 0.0000 | 0.0625 |
| stress | weighted | 4 | Round Robin | `latency_p95_s` | +7.22% | 0.0000 | 0.0625 |
| stress | weighted | 4 | Round Robin | `jain_throughput` | +13.89% | 0.0000 | 0.0625 |
| stress | weighted | 8 | Round Robin | `total_energy_j` | +0.45% | 0.0314 | 0.1250 |
| stress | weighted | 8 | Round Robin | `makespan_s` | +1.42% | 0.0504 | 0.1250 |
| stress | weighted | 8 | Round Robin | `ttft_p95_s` | -81.37% | 0.0000 | 0.0625 |
| stress | weighted | 8 | Round Robin | `latency_p95_s` | +4.95% | 0.0008 | 0.0625 |
| stress | weighted | 8 | Round Robin | `jain_throughput` | +62.63% | 0.0000 | 0.0625 |
| stress | weighted | 16 | Round Robin | `total_energy_j` | +1.08% | 0.0123 | 0.0625 |
| stress | weighted | 16 | Round Robin | `makespan_s` | +3.31% | 0.0102 | 0.0625 |
| stress | weighted | 16 | Round Robin | `ttft_p95_s` | -85.76% | 0.0000 | 0.0625 |
| stress | weighted | 16 | Round Robin | `latency_p95_s` | +7.03% | 0.0009 | 0.0625 |
| stress | weighted | 16 | Round Robin | `jain_throughput` | +126.15% | 0.0000 | 0.0625 |

## Paired Comparisons vs. Round Robin (PS-RR & Key Metrics)

| Model | Workload | C | Policy | Metric | % vs RR | Mean Diff | Paired t p-val | Wilcoxon p-val |
| :--- | :--- | -: | :--- | :--- | -: | -: | -: | -: |
| baseline | bursty | 4 | FIFO | `total_energy_j` | -0.83% | -95.251 | 0.0055 | 0.0625 |
| baseline | bursty | 4 | FIFO | `peak_power_w` | +1.93% | +2.401 | 0.0137 | 0.0625 |
| baseline | bursty | 4 | FIFO | `power_p95_w` | +3.78% | +4.574 | 0.0010 | 0.0625 |
| baseline | bursty | 4 | FIFO | `makespan_s` | -2.44% | -2.408 | 0.0134 | 0.0625 |
| baseline | bursty | 4 | FIFO | `ttft_p95_s` | +196.87% | +7.956 | 0.0000 | 0.0625 |
| baseline | bursty | 4 | FIFO | `latency_p95_s` | -9.97% | -1.772 | 0.0001 | 0.0625 |
| baseline | bursty | 4 | FIFO | `jain_throughput` | -21.34% | -0.206 | 0.0000 | 0.0625 |
| baseline | bursty | 4 | FIFO | `max_consec_prefill_ms` | -11.43% | -19.519 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | FIFO | `total_energy_j` | -0.96% | -110.445 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | FIFO | `peak_power_w` | +1.74% | +2.182 | 0.0011 | 0.0625 |
| baseline | bursty | 8 | FIFO | `power_p95_w` | +3.18% | +3.865 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | FIFO | `makespan_s` | -2.39% | -2.350 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | FIFO | `ttft_p95_s` | +216.03% | +17.787 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | FIFO | `latency_p95_s` | -18.82% | -6.870 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | FIFO | `jain_throughput` | -48.35% | -0.459 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | FIFO | `max_consec_prefill_ms` | -49.23% | -146.595 | 0.0000 | 0.0625 |
| baseline | bursty | 16 | FIFO | `total_energy_j` | -0.99% | -113.401 | 0.0011 | 0.0625 |
| baseline | bursty | 16 | FIFO | `peak_power_w` | -4.46% | -5.940 | 0.0078 | 0.0625 |
| baseline | bursty | 16 | FIFO | `power_p95_w` | +3.71% | +4.497 | 0.0003 | 0.0625 |
| baseline | bursty | 16 | FIFO | `makespan_s` | -2.47% | -2.431 | 0.0006 | 0.0625 |
| baseline | bursty | 16 | FIFO | `ttft_p95_s` | +244.36% | +38.322 | 0.0000 | 0.0625 |
| baseline | bursty | 16 | FIFO | `latency_p95_s` | -16.25% | -11.120 | 0.0000 | 0.0625 |
| baseline | bursty | 16 | FIFO | `jain_throughput` | -65.49% | -0.629 | 0.0000 | 0.0625 |
| baseline | bursty | 16 | FIFO | `max_consec_prefill_ms` | -72.20% | -392.963 | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | FIFO | `total_energy_j` | -0.66% | -81.516 | 0.0636 | 0.1250 |
| baseline | homogeneous | 4 | FIFO | `peak_power_w` | -4.64% | -5.901 | 0.0005 | 0.0625 |
| baseline | homogeneous | 4 | FIFO | `power_p95_w` | -1.06% | -1.292 | 0.1102 | 0.1250 |
| baseline | homogeneous | 4 | FIFO | `makespan_s` | -2.59% | -2.795 | 0.0131 | 0.0625 |
| baseline | homogeneous | 4 | FIFO | `ttft_p95_s` | +364.97% | +7.790 | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | FIFO | `latency_p95_s` | -7.66% | -1.091 | 0.0002 | 0.0625 |
| baseline | homogeneous | 4 | FIFO | `jain_throughput` | -18.42% | -0.184 | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | FIFO | `max_consec_prefill_ms` | -67.97% | -144.845 | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | FIFO | `total_energy_j` | -0.85% | -105.453 | 0.0074 | 0.0625 |
| baseline | homogeneous | 8 | FIFO | `peak_power_w` | -10.39% | -14.000 | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | FIFO | `power_p95_w` | +0.15% | +0.177 | 0.7552 | 0.8125 |
| baseline | homogeneous | 8 | FIFO | `makespan_s` | -2.74% | -2.980 | 0.0045 | 0.0625 |
| baseline | homogeneous | 8 | FIFO | `ttft_p95_s` | +429.06% | +18.808 | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | FIFO | `latency_p95_s` | -6.13% | -1.726 | 0.0002 | 0.0625 |
| baseline | homogeneous | 8 | FIFO | `jain_throughput` | -45.99% | -0.459 | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | FIFO | `max_consec_prefill_ms` | -80.73% | -287.486 | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | FIFO | `total_energy_j` | -0.59% | -72.704 | 0.0780 | 0.1250 |
| baseline | homogeneous | 16 | FIFO | `peak_power_w` | -17.39% | -25.463 | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | FIFO | `power_p95_w` | +1.37% | +1.631 | 0.0091 | 0.0625 |
| baseline | homogeneous | 16 | FIFO | `makespan_s` | -1.75% | -1.884 | 0.0307 | 0.1250 |
| baseline | homogeneous | 16 | FIFO | `ttft_p95_s` | +614.49% | +42.687 | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | FIFO | `latency_p95_s` | -4.95% | -2.756 | 0.0014 | 0.0625 |
| baseline | homogeneous | 16 | FIFO | `jain_throughput` | -63.42% | -0.632 | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | FIFO | `max_consec_prefill_ms` | -89.15% | -561.936 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | FIFO | `total_energy_j` | -0.55% | -65.653 | 0.0834 | 0.1875 |
| baseline | mixed_short_long | 4 | FIFO | `peak_power_w` | +0.00% | +0.005 | 0.9943 | 1.0000 |
| baseline | mixed_short_long | 4 | FIFO | `power_p95_w` | +2.28% | +2.773 | 0.0001 | 0.0625 |
| baseline | mixed_short_long | 4 | FIFO | `makespan_s` | -1.34% | -1.381 | 0.0188 | 0.0625 |
| baseline | mixed_short_long | 4 | FIFO | `ttft_p95_s` | +334.68% | +10.929 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | FIFO | `latency_p95_s` | -25.18% | -6.973 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | FIFO | `jain_throughput` | -41.30% | -0.377 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | FIFO | `max_consec_prefill_ms` | -5.94% | -9.613 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | FIFO | `total_energy_j` | -0.82% | -98.983 | 0.0004 | 0.0625 |
| baseline | mixed_short_long | 8 | FIFO | `peak_power_w` | -0.14% | -0.177 | 0.5098 | 0.6250 |
| baseline | mixed_short_long | 8 | FIFO | `power_p95_w` | +3.15% | +3.801 | 0.0001 | 0.0625 |
| baseline | mixed_short_long | 8 | FIFO | `makespan_s` | -2.01% | -2.084 | 0.0003 | 0.0625 |
| baseline | mixed_short_long | 8 | FIFO | `ttft_p95_s` | +308.71% | +21.895 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | FIFO | `latency_p95_s` | -46.01% | -25.391 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | FIFO | `jain_throughput` | -54.67% | -0.502 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | FIFO | `max_consec_prefill_ms` | -47.29% | -136.298 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | FIFO | `total_energy_j` | -0.83% | -99.339 | 0.0234 | 0.1250 |
| baseline | mixed_short_long | 16 | FIFO | `peak_power_w` | -0.97% | -1.234 | 0.0308 | 0.0625 |
| baseline | mixed_short_long | 16 | FIFO | `power_p95_w` | +2.77% | +3.365 | 0.0011 | 0.0625 |
| baseline | mixed_short_long | 16 | FIFO | `makespan_s` | -2.00% | -2.058 | 0.0236 | 0.1250 |
| baseline | mixed_short_long | 16 | FIFO | `ttft_p95_s` | +260.44% | +38.042 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | FIFO | `latency_p95_s` | -39.66% | -36.813 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | FIFO | `jain_throughput` | -66.81% | -0.593 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | FIFO | `max_consec_prefill_ms` | -71.43% | -381.949 | 0.0000 | 0.0625 |
| baseline | weighted | 4 | FIFO | `total_energy_j` | -0.92% | -113.957 | 0.0094 | 0.0625 |
| baseline | weighted | 4 | FIFO | `peak_power_w` | -4.61% | -5.898 | 0.0001 | 0.0625 |
| baseline | weighted | 4 | FIFO | `power_p95_w` | -1.83% | -2.267 | 0.0221 | 0.0625 |
| baseline | weighted | 4 | FIFO | `makespan_s` | -2.71% | -2.902 | 0.0043 | 0.0625 |
| baseline | weighted | 4 | FIFO | `ttft_p95_s` | +364.26% | +7.740 | 0.0000 | 0.0625 |
| baseline | weighted | 4 | FIFO | `latency_p95_s` | -7.72% | -1.093 | 0.0001 | 0.0625 |
| baseline | weighted | 4 | FIFO | `jain_throughput` | -12.18% | -0.096 | 0.0000 | 0.0625 |
| baseline | weighted | 4 | FIFO | `max_consec_prefill_ms` | -67.78% | -144.073 | 0.0000 | 0.0625 |
| baseline | weighted | 8 | FIFO | `total_energy_j` | -1.04% | -128.995 | 0.0025 | 0.0625 |
| baseline | weighted | 8 | FIFO | `peak_power_w` | -10.33% | -13.983 | 0.0000 | 0.0625 |
| baseline | weighted | 8 | FIFO | `power_p95_w` | +0.31% | +0.372 | 0.4101 | 0.6250 |
| baseline | weighted | 8 | FIFO | `makespan_s` | -2.79% | -3.002 | 0.0008 | 0.0625 |
| baseline | weighted | 8 | FIFO | `ttft_p95_s` | +428.25% | +18.626 | 0.0000 | 0.0625 |
| baseline | weighted | 8 | FIFO | `latency_p95_s` | -6.02% | -1.677 | 0.0000 | 0.0625 |
| baseline | weighted | 8 | FIFO | `jain_throughput` | -38.54% | -0.302 | 0.0000 | 0.0625 |
| baseline | weighted | 8 | FIFO | `max_consec_prefill_ms` | -80.58% | -282.787 | 0.0000 | 0.0625 |
| baseline | weighted | 16 | FIFO | `total_energy_j` | -0.93% | -115.015 | 0.0133 | 0.0625 |
| baseline | weighted | 16 | FIFO | `peak_power_w` | -18.13% | -26.918 | 0.0000 | 0.0625 |
| baseline | weighted | 16 | FIFO | `power_p95_w` | +2.21% | +2.614 | 0.0119 | 0.0625 |
| baseline | weighted | 16 | FIFO | `makespan_s` | -2.90% | -3.131 | 0.0114 | 0.0625 |
| baseline | weighted | 16 | FIFO | `ttft_p95_s` | +604.77% | +42.141 | 0.0000 | 0.0625 |
| baseline | weighted | 16 | FIFO | `latency_p95_s` | -6.29% | -3.516 | 0.0005 | 0.0625 |
| baseline | weighted | 16 | FIFO | `jain_throughput` | -55.91% | -0.437 | 0.0000 | 0.0625 |
| baseline | weighted | 16 | FIFO | `max_consec_prefill_ms` | -89.14% | -558.862 | 0.0000 | 0.0625 |
| stress | bursty | 4 | FIFO | `total_energy_j` | -0.22% | -33.954 | 0.0676 | 0.1250 |
| stress | bursty | 4 | FIFO | `peak_power_w` | +3.72% | +4.746 | 0.0001 | 0.0625 |
| stress | bursty | 4 | FIFO | `power_p95_w` | +4.18% | +5.170 | 0.0000 | 0.0625 |
| stress | bursty | 4 | FIFO | `makespan_s` | -0.87% | -1.121 | 0.0383 | 0.1250 |
| stress | bursty | 4 | FIFO | `ttft_p95_s` | +201.13% | +10.596 | 0.0000 | 0.0625 |
| stress | bursty | 4 | FIFO | `latency_p95_s` | -8.46% | -1.960 | 0.0000 | 0.0625 |
| stress | bursty | 4 | FIFO | `jain_throughput` | -21.61% | -0.209 | 0.0000 | 0.0625 |
| stress | bursty | 4 | FIFO | `max_consec_prefill_ms` | -11.63% | -25.986 | 0.0005 | 0.0625 |
| stress | bursty | 8 | FIFO | `total_energy_j` | -0.76% | -116.182 | 0.0008 | 0.0625 |
| stress | bursty | 8 | FIFO | `peak_power_w` | +2.69% | +3.475 | 0.0193 | 0.0625 |
| stress | bursty | 8 | FIFO | `power_p95_w` | +4.77% | +5.891 | 0.0000 | 0.0625 |
| stress | bursty | 8 | FIFO | `makespan_s` | -2.14% | -2.773 | 0.0000 | 0.0625 |
| stress | bursty | 8 | FIFO | `ttft_p95_s` | +217.69% | +23.479 | 0.0000 | 0.0625 |
| stress | bursty | 8 | FIFO | `latency_p95_s` | -18.71% | -8.979 | 0.0000 | 0.0625 |
| stress | bursty | 8 | FIFO | `jain_throughput` | -48.43% | -0.460 | 0.0000 | 0.0625 |
| stress | bursty | 8 | FIFO | `max_consec_prefill_ms` | -48.38% | -185.883 | 0.0000 | 0.0625 |
| stress | bursty | 16 | FIFO | `total_energy_j` | -0.97% | -148.152 | 0.0000 | 0.0625 |
| stress | bursty | 16 | FIFO | `peak_power_w` | -10.20% | -15.086 | 0.0013 | 0.0625 |
| stress | bursty | 16 | FIFO | `power_p95_w` | +6.01% | +7.325 | 0.0000 | 0.0625 |
| stress | bursty | 16 | FIFO | `makespan_s` | -2.66% | -3.462 | 0.0004 | 0.0625 |
| stress | bursty | 16 | FIFO | `ttft_p95_s` | +242.12% | +50.483 | 0.0000 | 0.0625 |
| stress | bursty | 16 | FIFO | `latency_p95_s` | -16.76% | -15.246 | 0.0000 | 0.0625 |
| stress | bursty | 16 | FIFO | `jain_throughput` | -65.60% | -0.630 | 0.0000 | 0.0625 |
| stress | bursty | 16 | FIFO | `max_consec_prefill_ms` | -72.59% | -523.087 | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | FIFO | `total_energy_j` | -0.34% | -56.835 | 0.0862 | 0.1250 |
| stress | homogeneous | 4 | FIFO | `peak_power_w` | -7.24% | -9.646 | 0.0001 | 0.0625 |
| stress | homogeneous | 4 | FIFO | `power_p95_w` | -1.57% | -1.957 | 0.0318 | 0.0625 |
| stress | homogeneous | 4 | FIFO | `makespan_s` | -1.22% | -1.724 | 0.0175 | 0.1250 |
| stress | homogeneous | 4 | FIFO | `ttft_p95_s` | +372.33% | +10.399 | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | FIFO | `latency_p95_s` | -6.46% | -1.206 | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | FIFO | `jain_throughput` | -18.42% | -0.184 | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | FIFO | `max_consec_prefill_ms` | -67.63% | -185.685 | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | FIFO | `total_energy_j` | -0.44% | -71.778 | 0.0484 | 0.0625 |
| stress | homogeneous | 8 | FIFO | `peak_power_w` | -13.69% | -19.744 | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | FIFO | `power_p95_w` | +0.89% | +1.092 | 0.0037 | 0.0625 |
| stress | homogeneous | 8 | FIFO | `makespan_s` | -1.65% | -2.311 | 0.0003 | 0.0625 |
| stress | homogeneous | 8 | FIFO | `ttft_p95_s` | +435.23% | +24.631 | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | FIFO | `latency_p95_s` | -4.99% | -1.814 | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | FIFO | `jain_throughput` | -45.93% | -0.458 | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | FIFO | `max_consec_prefill_ms` | -80.65% | -369.613 | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | FIFO | `total_energy_j` | -0.83% | -136.634 | 0.0001 | 0.0625 |
| stress | homogeneous | 16 | FIFO | `peak_power_w` | -25.93% | -43.597 | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | FIFO | `power_p95_w` | +2.42% | +2.910 | 0.0002 | 0.0625 |
| stress | homogeneous | 16 | FIFO | `makespan_s` | -2.40% | -3.389 | 0.0002 | 0.0625 |
| stress | homogeneous | 16 | FIFO | `ttft_p95_s` | +608.28% | +55.651 | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | FIFO | `latency_p95_s` | -5.77% | -4.232 | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | FIFO | `jain_throughput` | -63.34% | -0.631 | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | FIFO | `max_consec_prefill_ms` | -89.24% | -734.444 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | FIFO | `total_energy_j` | -0.23% | -36.518 | 0.1050 | 0.1875 |
| stress | mixed_short_long | 4 | FIFO | `peak_power_w` | +2.20% | +2.859 | 0.0018 | 0.0625 |
| stress | mixed_short_long | 4 | FIFO | `power_p95_w` | +3.33% | +4.153 | 0.0001 | 0.0625 |
| stress | mixed_short_long | 4 | FIFO | `makespan_s` | -0.85% | -1.139 | 0.0004 | 0.0625 |
| stress | mixed_short_long | 4 | FIFO | `ttft_p95_s` | +335.86% | +14.249 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | FIFO | `latency_p95_s` | -24.70% | -8.859 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | FIFO | `jain_throughput` | -41.42% | -0.379 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | FIFO | `max_consec_prefill_ms` | -5.74% | -12.079 | 0.0001 | 0.0625 |
| stress | mixed_short_long | 8 | FIFO | `total_energy_j` | -0.41% | -65.221 | 0.0173 | 0.0625 |
| stress | mixed_short_long | 8 | FIFO | `peak_power_w` | +2.22% | +2.891 | 0.0006 | 0.0625 |
| stress | mixed_short_long | 8 | FIFO | `power_p95_w` | +3.61% | +4.491 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | FIFO | `makespan_s` | -1.25% | -1.679 | 0.0004 | 0.0625 |
| stress | mixed_short_long | 8 | FIFO | `ttft_p95_s` | +309.91% | +28.556 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | FIFO | `latency_p95_s` | -45.53% | -32.441 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | FIFO | `jain_throughput` | -54.84% | -0.505 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | FIFO | `max_consec_prefill_ms` | -46.30% | -171.212 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | FIFO | `total_energy_j` | -0.50% | -79.599 | 0.0066 | 0.0625 |
| stress | mixed_short_long | 16 | FIFO | `peak_power_w` | -4.53% | -6.289 | 0.0322 | 0.0625 |
| stress | mixed_short_long | 16 | FIFO | `power_p95_w` | +4.57% | +5.635 | 0.0001 | 0.0625 |
| stress | mixed_short_long | 16 | FIFO | `makespan_s` | -1.40% | -1.889 | 0.0051 | 0.0625 |
| stress | mixed_short_long | 16 | FIFO | `ttft_p95_s` | +260.29% | +50.084 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | FIFO | `latency_p95_s` | -39.28% | -47.697 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | FIFO | `jain_throughput` | -67.16% | -0.600 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | FIFO | `max_consec_prefill_ms` | -71.42% | -497.108 | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | FIFO | `total_energy_j` | +0.29% | +97.882 | 0.0211 | 0.0625 |
| stress | vram_stress | 4 | FIFO | `peak_power_w` | -21.03% | -37.947 | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | FIFO | `power_p95_w` | +2.87% | +3.830 | 0.0015 | 0.0625 |
| stress | vram_stress | 4 | FIFO | `makespan_s` | +0.02% | +0.052 | 0.9334 | 1.0000 |
| stress | vram_stress | 4 | FIFO | `ttft_p95_s` | +492.29% | +21.878 | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | FIFO | `latency_p95_s` | -1.14% | -0.399 | 0.0066 | 0.0625 |
| stress | vram_stress | 4 | FIFO | `jain_throughput` | -18.60% | -0.186 | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | FIFO | `max_consec_prefill_ms` | -66.99% | -591.045 | 0.0001 | 0.0625 |
| stress | vram_stress | 8 | FIFO | `total_energy_j` | +0.14% | +48.471 | 0.0032 | 0.0625 |
| stress | vram_stress | 8 | FIFO | `peak_power_w` | -28.25% | -56.221 | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | FIFO | `power_p95_w` | +6.17% | +8.020 | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | FIFO | `makespan_s` | -0.78% | -2.179 | 0.0093 | 0.0625 |
| stress | vram_stress | 8 | FIFO | `ttft_p95_s` | +709.48% | +53.367 | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | FIFO | `latency_p95_s` | -3.27% | -2.342 | 0.0001 | 0.0625 |
| stress | vram_stress | 8 | FIFO | `jain_throughput` | -46.02% | -0.460 | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | FIFO | `max_consec_prefill_ms` | -82.34% | -1357.382 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | FIFO | `total_energy_j` | +0.84% | +286.517 | 0.0111 | 0.0625 |
| stress | vram_stress | 16 | FIFO | `peak_power_w` | -28.69% | -57.259 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | FIFO | `power_p95_w` | +9.30% | +11.703 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | FIFO | `makespan_s` | +0.72% | +1.982 | 0.2423 | 0.3125 |
| stress | vram_stress | 16 | FIFO | `ttft_p95_s` | +926.20% | +117.726 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | FIFO | `latency_p95_s` | +0.04% | +0.050 | 0.9480 | 1.0000 |
| stress | vram_stress | 16 | FIFO | `jain_throughput` | -63.40% | -0.633 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | FIFO | `max_consec_prefill_ms` | -91.00% | -2945.549 | 0.0000 | 0.0625 |
| stress | weighted | 4 | FIFO | `total_energy_j` | -0.50% | -82.815 | 0.0037 | 0.0625 |
| stress | weighted | 4 | FIFO | `peak_power_w` | -6.80% | -9.106 | 0.0000 | 0.0625 |
| stress | weighted | 4 | FIFO | `power_p95_w` | -1.55% | -1.947 | 0.0081 | 0.0625 |
| stress | weighted | 4 | FIFO | `makespan_s` | -1.51% | -2.113 | 0.0000 | 0.0625 |
| stress | weighted | 4 | FIFO | `ttft_p95_s` | +370.72% | +10.270 | 0.0000 | 0.0625 |
| stress | weighted | 4 | FIFO | `latency_p95_s` | -6.73% | -1.247 | 0.0000 | 0.0625 |
| stress | weighted | 4 | FIFO | `jain_throughput` | -12.20% | -0.096 | 0.0000 | 0.0625 |
| stress | weighted | 4 | FIFO | `max_consec_prefill_ms` | -67.79% | -186.433 | 0.0000 | 0.0625 |
| stress | weighted | 8 | FIFO | `total_energy_j` | -0.45% | -73.638 | 0.0314 | 0.1250 |
| stress | weighted | 8 | FIFO | `peak_power_w` | -14.03% | -20.228 | 0.0000 | 0.0625 |
| stress | weighted | 8 | FIFO | `power_p95_w` | +0.62% | +0.765 | 0.1651 | 0.3125 |
| stress | weighted | 8 | FIFO | `makespan_s` | -1.40% | -1.974 | 0.0504 | 0.1250 |
| stress | weighted | 8 | FIFO | `ttft_p95_s` | +436.67% | +24.747 | 0.0000 | 0.0625 |
| stress | weighted | 8 | FIFO | `latency_p95_s` | -4.71% | -1.715 | 0.0008 | 0.0625 |
| stress | weighted | 8 | FIFO | `jain_throughput` | -38.51% | -0.302 | 0.0000 | 0.0625 |
| stress | weighted | 8 | FIFO | `max_consec_prefill_ms` | -80.47% | -366.165 | 0.0000 | 0.0625 |
| stress | weighted | 16 | FIFO | `total_energy_j` | -1.06% | -176.148 | 0.0123 | 0.0625 |
| stress | weighted | 16 | FIFO | `peak_power_w` | -24.62% | -40.729 | 0.0002 | 0.0625 |
| stress | weighted | 16 | FIFO | `power_p95_w` | +3.05% | +3.658 | 0.0007 | 0.0625 |
| stress | weighted | 16 | FIFO | `makespan_s` | -3.20% | -4.549 | 0.0102 | 0.0625 |
| stress | weighted | 16 | FIFO | `ttft_p95_s` | +602.40% | +55.409 | 0.0000 | 0.0625 |
| stress | weighted | 16 | FIFO | `latency_p95_s` | -6.57% | -4.838 | 0.0009 | 0.0625 |
| stress | weighted | 16 | FIFO | `jain_throughput` | -55.78% | -0.436 | 0.0000 | 0.0625 |
| stress | weighted | 16 | FIFO | `max_consec_prefill_ms` | -89.25% | -735.919 | 0.0000 | 0.0625 |
| baseline | bursty | 4 | PS-RR | `total_energy_j` | -0.05% | -6.253 | 0.7026 | 1.0000 |
| baseline | bursty | 4 | PS-RR | `peak_power_w` | +0.25% | +0.316 | 0.4529 | 0.6250 |
| baseline | bursty | 4 | PS-RR | `power_p95_w` | +1.04% | +1.260 | 0.0990 | 0.0625 |
| baseline | bursty | 4 | PS-RR | `makespan_s` | -0.54% | -0.533 | 0.4011 | 1.0000 |
| baseline | bursty | 4 | PS-RR | `ttft_p95_s` | +10.65% | +0.431 | 0.0001 | 0.0625 |
| baseline | bursty | 4 | PS-RR | `latency_p95_s` | -2.98% | -0.529 | 0.0065 | 0.0625 |
| baseline | bursty | 4 | PS-RR | `jain_throughput` | -0.87% | -0.008 | 0.0000 | 0.0625 |
| baseline | bursty | 4 | PS-RR | `max_consec_prefill_ms` | -23.21% | -39.642 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | PS-RR | `total_energy_j` | +0.04% | +5.090 | 0.8718 | 0.8125 |
| baseline | bursty | 8 | PS-RR | `peak_power_w` | +0.81% | +1.009 | 0.0501 | 0.1250 |
| baseline | bursty | 8 | PS-RR | `power_p95_w` | -0.32% | -0.393 | 0.3929 | 0.4375 |
| baseline | bursty | 8 | PS-RR | `makespan_s` | +0.41% | +0.404 | 0.5224 | 0.6250 |
| baseline | bursty | 8 | PS-RR | `ttft_p95_s` | +21.07% | +1.735 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | PS-RR | `latency_p95_s` | -3.23% | -1.181 | 0.0049 | 0.0625 |
| baseline | bursty | 8 | PS-RR | `jain_throughput` | +0.23% | +0.002 | 0.0000 | 0.0625 |
| baseline | bursty | 8 | PS-RR | `max_consec_prefill_ms` | -43.30% | -128.920 | 0.0000 | 0.0625 |
| baseline | bursty | 16 | PS-RR | `total_energy_j` | +0.08% | +9.377 | 0.7534 | 0.8125 |
| baseline | bursty | 16 | PS-RR | `peak_power_w` | +0.84% | +1.123 | 0.3649 | 0.4375 |
| baseline | bursty | 16 | PS-RR | `power_p95_w` | +0.25% | +0.297 | 0.6650 | 0.8125 |
| baseline | bursty | 16 | PS-RR | `makespan_s` | +0.50% | +0.487 | 0.5298 | 0.8125 |
| baseline | bursty | 16 | PS-RR | `ttft_p95_s` | +18.83% | +2.952 | 0.0000 | 0.0625 |
| baseline | bursty | 16 | PS-RR | `latency_p95_s` | -2.24% | -1.532 | 0.0514 | 0.0625 |
| baseline | bursty | 16 | PS-RR | `jain_throughput` | -0.09% | -0.001 | 0.1846 | 0.3125 |
| baseline | bursty | 16 | PS-RR | `max_consec_prefill_ms` | -70.01% | -381.055 | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | PS-RR | `total_energy_j` | -0.06% | -7.046 | 0.9076 | 1.0000 |
| baseline | homogeneous | 4 | PS-RR | `peak_power_w` | -2.01% | -2.551 | 0.0420 | 0.0625 |
| baseline | homogeneous | 4 | PS-RR | `power_p95_w` | -1.21% | -1.469 | 0.2022 | 0.3125 |
| baseline | homogeneous | 4 | PS-RR | `makespan_s` | -0.09% | -0.102 | 0.9074 | 0.6250 |
| baseline | homogeneous | 4 | PS-RR | `ttft_p95_s` | +39.36% | +0.840 | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | PS-RR | `latency_p95_s` | +0.20% | +0.028 | 0.8256 | 0.8125 |
| baseline | homogeneous | 4 | PS-RR | `jain_throughput` | -0.11% | -0.001 | 0.0009 | 0.0625 |
| baseline | homogeneous | 4 | PS-RR | `max_consec_prefill_ms` | -24.18% | -51.525 | 0.0028 | 0.0625 |
| baseline | homogeneous | 8 | PS-RR | `total_energy_j` | -0.04% | -4.880 | 0.8123 | 1.0000 |
| baseline | homogeneous | 8 | PS-RR | `peak_power_w` | -3.86% | -5.206 | 0.0016 | 0.0625 |
| baseline | homogeneous | 8 | PS-RR | `power_p95_w` | +0.87% | +1.049 | 0.1060 | 0.1250 |
| baseline | homogeneous | 8 | PS-RR | `makespan_s` | -0.46% | -0.503 | 0.3309 | 0.1875 |
| baseline | homogeneous | 8 | PS-RR | `ttft_p95_s` | +49.84% | +2.185 | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | PS-RR | `latency_p95_s` | -0.38% | -0.108 | 0.4437 | 0.6250 |
| baseline | homogeneous | 8 | PS-RR | `jain_throughput` | -0.23% | -0.002 | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | PS-RR | `max_consec_prefill_ms` | -53.13% | -189.212 | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `total_energy_j` | -0.05% | -6.766 | 0.7521 | 0.6250 |
| baseline | homogeneous | 16 | PS-RR | `peak_power_w` | -3.68% | -5.386 | 0.0087 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `power_p95_w` | +0.99% | +1.179 | 0.0248 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `makespan_s` | +0.19% | +0.209 | 0.3517 | 0.4375 |
| baseline | homogeneous | 16 | PS-RR | `ttft_p95_s` | +26.90% | +1.869 | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `latency_p95_s` | -1.60% | -0.888 | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `jain_throughput` | -0.13% | -0.001 | 0.0002 | 0.0625 |
| baseline | homogeneous | 16 | PS-RR | `max_consec_prefill_ms` | -72.81% | -458.946 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `total_energy_j` | -0.14% | -16.906 | 0.4809 | 0.6250 |
| baseline | mixed_short_long | 4 | PS-RR | `peak_power_w` | +1.41% | +1.771 | 0.1262 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `power_p95_w` | -0.07% | -0.081 | 0.8154 | 0.8750 |
| baseline | mixed_short_long | 4 | PS-RR | `makespan_s` | -0.09% | -0.092 | 0.8578 | 0.6250 |
| baseline | mixed_short_long | 4 | PS-RR | `ttft_p95_s` | +13.27% | +0.433 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `latency_p95_s` | -2.83% | -0.785 | 0.0013 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `jain_throughput` | -0.39% | -0.004 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | PS-RR | `max_consec_prefill_ms` | +0.34% | +0.552 | 0.1357 | 0.1875 |
| baseline | mixed_short_long | 8 | PS-RR | `total_energy_j` | +0.00% | +0.542 | 0.9610 | 1.0000 |
| baseline | mixed_short_long | 8 | PS-RR | `peak_power_w` | -0.79% | -0.991 | 0.0287 | 0.1250 |
| baseline | mixed_short_long | 8 | PS-RR | `power_p95_w` | +0.54% | +0.657 | 0.0001 | 0.0625 |
| baseline | mixed_short_long | 8 | PS-RR | `makespan_s` | -0.02% | -0.017 | 0.6883 | 0.8125 |
| baseline | mixed_short_long | 8 | PS-RR | `ttft_p95_s` | +3.02% | +0.214 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | PS-RR | `latency_p95_s` | -2.44% | -1.344 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | PS-RR | `jain_throughput` | -2.88% | -0.026 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | PS-RR | `max_consec_prefill_ms` | -44.97% | -129.634 | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | PS-RR | `total_energy_j` | +0.22% | +25.847 | 0.4725 | 0.8125 |
| baseline | mixed_short_long | 16 | PS-RR | `peak_power_w` | +1.46% | +1.863 | 0.0590 | 0.1250 |
| baseline | mixed_short_long | 16 | PS-RR | `power_p95_w` | -0.50% | -0.610 | 0.4437 | 0.3125 |
| baseline | mixed_short_long | 16 | PS-RR | `makespan_s` | +0.86% | +0.883 | 0.2739 | 0.4375 |
| baseline | mixed_short_long | 16 | PS-RR | `ttft_p95_s` | +8.81% | +1.286 | 0.0015 | 0.0625 |
| baseline | mixed_short_long | 16 | PS-RR | `latency_p95_s` | +0.36% | +0.336 | 0.6452 | 0.8125 |
| baseline | mixed_short_long | 16 | PS-RR | `jain_throughput` | -1.07% | -0.009 | 0.0001 | 0.0625 |
| baseline | mixed_short_long | 16 | PS-RR | `max_consec_prefill_ms` | -69.18% | -369.921 | 0.0000 | 0.0625 |
| baseline | weighted | 4 | PS-RR | `total_energy_j` | -0.17% | -21.191 | 0.3211 | 0.4375 |
| baseline | weighted | 4 | PS-RR | `peak_power_w` | -2.04% | -2.612 | 0.0041 | 0.0625 |
| baseline | weighted | 4 | PS-RR | `power_p95_w` | -1.47% | -1.813 | 0.0562 | 0.1250 |
| baseline | weighted | 4 | PS-RR | `makespan_s` | -0.51% | -0.550 | 0.3334 | 0.1875 |
| baseline | weighted | 4 | PS-RR | `ttft_p95_s` | +39.02% | +0.829 | 0.0000 | 0.0625 |
| baseline | weighted | 4 | PS-RR | `latency_p95_s` | -0.19% | -0.027 | 0.7013 | 0.6250 |
| baseline | weighted | 4 | PS-RR | `jain_throughput` | -0.28% | -0.002 | 0.0000 | 0.0625 |
| baseline | weighted | 4 | PS-RR | `max_consec_prefill_ms` | -28.44% | -60.445 | 0.0000 | 0.0625 |
| baseline | weighted | 8 | PS-RR | `total_energy_j` | -0.26% | -32.175 | 0.3980 | 0.6250 |
| baseline | weighted | 8 | PS-RR | `peak_power_w` | -3.30% | -4.466 | 0.0173 | 0.1250 |
| baseline | weighted | 8 | PS-RR | `power_p95_w` | +1.21% | +1.453 | 0.0861 | 0.1250 |
| baseline | weighted | 8 | PS-RR | `makespan_s` | -0.53% | -0.572 | 0.4963 | 0.8125 |
| baseline | weighted | 8 | PS-RR | `ttft_p95_s` | +49.76% | +2.164 | 0.0000 | 0.0625 |
| baseline | weighted | 8 | PS-RR | `latency_p95_s` | -0.10% | -0.029 | 0.8676 | 0.6250 |
| baseline | weighted | 8 | PS-RR | `jain_throughput` | -0.73% | -0.006 | 0.0000 | 0.0625 |
| baseline | weighted | 8 | PS-RR | `max_consec_prefill_ms` | -50.64% | -177.729 | 0.0000 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `total_energy_j` | +0.08% | +9.665 | 0.8203 | 1.0000 |
| baseline | weighted | 16 | PS-RR | `peak_power_w` | -5.08% | -7.544 | 0.0004 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `power_p95_w` | +0.66% | +0.784 | 0.3412 | 0.6250 |
| baseline | weighted | 16 | PS-RR | `makespan_s` | +0.09% | +0.092 | 0.9178 | 0.6250 |
| baseline | weighted | 16 | PS-RR | `ttft_p95_s` | +26.68% | +1.859 | 0.0000 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `latency_p95_s` | -1.79% | -0.998 | 0.0714 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `jain_throughput` | +0.17% | +0.001 | 0.0000 | 0.0625 |
| baseline | weighted | 16 | PS-RR | `max_consec_prefill_ms` | -72.64% | -455.441 | 0.0000 | 0.0625 |
| stress | bursty | 4 | PS-RR | `total_energy_j` | +0.09% | +13.941 | 0.4675 | 0.6250 |
| stress | bursty | 4 | PS-RR | `peak_power_w` | -0.19% | -0.245 | 0.3895 | 0.4375 |
| stress | bursty | 4 | PS-RR | `power_p95_w` | +0.46% | +0.573 | 0.0218 | 0.0625 |
| stress | bursty | 4 | PS-RR | `makespan_s` | +0.22% | +0.279 | 0.5193 | 0.6250 |
| stress | bursty | 4 | PS-RR | `ttft_p95_s` | +11.51% | +0.606 | 0.0000 | 0.0625 |
| stress | bursty | 4 | PS-RR | `latency_p95_s` | -2.16% | -0.500 | 0.0015 | 0.0625 |
| stress | bursty | 4 | PS-RR | `jain_throughput` | -0.87% | -0.008 | 0.0000 | 0.0625 |
| stress | bursty | 4 | PS-RR | `max_consec_prefill_ms` | -23.69% | -52.933 | 0.0000 | 0.0625 |
| stress | bursty | 8 | PS-RR | `total_energy_j` | -0.13% | -20.451 | 0.2040 | 0.1875 |
| stress | bursty | 8 | PS-RR | `peak_power_w` | +2.26% | +2.918 | 0.0332 | 0.1250 |
| stress | bursty | 8 | PS-RR | `power_p95_w` | +0.56% | +0.696 | 0.0264 | 0.1250 |
| stress | bursty | 8 | PS-RR | `makespan_s` | -0.33% | -0.432 | 0.0028 | 0.0625 |
| stress | bursty | 8 | PS-RR | `ttft_p95_s` | +20.06% | +2.163 | 0.0000 | 0.0625 |
| stress | bursty | 8 | PS-RR | `latency_p95_s` | -3.82% | -1.832 | 0.0000 | 0.0625 |
| stress | bursty | 8 | PS-RR | `jain_throughput` | +0.26% | +0.002 | 0.0000 | 0.0625 |
| stress | bursty | 8 | PS-RR | `max_consec_prefill_ms` | -42.51% | -163.335 | 0.0000 | 0.0625 |
| stress | bursty | 16 | PS-RR | `total_energy_j` | -0.14% | -21.637 | 0.1879 | 0.3125 |
| stress | bursty | 16 | PS-RR | `peak_power_w` | -5.73% | -8.480 | 0.0111 | 0.0625 |
| stress | bursty | 16 | PS-RR | `power_p95_w` | +1.95% | +2.377 | 0.0025 | 0.0625 |
| stress | bursty | 16 | PS-RR | `makespan_s` | -0.35% | -0.451 | 0.1880 | 0.0625 |
| stress | bursty | 16 | PS-RR | `ttft_p95_s` | +17.30% | +3.607 | 0.0000 | 0.0625 |
| stress | bursty | 16 | PS-RR | `latency_p95_s` | -3.20% | -2.913 | 0.0001 | 0.0625 |
| stress | bursty | 16 | PS-RR | `jain_throughput` | -0.04% | -0.000 | 0.0139 | 0.0625 |
| stress | bursty | 16 | PS-RR | `max_consec_prefill_ms` | -69.99% | -504.369 | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | PS-RR | `total_energy_j` | -0.07% | -11.444 | 0.7517 | 1.0000 |
| stress | homogeneous | 4 | PS-RR | `peak_power_w` | -3.55% | -4.727 | 0.0044 | 0.0625 |
| stress | homogeneous | 4 | PS-RR | `power_p95_w` | -1.58% | -1.970 | 0.0303 | 0.0625 |
| stress | homogeneous | 4 | PS-RR | `makespan_s` | -0.01% | -0.013 | 0.7958 | 0.8125 |
| stress | homogeneous | 4 | PS-RR | `ttft_p95_s` | +39.89% | +1.114 | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | PS-RR | `latency_p95_s` | +0.09% | +0.017 | 0.1235 | 0.1875 |
| stress | homogeneous | 4 | PS-RR | `jain_throughput` | -0.09% | -0.001 | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | PS-RR | `max_consec_prefill_ms` | -23.88% | -65.559 | 0.0014 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `total_energy_j` | +0.44% | +73.212 | 0.0766 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `peak_power_w` | -4.02% | -5.801 | 0.0044 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `power_p95_w` | +0.76% | +0.931 | 0.2551 | 0.3125 |
| stress | homogeneous | 8 | PS-RR | `makespan_s` | +0.77% | +1.078 | 0.1807 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `ttft_p95_s` | +51.76% | +2.929 | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `latency_p95_s` | +0.93% | +0.338 | 0.1308 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `jain_throughput` | -0.24% | -0.002 | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | PS-RR | `max_consec_prefill_ms` | -48.86% | -223.926 | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | PS-RR | `total_energy_j` | +0.07% | +11.324 | 0.7378 | 1.0000 |
| stress | homogeneous | 16 | PS-RR | `peak_power_w` | -11.59% | -19.492 | 0.0001 | 0.0625 |
| stress | homogeneous | 16 | PS-RR | `power_p95_w` | +0.58% | +0.701 | 0.3580 | 0.4375 |
| stress | homogeneous | 16 | PS-RR | `makespan_s` | +0.23% | +0.324 | 0.7452 | 0.6250 |
| stress | homogeneous | 16 | PS-RR | `ttft_p95_s` | +26.67% | +2.440 | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | PS-RR | `latency_p95_s` | -1.44% | -1.057 | 0.0840 | 0.1250 |
| stress | homogeneous | 16 | PS-RR | `jain_throughput` | -0.13% | -0.001 | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | PS-RR | `max_consec_prefill_ms` | -71.10% | -585.122 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `total_energy_j` | -0.02% | -3.228 | 0.8556 | 1.0000 |
| stress | mixed_short_long | 4 | PS-RR | `peak_power_w` | +1.52% | +1.974 | 0.0437 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `power_p95_w` | -0.11% | -0.138 | 0.5489 | 0.4375 |
| stress | mixed_short_long | 4 | PS-RR | `makespan_s` | +0.04% | +0.051 | 0.5280 | 0.8125 |
| stress | mixed_short_long | 4 | PS-RR | `ttft_p95_s` | +12.74% | +0.540 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `latency_p95_s` | -3.03% | -1.086 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `jain_throughput` | -0.35% | -0.003 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | PS-RR | `max_consec_prefill_ms` | +0.97% | +2.046 | 0.0244 | 0.0625 |
| stress | mixed_short_long | 8 | PS-RR | `total_energy_j` | +0.06% | +9.146 | 0.5606 | 0.6250 |
| stress | mixed_short_long | 8 | PS-RR | `peak_power_w` | -0.40% | -0.517 | 0.2041 | 0.3125 |
| stress | mixed_short_long | 8 | PS-RR | `power_p95_w` | -0.28% | -0.353 | 0.3175 | 0.4375 |
| stress | mixed_short_long | 8 | PS-RR | `makespan_s` | -0.04% | -0.049 | 0.7546 | 0.8125 |
| stress | mixed_short_long | 8 | PS-RR | `ttft_p95_s` | +2.72% | +0.250 | 0.0018 | 0.0625 |
| stress | mixed_short_long | 8 | PS-RR | `latency_p95_s` | -2.57% | -1.828 | 0.0001 | 0.0625 |
| stress | mixed_short_long | 8 | PS-RR | `jain_throughput` | -2.69% | -0.025 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | PS-RR | `max_consec_prefill_ms` | -41.58% | -153.753 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `total_energy_j` | -0.05% | -8.798 | 0.7129 | 0.8125 |
| stress | mixed_short_long | 16 | PS-RR | `peak_power_w` | -2.51% | -3.483 | 0.1308 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `power_p95_w` | +0.59% | +0.728 | 0.0802 | 0.1250 |
| stress | mixed_short_long | 16 | PS-RR | `makespan_s` | -0.20% | -0.266 | 0.5732 | 0.8125 |
| stress | mixed_short_long | 16 | PS-RR | `ttft_p95_s` | +8.02% | +1.542 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `latency_p95_s` | -0.57% | -0.694 | 0.1610 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `jain_throughput` | -1.05% | -0.009 | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | PS-RR | `max_consec_prefill_ms` | -65.88% | -458.569 | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | PS-RR | `total_energy_j` | +0.33% | +111.968 | 0.0892 | 0.1875 |
| stress | vram_stress | 4 | PS-RR | `peak_power_w` | -18.60% | -33.557 | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | PS-RR | `power_p95_w` | +0.83% | +1.104 | 0.2614 | 0.3125 |
| stress | vram_stress | 4 | PS-RR | `makespan_s` | -0.18% | -0.489 | 0.1849 | 0.3125 |
| stress | vram_stress | 4 | PS-RR | `ttft_p95_s` | +98.67% | +4.385 | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | PS-RR | `latency_p95_s` | +0.58% | +0.206 | 0.0069 | 0.0625 |
| stress | vram_stress | 4 | PS-RR | `jain_throughput` | -0.19% | -0.002 | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | PS-RR | `max_consec_prefill_ms` | -73.21% | -645.915 | 0.0001 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `total_energy_j` | +0.17% | +57.871 | 0.0640 | 0.1250 |
| stress | vram_stress | 8 | PS-RR | `peak_power_w` | -21.65% | -43.079 | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `power_p95_w` | +6.34% | +8.244 | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `makespan_s` | -0.30% | -0.831 | 0.0493 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `ttft_p95_s` | +149.13% | +11.218 | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `latency_p95_s` | -1.25% | -0.897 | 0.0002 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `jain_throughput` | -0.52% | -0.005 | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | PS-RR | `max_consec_prefill_ms` | -84.96% | -1400.621 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | PS-RR | `total_energy_j` | +0.87% | +298.157 | 0.0069 | 0.0625 |
| stress | vram_stress | 16 | PS-RR | `peak_power_w` | -21.20% | -42.311 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | PS-RR | `power_p95_w` | +11.15% | +14.026 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | PS-RR | `makespan_s` | +0.77% | +2.121 | 0.1100 | 0.1875 |
| stress | vram_stress | 16 | PS-RR | `ttft_p95_s` | +121.41% | +15.432 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | PS-RR | `latency_p95_s` | +0.63% | +0.879 | 0.1990 | 0.3125 |
| stress | vram_stress | 16 | PS-RR | `jain_throughput` | -0.93% | -0.009 | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | PS-RR | `max_consec_prefill_ms` | -92.42% | -2991.415 | 0.0000 | 0.0625 |
| stress | weighted | 4 | PS-RR | `total_energy_j` | +0.02% | +2.729 | 0.8084 | 0.8125 |
| stress | weighted | 4 | PS-RR | `peak_power_w` | -3.36% | -4.495 | 0.0000 | 0.0625 |
| stress | weighted | 4 | PS-RR | `power_p95_w` | -1.67% | -2.106 | 0.0018 | 0.0625 |
| stress | weighted | 4 | PS-RR | `makespan_s` | +0.04% | +0.052 | 0.3526 | 0.3125 |
| stress | weighted | 4 | PS-RR | `ttft_p95_s` | +39.81% | +1.103 | 0.0000 | 0.0625 |
| stress | weighted | 4 | PS-RR | `latency_p95_s` | +0.14% | +0.027 | 0.0325 | 0.0625 |
| stress | weighted | 4 | PS-RR | `jain_throughput` | -0.29% | -0.002 | 0.0000 | 0.0625 |
| stress | weighted | 4 | PS-RR | `max_consec_prefill_ms` | -27.33% | -75.172 | 0.0000 | 0.0625 |
| stress | weighted | 8 | PS-RR | `total_energy_j` | +0.15% | +24.423 | 0.0823 | 0.1250 |
| stress | weighted | 8 | PS-RR | `peak_power_w` | -4.63% | -6.681 | 0.0014 | 0.0625 |
| stress | weighted | 8 | PS-RR | `power_p95_w` | +1.42% | +1.738 | 0.0011 | 0.0625 |
| stress | weighted | 8 | PS-RR | `makespan_s` | +0.23% | +0.321 | 0.0013 | 0.0625 |
| stress | weighted | 8 | PS-RR | `ttft_p95_s` | +51.08% | +2.895 | 0.0000 | 0.0625 |
| stress | weighted | 8 | PS-RR | `latency_p95_s` | +0.46% | +0.167 | 0.0003 | 0.0625 |
| stress | weighted | 8 | PS-RR | `jain_throughput` | -0.80% | -0.006 | 0.0000 | 0.0625 |
| stress | weighted | 8 | PS-RR | `max_consec_prefill_ms` | -49.07% | -223.302 | 0.0000 | 0.0625 |
| stress | weighted | 16 | PS-RR | `total_energy_j` | -0.04% | -7.322 | 0.8264 | 0.6250 |
| stress | weighted | 16 | PS-RR | `peak_power_w` | -11.54% | -19.089 | 0.0018 | 0.0625 |
| stress | weighted | 16 | PS-RR | `power_p95_w` | +1.34% | +1.604 | 0.0189 | 0.0625 |
| stress | weighted | 16 | PS-RR | `makespan_s` | -0.60% | -0.852 | 0.4274 | 0.6250 |
| stress | weighted | 16 | PS-RR | `ttft_p95_s` | +25.60% | +2.355 | 0.0000 | 0.0625 |
| stress | weighted | 16 | PS-RR | `latency_p95_s` | -2.23% | -1.642 | 0.0241 | 0.0625 |
| stress | weighted | 16 | PS-RR | `jain_throughput` | +0.17% | +0.001 | 0.0000 | 0.0625 |
| stress | weighted | 16 | PS-RR | `max_consec_prefill_ms` | -71.19% | -587.034 | 0.0000 | 0.0625 |

