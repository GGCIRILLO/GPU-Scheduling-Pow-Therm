#!/usr/bin/env bash
# ==============================================================================
# Environment Check & Capability Probe (T0.4)
# Inspects OS, kernel, CPU governor, RAPL, NVIDIA GPU/driver, NVML capabilities,
# PyTorch CUDA/BF16, Transformers, and optional CUDA C++ build tools.
# Writes a Markdown report to docs/env_<hostname>.md and never crashes on
# missing features or unprivileged SSH accounts.
# ==============================================================================

set -u

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

HOSTNAME_VAL="$(hostname 2>/dev/null || echo unknown)"
SAFE_HOST="$(echo "${HOSTNAME_VAL}" | tr -cd 'A-Za-z0-9._-')"
REPORT_PATH="${REPO_ROOT}/docs/env_${SAFE_HOST}.md"
TIMESTAMP="$(date -u +"%Y-%m-%dT%H:%M:%SZ" 2>/dev/null || date)"

OS_INFO="$(uname -srm 2>/dev/null || echo unknown)"
KERNEL_FULL="$(uname -a 2>/dev/null || echo unknown)"

echo "=================================================="
echo " Checking System & Hardware Environment"
echo " Hostname: ${HOSTNAME_VAL}"
echo "=================================================="
echo "OS / Kernel: ${OS_INFO}"

# CPU Governor & RAPL
CPU_GOV="unavailable"
if [ -r /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor ]; then
    CPU_GOV="$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo unavailable)"
    echo -e "${GREEN}[OK]${NC} CPU0 scaling governor: ${CPU_GOV}"
else
    echo -e "${YELLOW}[INFO]${NC} CPU scaling governor unreadable (normal on macOS/containers/restricted Linux)"
fi

RAPL_STATUS="unavailable"
if [ -r /sys/class/powercap/intel-rapl:0/energy_uj ]; then
    RAPL_STATUS="readable"
    echo -e "${GREEN}[OK]${NC} Linux RAPL energy counter readable"
elif [ -d /sys/class/powercap ]; then
    RAPL_STATUS="present_unreadable (needs root/cap)"
    echo -e "${YELLOW}[INFO]${NC} /sys/class/powercap exists but energy_uj is not readable without privileges"
else
    echo -e "${YELLOW}[INFO]${NC} Linux RAPL not present"
fi

# NVIDIA GPU & Driver (via nvidia-smi)
echo ""
echo "--- GPU & Driver Status ---"
NVIDIA_SMI_OUT="not found"
COMPUTE_PROCESSES="unavailable"
if command -v nvidia-smi &> /dev/null; then
    NVIDIA_SMI_OUT="$(nvidia-smi --query-gpu=index,name,driver_version,compute_cap,memory.total,temperature.gpu,power.limit,power.max_limit --format=csv,noheader 2>&1 || true)"
    echo -e "${GREEN}[OK]${NC} nvidia-smi detected:"
    echo "  ${NVIDIA_SMI_OUT}"
    COMPUTE_PROCESSES="$(nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>&1 || true)"
    if [ -z "${COMPUTE_PROCESSES}" ]; then
        COMPUTE_PROCESSES="none"
        echo -e "${GREEN}[OK]${NC} No competing GPU compute processes detected."
    else
        echo -e "${YELLOW}[WARNING]${NC} Active GPU compute processes:"
        echo "  ${COMPUTE_PROCESSES}"
    fi
else
    echo -e "${YELLOW}[WARNING]${NC} nvidia-smi not found (CPU-only machine)."
fi

# Optional CUDA Compiler & Host Build Tools (for optional M7 CUDA backend)
echo ""
echo "--- Optional CUDA / C++ Build Tools (M7) ---"
NVCC_VER="not found"
if command -v nvcc &> /dev/null; then
    NVCC_VER="$(nvcc --version | grep 'release' | head -n 1 || true)"
    echo -e "${GREEN}[OK]${NC} nvcc: ${NVCC_VER}"
