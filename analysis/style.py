"""Shared publication styling and semantic policy palette for M6 plots.

All figures import colors, markers, line styles, and policy order from this
module so every plot across the repository binds visual encoding to policy
meaning rather than arbitrary draw order.
"""
from __future__ import annotations

from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

POLICY_ORDER: list[str] = ["fifo", "rr", "ps_rr", "cfs", "eevdf"]

POLICY_LABELS: dict[str, str] = {
    "fifo": "FIFO",
    "rr": "Round Robin",
    "ps_rr": "PS-RR",
    "cfs": "CFS-like",
    "eevdf": "EEVDF",
}

# Colorblind-safe Okabe-Ito-based semantic colors bound to policy identity
POLICY_COLORS: dict[str, str] = {
    "fifo": "#0072B2",   # blue
    "rr": "#E69F00",     # orange
    "ps_rr": "#CC79A7",  # reddish purple
    "cfs": "#009E73",    # bluish green
    "eevdf": "#D55E00",  # vermilion
}

POLICY_MARKERS: dict[str, str] = {
    "fifo": "o",
    "rr": "s",
    "ps_rr": "P",
    "cfs": "^",
    "eevdf": "D",
}

POLICY_LINESTYLES: dict[str, Any] = {
    "fifo": "-",
    "rr": "--",
    "ps_rr": (0, (5, 1, 1, 1)),
    "cfs": "-.",
    "eevdf": ":",
}

THROTTLE_COLORS: dict[str, str] = {
    "sw_power_cap_s": "#E69F00",
    "sw_thermal_s": "#D55E00",
    "hw_thermal_s": "#CC79A7",
    "hw_slowdown_s": "#56B4E9",
}

THROTTLE_LABELS: dict[str, str] = {
    "sw_power_cap_s": "SW Power Cap",
    "sw_thermal_s": "SW Thermal",
    "hw_thermal_s": "HW Thermal",
    "hw_slowdown_s": "HW Slowdown",
}

PREFILL_COLOR = "#1F2937"
DECODE_ALPHA = 0.85


def ordered_policies(present: list[str] | set[str]) -> list[str]:
    """Return ``present`` policies in canonical workspace order."""
    present_set = set(present)
    ordered = [p for p in POLICY_ORDER if p in present_set]
    extras = sorted(p for p in present_set if p not in POLICY_ORDER)
    return ordered + extras


def policy_label(policy: str) -> str:
    return POLICY_LABELS.get(policy, policy.upper())


def policy_color(policy: str) -> str:
    return POLICY_COLORS.get(policy, "#6B7280")


def policy_marker(policy: str) -> str:
    return POLICY_MARKERS.get(policy, "o")


def policy_linestyle(policy: str) -> Any:
    return POLICY_LINESTYLES.get(policy, "-")


def apply_workspace_style() -> None:
    """Apply clean, consistent Matplotlib defaults across all generated figures."""
    plt.rcParams.update(
        {
            "figure.dpi": 150,
            "savefig.dpi": 200,
            "font.size": 10,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.labelsize": 10,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "legend.fontsize": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "grid.linestyle": "-",
            "lines.linewidth": 1.8,
            "lines.markersize": 6.5,
        }
    )
