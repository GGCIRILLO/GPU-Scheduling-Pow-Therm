# Experiment Analysis Summary

- **Configurations aggregated:** 108
- **Cross-policy parity cells verified:** 135 (all ok: `True`)

## `baseline` | `bursty` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11157.7 ± 98.9 | 2.958 ± 0.026 | 112.7 ± 1.6 | 66.0 ± 1.8 | 0.10 ± 0.28 | 99.012 ± 2.149 | 12.337 ± 0.262 | 16.476 ± 0.355 | 0.760 ± 0.001 |
| Round Robin | 5 | 11226.7 ± 107.1 | 2.976 ± 0.028 | 111.3 ± 1.6 | 64.2 ± 1.6 | 0.10 ± 0.28 | 100.828 ± 2.284 | 4.134 ± 0.095 | 18.186 ± 0.410 | 0.966 ± 0.000 |
| CFS-like | 5 | 11239.4 ± 107.1 | 2.980 ± 0.028 | 111.3 ± 1.6 | 65.0 ± 3.0 | 0.00 ± 0.00 | 100.986 ± 2.230 | 11.316 ± 0.255 | 22.208 ± 0.496 | 0.886 ± 0.000 |
| EEVDF | 5 | 11219.7 ± 127.2 | 2.974 ± 0.034 | 111.4 ± 1.5 | 64.4 ± 4.2 | 0.00 ± 0.00 | 100.766 ± 2.257 | 11.211 ± 0.250 | 21.583 ± 0.489 | 0.887 ± 0.000 |

## `baseline` | `bursty` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11103.0 ± 113.7 | 2.944 ± 0.030 | 113.2 ± 1.6 | 64.2 ± 3.0 | 0.30 ± 0.56 | 98.133 ± 2.203 | 26.559 ± 0.589 | 30.247 ± 0.672 | 0.492 ± 0.000 |
| Round Robin | 5 | 11211.2 ± 138.3 | 2.972 ± 0.037 | 111.6 ± 1.4 | 63.8 ± 2.4 | 0.00 ± 0.00 | 100.481 ± 2.375 | 8.404 ± 0.197 | 37.257 ± 0.878 | 0.950 ± 0.000 |
| CFS-like | 5 | 11235.2 ± 128.9 | 2.979 ± 0.034 | 111.6 ± 1.5 | 63.4 ± 1.1 | 0.10 ± 0.28 | 100.700 ± 2.357 | 23.058 ± 0.536 | 44.941 ± 1.037 | 0.874 ± 0.000 |
| EEVDF | 5 | 11241.7 ± 119.1 | 2.980 ± 0.032 | 111.1 ± 1.6 | 64.0 ± 2.8 | 0.00 ± 0.00 | 101.184 ± 2.213 | 23.006 ± 0.463 | 44.578 ± 1.001 | 0.889 ± 0.001 |

## `baseline` | `bursty` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11166.8 ± 72.4 | 2.960 ± 0.019 | 112.3 ± 1.3 | 66.0 ± 1.2 | 0.30 ± 0.34 | 99.437 ± 1.310 | 55.974 ± 0.745 | 59.402 ± 0.780 | 0.331 ± 0.002 |
| Round Robin | 5 | 11284.9 ± 53.9 | 2.992 ± 0.014 | 110.7 ± 1.2 | 62.4 ± 3.0 | 0.00 ± 0.00 | 101.914 ± 1.323 | 16.324 ± 0.213 | 71.104 ± 0.923 | 0.960 ± 0.000 |
| CFS-like | 5 | 11269.6 ± 84.4 | 2.988 ± 0.022 | 110.7 ± 1.7 | 63.6 ± 1.4 | 0.10 ± 0.28 | 101.794 ± 1.777 | 45.052 ± 0.657 | 83.229 ± 1.509 | 0.873 ± 0.001 |
| EEVDF | 5 | 11289.0 ± 74.9 | 2.993 ± 0.020 | 110.7 ± 1.4 | 63.4 ± 2.1 | 0.00 ± 0.00 | 102.002 ± 1.378 | 45.207 ± 0.591 | 81.455 ± 1.104 | 0.868 ± 0.000 |

## `baseline` | `homogeneous` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12127.7 ± 112.3 | 2.961 ± 0.027 | 112.5 ± 2.0 | 64.8 ± 1.0 | 0.10 ± 0.28 | 107.823 ± 2.771 | 10.196 ± 0.261 | 13.508 ± 0.347 | 0.815 ± 0.000 |
| Round Robin | 5 | 12209.6 ± 151.6 | 2.981 ± 0.037 | 110.9 ± 2.2 | 64.2 ± 2.7 | 0.30 ± 0.56 | 110.093 ± 3.329 | 2.180 ± 0.063 | 14.540 ± 0.437 | 0.998 ± 0.000 |
| CFS-like | 5 | 12196.6 ± 142.0 | 2.978 ± 0.035 | 111.3 ± 2.2 | 65.6 ± 0.7 | 0.00 ± 0.00 | 109.662 ± 3.395 | 4.493 ± 0.148 | 15.002 ± 0.458 | 0.994 ± 0.000 |
| EEVDF | 5 | 12178.3 ± 234.1 | 2.973 ± 0.057 | 110.7 ± 1.3 | 63.2 ± 2.0 | 0.10 ± 0.28 | 110.023 ± 3.259 | 5.390 ± 0.159 | 15.216 ± 0.448 | 0.992 ± 0.000 |

## `baseline` | `homogeneous` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12051.0 ± 89.6 | 2.942 ± 0.022 | 113.4 ± 2.3 | 64.2 ± 1.6 | 0.20 ± 0.56 | 106.276 ± 2.911 | 23.320 ± 0.638 | 26.585 ± 0.729 | 0.540 ± 0.000 |
| Round Robin | 5 | 12186.3 ± 131.4 | 2.975 ± 0.032 | 111.1 ± 2.4 | 64.6 ± 3.8 | 0.10 ± 0.28 | 109.769 ± 3.510 | 4.421 ± 0.135 | 28.436 ± 0.903 | 0.997 ± 0.000 |
| CFS-like | 5 | 12196.0 ± 123.1 | 2.978 ± 0.030 | 110.8 ± 2.7 | 64.2 ± 1.8 | 0.10 ± 0.28 | 110.117 ± 3.695 | 8.824 ± 0.290 | 29.932 ± 1.002 | 0.994 ± 0.000 |
| EEVDF | 5 | 12213.2 ± 118.6 | 2.982 ± 0.029 | 110.7 ± 2.1 | 65.0 ± 1.2 | 0.00 ± 0.00 | 110.304 ± 3.093 | 10.994 ± 0.301 | 29.277 ± 0.805 | 0.991 ± 0.000 |

## `baseline` | `homogeneous` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12068.1 ± 93.7 | 2.946 ± 0.023 | 113.0 ± 2.3 | 64.0 ± 2.9 | 0.20 ± 0.34 | 106.793 ± 2.952 | 50.135 ± 1.390 | 53.417 ± 1.482 | 0.366 ± 0.000 |
| Round Robin | 5 | 12231.1 ± 102.7 | 2.986 ± 0.025 | 110.5 ± 2.1 | 65.6 ± 1.4 | 0.00 ± 0.00 | 110.713 ± 2.975 | 7.158 ± 0.192 | 57.398 ± 1.474 | 0.996 ± 0.000 |
| CFS-like | 5 | 12232.7 ± 89.0 | 2.987 ± 0.022 | 110.2 ± 1.8 | 64.2 ± 2.0 | 0.00 ± 0.00 | 111.027 ± 2.482 | 10.415 ± 0.222 | 59.250 ± 1.345 | 0.994 ± 0.000 |
| EEVDF | 5 | 12251.3 ± 38.5 | 2.991 ± 0.009 | 110.3 ± 1.5 | 64.6 ± 2.9 | 0.00 ± 0.00 | 111.108 ± 1.722 | 13.494 ± 0.165 | 57.027 ± 0.846 | 0.992 ± 0.002 |

## `baseline` | `mixed_short_long` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11658.4 ± 85.3 | 2.962 ± 0.022 | 113.2 ± 2.3 | 65.0 ± 2.6 | 0.20 ± 0.34 | 103.029 ± 2.695 | 14.345 ± 0.375 | 20.931 ± 0.544 | 0.536 ± 0.000 |
| Round Robin | 5 | 11702.6 ± 115.5 | 2.973 ± 0.029 | 112.7 ± 2.0 | 64.8 ± 2.0 | 0.10 ± 0.28 | 103.844 ± 2.743 | 3.283 ± 0.082 | 27.830 ± 0.746 | 0.913 ± 0.000 |
| CFS-like | 5 | 11703.6 ± 125.8 | 2.973 ± 0.032 | 112.4 ± 1.6 | 65.2 ± 2.0 | 0.10 ± 0.28 | 104.118 ± 2.476 | 4.688 ± 0.106 | 30.074 ± 0.728 | 0.788 ± 0.001 |
| EEVDF | 5 | 11717.6 ± 106.2 | 2.977 ± 0.027 | 112.5 ± 1.7 | 64.8 ± 1.0 | 0.20 ± 0.34 | 104.228 ± 2.431 | 6.717 ± 0.155 | 30.081 ± 0.707 | 0.806 ± 0.000 |

