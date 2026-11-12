"""Run metadata helper (T0.5): config hash, git commit, hostname, GPU name.

Never crashes on missing git, NVML or GPU (e.g. on a Mac dev machine).
"""
from __future__ import annotations

import hashlib
import json
import socket
import subprocess
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = REPO_ROOT / "config.yaml"


def config_hash(config_path: Path | str = DEFAULT_CONFIG) -> str:
    """SHA-256 of the canonical JSON form of the YAML config (order/format independent)."""
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    canonical = json.dumps(cfg, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def git_commit(repo_root: Path | str = REPO_ROOT) -> str:
    """Current HEAD commit, suffixed with '-dirty' if the tree has local changes; 'unknown' on failure."""
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo_root, stderr=subprocess.DEVNULL, text=True
        ).strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=repo_root, stderr=subprocess.DEVNULL, text=True
        ).strip()
        return sha + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def gpu_name(device_id: int = 0) -> str:
    """GPU name via NVML, or 'none' when NVML/GPU is unavailable."""
    try:
        import pynvml

        pynvml.nvmlInit()
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(device_id)
            name = pynvml.nvmlDeviceGetName(handle)
            return name.decode() if isinstance(name, bytes) else str(name)
        finally:
            pynvml.nvmlShutdown()
    except Exception:
        return "none"


def collect_metadata(config_path: Path | str = DEFAULT_CONFIG, device_id: int = 0) -> dict:
    return {
        "config_hash": config_hash(config_path),
        "git_commit": git_commit(),
        "hostname": socket.gethostname(),
        "gpu_name": gpu_name(device_id),
    }


if __name__ == "__main__":
    print(json.dumps(collect_metadata(), indent=2))
