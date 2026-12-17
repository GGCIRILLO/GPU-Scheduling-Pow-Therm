"""NVML telemetry logger (T1.1).

Runs a background thread at ~10 Hz, records GPU power, energy, temperature,
clocks, utilisation, and throttle reasons to an in-memory list that can be
flushed to a CSV file. Degrades gracefully when any NVML counter is
unavailable on the target device (missing fields written as NaN).

Usage::

    logger = NvmlLogger(device_id=0, rate_hz=10)
    logger.start()
    # ... run your workload ...
    logger.stop()
    logger.to_csv("results/raw/telemetry_run0.csv", metadata={"policy": "fifo"})

The CSV header encodes capability flags and run metadata as ``# key: value``
comment lines so the file remains machine-readable with ``pandas.read_csv(...,
comment="#")``.
"""
from __future__ import annotations

import csv
import io
import math
import threading
import time
from dataclasses import dataclass, field, fields, asdict
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# NVML backend (optional, degrades gracefully)
# ---------------------------------------------------------------------------

try:
    import pynvml as _pynvml  # nvidia-ml-py

    _PYNVML_AVAILABLE = True
except ImportError:  # pragma: no cover
    _pynvml = None  # type: ignore[assignment]
    _PYNVML_AVAILABLE = False


def _nvml_available() -> bool:
    if not _PYNVML_AVAILABLE:
        return False
    try:
        _pynvml.nvmlInit()
        _pynvml.nvmlShutdown()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Data record
# ---------------------------------------------------------------------------

_NaN = float("nan")


@dataclass
class Sample:
    """One telemetry sample. Fields are ``NaN`` when unavailable."""

    t_ns: int           # monotonic timestamp in nanoseconds
    power_w: float      # GPU power draw (W)
    energy_j: float     # cumulative NVML energy (J); NaN if unavailable
    temp_c: float       # GPU temperature (°C)
    sm_clock_mhz: int   # SM clock (MHz)
    mem_clock_mhz: int  # Memory clock (MHz)
    util_gpu: float     # GPU utilisation 0-100 %
    util_mem: float     # Memory utilisation 0-100 %
    throttle_mask: int  # Throttle reason bitmask (0 = none)


_SAMPLE_FIELDS = [f.name for f in fields(Sample)]

# ---------------------------------------------------------------------------
# Capability probe
# ---------------------------------------------------------------------------


@dataclass
class DeviceCapabilities:
    """Flags indicating which NVML counters are available on this device."""

    power: bool = False
    energy_counter: bool = False
    throttle_reasons: bool = False
    power_limit_w: float | None = None
    power_limit_control: bool | None = None  # Write access untested. Never probe by writing.
    sm_clock: bool = False
    mem_clock: bool = False
    utilisation: bool = False
    temperature: bool = False
    name: str = "unknown"
    driver_version: str = "unknown"
    nvml_version: str = "unknown"
    compute_capability: str = "unknown"
    total_memory_mib: int = 0

    @classmethod
    def probe(cls, device_id: int = 0) -> "DeviceCapabilities":
        """Probe the device and return a populated capabilities object."""
        caps = cls()
        if not _PYNVML_AVAILABLE:
            return caps
        try:
            _pynvml.nvmlInit()
            handle = _pynvml.nvmlDeviceGetHandleByIndex(device_id)

            # --- identity ---
            try:
                raw = _pynvml.nvmlDeviceGetName(handle)
                caps.name = raw.decode() if isinstance(raw, bytes) else str(raw)
            except Exception:
                pass

            try:
                caps.driver_version = _pynvml.nvmlSystemGetDriverVersion()
            except Exception:
                pass

            try:
                caps.nvml_version = _pynvml.nvmlSystemGetNVMLVersion()
            except Exception:
                pass

            try:
                major, minor = _pynvml.nvmlDeviceGetCudaComputeCapability(handle)
                caps.compute_capability = f"{major}.{minor}"
            except Exception:
                pass

            try:
                info = _pynvml.nvmlDeviceGetMemoryInfo(handle)
                caps.total_memory_mib = info.total // (1024 * 1024)
            except Exception:
                pass

            # --- counters ---
            try:
                _pynvml.nvmlDeviceGetPowerUsage(handle)
                caps.power = True
            except Exception:
                pass

            try:
                _pynvml.nvmlDeviceGetTotalEnergyConsumption(handle)
                caps.energy_counter = True
            except Exception:
                pass

            try:
                _pynvml.nvmlDeviceGetCurrentClocksThrottleReasons(handle)
                caps.throttle_reasons = True
            except Exception:
                pass

            try:
                caps.power_limit_w = _pynvml.nvmlDeviceGetEnforcedPowerLimit(handle) / 1000.0
            except Exception:
                pass

            try:
                _pynvml.nvmlDeviceGetClockInfo(handle, _pynvml.NVML_CLOCK_SM)
                caps.sm_clock = True
            except Exception:
                pass

            try:
                _pynvml.nvmlDeviceGetClockInfo(handle, _pynvml.NVML_CLOCK_MEM)
                caps.mem_clock = True
            except Exception:
                pass

            try:
                _pynvml.nvmlDeviceGetUtilizationRates(handle)
                caps.utilisation = True
            except Exception:
                pass

            try:
                _pynvml.nvmlDeviceGetTemperature(handle, _pynvml.NVML_TEMPERATURE_GPU)
                caps.temperature = True
            except Exception:
                pass

        except Exception:
            pass
        finally:
            try:
                _pynvml.nvmlShutdown()
            except Exception:
                pass

        return caps

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Logger
# ---------------------------------------------------------------------------