## `baseline` | `mixed_short_long` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11630.0 ± 118.8 | 2.955 ± 0.030 | 114.1 ± 1.9 | 66.6 ± 0.7 | 0.20 ± 0.34 | 101.962 ± 2.552 | 29.016 ± 0.724 | 29.824 ± 0.744 | 0.416 ± 0.000 |
| Round Robin | 5 | 11737.7 ± 141.1 | 2.982 ± 0.036 | 112.3 ± 1.7 | 62.8 ± 3.2 | 0.00 ± 0.00 | 104.577 ± 2.674 | 7.140 ± 0.180 | 55.574 ± 1.459 | 0.918 ± 0.001 |
| CFS-like | 5 | 11757.8 ± 120.5 | 2.987 ± 0.031 | 112.4 ± 1.9 | 63.8 ± 1.6 | 0.00 ± 0.00 | 104.640 ± 2.725 | 8.582 ± 0.209 | 60.013 ± 1.579 | 0.781 ± 0.001 |
| EEVDF | 5 | 11738.2 ± 110.4 | 2.982 ± 0.028 | 112.3 ± 1.9 | 63.6 ± 2.4 | 0.00 ± 0.00 | 104.551 ± 2.670 | 10.582 ± 0.267 | 58.650 ± 1.512 | 0.798 ± 0.000 |

## `baseline` | `mixed_short_long` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 11675.4 ± 111.7 | 2.966 ± 0.028 | 112.9 ± 1.8 | 66.2 ± 1.0 | 0.10 ± 0.28 | 103.449 ± 2.324 | 53.915 ± 1.210 | 57.334 ± 1.287 | 0.294 ± 0.000 |
| Round Robin | 5 | 11806.3 ± 102.3 | 3.000 ± 0.026 | 111.5 ± 1.3 | 61.0 ± 0.9 | 0.00 ± 0.00 | 105.941 ± 2.039 | 15.008 ± 0.299 | 95.370 ± 1.839 | 0.887 ± 0.001 |
| CFS-like | 5 | 11771.8 ± 132.9 | 2.991 ± 0.034 | 111.8 ± 1.5 | 62.2 ± 0.6 | 0.00 ± 0.00 | 105.253 ± 2.369 | 21.602 ± 0.527 | 101.577 ± 2.301 | 0.692 ± 0.001 |
| EEVDF | 5 | 11814.7 ± 110.2 | 3.002 ± 0.028 | 111.2 ± 1.6 | 62.0 ± 2.0 | 0.00 ± 0.00 | 106.219 ± 2.298 | 22.502 ± 0.484 | 97.285 ± 2.104 | 0.749 ± 0.000 |

## `baseline` | `weighted` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12071.2 ± 77.9 | 2.947 ± 0.019 | 113.1 ± 1.6 | 64.2 ± 2.0 | 0.00 ± 0.00 | 106.750 ± 2.128 | 10.156 ± 0.225 | 13.456 ± 0.300 | 0.691 ± 0.005 |
| Round Robin | 5 | 12224.4 ± 64.3 | 2.984 ± 0.016 | 110.6 ± 0.9 | 64.0 ± 2.3 | 0.20 ± 0.34 | 110.586 ± 1.348 | 2.189 ± 0.027 | 14.606 ± 0.179 | 0.785 ± 0.000 |
| CFS-like | 5 | 12189.3 ± 72.6 | 2.976 ± 0.018 | 111.1 ± 1.9 | 63.6 ± 2.7 | 0.10 ± 0.28 | 109.778 ± 2.423 | 6.825 ± 0.155 | 21.578 ± 0.477 | 0.919 ± 0.000 |
| EEVDF | 5 | 12160.5 ± 115.9 | 2.969 ± 0.028 | 111.5 ± 2.1 | 65.0 ± 2.3 | 0.20 ± 0.34 | 109.101 ± 2.893 | 6.706 ± 0.176 | 22.093 ± 0.576 | 0.917 ± 0.000 |

## `baseline` | `weighted` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12095.5 ± 95.5 | 2.953 ± 0.023 | 112.5 ± 1.7 | 65.6 ± 1.4 | 0.00 ± 0.00 | 107.596 ± 2.386 | 23.671 ± 0.538 | 26.989 ± 0.614 | 0.480 ± 0.004 |
| Round Robin | 5 | 12176.3 ± 170.5 | 2.973 ± 0.042 | 111.1 ± 1.4 | 65.2 ± 2.7 | 0.10 ± 0.28 | 109.584 ± 2.820 | 4.413 ± 0.111 | 28.381 ± 0.742 | 0.784 ± 0.000 |
| CFS-like | 5 | 12224.6 ± 116.3 | 2.985 ± 0.028 | 110.5 ± 1.7 | 63.2 ± 2.4 | 0.00 ± 0.00 | 110.680 ± 2.628 | 15.507 ± 0.377 | 47.563 ± 1.134 | 0.920 ± 0.000 |
| EEVDF | 5 | 12212.0 ± 136.6 | 2.981 ± 0.033 | 110.8 ± 1.4 | 62.4 ± 1.7 | 0.10 ± 0.28 | 110.193 ± 2.383 | 15.735 ± 0.341 | 47.776 ± 1.051 | 0.918 ± 0.000 |

## `baseline` | `weighted` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 12110.0 ± 97.6 | 2.957 ± 0.024 | 112.4 ± 1.7 | 64.2 ± 1.6 | 0.10 ± 0.28 | 107.752 ± 2.363 | 50.650 ± 1.145 | 53.965 ± 1.221 | 0.342 ± 0.005 |
| Round Robin | 5 | 12234.0 ± 119.0 | 2.987 ± 0.029 | 110.2 ± 1.8 | 66.8 ± 2.0 | 0.00 ± 0.00 | 111.024 ± 2.626 | 7.183 ± 0.165 | 57.481 ± 1.354 | 0.782 ± 0.000 |
| CFS-like | 5 | 12227.1 ± 137.7 | 2.985 ± 0.034 | 110.0 ± 1.2 | 63.0 ± 2.3 | 0.00 ± 0.00 | 111.151 ± 2.291 | 32.443 ± 0.692 | 93.828 ± 1.944 | 0.897 ± 0.001 |
| EEVDF | 5 | 12199.9 ± 149.0 | 2.978 ± 0.036 | 110.9 ± 1.9 | 62.4 ± 2.1 | 0.00 ± 0.00 | 110.025 ± 3.151 | 34.015 ± 0.989 | 92.343 ± 2.641 | 0.895 ± 0.000 |

## `stress` | `bursty` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15076.1 ± 115.0 | 3.997 ± 0.030 | 122.0 ± 0.8 | 69.6 ± 1.4 | 1.00 ± 0.62 | 123.558 ± 1.035 | 15.384 ± 0.101 | 20.542 ± 0.078 | 0.757 ± 0.003 |
| Round Robin | 5 | 15140.0 ± 144.3 | 4.014 ± 0.038 | 120.8 ± 1.0 | 69.4 ± 0.7 | 1.30 ± 0.83 | 125.263 ± 1.753 | 5.143 ± 0.071 | 22.577 ± 0.326 | 0.966 ± 0.000 |
| CFS-like | 5 | 15157.9 ± 140.5 | 4.019 ± 0.037 | 121.1 ± 1.1 | 69.6 ± 1.1 | 1.10 ± 0.52 | 125.220 ± 1.826 | 14.052 ± 0.196 | 27.511 ± 0.405 | 0.886 ± 0.000 |
| EEVDF | 5 | 15148.5 ± 149.3 | 4.016 ± 0.040 | 121.1 ± 1.0 | 68.0 ± 1.5 | 1.00 ± 0.44 | 125.107 ± 1.908 | 13.941 ± 0.202 | 26.823 ± 0.403 | 0.887 ± 0.000 |

## `stress` | `bursty` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15120.3 ± 45.7 | 4.009 ± 0.012 | 121.2 ± 1.9 | 69.8 ± 1.0 | 1.50 ± 1.08 | 124.788 ± 2.187 | 33.792 ± 0.614 | 38.486 ± 0.692 | 0.490 ± 0.006 |
| Round Robin | 5 | 15189.5 ± 88.7 | 4.027 ± 0.024 | 120.5 ± 1.6 | 68.4 ± 1.4 | 1.00 ± 0.44 | 126.070 ± 1.820 | 10.513 ± 0.154 | 46.774 ± 0.670 | 0.950 ± 0.000 |
| CFS-like | 5 | 15161.2 ± 66.6 | 4.019 ± 0.018 | 120.9 ± 0.7 | 69.2 ± 1.0 | 1.50 ± 0.62 | 125.410 ± 0.232 | 28.847 ± 0.026 | 55.888 ± 0.122 | 0.875 ± 0.000 |
| EEVDF | 5 | 15192.1 ± 120.9 | 4.028 ± 0.032 | 120.4 ± 1.1 | 68.2 ± 1.8 | 1.60 ± 0.92 | 126.193 ± 1.840 | 28.764 ± 0.406 | 55.570 ± 0.784 | 0.890 ± 0.001 |

