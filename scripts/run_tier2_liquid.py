#!/usr/bin/env python3
"""Turnkey Tier 2 GPU validation suite for ``liquid`` (NVIDIA RTX 4070).

Runs three targeted follow-up experiments strictly into ``results/raw_tier2/``
without touching any immutable V1/V2 campaign directories:

- ``2a`` (**Hardware Power-Cap Head-to-Head**): Compares Round Robin and PS-RR
  at the default 200 W TDP limit vs. a hardware 160 W power cap
  (``nvidia-smi -pl 160`` / NVML power limit) on ``stress/vram_stress/C=16``.
- ``2b`` (**Real-Hardware Mechanism Ablation**): Evaluates RR, 1-boot one-way
  PS-RR, bounded-bootstrap PS-RR without wave pacing, and full frozen V2 PS-RR
  on ``stress/vram_stress/C=16`` on real silicon.
- ``2c`` (**Open-Loop Bursty Poisson Arrivals**): Evaluates RR vs. PS-RR under
  real-time Poisson arrivals (``real_time_arrivals=True``) at 60%, 80%, and 95%
  target GPU utilization on ``stress/homogeneous`` (32 requests, max ``C=16``).

Examples::

    # Check NVML power-limit permissions before running 2a on liquid
    python scripts/run_tier2_liquid.py --exp 2a --preflight

    # Run all three Tier 2 experiments on RTX 4070 (final protocol, 56 C cooldown)
    python scripts/run_tier2_liquid.py --exp all --env final --cooldown-target 56

    # Fast offline dry-run with MockBackend
    python scripts/run_tier2_liquid.py --exp all --backend mock --skip-cooldown --reps 2
"""
from __future__ import annotations

import argparse
import copy
import datetime
import json
import random
import signal
import subprocess
import sys
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from harness.runner import DEFAULT_CONFIG, build_backend, load_config, run_single_experiment
from workload.generate import DEFAULT_PROMPT_BANK, RequestSpec, WorkloadSpec, generate_workload


# ---------------------------------------------------------------------------
# Safe Hardware Power-Limit Guard (NVML primary, sudo -n nvidia-smi fallback)
# ---------------------------------------------------------------------------

