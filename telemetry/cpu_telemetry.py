"""Optional CPU-side telemetry (T1.4).

Reads RAPL energy counters (Linux ``/sys/class/powercap``) and ``hwmon``
temperatures where available.  On systems where these paths do not exist
(e.g. Mac, Windows, containers without ``/sys``), every function returns
``None`` gracefully — this module must never crash.

Usage::

    if cpu_telemetry.rapl_available():
        snapshot = cpu_telemetry.rapl_snapshot()
        # ... do work ...
        delta = cpu_telemetry.rapl_delta(snapshot)
        print(delta)   # {'package-0': 12.4, ...}  energy in Joules

    temp = cpu_telemetry.cpu_temperature_c()   # float | None
    gov  = cpu_telemetry.cpu_governor()         # e.g. "performance" | None
"""
from __future__ import annotations

import os
import time
from pathlib import Path

_SYS_POWERCAP = Path("/sys/class/powercap")
_SYS_HWMON = Path("/sys/class/hwmon")
_SYS_CPU = Path("/sys/devices/system/cpu")


# ---------------------------------------------------------------------------
# RAPL (Intel/AMD Running Average Power Limit)
# ---------------------------------------------------------------------------


def rapl_available() -> bool:
    """Return ``True`` if the RAPL ``powercap`` interface exists."""
    return _SYS_POWERCAP.exists()


def _rapl_zones() -> dict[str, Path]:
    """Return a mapping of ``{zone_name: energy_uj_path}`` for all RAPL zones."""
    zones: dict[str, Path] = {}
    if not rapl_available():
        return zones
    for zone_dir in sorted(_SYS_POWERCAP.iterdir()):
        name_file = zone_dir / "name"
        energy_file = zone_dir / "energy_uj"
        if name_file.exists() and energy_file.exists():
            try:
                name = name_file.read_text().strip()
                zones[name] = energy_file
            except OSError:
                pass
    return zones


def rapl_snapshot() -> dict[str, tuple[float, float]]:
    """Capture a RAPL snapshot: ``{zone_name: (energy_uj, timestamp_s)}``.

    Returns an empty dict when RAPL is unavailable.
    """
    zones = _rapl_zones()
    snapshot: dict[str, tuple[float, float]] = {}
    t = time.monotonic()
    for name, path in zones.items():
        try:
            energy_uj = float(path.read_text().strip())
            snapshot[name] = (energy_uj, t)
        except OSError:
            pass
    return snapshot


def rapl_delta(
    before: dict[str, tuple[float, float]],
    after: dict[str, tuple[float, float]] | None = None,
) -> dict[str, float]:
    """Compute energy consumed (Joules) between two RAPL snapshots.

    If *after* is ``None``, a new snapshot is taken immediately.

    Returns ``{zone_name: energy_j}`` for zones present in both snapshots.
    Handles counter wrap-around (Linux RAPL counters wrap at ``max_energy_uj``).
    """
    if after is None:
        after = rapl_snapshot()

    result: dict[str, float] = {}
    for name in before:
        if name not in after:
            continue
        e0, _ = before[name]
        e1, _ = after[name]

        delta_uj = e1 - e0
        if delta_uj < 0:
            # Counter wrapped; read max_energy_uj for the zone
            zone_dirs = [
                d for d in _SYS_POWERCAP.iterdir()
                if (d / "name").exists() and (d / "name").read_text().strip() == name
            ]
            max_uj = 0.0
            if zone_dirs:
                max_file = zone_dirs[0] / "max_energy_uj"
                if max_file.exists():
                    try:
                        max_uj = float(max_file.read_text().strip())
                    except OSError:
                        pass
            delta_uj += max_uj

        result[name] = delta_uj / 1e6  # µJ → J
    return result


# ---------------------------------------------------------------------------
# hwmon temperature (CPU package)
# ---------------------------------------------------------------------------


def cpu_temperature_c() -> float | None:
    """Return the CPU package temperature in °C, or ``None`` if unavailable.

    Searches ``/sys/class/hwmon`` for a sensor labelled ``"Package id 0"``
    (Intel) or ``"Tdie"`` / ``"Tctl"`` (AMD).  Falls back to the first
    CPU-class hwmon temperature if neither is found.
    """
    if not _SYS_HWMON.exists():
        return None

    # Priority labels (Intel, AMD, generic)
    priority_labels = {"Package id 0", "Tdie", "Tctl", "CPU Temperature"}

    candidates: list[tuple[int, float]] = []  # (priority, temp_c)

    for hwmon_dir in sorted(_SYS_HWMON.iterdir()):
        # Check if this hwmon belongs to a CPU-related driver
        name_file = hwmon_dir / "name"
        driver_name = ""
        if name_file.exists():
            try:
                driver_name = name_file.read_text().strip()
            except OSError:
                pass

        if driver_name not in {"coretemp", "k10temp", "zenpower", "nct6775", "it87", ""}:
            continue

        # Scan temp*_label and temp*_input files
        for label_file in sorted(hwmon_dir.glob("temp*_label")):
            try:
                label = label_file.read_text().strip()
            except OSError:
                continue
            input_file = Path(str(label_file).replace("_label", "_input"))
            if not input_file.exists():
                continue
            try:
                temp_mc = float(input_file.read_text().strip())  # millidegrees
                temp_c = temp_mc / 1000.0
                priority = 0 if label in priority_labels else 1
                candidates.append((priority, temp_c))
            except (OSError, ValueError):
                continue

    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0])
    return candidates[0][1]


# ---------------------------------------------------------------------------
# CPU governor
# ---------------------------------------------------------------------------


def cpu_governor(cpu_id: int = 0) -> str | None:
    """Return the scaling governor for *cpu_id*, or ``None`` if unavailable.

    Example return values: ``"performance"``, ``"powersave"``, ``"schedutil"``.
    """
    gov_path = _SYS_CPU / f"cpu{cpu_id}" / "cpufreq" / "scaling_governor"
    if not gov_path.exists():
        return None
    try:
        return gov_path.read_text().strip()
    except OSError:
        return None


def all_governors() -> dict[int, str]:
    """Return ``{cpu_id: governor}`` for all online CPUs with cpufreq support."""
    result: dict[int, str] = {}
    if not _SYS_CPU.exists():
        return result
    for cpu_dir in sorted(_SYS_CPU.glob("cpu[0-9]*")):
        try:
            cpu_id = int(cpu_dir.name[3:])
        except ValueError:
            continue
        gov = cpu_governor(cpu_id)
        if gov is not None:
            result[cpu_id] = gov
    return result


# ---------------------------------------------------------------------------
# Convenience summary
# ---------------------------------------------------------------------------


def cpu_telemetry_summary() -> dict:
    """Return a dict summarising available CPU telemetry (best-effort).

    Keys: ``rapl_available``, ``cpu_temp_c``, ``cpu_governors``.
    """
    return {
        "rapl_available": rapl_available(),
        "cpu_temp_c": cpu_temperature_c(),
        "cpu_governors": all_governors(),
    }

