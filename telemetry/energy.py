"""Energy computation utilities (T1.2).

Provides:
- ``trapezoid_energy(power_w, t_s)`` — integrate a power trace (W) over time (s)
  using the trapezoidal rule, returning energy in Joules.
- ``cross_check_energy(samples)`` — compare the trapezoidal estimate against
  the NVML cumulative energy counter when available.
- ``energy_summary(samples)`` — convenience wrapper returning a dict of key
  energy/power metrics from a list of :class:`telemetry.logger.Sample`.
"""
from __future__ import annotations

import math
from typing import Sequence

# ---------------------------------------------------------------------------
# Core integration
# ---------------------------------------------------------------------------


def trapezoid_energy(power_w: Sequence[float], t_s: Sequence[float]) -> float:
    """Trapezoidal integration of a power trace.

    Parameters
    ----------
    power_w:
        Power samples in Watts. ``NaN`` samples are skipped (no contribution
        to either the integral or the interval).
    t_s:
        Corresponding timestamps in seconds (same length as *power_w*).

    Returns
    -------
    float
        Total energy in Joules.  Returns ``0.0`` if fewer than 2 valid
        (non-NaN) samples are present.

    Examples
    --------
    >>> trapezoid_energy([100.0, 100.0], [0.0, 10.0])
    1000.0
    >>> trapezoid_energy([0.0, 200.0, 200.0], [0.0, 1.0, 2.0])
    300.0
    """
    if len(power_w) != len(t_s):
        raise ValueError(
            f"power_w and t_s must have the same length ({len(power_w)} vs {len(t_s)})"
        )

    # Filter out NaN entries
    valid = [(t, p) for t, p in zip(t_s, power_w) if not (math.isnan(t) or math.isnan(p))]

    if len(valid) < 2:
        return 0.0

    energy = 0.0
    for i in range(1, len(valid)):
        t0, p0 = valid[i - 1]
        t1, p1 = valid[i]
        dt = t1 - t0
        if dt < 0:
            raise ValueError(
                f"Timestamps must be non-decreasing (got {t0} then {t1} at index {i})"
            )
        energy += 0.5 * (p0 + p1) * dt

    return energy


# ---------------------------------------------------------------------------
# Cross-check with NVML cumulative counter
# ---------------------------------------------------------------------------


def cross_check_energy(
    samples: list,
    warn_threshold_pct: float = 5.0,
) -> dict:
    """Compare trapezoidal energy estimate against the NVML energy counter.

    Parameters
    ----------
    samples:
        List of :class:`telemetry.logger.Sample` objects from
        :class:`telemetry.logger.NvmlLogger`.
    warn_threshold_pct:
        If the two estimates differ by more than this percentage, a warning
        entry is added to the returned dict.

    Returns
    -------
    dict with keys:
        ``trapezoid_j`` — energy from trapezoidal integration (J)
        ``nvml_counter_j`` — energy from NVML counter delta (J); ``None`` if unavailable
        ``delta_j`` — absolute difference (J); ``None`` if unavailable
        ``delta_pct`` — relative difference (%; ``None`` if unavailable)
        ``warn`` — ``True`` if the relative difference exceeds the threshold
    """
    if not samples:
        return {
            "trapezoid_j": 0.0,
            "nvml_counter_j": None,
            "delta_j": None,
            "delta_pct": None,
            "warn": False,
        }

    t_s = [s.t_ns * 1e-9 for s in samples]
    power_w = [s.power_w for s in samples]
    trap_j = trapezoid_energy(power_w, t_s)

    # NVML cumulative counter delta
    nvml_j: float | None = None
    energy_vals = [s.energy_j for s in samples if not math.isnan(s.energy_j)]
    if len(energy_vals) >= 2:
        nvml_j = energy_vals[-1] - energy_vals[0]

    if nvml_j is not None:
        delta_j = abs(trap_j - nvml_j)
        # Use average of both as the denominator so neither estimate is treated
        # as ground truth.
        avg = 0.5 * (trap_j + nvml_j)
        delta_pct = (delta_j / avg * 100.0) if avg > 0 else 0.0
        warn = delta_pct > warn_threshold_pct
    else:
        delta_j = None
        delta_pct = None
        warn = False

    return {
        "trapezoid_j": trap_j,
        "nvml_counter_j": nvml_j,
        "delta_j": delta_j,
        "delta_pct": delta_pct,
        "warn": warn,
    }


# ---------------------------------------------------------------------------
# Convenience summary
# ---------------------------------------------------------------------------


def energy_summary(samples: list) -> dict:
    """Compute key energy and power metrics from a sample list.

    Parameters
    ----------
    samples:
        List of :class:`telemetry.logger.Sample` objects.

    Returns
    -------
    dict with keys:
        ``duration_s`` — elapsed time (s) from first to last sample
        ``n_samples`` — total sample count
        ``trapezoid_j`` — total energy via trapezoidal integration
        ``energy_per_token_j`` — ``None`` (caller supplies token count)
        ``mean_power_w`` — arithmetic mean of non-NaN power samples
        ``peak_power_w`` — maximum non-NaN power sample
        ``nvml_counter_j`` — NVML cumulative counter delta (or ``None``)
        ``delta_pct`` — discrepancy between methods (or ``None``)
        ``warn_energy_crosscheck`` — ``True`` if discrepancy > 5 %
        ``peak_temp_c`` — maximum non-NaN temperature
        ``final_temp_c`` — last non-NaN temperature
    """
    if not samples:
        return {
            "duration_s": 0.0, "n_samples": 0,
            "trapezoid_j": 0.0, "energy_per_token_j": None,
            "mean_power_w": float("nan"), "peak_power_w": float("nan"),
            "nvml_counter_j": None, "delta_pct": None,
            "warn_energy_crosscheck": False,
            "peak_temp_c": float("nan"), "final_temp_c": float("nan"),
        }

    t_ns_first = samples[0].t_ns
    t_ns_last = samples[-1].t_ns
    duration_s = (t_ns_last - t_ns_first) * 1e-9

    cc = cross_check_energy(samples)

    valid_powers = [s.power_w for s in samples if not math.isnan(s.power_w)]
    mean_power = sum(valid_powers) / len(valid_powers) if valid_powers else float("nan")
    peak_power = max(valid_powers) if valid_powers else float("nan")

    valid_temps = [s.temp_c for s in samples if not math.isnan(s.temp_c)]
    peak_temp = max(valid_temps) if valid_temps else float("nan")
    final_temp = valid_temps[-1] if valid_temps else float("nan")

    return {
        "duration_s": duration_s,
        "n_samples": len(samples),
        "trapezoid_j": cc["trapezoid_j"],
        "energy_per_token_j": None,
        "mean_power_w": mean_power,
        "peak_power_w": peak_power,
        "nvml_counter_j": cc["nvml_counter_j"],
        "delta_pct": cc["delta_pct"],
        "warn_energy_crosscheck": cc["warn"],
        "peak_temp_c": peak_temp,
        "final_temp_c": final_temp,
    }