class GpuPowerLimitGuard:
    """Context manager that sets a GPU power limit and always restores default.

    Works on real NVIDIA GPUs via ``pynvml.nvmlDeviceSetPowerManagementLimit``
    (falling back to ``sudo -n nvidia-smi -i <dev> -pl <watts>``). In dry-run
    / mock mode (``dry_run=True``), records requested transitions without
    touching hardware.
    """

    def __init__(self, device_id: int = 0, default_watts: int = 200, dry_run: bool = False) -> None:
        self.device_id = int(device_id)
        self.default_watts = int(default_watts)
        self.dry_run = bool(dry_run)
        self.original_watts: int | None = None
        self.history: list[int] = []
        self._prev_sigint: Any = None
        self._prev_sigterm: Any = None

    def query_current_watts(self) -> int:
        if self.dry_run:
            return self.history[-1] if self.history else self.default_watts
        import pynvml

        pynvml.nvmlInit()
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(self.device_id)
            mw = int(pynvml.nvmlDeviceGetPowerManagementLimit(handle))
            return int(round(mw / 1000.0))
        finally:
            pynvml.nvmlShutdown()

    def set_limit_watts(self, watts: int) -> str:
        watts = int(watts)
        self.history.append(watts)
        if self.dry_run:
            return "dry_run"

        # 1. Try direct NVML call (works when user has CAP_SYS_ADMIN / root)
        nvml_err: Exception | None = None
        try:
            import pynvml

            pynvml.nvmlInit()
            try:
                handle = pynvml.nvmlDeviceGetHandleByIndex(self.device_id)
                pynvml.nvmlDeviceSetPowerManagementLimit(handle, watts * 1000)
                return "nvml"
            finally:
                pynvml.nvmlShutdown()
        except Exception as exc:
            nvml_err = exc

        # 2. Fallback to passwordless sudo nvidia-smi
        cmd = ["sudo", "-n", "nvidia-smi", "-i", str(self.device_id), "-pl", str(watts)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0:
            return "sudo_nvidia_smi"

        raise PermissionError(
            f"Cannot set GPU {self.device_id} power limit to {watts} W.\n"
            f"  NVML error: {nvml_err}\n"
            f"  sudo nvidia-smi stderr: {proc.stderr.strip()}\n"
            "To run Experiment 2a on liquid, either run under sudo or grant passwordless "
            "sudo for `/usr/bin/nvidia-smi -i 0 -pl *` (or run `--exp 2b` and `--exp 2c`, "
            "which require no root privileges)."
        )

    def restore(self) -> None:
        target = self.original_watts if self.original_watts is not None else self.default_watts
        try:
            self.set_limit_watts(target)
        except Exception as exc:
            print(f"[WARNING] Failed to restore GPU power limit to {target} W: {exc}", file=sys.stderr)

    def __enter__(self) -> "GpuPowerLimitGuard":
        self.original_watts = self.query_current_watts()

        def _handle_signal(signum: int, _frame: Any) -> None:
            self.restore()
            raise KeyboardInterrupt(f"Interrupted by signal {signum}; restored GPU power limit.")

        self._prev_sigint = signal.getsignal(signal.SIGINT)
        self._prev_sigterm = signal.getsignal(signal.SIGTERM)
        signal.signal(signal.SIGINT, _handle_signal)
        signal.signal(signal.SIGTERM, _handle_signal)
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        try:
            self.restore()
        finally:
            if self._prev_sigint is not None:
                signal.signal(signal.SIGINT, self._prev_sigint)
            if self._prev_sigterm is not None:
                signal.signal(signal.SIGTERM, self._prev_sigterm)


# ---------------------------------------------------------------------------
# Workload builder for Tier 2C open-loop Poisson arrivals
# ---------------------------------------------------------------------------

def build_poisson_workload(
    base_spec: WorkloadSpec,
    arrival_rate_rps: float,
    seed: int,
    label_suffix: str,
) -> WorkloadSpec:
    """Assign deterministic exponential inter-arrival times to an existing workload."""
    rng = random.Random(seed)
    t = 0.0
    reqs: list[RequestSpec] = []
    for idx, req in enumerate(base_spec.requests):
        if idx > 0:
            t += rng.expovariate(max(float(arrival_rate_rps), 1e-6))
        reqs.append(replace(req, arrival_time_s=round(t, 4)))
    return WorkloadSpec(
        profile=f"{base_spec.profile}_{label_suffix}",
        seed=seed,
        num_requests=len(reqs),
        prompt_bank_version=base_spec.prompt_bank_version,
        prompt_bank_sha256=base_spec.prompt_bank_sha256,
        requests=reqs,
    )


# ---------------------------------------------------------------------------
# Tier 2 Experiment Runners
# ---------------------------------------------------------------------------

def _make_cfg_with_ps_override(
    base_cfg: dict[str, Any],
    model_profile: str,
    cooldown_target_c: float | None,
    ps_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = copy.deepcopy(base_cfg)
    if cooldown_target_c is not None:
        cfg.setdefault("telemetry", {})["cooldown_target_temp_c"] = float(cooldown_target_c)
    if ps_overrides:
        ps = cfg.setdefault("scheduler", {}).setdefault("power_shaping_rr", {})
        ps.update(ps_overrides)
        profiles = ps.setdefault("model_profiles", {})
        prof_cfg = profiles.setdefault(model_profile, {})
        prof_cfg.update(ps_overrides)
    return cfg


def run_exp_2a(
    backend: Any,
    base_cfg: dict[str, Any],
    output_root: Path,
    model_profile: str,
    reps: int,
    seed: int,
    env_label: str,
    skip_cooldown: bool,
    cooldown_target_c: float | None,
    power_cap_w: int,
    default_tdp_w: int,
    dry_run_power: bool,
    num_requests: int = 32,
    token_scale: float = 1.0,
) -> list[dict[str, Any]]:
    """Experiment 2A: RR & PS-RR at default TDP vs. hardware power cap (e.g. 160 W)."""
    out_dir = output_root / "exp2a_power_cap"
    out_dir.mkdir(parents=True, exist_ok=True)
    campaign_id = f"{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_tier2a_{uuid.uuid4().hex[:6]}"

    wl_spec = generate_workload(
        profile="vram_stress",
        num_requests=num_requests,
        seed=seed,
        workload_cfg=base_cfg.get("workload", {}),
        prompt_bank_path=DEFAULT_PROMPT_BANK,
        token_scale=token_scale,
    )
    conditions = [
        ("rr_pl200", "rr", default_tdp_w),
        ("ps_rr_pl200", "ps_rr", default_tdp_w),
        (f"rr_pl{power_cap_w}", "rr", power_cap_w),
        (f"ps_rr_pl{power_cap_w}", "ps_rr", power_cap_w),
    ]
    cfg = _make_cfg_with_ps_override(base_cfg, model_profile, cooldown_target_c)
    manifests: list[dict[str, Any]] = []
    rng = random.Random(seed + 201)

    with GpuPowerLimitGuard(
        device_id=int(base_cfg.get("telemetry", {}).get("device_id", 0)),
        default_watts=default_tdp_w,
        dry_run=dry_run_power,
    ) as guard:
        for rep in range(reps):
            order = list(conditions)
            rng.shuffle(order)
            for cond_label, policy_name, pl_w in order:
                method = guard.set_limit_watts(pl_w)
                man = run_single_experiment(
                    backend=backend,
                    cfg=cfg,
                    model_profile=model_profile,
                    workload_spec=wl_spec,
                    policy_name=policy_name,
                    concurrency=16,
                    repetition=rep,
                    output_dir=out_dir,
                    env_label=env_label,
                    skip_cooldown=skip_cooldown,
                    real_time_arrivals=False,
                    strict_exclusive_gpu=(env_label == "final"),
                    campaign_id=campaign_id,
                    run_options={
                        "tier2_experiment": "2a_power_cap",
                        "condition_label": cond_label,
                        "hardware_power_limit_w": int(pl_w),
                        "power_limit_method": method,
                    },
                )
                manifests.append(man)
    return manifests


def run_exp_2b(
    backend: Any,
    base_cfg: dict[str, Any],
    output_root: Path,
    model_profile: str,
    reps: int,
    seed: int,
    env_label: str,
    skip_cooldown: bool,
    cooldown_target_c: float | None,
    num_requests: int = 32,
    token_scale: float = 1.0,
) -> list[dict[str, Any]]:
    """Experiment 2B: Real-hardware mechanism ablation on stress/vram_stress/C=16."""
    out_dir = output_root / "exp2b_ablation"
    out_dir.mkdir(parents=True, exist_ok=True)
    campaign_id = f"{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_tier2b_{uuid.uuid4().hex[:6]}"

    wl_spec = generate_workload(
        profile="vram_stress",
        num_requests=num_requests,
        seed=seed,
        workload_cfg=base_cfg.get("workload", {}),
        prompt_bank_path=DEFAULT_PROMPT_BANK,
        token_scale=token_scale,
    )
    variants: list[tuple[str, str, dict[str, Any] | None]] = [
        ("rr", "rr", None),
        ("ps_rr_1boot", "ps_rr", {"bootstrap_enabled": True, "bootstrap_max_prefill_burst": None, "symmetric_round_pacing": False}),
        ("ps_rr_nopace", "ps_rr", {"bootstrap_enabled": True, "bootstrap_max_prefill_burst": 4, "symmetric_round_pacing": False}),
        ("ps_rr_full", "ps_rr", {"bootstrap_enabled": True, "bootstrap_max_prefill_burst": 4, "symmetric_round_pacing": True}),
    ]
    manifests: list[dict[str, Any]] = []
    rng = random.Random(seed + 202)

    for rep in range(reps):
        order = list(variants)
        rng.shuffle(order)
        for var_label, policy_name, ps_ov in order:
            cfg = _make_cfg_with_ps_override(base_cfg, model_profile, cooldown_target_c, ps_ov)
            man = run_single_experiment(
                backend=backend,
                cfg=cfg,
                model_profile=model_profile,
                workload_spec=wl_spec,
                policy_name=policy_name,
                concurrency=16,
                repetition=rep,
                output_dir=out_dir,
                env_label=env_label,
                skip_cooldown=skip_cooldown,
                real_time_arrivals=False,
                strict_exclusive_gpu=(env_label == "final"),
                campaign_id=campaign_id,
                run_options={
                    "tier2_experiment": "2b_ablation",
                    "condition_label": var_label,
                    "ablation_variant": var_label,
                },
            )
            manifests.append(man)
    return manifests


def run_exp_2c(
    backend: Any,
    base_cfg: dict[str, Any],
    output_root: Path,
    model_profile: str,
    reps: int,
    seed: int,
    env_label: str,
    skip_cooldown: bool,
    cooldown_target_c: float | None,
    util_targets: list[float],
    mean_service_s: float = 4.25,
    num_requests: int = 32,
    token_scale: float = 1.0,
) -> list[dict[str, Any]]:
    """Experiment 2C: Open-loop bursty Poisson arrival sweep (real_time_arrivals=True)."""
    out_dir = output_root / "exp2c_poisson"
    out_dir.mkdir(parents=True, exist_ok=True)
    campaign_id = f"{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_tier2c_{uuid.uuid4().hex[:6]}"

    base_wl = generate_workload(
        profile="homogeneous",
        num_requests=num_requests,
        seed=seed,
        workload_cfg=base_cfg.get("workload", {}),
        prompt_bank_path=DEFAULT_PROMPT_BANK,
        token_scale=token_scale,
    )
    cfg = _make_cfg_with_ps_override(base_cfg, model_profile, cooldown_target_c)
    manifests: list[dict[str, Any]] = []
    rng = random.Random(seed + 203)

    for util in util_targets:
        rate_rps = float(util) / max(float(mean_service_s), 1e-3)
        pct_tag = f"u{int(round(util * 100))}"
        wl_spec = build_poisson_workload(base_wl, arrival_rate_rps=rate_rps, seed=seed + int(round(util * 1000)), label_suffix=f"poisson_{pct_tag}")
        for rep in range(reps):
            pols = ["rr", "ps_rr"]
            rng.shuffle(pols)
            for pol in pols:
                man = run_single_experiment(
                    backend=backend,
                    cfg=cfg,
                    model_profile=model_profile,
                    workload_spec=wl_spec,
                    policy_name=pol,
                    concurrency=16,
                    repetition=rep,
                    output_dir=out_dir,
                    env_label=env_label,
                    skip_cooldown=skip_cooldown,
                    real_time_arrivals=True,
                    strict_exclusive_gpu=(env_label == "final"),
                    campaign_id=campaign_id,
                    run_options={
                        "tier2_experiment": "2c_poisson",
                        "condition_label": f"{pol}_{pct_tag}",
                        "target_utilization": float(util),
                        "arrival_rate_rps": float(rate_rps),
                    },
                )
                manifests.append(man)
    return manifests


def main() -> None:
    parser = argparse.ArgumentParser(description="Tier 2 GPU validation suite for liquid (RTX 4070)")
    parser.add_argument("--exp", choices=["2a", "2b", "2c", "all"], default="all")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--model", default="stress", choices=["baseline", "stress", "debug"])
    parser.add_argument("--backend", default=None, choices=["pytorch", "mock"])
    parser.add_argument("--env", default="final")
    parser.add_argument("--reps", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--power-cap", type=int, default=160)
    parser.add_argument("--default-tdp", type=int, default=200)
    parser.add_argument("--cooldown-target", type=float, default=56.0)
    parser.add_argument("--skip-cooldown", action="store_true")
    parser.add_argument("--output-dir", default=str(_REPO_ROOT / "results" / "raw_tier2"))
    parser.add_argument("--utils", default="0.60,0.80,0.95", help="Comma-separated utilization targets for 2c")
    parser.add_argument("--mean-service-s", type=float, default=4.25, help="Single-request service time (s) for 2c Poisson rate")
    parser.add_argument("--preflight", action="store_true", help="Verify power-limit permissions only and exit")
    args = parser.parse_args()

    cfg = load_config(args.config)
    device_id = int(cfg.get("telemetry", {}).get("device_id", 0))
    dry_run_power = (args.backend == "mock")

    if args.preflight:
        with GpuPowerLimitGuard(device_id=device_id, default_watts=args.default_tdp, dry_run=dry_run_power) as g:
            cur = g.query_current_watts()
            method = g.set_limit_watts(args.power_cap)
            print(f"[PREFLIGHT OK] GPU {device_id} power limit set {cur} W -> {args.power_cap} W via {method}; restoring to {cur} W.")
        return

    model_cfg = cfg["models"][args.model]
    backend = build_backend(cfg.get("engine", {}), model_cfg, backend_override=args.backend)
    out_root = Path(args.output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    util_list = [float(x.strip()) for x in args.utils.split(",") if x.strip()]

    all_manifests: list[dict[str, Any]] = []
    if args.exp in ("2a", "all"):
        print("=== Running Tier 2A: Hardware Power-Cap Head-to-Head ===")
        all_manifests.extend(
            run_exp_2a(
                backend, cfg, out_root, args.model, args.reps, args.seed,
                args.env, args.skip_cooldown, args.cooldown_target,
                args.power_cap, args.default_tdp, dry_run_power,
            )
        )
    if args.exp in ("2b", "all"):
        print("=== Running Tier 2B: Real-Hardware Mechanism Ablation ===")
        all_manifests.extend(
            run_exp_2b(
                backend, cfg, out_root, args.model, args.reps, args.seed,
                args.env, args.skip_cooldown, args.cooldown_target,
            )
        )
    if args.exp in ("2c", "all"):
        print("=== Running Tier 2C: Open-Loop Bursty Poisson Arrivals ===")
        all_manifests.extend(
            run_exp_2c(
                backend, cfg, out_root, args.model, args.reps, args.seed,
                args.env, args.skip_cooldown, args.cooldown_target,
                util_list, mean_service_s=args.mean_service_s,
            )
        )

    print(f"Completed {len(all_manifests)} Tier 2 runs under {out_root}.")


if __name__ == "__main__":
    main()
