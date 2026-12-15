# Environment Report — `liquid`

- **Generated (UTC):** `2026-12-14T13:30:00Z`
- **OS / Kernel:** `Linux 7.0.0-48-generic x86_64` (`Linux liquid 7.0.0-48-generic #48-Ubuntu SMP PREEMPT_DYNAMIC Wed Dec  2 13:12:37 UTC 2026 x86_64 GNU/Linux`)
- **Python:** `3.14.4` (`/home/lcirillo/GPU-Scheduling-Pow-Therm/.venv/bin/python`)
- **CPU0 Governor:** `powersave`
- **Linux RAPL:** `present_unreadable (needs root/cap)`

## GPU & Driver

- **nvidia-smi:** `0, NVIDIA GeForce RTX 4070, 580.196.07, 8.9, 12282 MiB, 51, 200.00 W, 200.00 W`
- **Active GPU compute processes:** `none`
- **PyTorch CUDA available:** `True` (build CUDA `13.2`)
- **PyTorch BF16 supported:** `True`

## NVML Capability Probe (device 0)

| Capability | Value |
| :--- | :--- |
| `power` | `True` |
| `energy_counter` | `True` |
| `throttle_reasons` | `True` |
| `power_limit_control` | `True` |
| `sm_clock` | `True` |
| `mem_clock` | `True` |
| `utilisation` | `True` |
| `temperature` | `True` |
| `name` | `NVIDIA GeForce RTX 4070` |
| `driver_version` | `580.196.07` |
| `nvml_version` | `13.580.196.07` |
| `compute_capability` | `8.9` |
| `total_memory_mib` | `12282` |

## Python Packages

| Package | Version |
| :--- | :--- |
| `torch` | `2.15.0+cu132` |
| `transformers` | `5.27.1` |
| `accelerate` | `1.16.0` |
| `numpy` | `2.5.5` |
| `pandas` | `3.1.2` |
| `scipy` | `1.18.1` |
| `matplotlib` | `3.11.2` |
| `nvidia-ml-py` | `installed` |
| `pyyaml` | `6.0.4` |
| `pytest` | `9.2.0` |

## Hugging Face & Optional C++/CUDA Toolchain

- **HF cache dir:** `/home/lcirillo/.cache/huggingface` (exists: `False`)
- **HF token set:** `False` (not required for ungated Qwen2.5 / Qwen3 models)
- **nvcc (optional M7):** `Cuda compilation tools, release 12.4, V12.4.131`
- **C++ compiler (optional M7):** `g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0`
- **CMake (optional M7):** `cmake version 4.2.3`
