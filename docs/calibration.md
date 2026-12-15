# GPU Calibration Report

> Generated: 2026-12-14T13:35:02  
> Mode: `pytorch`  
> Environment: `final`  
> Git commit: `9fede70b02b40775bb650156a4277b7a529e1b6a-dirty`  
> Config hash: `0549e2b1eb6acd014e007f700cc8af295edf50049bb6c294864de0f30fc1f5b0`  
> Host: `liquid`  
> GPU: `NVIDIA GeForce RTX 4070`  

> **Note:** Final reported calibration numbers must come from the target RTX 4070 (`env: final`).

## Phase Summary

| Phase | Mean Power (W) | Peak Power (W) | Energy (J) | Peak Temp (°C) | Throttle (s) | Throughput |
| :---- | -------------: | -------------: | ---------: | -------------: | -----------: | :--------- |
| idle | 7.81 | 7.99 | 468.52 | 52.00 | 0.00 | — |
| compute | 195.88 | 200.61 | 11732.62 | 82.00 | 59.15 | 61.39 TFLOP/s |
| memory | 140.28 | 196.82 | 8406.58 | 79.00 | 0.20 | 466.3 GB/s |

## Throttle Breakdown

### idle
- No throttling detected.

### compute
- SwPowerCap: 59.15 s

### memory
- SwPowerCap: 0.20 s

## CSV Files

- `/home/lcirillo/GPU-Scheduling-Pow-Therm/results/raw/calibration_pytorch_idle_20261214_133301.csv`
- `/home/lcirillo/GPU-Scheduling-Pow-Therm/results/raw/calibration_pytorch_compute_20261214_133402.csv`
- `/home/lcirillo/GPU-Scheduling-Pow-Therm/results/raw/calibration_pytorch_memory_20261214_133502.csv`
