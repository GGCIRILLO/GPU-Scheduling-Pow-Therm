"""Runs the C++ scheduler unit tests (scheduler/tests, M4) from pytest."""
import subprocess

from engine_build import build_dir


def test_scheduler_policies_cpp():
    exe = build_dir() / "scheduler" / "test_policies"
    proc = subprocess.run([str(exe)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