class NvmlLogger:
    """Background-thread NVML telemetry sampler.

    Parameters
    ----------
    device_id:
        GPU device index (default 0).
    rate_hz:
        Target sampling rate in Hz (default 10).  The actual rate may be
        slightly lower due to OS scheduling jitter.
    """

    def __init__(self, device_id: int = 0, rate_hz: float = 10.0, log_throttle_reasons: bool = True) -> None:
        self.device_id = device_id
        self.rate_hz = rate_hz
        self.log_throttle_reasons = log_throttle_reasons
        self._interval = 1.0 / rate_hz

        self._samples: list[Sample] = []
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._running = False

        # Probe capabilities once at construction (before NVML init in thread)
        self.caps = DeviceCapabilities.probe(device_id)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start the background sampling thread."""
        if self._running:
            raise RuntimeError("Logger is already running.")
        self._stop_event.clear()
        with self._lock:
            self._samples.clear()
        self._thread = threading.Thread(
            target=self._run, name="nvml-logger", daemon=True
        )
        self._running = True
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Signal the sampling thread to stop and wait for it."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        self._running = False

    def get_samples(self) -> list[Sample]:
        """Return a snapshot of collected samples (thread-safe copy)."""
        with self._lock:
            return list(self._samples)

    def to_csv(
        self,
        path: str | Path,
        metadata: dict[str, Any] | None = None,
    ) -> Path:
        """Write samples to a CSV file with comment-line metadata header.

        Parameters
        ----------
        path:
            Destination file path; parent directories are created as needed.
        metadata:
            Extra key/value pairs written as ``# key: value`` comment lines
            (e.g. policy name, seed, run index).
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        samples = self.get_samples()

        with path.open("x", newline="", encoding="utf-8") as f:
            # --- metadata comment lines ---
            f.write(f"# gpu_name: {self.caps.name}\n")
            f.write(f"# driver_version: {self.caps.driver_version}\n")
            f.write(f"# nvml_version: {self.caps.nvml_version}\n")
            f.write(f"# compute_capability: {self.caps.compute_capability}\n")
            f.write(f"# total_memory_mib: {self.caps.total_memory_mib}\n")
            f.write(f"# device_id: {self.device_id}\n")
            f.write(f"# rate_hz: {self.rate_hz}\n")
            f.write(f"# n_samples: {len(samples)}\n")
            f.write(f"# cap_power: {self.caps.power}\n")
            f.write(f"# cap_energy_counter: {self.caps.energy_counter}\n")
            f.write(f"# cap_throttle_reasons: {self.caps.throttle_reasons}\n")
            f.write(f"# cap_sm_clock: {self.caps.sm_clock}\n")
            f.write(f"# cap_mem_clock: {self.caps.mem_clock}\n")
            f.write(f"# cap_utilisation: {self.caps.utilisation}\n")
            f.write(f"# cap_temperature: {self.caps.temperature}\n")

            if metadata:
                for k, v in metadata.items():
                    f.write(f"# {k}: {v}\n")

            writer = csv.writer(f)
            writer.writerow(_SAMPLE_FIELDS)
            for s in samples:
                writer.writerow(
                    [
                        s.t_ns,
                        _fmt(s.power_w),
                        _fmt(s.energy_j),
                        _fmt(s.temp_c),
                        s.sm_clock_mhz if not math.isnan(s.sm_clock_mhz) else "",  # type: ignore[arg-type]
                        s.mem_clock_mhz if not math.isnan(s.mem_clock_mhz) else "",  # type: ignore[arg-type]
                        _fmt(s.util_gpu),
                        _fmt(s.util_mem),
                        s.throttle_mask,
                    ]
                )

        return path

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _run(self) -> None:
        """Sampling loop executed in the background thread."""
        handle = None
        nvml_ok = False

        if _PYNVML_AVAILABLE:
            try:
                _pynvml.nvmlInit()
                handle = _pynvml.nvmlDeviceGetHandleByIndex(self.device_id)
                nvml_ok = True
            except Exception as exc:
                # Non-fatal: log once, then fall through to null-sample mode.
                import warnings
                warnings.warn(
                    f"[NvmlLogger] NVML init failed on device {self.device_id}: {exc}. "
                    "All samples will be NaN.",
                    stacklevel=1,
                )

        try:
            while not self._stop_event.is_set():
                t0 = time.monotonic()

                sample = self._read_sample(handle, nvml_ok)
                with self._lock:
                    self._samples.append(sample)

                elapsed = time.monotonic() - t0
                sleep_for = self._interval - elapsed
                if sleep_for > 0:
                    self._stop_event.wait(sleep_for)

        finally:
            if nvml_ok:
                try:
                    _pynvml.nvmlShutdown()
                except Exception:
                    pass

    def _read_sample(self, handle: Any, nvml_ok: bool) -> Sample:
        t_ns = time.monotonic_ns()

        if not nvml_ok or handle is None:
            return Sample(
                t_ns=t_ns,
                power_w=_NaN, energy_j=_NaN, temp_c=_NaN,
                sm_clock_mhz=0, mem_clock_mhz=0,
                util_gpu=_NaN, util_mem=_NaN,
                throttle_mask=0,
            )

        power_w = _NaN
        energy_j = _NaN
        temp_c = _NaN
        sm_clock_mhz = 0
        mem_clock_mhz = 0
        util_gpu = _NaN
        util_mem = _NaN
        throttle_mask = 0

        if self.caps.power:
            try:
                power_w = _pynvml.nvmlDeviceGetPowerUsage(handle) / 1_000.0  # mW → W
            except Exception:
                pass

        if self.caps.energy_counter:
            try:
                energy_j = _pynvml.nvmlDeviceGetTotalEnergyConsumption(handle) / 1_000.0  # mJ → J
            except Exception:
                pass

        if self.caps.temperature:
            try:
                temp_c = float(_pynvml.nvmlDeviceGetTemperature(handle, _pynvml.NVML_TEMPERATURE_GPU))
            except Exception:
                pass

        if self.caps.sm_clock:
            try:
                sm_clock_mhz = _pynvml.nvmlDeviceGetClockInfo(handle, _pynvml.NVML_CLOCK_SM)
            except Exception:
                pass

        if self.caps.mem_clock:
            try:
                mem_clock_mhz = _pynvml.nvmlDeviceGetClockInfo(handle, _pynvml.NVML_CLOCK_MEM)
            except Exception:
                pass

        if self.caps.utilisation:
            try:
                util = _pynvml.nvmlDeviceGetUtilizationRates(handle)
                util_gpu = float(util.gpu)
                util_mem = float(util.memory)
            except Exception:
                pass

        if self.log_throttle_reasons and self.caps.throttle_reasons:
            try:
                throttle_mask = _pynvml.nvmlDeviceGetCurrentClocksThrottleReasons(handle)
            except Exception:
                pass

        return Sample(
            t_ns=t_ns,
            power_w=power_w,
            energy_j=energy_j,
            temp_c=temp_c,
            sm_clock_mhz=sm_clock_mhz,
            mem_clock_mhz=mem_clock_mhz,
            util_gpu=util_gpu,
            util_mem=util_mem,
            throttle_mask=throttle_mask,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _fmt(v: float) -> str:
    """Format a float: empty string for NaN, else round-trip str."""
    return "" if math.isnan(v) else str(v)


def load_csv(path: str | Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Load a telemetry CSV written by :meth:`NvmlLogger.to_csv`.

    Returns
    -------
    metadata : dict
        Key/value pairs from the ``# key: value`` comment lines.
    rows : list[dict]
        One dict per sample row (all values as strings; use ``float()`` / ``int()``
        with an empty-string guard for NaN fields).
    """
    path = Path(path)
    meta: dict[str, str] = {}
    rows: list[dict[str, str]] = []

    with path.open(encoding="utf-8") as f:
        content = f.read()

    comment_lines = []
    data_lines = []
    for line in content.splitlines():
        if line.startswith("#"):
            comment_lines.append(line[1:].strip())
        else:
            data_lines.append(line)

    for cl in comment_lines:
        if ": " in cl:
            k, _, v = cl.partition(": ")
            meta[k.strip()] = v.strip()

    reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
    for row in reader:
        rows.append(dict(row))

    return meta, rows