else
    echo -e "${YELLOW}[INFO]${NC} nvcc not found (not required for primary PyTorch engine)."
fi

CXX_VER="not found"
if command -v g++ &> /dev/null; then
    CXX_VER="$(g++ --version | head -n 1)"
    echo -e "${GREEN}[OK]${NC} g++: ${CXX_VER}"
elif command -v clang++ &> /dev/null; then
    CXX_VER="$(clang++ --version | head -n 1)"
    echo -e "${GREEN}[OK]${NC} clang++: ${CXX_VER}"
else
    echo -e "${YELLOW}[INFO]${NC} No C++ compiler found."
fi

CMAKE_VER="not found"
if command -v cmake &> /dev/null; then
    CMAKE_VER="$(cmake --version | head -n 1)"
    echo -e "${GREEN}[OK]${NC} cmake: ${CMAKE_VER}"
else
    echo -e "${YELLOW}[INFO]${NC} cmake not found."
fi

# Python, PyTorch, Transformers, and NVML Capability Probe
echo ""
echo "--- Python, PyTorch & NVML Capability Probe ---"
if command -v python &> /dev/null; then
    PYTHON_BIN="python"
elif command -v python3 &> /dev/null; then
    PYTHON_BIN="python3"
else
    echo -e "${RED}[ERROR]${NC} Python not found in PATH."
    exit 1
fi

PY_PROBE_JSON="$($PYTHON_BIN - <<'PYEOF'
import importlib, json, os, sys
from pathlib import Path

repo_root = Path(os.getcwd())
sys.path.insert(0, str(repo_root))

pkgs = {}
for mod, label in [
    ("torch", "torch"),
    ("transformers", "transformers"),
    ("accelerate", "accelerate"),
    ("numpy", "numpy"),
    ("pandas", "pandas"),
    ("scipy", "scipy"),
    ("matplotlib", "matplotlib"),
    ("pynvml", "nvidia-ml-py"),
    ("yaml", "pyyaml"),
    ("pytest", "pytest"),
]:
    try:
        m = importlib.import_module(mod)
        pkgs[label] = getattr(m, "__version__", "installed")
    except Exception:
        pkgs[label] = None

torch_info = {"cuda_available": False, "bf16_supported": False, "device_count": 0, "devices": []}
try:
    import torch
    cuda_ok = bool(torch.cuda.is_available())
    torch_info["cuda_available"] = cuda_ok
    torch_info["cuda_version"] = getattr(torch.version, "cuda", None)
    if cuda_ok:
        torch_info["bf16_supported"] = bool(torch.cuda.is_bf16_supported())
        torch_info["device_count"] = int(torch.cuda.device_count())
        for i in range(torch.cuda.device_count()):
            props = torch.cuda.get_device_properties(i)
            torch_info["devices"].append({
                "index": i,
                "name": props.name,
                "sm": f"{props.major}.{props.minor}",
                "total_memory_gib": round(props.total_memory / (1024 ** 3), 2),
                "multi_processor_count": props.multi_processor_count,
            })
except Exception as exc:
    torch_info["error"] = str(exc)

nvml_caps = {}
try:
    from telemetry.logger import DeviceCapabilities
    nvml_caps = DeviceCapabilities.probe(0).to_dict()
except Exception as exc:
    nvml_caps = {"error": str(exc)}

hf_cache = os.environ.get("HF_HOME") or os.path.expanduser("~/.cache/huggingface")
hf_info = {
    "hf_home": hf_cache,
    "hf_home_exists": os.path.isdir(hf_cache),
    "hf_token_set": bool(os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")),
}

print(json.dumps({
    "python_version": sys.version.split()[0],
    "python_executable": sys.executable,
    "packages": pkgs,
    "torch": torch_info,
    "nvml": nvml_caps,
    "huggingface": hf_info,
}))
PYEOF
)"

