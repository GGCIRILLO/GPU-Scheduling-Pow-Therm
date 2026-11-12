"""Helpers to locate or build the engine binaries for the tests.

Set ENGINE_BUILD_DIR to reuse an existing build (e.g. a CUDA build on the GPU
machine: ENGINE_BUILD_DIR=build pytest). Otherwise a CPU-only build is configured
in build-test/ (ENABLE_CUDA=OFF) the first time it is needed.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def build_dir() -> Path:
    env = os.environ.get("ENGINE_BUILD_DIR")
    if env:
        d = Path(env).resolve()
        if not (d / "engine" / "llm").exists():
            pytest.skip(f"ENGINE_BUILD_DIR={d} has no engine/llm binary")
        return d
    if shutil.which("cmake") is None:
        pytest.skip("cmake not available")
    d = REPO_ROOT / "build-test"
    cfg = subprocess.run(["cmake", "-S", str(REPO_ROOT), "-B", str(d), "-DENABLE_CUDA=OFF",
                          "-DCMAKE_BUILD_TYPE=Release"], capture_output=True, text=True)
    if cfg.returncode != 0:
        pytest.fail(f"cmake configure failed:\n{cfg.stdout}\n{cfg.stderr}")
    bld = subprocess.run(["cmake", "--build", str(d), "-j", "--target", "llm", "llm_ops", "serve", "test_policies", "test_engine_m3"],
                         capture_output=True, text=True)
    if bld.returncode != 0:
        pytest.fail(f"cmake build failed:\n{bld.stdout}\n{bld.stderr}")
    return d


def binary(name: str) -> Path:
    return build_dir() / "engine" / name


@lru_cache(maxsize=1)
def cuda_available() -> bool:
    """True if the build has CUDA and a device answers (probe with a tiny op)."""
    if shutil.which("nvidia-smi") is None:
        return False
    import tempfile

    import numpy as np

    with tempfile.TemporaryDirectory() as td:
        x = Path(td) / "x.bin"
        np.zeros(4, dtype="<f4").tofile(x)
        p = subprocess.run([str(binary("llm_ops")), "--backend", "cuda", "--op", "argmax", "--len", "4",
                            "--in", str(x), "--out", str(Path(td) / "y.bin")], capture_output=True)
        return p.returncode == 0


BACKENDS = ["cpu", "cuda"]


def require_backend(backend: str) -> None:
    if backend == "cuda" and not cuda_available():
        pytest.skip("CUDA backend not available (no GPU or CPU-only build)")