## `stress` | `bursty` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15109.1 ± 143.2 | 4.006 ± 0.038 | 121.6 ± 1.4 | 70.0 ± 1.5 | 1.50 ± 0.98 | 124.229 ± 2.112 | 69.914 ± 1.204 | 74.231 ± 1.320 | 0.330 ± 0.001 |
| Round Robin | 5 | 15289.8 ± 194.3 | 4.053 ± 0.052 | 119.1 ± 1.4 | 68.6 ± 1.1 | 1.30 ± 0.83 | 128.319 ± 3.023 | 20.530 ± 0.486 | 89.689 ± 2.084 | 0.960 ± 0.000 |
| CFS-like | 5 | 15237.0 ± 155.5 | 4.039 ± 0.041 | 119.7 ± 1.4 | 70.0 ± 0.9 | 1.60 ± 0.68 | 127.307 ± 2.203 | 56.471 ± 1.019 | 104.219 ± 1.900 | 0.873 ± 0.001 |
| EEVDF | 5 | 15166.6 ± 94.5 | 4.021 ± 0.025 | 120.5 ± 0.9 | 68.6 ± 1.4 | 1.80 ± 0.71 | 125.907 ± 0.552 | 56.062 ± 0.545 | 100.695 ± 0.528 | 0.869 ± 0.001 |

## `stress` | `homogeneous` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16269.6 ± 114.1 | 3.972 ± 0.028 | 121.3 ± 1.6 | 68.4 ± 1.4 | 1.00 ± 0.62 | 134.172 ± 1.576 | 12.716 ± 0.190 | 16.845 ± 0.254 | 0.815 ± 0.002 |
| Round Robin | 5 | 16385.9 ± 162.5 | 4.000 ± 0.040 | 120.1 ± 1.1 | 69.0 ± 0.9 | 1.80 ± 1.29 | 136.432 ± 1.988 | 2.698 ± 0.041 | 18.060 ± 0.249 | 0.998 ± 0.000 |
| CFS-like | 5 | 16371.5 ± 140.8 | 3.997 ± 0.034 | 120.2 ± 1.4 | 68.4 ± 1.1 | 1.90 ± 0.28 | 136.198 ± 1.264 | 5.567 ± 0.050 | 18.610 ± 0.210 | 0.994 ± 0.000 |
| EEVDF | 5 | 16373.4 ± 164.7 | 3.997 ± 0.040 | 119.9 ± 1.4 | 68.8 ± 1.0 | 1.30 ± 0.83 | 136.648 ± 2.097 | 6.695 ± 0.101 | 18.924 ± 0.279 | 0.992 ± 0.000 |

## `stress` | `homogeneous` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16253.3 ± 102.6 | 3.968 ± 0.025 | 122.1 ± 0.8 | 68.6 ± 0.7 | 1.10 ± 1.55 | 133.157 ± 0.350 | 29.233 ± 0.074 | 33.324 ± 0.085 | 0.539 ± 0.001 |
| Round Robin | 5 | 16374.3 ± 94.2 | 3.998 ± 0.023 | 120.1 ± 1.1 | 70.0 ± 1.8 | 1.10 ± 0.52 | 136.294 ± 0.841 | 5.511 ± 0.062 | 35.249 ± 0.140 | 0.997 ± 0.000 |
| CFS-like | 5 | 16487.3 ± 193.6 | 4.025 ± 0.047 | 119.1 ± 1.8 | 66.6 ± 3.4 | 0.80 ± 0.34 | 138.513 ± 3.340 | 11.141 ± 0.283 | 37.707 ± 0.962 | 0.994 ± 0.000 |
| EEVDF | 5 | 16402.0 ± 94.6 | 4.004 ± 0.023 | 120.3 ± 0.6 | 67.4 ± 2.1 | 0.90 ± 0.81 | 136.349 ± 0.579 | 13.632 ± 0.058 | 36.207 ± 0.159 | 0.991 ± 0.000 |

## `stress` | `homogeneous` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16234.3 ± 60.0 | 3.963 ± 0.015 | 122.0 ± 0.6 | 68.6 ± 1.4 | 1.70 ± 0.56 | 133.095 ± 0.368 | 62.512 ± 0.215 | 66.598 ± 0.225 | 0.366 ± 0.000 |
| Round Robin | 5 | 16386.0 ± 87.0 | 4.000 ± 0.021 | 119.9 ± 0.7 | 70.8 ± 1.0 | 1.30 ± 0.34 | 136.665 ± 0.435 | 8.835 ± 0.039 | 70.832 ± 0.199 | 0.996 ± 0.000 |
| CFS-like | 5 | 16424.8 ± 96.1 | 4.010 ± 0.023 | 119.7 ± 0.7 | 70.0 ± 0.9 | 1.00 ± 0.76 | 137.242 ± 0.459 | 12.879 ± 0.020 | 73.192 ± 0.077 | 0.994 ± 0.000 |
| EEVDF | 5 | 16416.3 ± 147.9 | 4.008 ± 0.036 | 119.4 ± 1.1 | 71.0 ± 2.0 | 1.30 ± 0.56 | 137.539 ± 1.795 | 16.666 ± 0.208 | 70.381 ± 0.937 | 0.992 ± 0.000 |

## `stress` | `mixed_short_long` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15776.3 ± 88.8 | 4.008 ± 0.023 | 123.3 ± 0.9 | 70.2 ± 0.6 | 1.70 ± 0.94 | 127.945 ± 1.592 | 17.817 ± 0.225 | 26.009 ± 0.322 | 0.536 ± 0.000 |
| Round Robin | 5 | 15783.0 ± 94.0 | 4.010 ± 0.024 | 122.9 ± 1.2 | 69.2 ± 0.6 | 1.20 ± 1.13 | 128.409 ± 1.687 | 4.069 ± 0.048 | 34.341 ± 0.455 | 0.915 ± 0.001 |
| CFS-like | 5 | 15829.3 ± 158.7 | 4.022 ± 0.040 | 122.8 ± 1.0 | 70.4 ± 1.4 | 1.90 ± 1.02 | 128.885 ± 2.065 | 5.838 ± 0.082 | 37.209 ± 0.509 | 0.790 ± 0.002 |
| EEVDF | 5 | 15829.7 ± 117.9 | 4.022 ± 0.030 | 122.6 ± 1.4 | 70.2 ± 1.6 | 1.40 ± 0.81 | 129.122 ± 2.338 | 8.335 ± 0.151 | 37.207 ± 0.675 | 0.808 ± 0.001 |

## `stress` | `mixed_short_long` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15835.8 ± 112.5 | 4.023 ± 0.029 | 122.5 ± 1.7 | 70.2 ± 3.0 | 1.50 ± 0.76 | 129.255 ± 2.273 | 36.943 ± 0.858 | 37.963 ± 0.874 | 0.415 ± 0.002 |
| Round Robin | 5 | 15911.7 ± 121.9 | 4.043 ± 0.031 | 121.2 ± 2.1 | 68.8 ± 2.7 | 1.20 ± 0.94 | 131.327 ± 3.002 | 9.007 ± 0.197 | 69.598 ± 1.581 | 0.921 ± 0.000 |
| CFS-like | 5 | 15840.8 ± 122.1 | 4.025 ± 0.031 | 122.2 ± 1.6 | 71.0 ± 0.9 | 1.30 ± 0.56 | 129.656 ± 2.288 | 10.791 ± 0.175 | 74.092 ± 1.270 | 0.784 ± 0.001 |
| EEVDF | 5 | 15839.8 ± 140.8 | 4.024 ± 0.036 | 122.1 ± 1.4 | 70.8 ± 1.0 | 1.80 ± 1.13 | 129.790 ± 2.360 | 13.263 ± 0.237 | 72.638 ± 1.364 | 0.801 ± 0.000 |

## `stress` | `mixed_short_long` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 15859.5 ± 108.6 | 4.029 ± 0.028 | 122.0 ± 2.0 | 69.4 ± 1.1 | 1.20 ± 1.04 | 130.046 ± 2.755 | 67.753 ± 1.435 | 72.054 ± 1.534 | 0.294 ± 0.002 |
| Round Robin | 5 | 15941.8 ± 134.8 | 4.050 ± 0.034 | 120.8 ± 1.9 | 67.4 ± 1.1 | 1.30 ± 1.04 | 132.025 ± 2.878 | 18.847 ± 0.416 | 118.780 ± 2.595 | 0.893 ± 0.001 |
| CFS-like | 5 | 15940.4 ± 116.6 | 4.050 ± 0.030 | 121.2 ± 2.1 | 70.2 ± 1.6 | 1.52 ± 0.48 | 131.521 ± 2.885 | 27.590 ± 0.573 | 126.928 ± 2.778 | 0.696 ± 0.002 |
| EEVDF | 5 | 15961.0 ± 74.5 | 4.055 ± 0.019 | 121.0 ± 2.9 | 69.2 ± 3.2 | 2.00 ± 1.58 | 131.974 ± 3.624 | 28.445 ± 0.737 | 120.751 ± 3.313 | 0.752 ± 0.002 |