# Print human-readable summary & write docs/env_<hostname>.md
$PYTHON_BIN - "${REPORT_PATH}" "${HOSTNAME_VAL}" "${TIMESTAMP}" "${OS_INFO}" "${KERNEL_FULL}" \
    "${CPU_GOV}" "${RAPL_STATUS}" "${NVIDIA_SMI_OUT}" "${COMPUTE_PROCESSES}" \
    "${NVCC_VER}" "${CXX_VER}" "${CMAKE_VER}" "${PY_PROBE_JSON}" <<'PYEOF'
import json, sys
from pathlib import Path

(
    _, report_path, host, ts, os_info, kernel_full,
    cpu_gov, rapl_status, nvidia_smi, compute_procs,
    nvcc_ver, cxx_ver, cmake_ver, probe_raw,
) = sys.argv

probe = json.loads(probe_raw)
pkgs = probe["packages"]
tinfo = probe["torch"]
nvml = probe["nvml"]
hf = probe["huggingface"]

print(f"Python: {probe['python_version']} ({probe['python_executable']})")
for name, ver in pkgs.items():
    tag = f"[OK] {ver}" if ver else "[MISSING]"
    print(f"  {name:15s}: {tag}")

print(f"PyTorch CUDA available : {tinfo.get('cuda_available')} (CUDA {tinfo.get('cuda_version')})")
print(f"PyTorch BF16 supported : {tinfo.get('bf16_supported')}")
for d in tinfo.get("devices", []):
    print(f"  GPU[{d['index']}]: {d['name']} (sm_{d['sm']}, {d['total_memory_gib']} GiB, {d['multi_processor_count']} SMs)")

print("NVML Capabilities:")
for k in [
    "name", "driver_version", "compute_capability", "total_memory_mib",
    "power", "energy_counter", "throttle_reasons", "power_limit_w", "power_limit_control",
    "sm_clock", "mem_clock", "utilisation", "temperature",
]:
    if k in nvml:
        print(f"  {k:22s}: {nvml[k]}")

lines = [
    f"# Environment Report — `{host}`",
    "",
    f"- **Generated (UTC):** `{ts}`",
    f"- **OS / Kernel:** `{os_info}` (`{kernel_full}`)",
    f"- **Python:** `{probe['python_version']}` (`{probe['python_executable']}`)",
    f"- **CPU0 Governor:** `{cpu_gov}`",
    f"- **Linux RAPL:** `{rapl_status}`",
    "",
    "## GPU & Driver",
    "",
    f"- **nvidia-smi:** `{nvidia_smi}`",
    f"- **Active GPU compute processes:** `{compute_procs}`",
    f"- **PyTorch CUDA available:** `{tinfo.get('cuda_available')}` (build CUDA `{tinfo.get('cuda_version')}`)",
    f"- **PyTorch BF16 supported:** `{tinfo.get('bf16_supported')}`",
    "",
    "## NVML Capability Probe (device 0)",
    "",
    "| Capability | Value |",
    "| :--- | :--- |",
]

for k, v in nvml.items():
    lines.append(f"| `{k}` | `{v}` |")

lines += [
    "",
    "## Python Packages",
    "",
    "| Package | Version |",
    "| :--- | :--- |",
]
for k, v in pkgs.items():
    lines.append(f"| `{k}` | `{v or 'MISSING'}` |")

lines += [
    "",
    "## Hugging Face & Optional C++/CUDA Toolchain",
    "",
    f"- **HF cache dir:** `{hf['hf_home']}` (exists: `{hf['hf_home_exists']}`)",
    f"- **HF token set:** `{hf['hf_token_set']}` (not required for ungated Qwen2.5 / Qwen3 models)",
    f"- **nvcc (optional M7):** `{nvcc_ver}`",
    f"- **C++ compiler (optional M7):** `{cxx_ver}`",
    f"- **CMake (optional M7):** `{cmake_ver}`",
    "",
]

out = Path(report_path)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(lines), encoding="utf-8")
print(f"\nReport written to: {out}")
PYEOF

echo "=================================================="
echo " Environment check complete."
echo "=================================================="
