#!/usr/bin/env bash
# ==============================================================================
# Environment Check Script for GPU Scheduling Power & Thermal Study
# ==============================================================================

set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo "=================================================="
echo " Checking System & Hardware Environment"
echo "=================================================="

# 1. Operating System
echo -n "Operating System: "
uname -srm

# 2. NVIDIA GPU & Driver (via nvidia-smi)
echo ""
echo "--- GPU & Driver Status ---"
if command -v nvidia-smi &> /dev/null; then
    echo -e "${GREEN}[OK]${NC} nvidia-smi detected:"
    nvidia-smi --query-gpu=index,name,driver_version,memory.total,temperature.gpu,power.limit --format=csv,noheader
else
    echo -e "${YELLOW}[WARNING]${NC} nvidia-smi not found. (Expected if running on Mac/CPU dev machine)"
fi

# 3. CUDA Compiler (nvcc)
echo ""
echo "--- CUDA Compiler ---"
if command -v nvcc &> /dev/null; then
    echo -e "${GREEN}[OK]${NC} nvcc detected:"
    nvcc --version | grep "release"
else
    echo -e "${YELLOW}[WARNING]${NC} nvcc not found in PATH."
fi

# 4. Host C++ Compiler & CMake
echo ""
echo "--- Build Tools ---"
if command -v g++ &> /dev/null; then
    echo -e "${GREEN}[OK]${NC} g++ detected: $(g++ --version | head -n 1)"
elif command -v clang++ &> /dev/null; then
    echo -e "${GREEN}[OK]${NC} clang++ detected: $(clang++ --version | head -n 1)"
else
    echo -e "${RED}[ERROR]${NC} Neither g++ nor clang++ found."
fi

if command -v cmake &> /dev/null; then
    echo -e "${GREEN}[OK]${NC} cmake detected: $(cmake --version | head -n 1)"
else
    echo -e "${YELLOW}[WARNING]${NC} cmake not found in PATH."
fi

# 5. Python Environment & Libraries
echo ""
echo "--- Python 3 & Dependencies ---"
if command -v python3 &> /dev/null; then
    PYTHON_BIN="python3"
elif command -v python &> /dev/null; then
    PYTHON_BIN="python"
else
    echo -e "${RED}[ERROR]${NC} Python not found in PATH."
    exit 1
fi

echo -e "${GREEN}[OK]${NC} Python binary: $($PYTHON_BIN --version) ($($PYTHON_BIN -c 'import sys; print(sys.executable)'))"

check_python_pkg() {
    local pkg_import=$1
    local pkg_name=$2
    if $PYTHON_BIN -c "import $pkg_import" &> /dev/null; then
        local version=$($PYTHON_BIN -c "import $pkg_import; print(getattr($pkg_import, '__version__', 'installed'))")
        echo -e "  ${GREEN}[OK]${NC} $pkg_name ($version)"
    else
        echo -e "  ${YELLOW}[MISSING]${NC} $pkg_name"
    fi
}

echo "Required packages:"
check_python_pkg "numpy" "numpy"
check_python_pkg "pandas" "pandas"
check_python_pkg "matplotlib" "matplotlib"
check_python_pkg "pynvml" "pynvml (nvidia-ml-py)"
check_python_pkg "yaml" "pyyaml"
check_python_pkg "pytest" "pytest"

echo "Optional numerical reference packages:"
check_python_pkg "torch" "PyTorch (numerical reference only)"
check_python_pkg "transformers" "Transformers (numerical reference only)"

echo ""
echo "=================================================="
echo " Environment check complete."
echo "=================================================="