## `stress` | `vram_stress` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 34278.5 ± 213.8 | 4.184 ± 0.026 | 124.0 ± 2.4 | 71.6 ± 0.7 | 7.31 ± 1.89 | 276.578 ± 7.041 | 26.276 ± 0.666 | 34.704 ± 0.890 | 0.814 ± 0.001 |
| Round Robin | 5 | 34146.4 ± 337.4 | 4.168 ± 0.041 | 123.9 ± 2.3 | 72.6 ± 0.7 | 5.91 ± 0.81 | 275.735 ± 7.686 | 4.422 ± 0.105 | 34.970 ± 1.007 | 1.000 ± 0.000 |
| CFS-like | 5 | 34159.9 ± 300.5 | 4.170 ± 0.037 | 123.1 ± 2.1 | 71.6 ± 0.7 | 5.30 ± 0.94 | 277.417 ± 6.118 | 17.185 ± 0.379 | 36.839 ± 0.812 | 0.997 ± 0.000 |
| EEVDF | 5 | 34253.6 ± 158.0 | 4.181 ± 0.019 | 123.4 ± 2.4 | 72.2 ± 0.6 | 5.70 ± 1.21 | 277.644 ± 6.280 | 15.378 ± 0.357 | 36.353 ± 0.822 | 0.996 ± 0.000 |

## `stress` | `vram_stress` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 34341.3 ± 270.3 | 4.192 ± 0.033 | 123.8 ± 2.2 | 71.6 ± 1.1 | 5.91 ± 1.02 | 277.537 ± 6.917 | 61.178 ± 1.494 | 69.669 ± 1.663 | 0.539 ± 0.001 |
| Round Robin | 5 | 34339.2 ± 281.1 | 4.192 ± 0.034 | 122.2 ± 1.6 | 72.6 ± 0.7 | 6.51 ± 0.00 | 280.987 ± 5.869 | 7.573 ± 0.135 | 72.209 ± 1.532 | 0.999 ± 0.000 |
| CFS-like | 5 | 34148.6 ± 304.5 | 4.169 ± 0.037 | 123.3 ± 2.3 | 72.6 ± 0.7 | 5.91 ± 2.13 | 277.056 ± 7.559 | 19.664 ± 0.532 | 73.808 ± 2.206 | 0.996 ± 0.000 |
| EEVDF | 5 | 34129.2 ± 405.0 | 4.166 ± 0.049 | 123.6 ± 2.4 | 72.6 ± 0.7 | 6.11 ± 1.02 | 276.095 ± 8.496 | 24.431 ± 0.694 | 73.612 ± 2.279 | 0.995 ± 0.000 |

## `stress` | `vram_stress` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 34027.5 ± 342.7 | 4.154 ± 0.042 | 126.0 ± 1.5 | 72.4 ± 0.7 | 7.31 ± 0.56 | 270.173 ± 5.835 | 126.994 ± 2.715 | 135.214 ± 2.897 | 0.366 ± 0.000 |
| Round Robin | 5 | 33833.8 ± 130.3 | 4.130 ± 0.016 | 124.9 ± 1.0 | 73.4 ± 0.7 | 6.31 ± 0.56 | 270.877 ± 3.218 | 12.551 ± 0.184 | 137.210 ± 2.506 | 0.999 ± 0.000 |
| CFS-like | 5 | 33846.4 ± 334.7 | 4.132 ± 0.041 | 125.1 ± 1.5 | 73.4 ± 0.7 | 5.81 ± 0.71 | 270.582 ± 5.673 | 18.847 ± 0.355 | 138.184 ± 3.086 | 0.997 ± 0.000 |
| EEVDF | 5 | 33899.5 ± 299.3 | 4.138 ± 0.037 | 124.7 ± 1.8 | 73.4 ± 0.7 | 6.31 ± 0.34 | 271.892 ± 6.096 | 27.329 ± 0.623 | 140.199 ± 3.020 | 0.995 ± 0.000 |

## `stress` | `weighted` | concurrency=4 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16318.8 ± 175.3 | 3.984 ± 0.043 | 121.7 ± 0.8 | 69.0 ± 1.5 | 1.30 ± 1.21 | 134.048 ± 2.012 | 12.683 ± 0.190 | 16.804 ± 0.250 | 0.689 ± 0.000 |
| Round Robin | 5 | 16467.4 ± 237.8 | 4.020 ± 0.058 | 119.9 ± 1.3 | 70.0 ± 2.0 | 2.30 ± 0.83 | 137.344 ± 3.395 | 2.716 ± 0.068 | 18.177 ± 0.451 | 0.785 ± 0.000 |
| CFS-like | 5 | 16444.6 ± 187.7 | 4.015 ± 0.046 | 120.1 ± 0.5 | 68.4 ± 1.4 | 1.50 ± 0.76 | 136.926 ± 2.155 | 8.503 ± 0.151 | 27.014 ± 0.658 | 0.918 ± 0.001 |
| EEVDF | 5 | 16407.5 ± 168.4 | 4.006 ± 0.041 | 120.5 ± 0.9 | 69.6 ± 2.3 | 1.20 ± 0.34 | 136.123 ± 2.056 | 8.394 ± 0.127 | 27.516 ± 0.428 | 0.918 ± 0.000 |

## `stress` | `weighted` | concurrency=8 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16376.4 ± 251.9 | 3.998 ± 0.062 | 121.2 ± 1.1 | 68.4 ± 1.4 | 1.00 ± 0.88 | 135.193 ± 3.140 | 29.691 ± 0.676 | 33.863 ± 0.765 | 0.482 ± 0.001 |
| Round Robin | 5 | 16458.8 ± 183.9 | 4.018 ± 0.045 | 119.8 ± 1.5 | 68.4 ± 3.1 | 0.70 ± 0.56 | 137.441 ± 2.381 | 5.548 ± 0.095 | 35.575 ± 0.599 | 0.784 ± 0.000 |
| CFS-like | 5 | 16521.0 ± 241.7 | 4.033 ± 0.059 | 118.7 ± 1.4 | 68.8 ± 1.6 | 1.10 ± 0.81 | 139.198 ± 3.332 | 19.565 ± 0.477 | 59.833 ± 1.432 | 0.919 ± 0.000 |
| EEVDF | 5 | 16532.5 ± 257.0 | 4.036 ± 0.063 | 118.9 ± 1.2 | 67.0 ± 1.2 | 1.00 ± 0.62 | 139.034 ± 3.187 | 19.876 ± 0.450 | 60.322 ± 1.366 | 0.917 ± 0.000 |

## `stress` | `weighted` | concurrency=16 (`env=final`)

| Policy | n | Energy (J) | J/tok | Mean P (W) | Peak T (°C) | Throttle (s) | Makespan (s) | TTFT p95 (s) | Lat p95 (s) | Jain (TP) |
| :--- | -: | -: | -: | -: | -: | -: | -: | -: | -: | -: |
| FIFO | 5 | 16331.9 ± 156.9 | 3.987 ± 0.038 | 121.9 ± 1.2 | 69.0 ± 2.3 | 1.50 ± 0.44 | 134.040 ± 1.835 | 63.005 ± 0.881 | 67.140 ± 0.956 | 0.345 ± 0.001 |
| Round Robin | 5 | 16472.4 ± 174.8 | 4.022 ± 0.043 | 119.3 ± 1.4 | 71.2 ± 1.0 | 1.30 ± 0.56 | 138.145 ± 2.299 | 8.933 ± 0.143 | 71.547 ± 1.183 | 0.782 ± 0.000 |
| CFS-like | 5 | 16468.2 ± 165.7 | 4.021 ± 0.040 | 119.3 ± 1.2 | 69.4 ± 1.4 | 1.50 ± 0.76 | 138.082 ± 1.795 | 40.232 ± 0.541 | 116.715 ± 1.506 | 0.896 ± 0.001 |
| EEVDF | 5 | 16470.9 ± 154.2 | 4.021 ± 0.038 | 119.8 ± 1.0 | 70.6 ± 1.1 | 1.20 ± 0.83 | 137.534 ± 1.809 | 42.541 ± 0.554 | 115.553 ± 1.520 | 0.894 ± 0.000 |

## Paired Comparisons vs. FIFO (Key Metrics)

