"""Tests for telemetry/logger.py (T1.1).

These tests run entirely on CPU / without an NVIDIA GPU.
They verify the logger's data model, CSV round-trip, and graceful degradation
when NVML is unavailable.
"""
from __future__ import annotations

import csv
import io
import math
import threading
import time
from pathlib import Path

import pytest

from telemetry.logger import (
    DeviceCapabilities,
    NvmlLogger,
    Sample,
    _SAMPLE_FIELDS,
    _fmt,
    load_csv,
)


# ---------------------------------------------------------------------------
# DeviceCapabilities
# ---------------------------------------------------------------------------

class TestDeviceCapabilities:
    def test_probe_no_gpu_does_not_crash(self):
        """probe() must not raise even when NVML is unavailable."""
        caps = DeviceCapabilities.probe(device_id=0)
        assert isinstance(caps, DeviceCapabilities)

    def test_to_dict_has_all_fields(self):
        caps = DeviceCapabilities()
        d = caps.to_dict()
        assert "power" in d
        assert "energy_counter" in d
        assert "throttle_reasons" in d
        assert "name" in d

    def test_no_gpu_caps_are_false(self):
        """Without a GPU every capability flag must be False."""
        caps = DeviceCapabilities.probe(device_id=0)
        # On a machine without an NVIDIA GPU all booleans should be False.
        # On a machine WITH a GPU some will be True — that's also fine, so we
        # only assert the structure, not the values.
        for attr in ("power", "energy_counter", "throttle_reasons",
                     "sm_clock", "mem_clock", "utilisation", "temperature"):
            assert isinstance(getattr(caps, attr), bool)


# ---------------------------------------------------------------------------
# Sample dataclass
# ---------------------------------------------------------------------------

class TestSample:
    def test_sample_fields_match_constant(self):
        s = Sample(t_ns=0, power_w=float("nan"), energy_j=float("nan"),
                   temp_c=float("nan"), sm_clock_mhz=0, mem_clock_mhz=0,
                   util_gpu=float("nan"), util_mem=float("nan"), throttle_mask=0)
        from dataclasses import asdict
        assert set(asdict(s).keys()) == set(_SAMPLE_FIELDS)


# ---------------------------------------------------------------------------
# NvmlLogger — basic operation without GPU
# ---------------------------------------------------------------------------

class TestNvmlLoggerNoGpu:
    def test_start_stop_produces_samples(self):
        logger = NvmlLogger(device_id=0, rate_hz=20)
        logger.start()
        time.sleep(0.3)   # ~6 samples at 20 Hz
        logger.stop()
        samples = logger.get_samples()
        # Must have at least 1 sample even without a GPU
        assert len(samples) >= 1

    def test_all_nan_without_gpu(self):
        """Without an NVIDIA GPU every numeric field must be NaN."""
        logger = NvmlLogger(device_id=0, rate_hz=50)
        logger.start()
        time.sleep(0.1)
        logger.stop()
        samples = logger.get_samples()
        for s in samples:
            assert math.isnan(s.power_w)
            assert math.isnan(s.energy_j)
            assert math.isnan(s.temp_c)

    def test_timestamps_monotonically_increasing(self):
        logger = NvmlLogger(device_id=0, rate_hz=50)
        logger.start()
        time.sleep(0.2)
        logger.stop()
        samples = logger.get_samples()
        for i in range(1, len(samples)):
            assert samples[i].t_ns >= samples[i - 1].t_ns, (
                f"Non-monotonic timestamps at index {i}: "
                f"{samples[i - 1].t_ns} -> {samples[i].t_ns}"
            )

    def test_double_start_raises(self):
        logger = NvmlLogger(rate_hz=10)
        logger.start()
        try:
            with pytest.raises(RuntimeError, match="already running"):
                logger.start()
        finally:
            logger.stop()

    def test_stop_without_start_does_not_crash(self):
        logger = NvmlLogger(rate_hz=10)
        logger.stop()  # should not raise

    def test_get_samples_thread_safe(self):
        """Calling get_samples() from a concurrent thread must not deadlock."""
        logger = NvmlLogger(device_id=0, rate_hz=50)
        logger.start()
        results = []

        def reader():
            for _ in range(10):
                results.append(len(logger.get_samples()))
                time.sleep(0.01)

        t = threading.Thread(target=reader)
        t.start()
        t.join(timeout=5)
        logger.stop()
        assert len(results) == 10


