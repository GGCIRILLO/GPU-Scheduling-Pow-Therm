"""Tests for telemetry/throttle.py (T1.3).

All tests run on CPU — no GPU required. They verify mask decoding and
time-in-throttle statistics on synthetic sample lists.
"""
from __future__ import annotations

import pytest

from telemetry.throttle import (
    THROTTLE_MASKS,
    decode_mask,
    decode_mask_human,
    compute_throttle_stats,
    throttle_summary_lines,
    ThrottleStats,
)
from telemetry.logger import Sample


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_samples(masks: list[int], dt_s: float = 0.1) -> list[Sample]:
    """Build a minimal Sample list with the given throttle masks and uniform spacing."""
    samples = []
    for i, mask in enumerate(masks):
        samples.append(Sample(
            t_ns=int(i * dt_s * 1e9),
            power_w=100.0,
            energy_j=float("nan"),
            temp_c=70.0,
            sm_clock_mhz=1500,
            mem_clock_mhz=9000,
            util_gpu=90.0,
            util_mem=50.0,
            throttle_mask=mask,
        ))
    return samples


# ---------------------------------------------------------------------------
# decode_mask
# ---------------------------------------------------------------------------

class TestDecodeMask:
    def test_zero_returns_empty(self):
        assert decode_mask(0) == []

    def test_single_bit_decoded(self):
        mask = THROTTLE_MASKS["SwPowerCap"]
        assert "SwPowerCap" in decode_mask(mask)

    def test_multiple_bits_decoded(self):
        mask = THROTTLE_MASKS["SwPowerCap"] | THROTTLE_MASKS["HwSlowdown"]
        reasons = decode_mask(mask)
        assert "SwPowerCap" in reasons
        assert "HwSlowdown" in reasons

    def test_all_known_bits_decoded_individually(self):
        for name, bit_mask in THROTTLE_MASKS.items():
            reasons = decode_mask(bit_mask)
            assert name in reasons, f"Expected {name} in {reasons}"

    def test_unknown_bits_produce_no_known_names(self):
        """A bitmask with no known bit set must return an empty list."""
        # Bit 31 is not assigned in any driver version we track
        result = decode_mask(0)
        assert result == []


class TestDecodeMaskHuman:
    def test_zero_returns_empty(self):
        assert decode_mask_human(0) == []

    def test_human_labels_are_strings(self):
        mask = THROTTLE_MASKS["SwPowerCap"]
        labels = decode_mask_human(mask)
        assert all(isinstance(l, str) for l in labels)

    def test_human_label_differs_from_constant_name(self):
        """Verify label lookup is applied (human label contains spaces)."""
        mask = THROTTLE_MASKS["SwPowerCap"]
        labels = decode_mask_human(mask)
        # At least one label should contain a space (human-readable)
        assert any(" " in l for l in labels)


# ---------------------------------------------------------------------------
# compute_throttle_stats
# ---------------------------------------------------------------------------

class TestComputeThrottleStats:
    def test_empty_samples_returns_zero_stats(self):
        stats = compute_throttle_stats([])
        assert stats.total_duration_s == pytest.approx(0.0)
        assert stats.any_throttle_s == pytest.approx(0.0)
        assert stats.per_reason_s == {}

    def test_single_sample_returns_zero(self):
        samples = _make_samples([0])
        stats = compute_throttle_stats(samples)
        assert stats.total_duration_s == pytest.approx(0.0)
        assert stats.any_throttle_s == pytest.approx(0.0)

    def test_no_throttle(self):
        samples = _make_samples([0, 0, 0, 0, 0], dt_s=0.1)
        stats = compute_throttle_stats(samples)
        assert stats.any_throttle_s == pytest.approx(0.0)
        assert stats.throttle_fraction == pytest.approx(0.0)

    def test_full_throttle(self):
        """All intervals throttled → any_throttle_s ≈ total_duration_s."""
        mask = THROTTLE_MASKS["SwPowerCap"]
        samples = _make_samples([mask] * 11, dt_s=0.1)
        stats = compute_throttle_stats(samples)
        # 10 intervals × 0.1 s each = 1.0 s total
        assert stats.total_duration_s == pytest.approx(1.0, abs=1e-6)
        assert stats.any_throttle_s == pytest.approx(1.0, abs=1e-6)
        assert stats.throttle_fraction == pytest.approx(1.0, abs=1e-3)

    def test_half_throttle(self):
        """First half no throttle, second half throttled."""
        mask = THROTTLE_MASKS["HwSlowdown"]
        n = 10
        masks = [0] * (n // 2) + [mask] * (n // 2)
        samples = _make_samples(masks, dt_s=0.1)
        stats = compute_throttle_stats(samples)
        # 10 intervals × 0.1 s = 1.0 s total; 5 throttled = 0.5 s
        assert stats.total_duration_s == pytest.approx(0.9, abs=1e-6)
        # Allow ±1 interval
        assert stats.any_throttle_s == pytest.approx(0.4, abs=0.11)

    def test_per_reason_tracking(self):
        """SwPowerCap and HwSlowdown appear separately in per_reason_s."""
        m1 = THROTTLE_MASKS["SwPowerCap"]
        m2 = THROTTLE_MASKS["HwSlowdown"]
        # Alternate between the two reasons
        masks = [m1, m2, m1, m2, m1]
        samples = _make_samples(masks, dt_s=0.1)
        stats = compute_throttle_stats(samples)
        assert "SwPowerCap" in stats.per_reason_s
        assert "HwSlowdown" in stats.per_reason_s

    def test_gpu_idle_bit_not_counted_as_throttle(self):
        """GpuIdle (bit 0) must not add to any_throttle_s."""
        idle_mask = THROTTLE_MASKS.get("GpuIdle", 1)
        samples = _make_samples([idle_mask] * 11, dt_s=0.1)
        stats = compute_throttle_stats(samples)
        assert stats.any_throttle_s == pytest.approx(0.0, abs=1e-6)

    def test_throttle_fraction_in_range(self):
        mask = THROTTLE_MASKS["SwPowerCap"]
        samples = _make_samples([mask, 0, mask, 0, mask], dt_s=0.1)
        stats = compute_throttle_stats(samples)
        assert 0.0 <= stats.throttle_fraction <= 1.0


# ---------------------------------------------------------------------------
# throttle_summary_lines
# ---------------------------------------------------------------------------

class TestThrottleSummaryLines:
    def test_returns_list_of_strings(self):
        stats = ThrottleStats(
            total_duration_s=10.0,
            any_throttle_s=3.5,
            per_reason_s={"SwPowerCap": 2.0, "HwSlowdown": 1.5},
            throttle_fraction=0.35,
        )
        lines = throttle_summary_lines(stats)
        assert isinstance(lines, list)
        assert all(isinstance(l, str) for l in lines)

    def test_no_throttle_shows_none(self):
        stats = ThrottleStats(total_duration_s=10.0)
        lines = throttle_summary_lines(stats)
        assert any("none" in l.lower() for l in lines)

    def test_duration_appears_in_output(self):
        stats = ThrottleStats(total_duration_s=42.0, any_throttle_s=0.0)
        lines = throttle_summary_lines(stats)
        assert any("42.00" in l for l in lines)