| Model | Workload | C | Policy | Metric | % vs FIFO | Paired t p-val | Wilcoxon p-val |
| :--- | :--- | -: | :--- | :--- | -: | -: | -: |
| baseline | bursty | 4 | CFS-like | `total_energy_j` | +0.73% | 0.0001 | 0.0625 |
| baseline | bursty | 4 | CFS-like | `makespan_s` | +1.99% | 0.0001 | 0.0625 |
| baseline | bursty | 4 | CFS-like | `ttft_p95_s` | -8.28% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | CFS-like | `latency_p95_s` | +34.79% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | CFS-like | `jain_throughput` | +16.67% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | CFS-like | `total_energy_j` | +1.19% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | CFS-like | `makespan_s` | +2.62% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | CFS-like | `ttft_p95_s` | -13.18% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | CFS-like | `latency_p95_s` | +48.58% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | CFS-like | `jain_throughput` | +77.70% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | CFS-like | `total_energy_j` | +0.92% | 0.0003 | 0.0625 |
| baseline | bursty | 16 | CFS-like | `makespan_s` | +2.37% | 0.0004 | 0.0625 |
| baseline | bursty | 16 | CFS-like | `ttft_p95_s` | -19.51% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | CFS-like | `latency_p95_s` | +40.11% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | CFS-like | `jain_throughput` | +164.09% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | CFS-like | `total_energy_j` | +0.57% | 0.0693 | 0.1250 |
| baseline | homogeneous | 4 | CFS-like | `makespan_s` | +1.71% | 0.0380 | 0.1250 |
| baseline | homogeneous | 4 | CFS-like | `ttft_p95_s` | -55.93% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | CFS-like | `latency_p95_s` | +11.07% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | CFS-like | `jain_throughput` | +21.95% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | CFS-like | `total_energy_j` | +1.20% | 0.0287 | 0.0625 |
| baseline | homogeneous | 8 | CFS-like | `makespan_s` | +3.61% | 0.0154 | 0.0625 |
| baseline | homogeneous | 8 | CFS-like | `ttft_p95_s` | -62.16% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | CFS-like | `latency_p95_s` | +12.59% | 0.0002 | 0.0625 |
| baseline | homogeneous | 8 | CFS-like | `jain_throughput` | +84.03% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | CFS-like | `total_energy_j` | +1.36% | 0.0034 | 0.0625 |
| baseline | homogeneous | 16 | CFS-like | `makespan_s` | +3.96% | 0.0036 | 0.0625 |
| baseline | homogeneous | 16 | CFS-like | `ttft_p95_s` | -79.23% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | CFS-like | `latency_p95_s` | +10.92% | 0.0001 | 0.0625 |
| baseline | homogeneous | 16 | CFS-like | `jain_throughput` | +171.46% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | CFS-like | `total_energy_j` | +0.39% | 0.3609 | 0.4375 |
| baseline | mixed_short_long | 4 | CFS-like | `makespan_s` | +1.06% | 0.2958 | 0.6250 |
| baseline | mixed_short_long | 4 | CFS-like | `ttft_p95_s` | -67.32% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | CFS-like | `latency_p95_s` | +43.68% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | CFS-like | `jain_throughput` | +47.03% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | CFS-like | `total_energy_j` | +1.10% | 0.0007 | 0.0625 |
| baseline | mixed_short_long | 8 | CFS-like | `makespan_s` | +2.63% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | CFS-like | `ttft_p95_s` | -70.42% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | CFS-like | `latency_p95_s` | +101.23% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | CFS-like | `jain_throughput` | +87.67% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | CFS-like | `total_energy_j` | +0.83% | 0.0125 | 0.0625 |
| baseline | mixed_short_long | 16 | CFS-like | `makespan_s` | +1.74% | 0.0312 | 0.0625 |
| baseline | mixed_short_long | 16 | CFS-like | `ttft_p95_s` | -59.93% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | CFS-like | `latency_p95_s` | +77.17% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | CFS-like | `jain_throughput` | +135.63% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | CFS-like | `total_energy_j` | +0.98% | 0.0028 | 0.0625 |
| baseline | weighted | 4 | CFS-like | `makespan_s` | +2.84% | 0.0118 | 0.0625 |
| baseline | weighted | 4 | CFS-like | `ttft_p95_s` | -32.80% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | CFS-like | `latency_p95_s` | +60.36% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | CFS-like | `jain_throughput` | +32.85% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | CFS-like | `total_energy_j` | +1.07% | 0.0002 | 0.0625 |
| baseline | weighted | 8 | CFS-like | `makespan_s` | +2.87% | 0.0001 | 0.0625 |
| baseline | weighted | 8 | CFS-like | `ttft_p95_s` | -34.49% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | CFS-like | `latency_p95_s` | +76.23% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | CFS-like | `jain_throughput` | +91.42% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | CFS-like | `total_energy_j` | +0.97% | 0.1443 | 0.1250 |
| baseline | weighted | 16 | CFS-like | `makespan_s` | +3.15% | 0.0681 | 0.1250 |
| baseline | weighted | 16 | CFS-like | `ttft_p95_s` | -35.95% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | CFS-like | `latency_p95_s` | +73.87% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | CFS-like | `jain_throughput` | +161.93% | 0.0000 | 0.0625 |
| stress | bursty | 4 | CFS-like | `total_energy_j` | +0.54% | 0.0232 | 0.0625 |
| stress | bursty | 4 | CFS-like | `makespan_s` | +1.35% | 0.0059 | 0.0625 |
| stress | bursty | 4 | CFS-like | `ttft_p95_s` | -8.66% | 0.0000 | 0.0625 |
| stress | bursty | 4 | CFS-like | `latency_p95_s` | +33.93% | 0.0000 | 0.0625 |
| stress | bursty | 4 | CFS-like | `jain_throughput` | +17.13% | 0.0000 | 0.0625 |
| stress | bursty | 8 | CFS-like | `total_energy_j` | +0.27% | 0.2039 | 0.3125 |
| stress | bursty | 8 | CFS-like | `makespan_s` | +0.50% | 0.4587 | 0.6250 |
| stress | bursty | 8 | CFS-like | `ttft_p95_s` | -14.63% | 0.0000 | 0.0625 |
| stress | bursty | 8 | CFS-like | `latency_p95_s` | +45.22% | 0.0000 | 0.0625 |
| stress | bursty | 8 | CFS-like | `jain_throughput` | +78.52% | 0.0000 | 0.0625 |
| stress | bursty | 16 | CFS-like | `total_energy_j` | +0.85% | 0.0260 | 0.0625 |
| stress | bursty | 16 | CFS-like | `makespan_s` | +2.48% | 0.0337 | 0.0625 |
| stress | bursty | 16 | CFS-like | `ttft_p95_s` | -19.23% | 0.0000 | 0.0625 |
| stress | bursty | 16 | CFS-like | `latency_p95_s` | +40.40% | 0.0000 | 0.0625 |
| stress | bursty | 16 | CFS-like | `jain_throughput` | +164.41% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | CFS-like | `total_energy_j` | +0.63% | 0.0640 | 0.1250 |
| stress | homogeneous | 4 | CFS-like | `makespan_s` | +1.51% | 0.0464 | 0.1250 |
| stress | homogeneous | 4 | CFS-like | `ttft_p95_s` | -56.22% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | CFS-like | `latency_p95_s` | +10.48% | 0.0002 | 0.0625 |
| stress | homogeneous | 4 | CFS-like | `jain_throughput` | +21.90% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | CFS-like | `total_energy_j` | +1.44% | 0.0043 | 0.0625 |
| stress | homogeneous | 8 | CFS-like | `makespan_s` | +4.02% | 0.0134 | 0.0625 |
| stress | homogeneous | 8 | CFS-like | `ttft_p95_s` | -61.89% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | CFS-like | `latency_p95_s` | +13.15% | 0.0003 | 0.0625 |
| stress | homogeneous | 8 | CFS-like | `jain_throughput` | +84.36% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | CFS-like | `total_energy_j` | +1.17% | 0.0003 | 0.0625 |
| stress | homogeneous | 16 | CFS-like | `makespan_s` | +3.12% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | CFS-like | `ttft_p95_s` | -79.40% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | CFS-like | `latency_p95_s` | +9.90% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | CFS-like | `jain_throughput` | +171.83% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | CFS-like | `total_energy_j` | +0.34% | 0.1843 | 0.1875 |
| stress | mixed_short_long | 4 | CFS-like | `makespan_s` | +0.73% | 0.0500 | 0.0625 |
| stress | mixed_short_long | 4 | CFS-like | `ttft_p95_s` | -67.23% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | CFS-like | `latency_p95_s` | +43.07% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | CFS-like | `jain_throughput` | +47.58% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | CFS-like | `total_energy_j` | +0.03% | 0.8798 | 0.8125 |
| stress | mixed_short_long | 8 | CFS-like | `makespan_s` | +0.31% | 0.4751 | 0.6250 |
| stress | mixed_short_long | 8 | CFS-like | `ttft_p95_s` | -70.79% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | CFS-like | `latency_p95_s` | +95.17% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | CFS-like | `jain_throughput` | +89.10% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | CFS-like | `total_energy_j` | +0.51% | 0.0103 | 0.0625 |
| stress | mixed_short_long | 16 | CFS-like | `makespan_s` | +1.13% | 0.0704 | 0.1250 |
| stress | mixed_short_long | 16 | CFS-like | `ttft_p95_s` | -59.28% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | CFS-like | `latency_p95_s` | +76.16% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | CFS-like | `jain_throughput` | +136.63% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | CFS-like | `total_energy_j` | -0.35% | 0.1882 | 0.0625 |
| stress | vram_stress | 4 | CFS-like | `makespan_s` | +0.30% | 0.3119 | 0.4375 |
| stress | vram_stress | 4 | CFS-like | `ttft_p95_s` | -34.60% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | CFS-like | `latency_p95_s` | +6.15% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | CFS-like | `jain_throughput` | +22.37% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | CFS-like | `total_energy_j` | -0.56% | 0.0599 | 0.0625 |
| stress | vram_stress | 8 | CFS-like | `makespan_s` | -0.17% | 0.8324 | 0.6250 |
| stress | vram_stress | 8 | CFS-like | `ttft_p95_s` | -67.86% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | CFS-like | `latency_p95_s` | +5.94% | 0.0016 | 0.0625 |
| stress | vram_stress | 8 | CFS-like | `jain_throughput` | +84.82% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | CFS-like | `total_energy_j` | -0.53% | 0.3155 | 0.4375 |
| stress | vram_stress | 16 | CFS-like | `makespan_s` | +0.15% | 0.9075 | 0.6250 |
| stress | vram_stress | 16 | CFS-like | `ttft_p95_s` | -85.16% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | CFS-like | `latency_p95_s` | +2.20% | 0.1448 | 0.1250 |
| stress | vram_stress | 16 | CFS-like | `jain_throughput` | +172.46% | 0.0000 | 0.0625 |
| stress | weighted | 4 | CFS-like | `total_energy_j` | +0.77% | 0.0123 | 0.0625 |
| stress | weighted | 4 | CFS-like | `makespan_s` | +2.15% | 0.0059 | 0.0625 |
| stress | weighted | 4 | CFS-like | `ttft_p95_s` | -32.96% | 0.0000 | 0.0625 |
| stress | weighted | 4 | CFS-like | `latency_p95_s` | +60.76% | 0.0000 | 0.0625 |
| stress | weighted | 4 | CFS-like | `jain_throughput` | +33.28% | 0.0000 | 0.0625 |
| stress | weighted | 8 | CFS-like | `total_energy_j` | +0.88% | 0.0034 | 0.0625 |
| stress | weighted | 8 | CFS-like | `makespan_s` | +2.96% | 0.0020 | 0.0625 |
| stress | weighted | 8 | CFS-like | `ttft_p95_s` | -34.11% | 0.0000 | 0.0625 |
| stress | weighted | 8 | CFS-like | `latency_p95_s` | +76.69% | 0.0000 | 0.0625 |
| stress | weighted | 8 | CFS-like | `jain_throughput` | +90.77% | 0.0000 | 0.0625 |
| stress | weighted | 16 | CFS-like | `total_energy_j` | +0.83% | 0.0004 | 0.0625 |
| stress | weighted | 16 | CFS-like | `makespan_s` | +3.02% | 0.0000 | 0.0625 |
| stress | weighted | 16 | CFS-like | `ttft_p95_s` | -36.15% | 0.0000 | 0.0625 |
| stress | weighted | 16 | CFS-like | `latency_p95_s` | +73.84% | 0.0000 | 0.0625 |
| stress | weighted | 16 | CFS-like | `jain_throughput` | +159.58% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | EEVDF | `total_energy_j` | +0.56% | 0.0064 | 0.0625 |
| baseline | bursty | 4 | EEVDF | `makespan_s` | +1.77% | 0.0002 | 0.0625 |
| baseline | bursty | 4 | EEVDF | `ttft_p95_s` | -9.13% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | EEVDF | `latency_p95_s` | +31.00% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | EEVDF | `jain_throughput` | +16.76% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | EEVDF | `total_energy_j` | +1.25% | 0.0155 | 0.0625 |
| baseline | bursty | 8 | EEVDF | `makespan_s` | +3.11% | 0.0137 | 0.0625 |
| baseline | bursty | 8 | EEVDF | `ttft_p95_s` | -13.38% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | EEVDF | `latency_p95_s` | +47.38% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | EEVDF | `jain_throughput` | +80.81% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | EEVDF | `total_energy_j` | +1.09% | 0.0002 | 0.0625 |
| baseline | bursty | 16 | EEVDF | `makespan_s` | +2.58% | 0.0001 | 0.0625 |
| baseline | bursty | 16 | EEVDF | `ttft_p95_s` | -19.24% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | EEVDF | `latency_p95_s` | +37.12% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | EEVDF | `jain_throughput` | +162.73% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | EEVDF | `total_energy_j` | +0.42% | 0.3312 | 0.6250 |
| baseline | homogeneous | 4 | EEVDF | `makespan_s` | +2.04% | 0.0003 | 0.0625 |
| baseline | homogeneous | 4 | EEVDF | `ttft_p95_s` | -47.13% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | EEVDF | `latency_p95_s` | +12.65% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | EEVDF | `jain_throughput` | +21.70% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | EEVDF | `total_energy_j` | +1.35% | 0.0117 | 0.0625 |
| baseline | homogeneous | 8 | EEVDF | `makespan_s` | +3.79% | 0.0113 | 0.0625 |
| baseline | homogeneous | 8 | EEVDF | `ttft_p95_s` | -52.86% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | EEVDF | `latency_p95_s` | +10.13% | 0.0003 | 0.0625 |
| baseline | homogeneous | 8 | EEVDF | `jain_throughput` | +83.53% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | EEVDF | `total_energy_j` | +1.52% | 0.0014 | 0.0625 |
| baseline | homogeneous | 16 | EEVDF | `makespan_s` | +4.04% | 0.0021 | 0.0625 |
| baseline | homogeneous | 16 | EEVDF | `ttft_p95_s` | -73.08% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | EEVDF | `latency_p95_s` | +6.76% | 0.0008 | 0.0625 |
| baseline | homogeneous | 16 | EEVDF | `jain_throughput` | +170.96% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | EEVDF | `total_energy_j` | +0.51% | 0.2232 | 0.4375 |
| baseline | mixed_short_long | 4 | EEVDF | `makespan_s` | +1.16% | 0.2935 | 0.4375 |
| baseline | mixed_short_long | 4 | EEVDF | `ttft_p95_s` | -53.17% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | EEVDF | `latency_p95_s` | +43.71% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | EEVDF | `jain_throughput` | +50.31% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | EEVDF | `total_energy_j` | +0.93% | 0.0004 | 0.0625 |
| baseline | mixed_short_long | 8 | EEVDF | `makespan_s` | +2.54% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | EEVDF | `ttft_p95_s` | -63.53% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | EEVDF | `latency_p95_s` | +96.66% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | EEVDF | `jain_throughput` | +91.61% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | EEVDF | `total_energy_j` | +1.19% | 0.0001 | 0.0625 |
| baseline | mixed_short_long | 16 | EEVDF | `makespan_s` | +2.68% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | EEVDF | `ttft_p95_s` | -58.26% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | EEVDF | `latency_p95_s` | +69.68% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | EEVDF | `jain_throughput` | +155.14% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | EEVDF | `total_energy_j` | +0.74% | 0.0709 | 0.1250 |
| baseline | weighted | 4 | EEVDF | `makespan_s` | +2.20% | 0.0754 | 0.1250 |
| baseline | weighted | 4 | EEVDF | `ttft_p95_s` | -33.97% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | EEVDF | `latency_p95_s` | +64.19% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | EEVDF | `jain_throughput` | +32.68% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | EEVDF | `total_energy_j` | +0.96% | 0.0047 | 0.0625 |
| baseline | weighted | 8 | EEVDF | `makespan_s` | +2.41% | 0.0036 | 0.0625 |
| baseline | weighted | 8 | EEVDF | `ttft_p95_s` | -33.53% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | EEVDF | `latency_p95_s` | +77.02% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | EEVDF | `jain_throughput` | +91.07% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | EEVDF | `total_energy_j` | +0.74% | 0.0526 | 0.1250 |
| baseline | weighted | 16 | EEVDF | `makespan_s` | +2.11% | 0.0663 | 0.1250 |
| baseline | weighted | 16 | EEVDF | `ttft_p95_s` | -32.84% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | EEVDF | `latency_p95_s` | +71.12% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | EEVDF | `jain_throughput` | +161.32% | 0.0000 | 0.0625 |
| stress | bursty | 4 | EEVDF | `total_energy_j` | +0.48% | 0.0669 | 0.1250 |
| stress | bursty | 4 | EEVDF | `makespan_s` | +1.25% | 0.0109 | 0.0625 |
| stress | bursty | 4 | EEVDF | `ttft_p95_s` | -9.38% | 0.0000 | 0.0625 |
| stress | bursty | 4 | EEVDF | `latency_p95_s` | +30.58% | 0.0000 | 0.0625 |
| stress | bursty | 4 | EEVDF | `jain_throughput` | +17.24% | 0.0000 | 0.0625 |
| stress | bursty | 8 | EEVDF | `total_energy_j` | +0.47% | 0.1561 | 0.1875 |
| stress | bursty | 8 | EEVDF | `makespan_s` | +1.13% | 0.2489 | 0.3125 |
| stress | bursty | 8 | EEVDF | `ttft_p95_s` | -14.88% | 0.0001 | 0.0625 |
| stress | bursty | 8 | EEVDF | `latency_p95_s` | +44.39% | 0.0000 | 0.0625 |
| stress | bursty | 8 | EEVDF | `jain_throughput` | +81.66% | 0.0000 | 0.0625 |
| stress | bursty | 16 | EEVDF | `total_energy_j` | +0.38% | 0.3119 | 0.3125 |
| stress | bursty | 16 | EEVDF | `makespan_s` | +1.35% | 0.0719 | 0.1250 |
| stress | bursty | 16 | EEVDF | `ttft_p95_s` | -19.81% | 0.0000 | 0.0625 |
| stress | bursty | 16 | EEVDF | `latency_p95_s` | +35.65% | 0.0000 | 0.0625 |
| stress | bursty | 16 | EEVDF | `jain_throughput` | +163.42% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | EEVDF | `total_energy_j` | +0.64% | 0.0606 | 0.0625 |
| stress | homogeneous | 4 | EEVDF | `makespan_s` | +1.85% | 0.0651 | 0.1250 |
| stress | homogeneous | 4 | EEVDF | `ttft_p95_s` | -47.35% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | EEVDF | `latency_p95_s` | +12.34% | 0.0002 | 0.0625 |
| stress | homogeneous | 4 | EEVDF | `jain_throughput` | +21.64% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | EEVDF | `total_energy_j` | +0.91% | 0.0003 | 0.0625 |
| stress | homogeneous | 8 | EEVDF | `makespan_s` | +2.40% | 0.0001 | 0.0625 |
| stress | homogeneous | 8 | EEVDF | `ttft_p95_s` | -53.37% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | EEVDF | `latency_p95_s` | +8.65% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | EEVDF | `jain_throughput` | +83.86% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | EEVDF | `total_energy_j` | +1.12% | 0.0087 | 0.0625 |
| stress | homogeneous | 16 | EEVDF | `makespan_s` | +3.34% | 0.0020 | 0.0625 |
| stress | homogeneous | 16 | EEVDF | `ttft_p95_s` | -73.34% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | EEVDF | `latency_p95_s` | +5.68% | 0.0003 | 0.0625 |
| stress | homogeneous | 16 | EEVDF | `jain_throughput` | +171.42% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | EEVDF | `total_energy_j` | +0.34% | 0.1040 | 0.1250 |
| stress | mixed_short_long | 4 | EEVDF | `makespan_s` | +0.92% | 0.0915 | 0.0625 |
| stress | mixed_short_long | 4 | EEVDF | `ttft_p95_s` | -53.22% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | EEVDF | `latency_p95_s` | +43.06% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | EEVDF | `jain_throughput` | +50.85% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | EEVDF | `total_energy_j` | +0.02% | 0.9189 | 0.6250 |
| stress | mixed_short_long | 8 | EEVDF | `makespan_s` | +0.41% | 0.4672 | 0.6250 |
| stress | mixed_short_long | 8 | EEVDF | `ttft_p95_s` | -64.10% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | EEVDF | `latency_p95_s` | +91.34% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | EEVDF | `jain_throughput` | +93.20% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | EEVDF | `total_energy_j` | +0.64% | 0.1013 | 0.0625 |
| stress | mixed_short_long | 16 | EEVDF | `makespan_s` | +1.48% | 0.2362 | 0.1875 |
| stress | mixed_short_long | 16 | EEVDF | `ttft_p95_s` | -58.02% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | EEVDF | `latency_p95_s` | +67.58% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | EEVDF | `jain_throughput` | +155.61% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | EEVDF | `total_energy_j` | -0.07% | 0.4894 | 0.6250 |
| stress | vram_stress | 4 | EEVDF | `makespan_s` | +0.39% | 0.1196 | 0.1250 |
| stress | vram_stress | 4 | EEVDF | `ttft_p95_s` | -41.48% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | EEVDF | `latency_p95_s` | +4.75% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | EEVDF | `jain_throughput` | +22.33% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | EEVDF | `total_energy_j` | -0.62% | 0.0675 | 0.0625 |
| stress | vram_stress | 8 | EEVDF | `makespan_s` | -0.52% | 0.5388 | 0.8125 |
| stress | vram_stress | 8 | EEVDF | `ttft_p95_s` | -60.07% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | EEVDF | `latency_p95_s` | +5.66% | 0.0019 | 0.0625 |
| stress | vram_stress | 8 | EEVDF | `jain_throughput` | +84.55% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | EEVDF | `total_energy_j` | -0.38% | 0.2700 | 0.4375 |
| stress | vram_stress | 16 | EEVDF | `makespan_s` | +0.64% | 0.5380 | 0.4375 |
| stress | vram_stress | 16 | EEVDF | `ttft_p95_s` | -78.48% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | EEVDF | `latency_p95_s` | +3.69% | 0.0324 | 0.0625 |
| stress | vram_stress | 16 | EEVDF | `jain_throughput` | +171.83% | 0.0000 | 0.0625 |
| stress | weighted | 4 | EEVDF | `total_energy_j` | +0.54% | 0.0001 | 0.0625 |
| stress | weighted | 4 | EEVDF | `makespan_s` | +1.55% | 0.0000 | 0.0625 |
| stress | weighted | 4 | EEVDF | `ttft_p95_s` | -33.82% | 0.0000 | 0.0625 |
| stress | weighted | 4 | EEVDF | `latency_p95_s` | +63.74% | 0.0000 | 0.0625 |
| stress | weighted | 4 | EEVDF | `jain_throughput` | +33.17% | 0.0000 | 0.0625 |
| stress | weighted | 8 | EEVDF | `total_energy_j` | +0.95% | 0.0027 | 0.0625 |
| stress | weighted | 8 | EEVDF | `makespan_s` | +2.84% | 0.0017 | 0.0625 |
| stress | weighted | 8 | EEVDF | `ttft_p95_s` | -33.06% | 0.0000 | 0.0625 |
| stress | weighted | 8 | EEVDF | `latency_p95_s` | +78.13% | 0.0000 | 0.0625 |
| stress | weighted | 8 | EEVDF | `jain_throughput` | +90.41% | 0.0000 | 0.0625 |
| stress | weighted | 16 | EEVDF | `total_energy_j` | +0.85% | 0.0024 | 0.0625 |
| stress | weighted | 16 | EEVDF | `makespan_s` | +2.61% | 0.0004 | 0.0625 |
| stress | weighted | 16 | EEVDF | `ttft_p95_s` | -32.48% | 0.0000 | 0.0625 |
| stress | weighted | 16 | EEVDF | `latency_p95_s` | +72.11% | 0.0000 | 0.0625 |
| stress | weighted | 16 | EEVDF | `jain_throughput` | +159.10% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `total_energy_j` | +0.62% | 0.0048 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `makespan_s` | +1.83% | 0.0002 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `ttft_p95_s` | -66.49% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `latency_p95_s` | +10.38% | 0.0000 | 0.0625 |
| baseline | bursty | 4 | Round Robin | `jain_throughput` | +27.13% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `total_energy_j` | +0.97% | 0.0006 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `makespan_s` | +2.39% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `ttft_p95_s` | -68.36% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `latency_p95_s` | +23.18% | 0.0000 | 0.0625 |
| baseline | bursty | 8 | Round Robin | `jain_throughput` | +93.23% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `total_energy_j` | +1.06% | 0.0014 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `makespan_s` | +2.49% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `ttft_p95_s` | -70.84% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `latency_p95_s` | +19.70% | 0.0000 | 0.0625 |
| baseline | bursty | 16 | Round Robin | `jain_throughput` | +190.54% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | Round Robin | `total_energy_j` | +0.68% | 0.0059 | 0.0625 |
| baseline | homogeneous | 4 | Round Robin | `makespan_s` | +2.11% | 0.0005 | 0.0625 |
| baseline | homogeneous | 4 | Round Robin | `ttft_p95_s` | -78.62% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | Round Robin | `latency_p95_s` | +7.64% | 0.0000 | 0.0625 |
| baseline | homogeneous | 4 | Round Robin | `jain_throughput` | +22.43% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `total_energy_j` | +1.12% | 0.0228 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `makespan_s` | +3.29% | 0.0180 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `ttft_p95_s` | -81.04% | 0.0000 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `latency_p95_s` | +6.96% | 0.0013 | 0.0625 |
| baseline | homogeneous | 8 | Round Robin | `jain_throughput` | +84.70% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | Round Robin | `total_energy_j` | +1.35% | 0.0227 | 0.0625 |
| baseline | homogeneous | 16 | Round Robin | `makespan_s` | +3.67% | 0.0148 | 0.0625 |
| baseline | homogeneous | 16 | Round Robin | `ttft_p95_s` | -85.72% | 0.0000 | 0.0625 |
| baseline | homogeneous | 16 | Round Robin | `latency_p95_s` | +7.45% | 0.0011 | 0.0625 |
| baseline | homogeneous | 16 | Round Robin | `jain_throughput` | +172.22% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | Round Robin | `total_energy_j` | +0.38% | 0.2895 | 0.6250 |
| baseline | mixed_short_long | 4 | Round Robin | `makespan_s` | +0.79% | 0.4065 | 0.6250 |
| baseline | mixed_short_long | 4 | Round Robin | `ttft_p95_s` | -77.12% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | Round Robin | `latency_p95_s` | +32.96% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 4 | Round Robin | `jain_throughput` | +70.35% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `total_energy_j` | +0.93% | 0.0005 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `makespan_s` | +2.56% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `ttft_p95_s` | -75.39% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `latency_p95_s` | +86.34% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 8 | Round Robin | `jain_throughput` | +120.45% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | Round Robin | `total_energy_j` | +1.12% | 0.0002 | 0.0625 |
| baseline | mixed_short_long | 16 | Round Robin | `makespan_s` | +2.41% | 0.0026 | 0.0625 |
| baseline | mixed_short_long | 16 | Round Robin | `ttft_p95_s` | -72.16% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | Round Robin | `latency_p95_s` | +66.34% | 0.0000 | 0.0625 |
| baseline | mixed_short_long | 16 | Round Robin | `jain_throughput` | +202.04% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `total_energy_j` | +1.27% | 0.0170 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `makespan_s` | +3.59% | 0.0161 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `ttft_p95_s` | -78.45% | 0.0000 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `latency_p95_s` | +8.55% | 0.0005 | 0.0625 |
| baseline | weighted | 4 | Round Robin | `jain_throughput` | +13.49% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | Round Robin | `total_energy_j` | +0.67% | 0.1385 | 0.1875 |
| baseline | weighted | 8 | Round Robin | `makespan_s` | +1.85% | 0.0927 | 0.1250 |
| baseline | weighted | 8 | Round Robin | `ttft_p95_s` | -81.36% | 0.0000 | 0.0625 |
| baseline | weighted | 8 | Round Robin | `latency_p95_s` | +5.16% | 0.0030 | 0.0625 |
| baseline | weighted | 8 | Round Robin | `jain_throughput` | +63.10% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `total_energy_j` | +1.02% | 0.0006 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `makespan_s` | +3.04% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `ttft_p95_s` | -85.82% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `latency_p95_s` | +6.51% | 0.0000 | 0.0625 |
| baseline | weighted | 16 | Round Robin | `jain_throughput` | +128.36% | 0.0000 | 0.0625 |
| stress | bursty | 4 | Round Robin | `total_energy_j` | +0.42% | 0.0485 | 0.0625 |
| stress | bursty | 4 | Round Robin | `makespan_s` | +1.38% | 0.0045 | 0.0625 |
| stress | bursty | 4 | Round Robin | `ttft_p95_s` | -66.57% | 0.0000 | 0.0625 |
| stress | bursty | 4 | Round Robin | `latency_p95_s` | +9.91% | 0.0000 | 0.0625 |
| stress | bursty | 4 | Round Robin | `jain_throughput` | +27.65% | 0.0000 | 0.0625 |
| stress | bursty | 8 | Round Robin | `total_energy_j` | +0.46% | 0.0860 | 0.1250 |
| stress | bursty | 8 | Round Robin | `makespan_s` | +1.03% | 0.1697 | 0.3125 |
| stress | bursty | 8 | Round Robin | `ttft_p95_s` | -68.89% | 0.0000 | 0.0625 |
| stress | bursty | 8 | Round Robin | `latency_p95_s` | +21.54% | 0.0000 | 0.0625 |
| stress | bursty | 8 | Round Robin | `jain_throughput` | +93.83% | 0.0000 | 0.0625 |
| stress | bursty | 16 | Round Robin | `total_energy_j` | +1.20% | 0.0047 | 0.0625 |
| stress | bursty | 16 | Round Robin | `makespan_s` | +3.29% | 0.0086 | 0.0625 |
| stress | bursty | 16 | Round Robin | `ttft_p95_s` | -70.64% | 0.0000 | 0.0625 |
| stress | bursty | 16 | Round Robin | `latency_p95_s` | +20.83% | 0.0000 | 0.0625 |
| stress | bursty | 16 | Round Robin | `jain_throughput` | +190.80% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | Round Robin | `total_energy_j` | +0.71% | 0.0436 | 0.0625 |
| stress | homogeneous | 4 | Round Robin | `makespan_s` | +1.69% | 0.0925 | 0.1250 |
| stress | homogeneous | 4 | Round Robin | `ttft_p95_s` | -78.78% | 0.0000 | 0.0625 |
| stress | homogeneous | 4 | Round Robin | `latency_p95_s` | +7.21% | 0.0012 | 0.0625 |
| stress | homogeneous | 4 | Round Robin | `jain_throughput` | +22.37% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `total_energy_j` | +0.74% | 0.0005 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `makespan_s` | +2.36% | 0.0004 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `ttft_p95_s` | -81.15% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `latency_p95_s` | +5.78% | 0.0000 | 0.0625 |
| stress | homogeneous | 8 | Round Robin | `jain_throughput` | +85.06% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `total_energy_j` | +0.93% | 0.0002 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `makespan_s` | +2.68% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `ttft_p95_s` | -85.87% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `latency_p95_s` | +6.36% | 0.0000 | 0.0625 |
| stress | homogeneous | 16 | Round Robin | `jain_throughput` | +172.59% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | Round Robin | `total_energy_j` | +0.04% | 0.8427 | 0.8125 |
| stress | mixed_short_long | 4 | Round Robin | `makespan_s` | +0.36% | 0.0417 | 0.1250 |
| stress | mixed_short_long | 4 | Round Robin | `ttft_p95_s` | -77.16% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | Round Robin | `latency_p95_s` | +32.04% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 4 | Round Robin | `jain_throughput` | +70.78% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `total_energy_j` | +0.48% | 0.0154 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `makespan_s` | +1.60% | 0.0286 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `ttft_p95_s` | -75.62% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `latency_p95_s` | +83.33% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 8 | Round Robin | `jain_throughput` | +122.16% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `total_energy_j` | +0.52% | 0.0135 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `makespan_s` | +1.52% | 0.0172 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `ttft_p95_s` | -72.18% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `latency_p95_s` | +64.85% | 0.0000 | 0.0625 |
| stress | mixed_short_long | 16 | Round Robin | `jain_throughput` | +203.56% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | Round Robin | `total_energy_j` | -0.39% | 0.2917 | 0.3125 |
| stress | vram_stress | 4 | Round Robin | `makespan_s` | -0.30% | 0.7597 | 0.6250 |
| stress | vram_stress | 4 | Round Robin | `ttft_p95_s` | -83.17% | 0.0000 | 0.0625 |
| stress | vram_stress | 4 | Round Robin | `latency_p95_s` | +0.77% | 0.4857 | 0.6250 |
| stress | vram_stress | 4 | Round Robin | `jain_throughput` | +22.74% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | Round Robin | `total_energy_j` | -0.01% | 0.9806 | 0.6250 |
| stress | vram_stress | 8 | Round Robin | `makespan_s` | +1.24% | 0.1353 | 0.0625 |
| stress | vram_stress | 8 | Round Robin | `ttft_p95_s` | -87.62% | 0.0000 | 0.0625 |
| stress | vram_stress | 8 | Round Robin | `latency_p95_s` | +3.65% | 0.0043 | 0.0625 |
| stress | vram_stress | 8 | Round Robin | `jain_throughput` | +85.34% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | Round Robin | `total_energy_j` | -0.57% | 0.1798 | 0.1250 |
| stress | vram_stress | 16 | Round Robin | `makespan_s` | +0.26% | 0.7929 | 0.6250 |
| stress | vram_stress | 16 | Round Robin | `ttft_p95_s` | -90.12% | 0.0000 | 0.0625 |
| stress | vram_stress | 16 | Round Robin | `latency_p95_s` | +1.48% | 0.2770 | 0.3125 |
| stress | vram_stress | 16 | Round Robin | `jain_throughput` | +172.95% | 0.0000 | 0.0625 |
| stress | weighted | 4 | Round Robin | `total_energy_j` | +0.91% | 0.0530 | 0.0625 |
| stress | weighted | 4 | Round Robin | `makespan_s` | +2.46% | 0.0494 | 0.0625 |
| stress | weighted | 4 | Round Robin | `ttft_p95_s` | -78.58% | 0.0000 | 0.0625 |
| stress | weighted | 4 | Round Robin | `latency_p95_s` | +8.17% | 0.0008 | 0.0625 |
| stress | weighted | 4 | Round Robin | `jain_throughput` | +13.90% | 0.0000 | 0.0625 |
| stress | weighted | 8 | Round Robin | `total_energy_j` | +0.50% | 0.1604 | 0.1875 |
| stress | weighted | 8 | Round Robin | `makespan_s` | +1.66% | 0.1662 | 0.1250 |
| stress | weighted | 8 | Round Robin | `ttft_p95_s` | -81.32% | 0.0000 | 0.0625 |
| stress | weighted | 8 | Round Robin | `latency_p95_s` | +5.05% | 0.0055 | 0.0625 |
| stress | weighted | 8 | Round Robin | `jain_throughput` | +62.64% | 0.0000 | 0.0625 |
| stress | weighted | 16 | Round Robin | `total_energy_j` | +0.86% | 0.0010 | 0.0625 |
| stress | weighted | 16 | Round Robin | `makespan_s` | +3.06% | 0.0006 | 0.0625 |
| stress | weighted | 16 | Round Robin | `ttft_p95_s` | -85.82% | 0.0000 | 0.0625 |
| stress | weighted | 16 | Round Robin | `latency_p95_s` | +6.56% | 0.0000 | 0.0625 |
| stress | weighted | 16 | Round Robin | `jain_throughput` | +126.54% | 0.0000 | 0.0625 |