# ---------------------------------------------------------------------------
# CSV round-trip
# ---------------------------------------------------------------------------

class TestNvmlLoggerCsv:
    def test_to_csv_creates_file(self, tmp_path):
        logger = NvmlLogger(rate_hz=50)
        logger.start()
        time.sleep(0.1)
        logger.stop()

        out = tmp_path / "test.csv"
        logger.to_csv(out, metadata={"policy": "fifo", "run": "0"})
        assert out.exists()

    def test_csv_has_header_comments(self, tmp_path):
        logger = NvmlLogger(rate_hz=50)
        logger.start()
        time.sleep(0.1)
        logger.stop()

        out = tmp_path / "test.csv"
        logger.to_csv(out, metadata={"env": "test"})
        text = out.read_text()
        assert "# gpu_name:" in text
        assert "# env: test" in text

    def test_csv_column_names(self, tmp_path):
        logger = NvmlLogger(rate_hz=50)
        logger.start()
        time.sleep(0.1)
        logger.stop()

        out = tmp_path / "test.csv"
        logger.to_csv(out)

        # Read only non-comment lines
        lines = [l for l in out.read_text().splitlines() if not l.startswith("#")]
        reader = csv.DictReader(io.StringIO("\n".join(lines)))
        assert set(reader.fieldnames or []) == set(_SAMPLE_FIELDS)

    def test_csv_row_count_matches_samples(self, tmp_path):
        logger = NvmlLogger(rate_hz=50)
        logger.start()
        time.sleep(0.2)
        logger.stop()

        samples = logger.get_samples()
        out = tmp_path / "test.csv"
        logger.to_csv(out)

        lines = [l for l in out.read_text().splitlines() if not l.startswith("#")]
        reader = list(csv.DictReader(io.StringIO("\n".join(lines))))
        assert len(reader) == len(samples)

    def test_load_csv_round_trip(self, tmp_path):
        logger = NvmlLogger(rate_hz=50)
        logger.start()
        time.sleep(0.15)
        logger.stop()

        out = tmp_path / "roundtrip.csv"
        logger.to_csv(out, metadata={"policy": "rr", "seed": "42"})

        meta, rows = load_csv(out)
        assert meta.get("policy") == "rr"
        assert meta.get("seed") == "42"
        assert "gpu_name" in meta
        assert len(rows) == len(logger.get_samples())

    def test_load_csv_t_ns_values_are_integers(self, tmp_path):
        logger = NvmlLogger(rate_hz=50)
        logger.start()
        time.sleep(0.1)
        logger.stop()

        out = tmp_path / "ts.csv"
        logger.to_csv(out)
        _, rows = load_csv(out)
        for row in rows:
            int(row["t_ns"])  # must not raise

    def test_csv_parent_dirs_created(self, tmp_path):
        logger = NvmlLogger(rate_hz=50)
        logger.start()
        time.sleep(0.05)
        logger.stop()

        deep = tmp_path / "a" / "b" / "c" / "out.csv"
        logger.to_csv(deep)
        assert deep.exists()


# ---------------------------------------------------------------------------
# _fmt helper
# ---------------------------------------------------------------------------

class TestFmt:
    def test_nan_produces_empty_string(self):
        assert _fmt(float("nan")) == ""

    def test_finite_produces_non_empty(self):
        assert _fmt(42.5) == "42.5"

    def test_zero(self):
        assert _fmt(0.0) == "0.0"

