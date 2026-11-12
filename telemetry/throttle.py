"""Throttle reason bitmask decoder (T1.3).

Maps the NVML throttle reason bitmask to named reasons and computes time
spent under each reason from a telemetry sample list.

Bit definitions follow ``nvml.h``  (NVML_CLOCKS_THROTTLE_REASON_*). The
exact integer values are reproduced here so the module works even when pynvml
is not installed (useful in CPU-only test environments).

References
----------
NVIDIA NVML API Reference, section "Clock Throttle Reasons":
https://docs.nvidia.com/deploy/nvml-api/group__nvmlClocksThrottleReasons.html
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Bit definitions (from nvml.h)
# ---------------------------------------------------------------------------

# Map of (bit_position, constant_name, human_readable_name)
_THROTTLE_BITS: list[tuple[int, str, str]] = [
    (0,  "GpuIdle",                 "GPU Idle"),
    (1,  "ApplicationsClocksSetting", "Application Clock Setting"),
    (2,  "SwPowerCap",              "SW Power Cap"),
    (3,  "HwSlowdown",              "HW Slowdown (thermal/power)"),
    (4,  "SyncBoost",               "Sync Boost"),
    (5,  "SwThermalSlowdown",       "SW Thermal Slowdown"),
    (6,  "HwThermalSlowdown",       "HW Thermal Slowdown"),
    (7,  "HwPowerBrakeSlowdown",    "HW Power Brake Slowdown"),
    (8,  "DisplayClockSetting",     "Display Clock Setting"),
]

# Build masks from pynvml constants if available, else fall back to bit shifts.
def _build_mask_map() -> dict[str, int]:
    masks: dict[str, int] = {}
    try:
        import pynvml as _pv

        # Try the constant names as they appear in pynvml (varies by version)
        attr_candidates = {
            "GpuIdle":                  ["NVML_CLOCKS_THROTTLE_REASON_GPU_IDLE",
                                          "NVML_CLOCKS_THROTTLE_REASON_GPU_IS_IDLE"],
            "ApplicationsClocksSetting": ["NVML_CLOCKS_THROTTLE_REASON_APPLICATIONS_CLOCKS_SETTING",
                                          "NVML_CLOCKS_THROTTLE_REASON_USER_DEFINED_CLOCKS"],
            "SwPowerCap":               ["NVML_CLOCKS_THROTTLE_REASON_SW_POWER_CAP"],
            "HwSlowdown":               ["NVML_CLOCKS_THROTTLE_REASON_HW_SLOWDOWN"],
            "SyncBoost":                ["NVML_CLOCKS_THROTTLE_REASON_SYNC_BOOST"],
            "SwThermalSlowdown":        ["NVML_CLOCKS_THROTTLE_REASON_SW_THERMAL_SLOWDOWN"],
            "HwThermalSlowdown":        ["NVML_CLOCKS_THROTTLE_REASON_HW_THERMAL_SLOWDOWN"],
            "HwPowerBrakeSlowdown":     ["NVML_CLOCKS_THROTTLE_REASON_HW_POWER_BRAKE_SLOWDOWN"],
            "DisplayClockSetting":      ["NVML_CLOCKS_THROTTLE_REASON_DISPLAY_CLOCKS_SETTING",
                                          "NVML_CLOCKS_THROTTLE_REASON_DISPLAY_CLOCKS_SETTING"],
        }
        for key, candidates in attr_candidates.items():
            for attr in candidates:
                if hasattr(_pv, attr):
                    masks[key] = getattr(_pv, attr)
                    break
    except ImportError:
        pass

    # Fill in any missing entries using the standard bit positions
    for bit, name, _ in _THROTTLE_BITS:
        if name not in masks:
            masks[name] = 1 << bit

    return masks


THROTTLE_MASKS: dict[str, int] = _build_mask_map()

# Human-readable labels indexed by constant name
THROTTLE_LABELS: dict[str, str] = {name: label for _, name, label in _THROTTLE_BITS}


# ---------------------------------------------------------------------------
# Decoding helpers
# ---------------------------------------------------------------------------


def decode_mask(mask: int) -> list[str]:
    """Return the list of active throttle reason names for a given bitmask.

    Parameters
    ----------
    mask:
        Raw throttle bitmask from NVML (or from a telemetry CSV sample).

    Returns
    -------
    list[str]
        Constant names of active reasons (e.g. ``["SwPowerCap", "HwSlowdown"]``).
        Returns ``[]`` when no bits are set.

    Examples
    --------
    >>> decode_mask(0)
    []
    >>> "SwPowerCap" in decode_mask(THROTTLE_MASKS["SwPowerCap"])
    True
    """
    if mask == 0:
        return []
    return [name for name, bit_mask in THROTTLE_MASKS.items() if mask & bit_mask]


def decode_mask_human(mask: int) -> list[str]:
    """Like :func:`decode_mask` but returns human-readable labels."""
    return [THROTTLE_LABELS.get(name, name) for name in decode_mask(mask)]


# ---------------------------------------------------------------------------
# Time-in-throttle analysis
# ---------------------------------------------------------------------------


@dataclass
class ThrottleStats:
    """Throttle time statistics computed from a telemetry sample list."""

    total_duration_s: float = 0.0
    """Total elapsed time covered by the sample list (s)."""

    any_throttle_s: float = 0.0
    """Time during which *any* throttle reason was active (s)."""

    per_reason_s: dict[str, float] = field(default_factory=dict)
    """Time spent under each named throttle reason (s)."""

    throttle_fraction: float = 0.0
    """``any_throttle_s / total_duration_s``; 0 when duration is 0."""


def compute_throttle_stats(samples: list) -> ThrottleStats:
    """Compute throttle time statistics from a list of :class:`telemetry.logger.Sample`.

    Uses the trapezoidal time rule (each interval = midpoint between adjacent
    sample timestamps, attributed equally to both endpoints) — which here
    simplifies to: for each consecutive pair, the interval duration is
    attributed to both samples if the reason is active.

    In practice we use the simpler *interval* rule: the interval
    ``[t_i, t_{i+1}]`` is considered throttled if ``samples[i]`` has the
    bit set.  This is consistent with how power integration works.

    Parameters
    ----------
    samples:
        List of :class:`telemetry.logger.Sample` from :class:`telemetry.logger.NvmlLogger`.

    Returns
    -------
    :class:`ThrottleStats`
    """
    stats = ThrottleStats()
    if len(samples) < 2:
        return stats

    t_first = samples[0].t_ns * 1e-9
    t_last = samples[-1].t_ns * 1e-9
    stats.total_duration_s = t_last - t_first

    per_reason: dict[str, float] = {name: 0.0 for name in THROTTLE_MASKS}
    any_throttle = 0.0

    for i in range(len(samples) - 1):
        s = samples[i]
        s_next = samples[i + 1]
        dt = (s_next.t_ns - s.t_ns) * 1e-9

        mask = s.throttle_mask
        # Bit 0 (GpuIdle) is the "no throttle" state on some drivers; skip it.
        active_mask = mask & ~THROTTLE_MASKS.get("GpuIdle", 1)

        if active_mask:
            any_throttle += dt
            for name, bit_mask in THROTTLE_MASKS.items():
                if name == "GpuIdle":
                    continue
                if active_mask & bit_mask:
                    per_reason[name] = per_reason.get(name, 0.0) + dt

    stats.any_throttle_s = any_throttle
    stats.per_reason_s = {k: v for k, v in per_reason.items() if v > 0.0}
    stats.throttle_fraction = (
        any_throttle / stats.total_duration_s if stats.total_duration_s > 0 else 0.0
    )
    return stats


def throttle_summary_lines(stats: ThrottleStats) -> list[str]:
    """Format :class:`ThrottleStats` as a list of human-readable lines."""
    lines = [
        f"Total duration  : {stats.total_duration_s:.2f} s",
        f"Any throttle    : {stats.any_throttle_s:.2f} s  "
        f"({stats.throttle_fraction * 100:.1f} %)",
    ]
    if stats.per_reason_s:
        lines.append("Per-reason breakdown:")
        for name, duration in sorted(stats.per_reason_s.items(), key=lambda x: -x[1]):
            label = THROTTLE_LABELS.get(name, name)
            lines.append(f"  {label:<35s}: {duration:.2f} s")
    else:
        lines.append("Per-reason breakdown: (none)")
    return lines

