"""Append-only experiment harness runner (M5 / T5.3-T5.4).

Orchestrates benchmark sweeps across ``model × workload × concurrency ×
repetition × policy`` with:

- One-time model loading per campaign (reused cleanly across policies/reps)
- Pre-run GPU thermal cooldown with stable-window guard (``scripts/cooldown.py``)
- Competing GPU compute process detection (graceful when NVML unavailable)
- Seeded per-repetition policy order randomization to cancel thermal drift
- 10 Hz background NVML telemetry + optional Linux CPU RAPL/governor capture
- Immutable append-only raw outputs: telemetry CSV, requests CSV, decisions CSV,
  and JSON run manifest with full metadata and cross-policy parity digests
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import io
import json
import os
import random
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

import yaml

from engine.backend import InferenceBackend
from engine.dispatcher import Dispatcher, DispatchResult
from engine.mock_backend import MockInferenceBackend
from engine.pytorch_backend import PyTorchStepBackend
from engine.request import InferenceRequest
from harness.metadata import collect_metadata
from scheduler import create_policy, write_decisions_csv
from scripts.cooldown import wait_for_cooldown
from telemetry.cpu_telemetry import cpu_telemetry_summary, rapl_delta, rapl_snapshot
from telemetry.energy import energy_summary
from telemetry.logger import NvmlLogger
from telemetry.throttle import compute_throttle_stats
from workload.generate import DEFAULT_PROMPT_BANK, WorkloadSpec, generate_workload

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = _REPO_ROOT / "config.yaml"


# ---------------------------------------------------------------------------
# Config & environment helpers
# ---------------------------------------------------------------------------

def load_config(config_path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as f:
        return dict(yaml.safe_load(f))


def check_competing_gpu_processes(device_id: int = 0) -> list[dict[str, Any]] | None:
    """Return any *other* active compute processes on GPU ``device_id``.

    None means the process list could not be queried.
    """
    my_pid = os.getpid()
    others: list[dict[str, Any]] = []
    try:
        import pynvml

        pynvml.nvmlInit()
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(device_id)
            procs = pynvml.nvmlDeviceGetComputeRunningProcesses(handle)
            for p in procs:
                if int(p.pid) == my_pid:
                    continue
                mem_mib = (
                    round(p.usedGpuMemory / (1024 ** 2), 1)
                    if getattr(p, "usedGpuMemory", None) not in (None, 0)
                    else None
                )
                others.append({"pid": int(p.pid), "used_gpu_memory_mib": mem_mib})
        finally:
            pynvml.nvmlShutdown()
    except Exception:
        return None
    return others


def build_backend(
    engine_cfg: dict[str, Any],
    model_cfg: dict[str, Any],
    backend_override: str | None = None,
    device_override: str | None = None,
    ignore_eos: bool = False,
    local_files_only: bool = False,
) -> InferenceBackend:
    """Instantiate and load the requested :class:`InferenceBackend`."""
    backend_kind = (backend_override or engine_cfg.get("backend", "pytorch")).strip().lower()
    cfg = dict(model_cfg)
    if local_files_only:
        cfg["local_files_only"] = True

    if backend_kind == "mock":
        backend: InferenceBackend = MockInferenceBackend(
            vocab_size=int(cfg.get("vocab_size", 256)),
            eos_token_id=None if ignore_eos else 0,
            prefill_ms_per_token=float(cfg.get("mock_prefill_ms_per_token", 0.0)),
            decode_ms_per_token=float(cfg.get("mock_decode_ms_per_token", 0.0)),
        )
        backend.load_model(cfg)
        return backend

    if backend_kind == "pytorch":
        device = device_override or str(engine_cfg.get("device", "auto"))
        backend = PyTorchStepBackend(
            device=device,
            sync_after_step=bool(engine_cfg.get("sync_after_step", True)),
            empty_cache_on_complete=bool(engine_cfg.get("empty_cache_on_complete", False)),
            ignore_eos=ignore_eos,
        )
        backend.load_model(cfg)
        return backend

    raise ValueError(f"Unsupported backend: {backend_kind!r}. Expected 'pytorch' or 'mock'.")


# ---------------------------------------------------------------------------
# Append-only per-request CSV writer / reader
# ---------------------------------------------------------------------------

def write_requests_csv(
    requests: list[InferenceRequest],
    path: str | Path,
    metadata: dict[str, Any] | None = None,
) -> Path:
    """Write per-request metrics to a CSV with ``# key: value`` comment headers."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    records = [r.to_record() for r in requests]
    fieldnames = list(records[0].keys()) if records else []

    with path.open("x", newline="", encoding="utf-8") as f:
        if metadata:
            for k, v in metadata.items():
                f.write(f"# {k}: {v}\n")
        f.write(f"# n_requests: {len(records)}\n")
        if fieldnames:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for rec in records:
                writer.writerow(rec)
    return path


def load_requests_csv(path: str | Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Load a per-request metrics CSV written by :func:`write_requests_csv`."""
    path = Path(path)
    meta: dict[str, str] = {}
    comment_lines: list[str] = []
    data_lines: list[str] = []

    with path.open("r", encoding="utf-8") as f:
        for line in f.read().splitlines():
            if line.startswith("#"):
                comment_lines.append(line[1:].strip())
            else:
                data_lines.append(line)

    for cl in comment_lines:
        if ": " in cl:
            k, _, v = cl.partition(": ")
            meta[k.strip()] = v.strip()

    rows = list(csv.DictReader(io.StringIO("\n".join(data_lines)))) if data_lines else []
    return meta, rows


# ---------------------------------------------------------------------------
# Single run execution
# ---------------------------------------------------------------------------

def _make_run_id(
    model_profile: str,
    workload_profile: str,
    concurrency: int,
    repetition: int,
    policy_name: str,
) -> str:
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    short = uuid.uuid4().hex[:6]
    return f"{ts}_{model_profile}_{workload_profile}_c{concurrency}_r{repetition}_{policy_name}_{short}"


def _json_safe(obj: Any) -> Any:
    """Convert floats NaN/Inf to None so written JSON manifests stay strict RFC 8259."""
    import math

    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    return obj


def run_single_experiment(
    backend: InferenceBackend,
    cfg: dict[str, Any],
    model_profile: str,
    workload_spec: WorkloadSpec,
    policy_name: str,
    concurrency: int,
    repetition: int,
    output_dir: str | Path,
    env_label: str = "local",
    config_path: str | Path = DEFAULT_CONFIG,
    skip_cooldown: bool = False,
    real_time_arrivals: bool = False,
    strict_exclusive_gpu: bool = False,
    verbose: bool = True,
    campaign_id: str | None = None,
    run_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute one ``(model, workload, concurrency, repetition, policy)`` run."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    tel_cfg = cfg.get("telemetry", {})
    sched_cfg = cfg.get("scheduler", {})
    model_cfg = cfg.get("models", {}).get(model_profile, {})

    device_id = int(tel_cfg.get("device_id", 0))
    rate_hz = float(tel_cfg.get("sampling_rate_hz", 10.0))
    prefill_chunk = int(
        model_cfg.get("prefill_chunk_size", sched_cfg.get("prefill_chunk_size", 256))
    )

    # Ensure clean KV cache state before run
    kv_mgr = getattr(backend, "kv_manager", None)
    if kv_mgr is not None:
        kv_mgr.free_all()
        kv_mgr.reset_peaks()

    # Check for competing GPU compute processes
    competing = check_competing_gpu_processes(device_id=device_id)
    if env_label == "final" and not backend.model_info().get("device", "").startswith("cuda"):
        raise RuntimeError("Final runs require a CUDA backend")
    if competing is None and strict_exclusive_gpu:
        raise RuntimeError("Cannot verify exclusive GPU access")
    if competing:
        msg = f"[harness] Competing GPU processes detected on device {device_id}: {competing}"
        if strict_exclusive_gpu:
            raise RuntimeError(msg)
        if verbose:
            print(f"  [WARNING] {msg}")

    # Thermal cooldown before each run
    if skip_cooldown:
        cooldown_res = {
            "success": True,
            "elapsed_s": 0.0,
            "final_temp_c": None,
            "nvml_available": False,
            "skipped": True,
        }
    else:
        cooldown_res = wait_for_cooldown(
            target_c=float(tel_cfg.get("cooldown_target_temp_c", 45.0)),
            stable_s=float(tel_cfg.get("cooldown_stable_s", 5.0)),
            timeout_s=float(tel_cfg.get("cooldown_timeout_s", 300.0)),
            device_id=device_id,
            verbose=verbose,
        )
        cooldown_res["skipped"] = False

    if env_label == "final" and (
        cooldown_res["skipped"] or not cooldown_res["success"]
        or not cooldown_res["nvml_available"] or cooldown_res["final_temp_c"] is None
    ):
        raise RuntimeError(f"Final run requires a verified cooldown: {cooldown_res}")

    meta = collect_metadata(config_path=config_path, device_id=device_id)
    cpu_info = cpu_telemetry_summary()
    rapl_before = rapl_snapshot()

    run_id = _make_run_id(model_profile, workload_spec.profile, concurrency, repetition, policy_name)
    timestamp_utc = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

    # Start background NVML telemetry
    backend.reset_memory_peaks()
    logger = NvmlLogger(
        device_id=device_id, rate_hz=rate_hz,
        log_throttle_reasons=bool(tel_cfg.get("log_throttle_reasons", True)),
    )
    logger.start()

    try:
        fresh_requests = workload_spec.to_inference_requests()
        # Policy-specific quanta take precedence over the model fallback.
        rr = {"quantum_tokens": model_cfg.get("decode_step_tokens", 16),
              **sched_cfg.get("round_robin", {})}
        policy = create_policy(
            policy_name,
            {
                **sched_cfg,
                "round_robin": rr,
                "prefill_chunk_size": prefill_chunk,
                "model_profile": model_profile,
            },
        )
        dispatcher = Dispatcher(
            backend=backend,
            policy=policy,
            prefill_chunk_size=prefill_chunk,
            max_concurrency=concurrency,
            real_time_arrivals=real_time_arrivals,
            detokenize_outputs=True,
        )
        dispatch_res: DispatchResult = dispatcher.run(fresh_requests)
    finally:
        logger.stop()

    rapl_after = rapl_snapshot()
    rapl_j = rapl_delta(rapl_before, rapl_after) if rapl_before else {}

    samples = logger.get_samples()
    e_sum = energy_summary(samples)
    t_stats = compute_throttle_stats(samples)

    total_prompt_tokens = sum(r.prompt_len for r in dispatch_res.requests)
    total_gen_tokens = sum(r.num_generated for r in dispatch_res.requests)
    if total_gen_tokens > 0 and e_sum["trapezoid_j"] is not None:
        e_sum["energy_per_token_j"] = e_sum["trapezoid_j"] / total_gen_tokens

    # Deterministic per-request output digests for cross-policy parity auditing
    output_hashes = {r.request_id: r.output_sha256 for r in dispatch_res.requests}
    combined_parity_hash = hashlib.sha256(
        json.dumps(output_hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:16]

    common_csv_meta = {
        "run_id": run_id,
        "timestamp_utc": timestamp_utc,
        "env": env_label,
        "model_profile": model_profile,
        "model_id": backend.model_info().get("model_id", "unknown"),
        "backend": backend.backend_name,
        "workload_profile": workload_spec.profile,
        "workload_spec_sha256": workload_spec.spec_sha256,
        "concurrency": concurrency,
        "repetition": repetition,
        "policy": policy_name,
        "seed": workload_spec.seed,
        "start_temp_c": cooldown_res.get("final_temp_c"),
        "config_hash": meta["config_hash"],
        "git_commit": meta["git_commit"],
        "hostname": meta["hostname"],
        "gpu_name": meta["gpu_name"],
    }

    # Append-only raw file paths (unique run_id prevents overwrites)
    tel_path = out_dir / f"telemetry_{run_id}.csv"
    req_path = out_dir / f"requests_{run_id}.csv"
    dec_path = out_dir / f"decisions_{run_id}.csv"
    man_path = out_dir / f"manifest_{run_id}.json"

    for p in (tel_path, req_path, dec_path, man_path):
        if p.exists():
            raise FileExistsError(f"Refusing to overwrite immutable raw artifact: {p}")

    logger.to_csv(tel_path, metadata=common_csv_meta)
    write_requests_csv(dispatch_res.requests, req_path, metadata=common_csv_meta)
    write_decisions_csv(dispatch_res.decisions, dec_path, metadata=common_csv_meta)

    manifest: dict[str, Any] = {
        "schema_version": "1.1",
        "campaign_id": campaign_id,
        "run_options": run_options or {},
        "run_id": run_id,
        "throttle_logging": logger.log_throttle_reasons,
        "cooldown_target_c": tel_cfg.get("cooldown_target_temp_c", 45.0),
        "gpu_process_check_ok": competing is not None,
        "timestamp_utc": timestamp_utc,
        "env": env_label,
        "model_profile": model_profile,
        "model_info": backend.model_info(),
        "workload_profile": workload_spec.profile,
        "workload_spec_sha256": workload_spec.spec_sha256,
        "prompt_bank_version": workload_spec.prompt_bank_version,
        "prompt_bank_sha256": workload_spec.prompt_bank_sha256,
        "num_requests": workload_spec.num_requests,
        "concurrency": concurrency,
        "repetition": repetition,
        "policy": policy_name,
        "seed": workload_spec.seed,
        "prefill_chunk_size": prefill_chunk,
        "real_time_arrivals": real_time_arrivals,
        "metadata": meta,
        "nvml_capabilities": logger.caps.to_dict(),
        "cooldown": cooldown_res,
        "competing_gpu_processes": competing,
        "cpu_telemetry": cpu_info,
        "rapl_delta_j": rapl_j,
        "telemetry_summary": e_sum,
        "throttle_summary": asdict(t_stats),
        "dispatch_summary": {
            "context_limited_requests": sum(r.context_limit_reached for r in dispatch_res.requests),
            "makespan_s": dispatch_res.makespan_s,
            "total_steps": dispatch_res.total_steps,
            "total_prefill_steps": dispatch_res.total_prefill_steps,
            "total_decode_steps": dispatch_res.total_decode_steps,
            "total_preemptions": dispatch_res.total_preemptions,
            "total_prompt_tokens": total_prompt_tokens,
            "total_generated_tokens": total_gen_tokens,
            "peak_vram_allocated_mb": dispatch_res.peak_vram_allocated_mb,
            "allocator_peak_mib": backend.allocator_peak_mib(),
            "peak_vram_reserved_mb": dispatch_res.peak_vram_reserved_mb,
            "peak_kv_cache_mb": dispatch_res.peak_kv_cache_mb,
            "peak_active_requests": dispatch_res.peak_active_requests,
            "failed_requests": dispatch_res.failed_requests,
        },
        "output_parity_sha256": combined_parity_hash,
        "output_parity_per_request": output_hashes,
        "files": {
            "telemetry_csv": tel_path.name,
            "requests_csv": req_path.name,
            "decisions_csv": dec_path.name,
            "manifest_json": man_path.name,
        },
    }
    if hasattr(policy, "config_summary"):
        ps_summary = policy.config_summary()
        manifest["ps_rr_config"] = ps_summary
        if ps_summary.get("calibration_sha256"):
            manifest["calibration_sha256"] = ps_summary["calibration_sha256"]

    with man_path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(_json_safe(manifest), indent=2) + "\n")

    if verbose:
        print(
            f"  [{run_id}] policy={policy_name:5s} makespan={dispatch_res.makespan_s:.3f}s "
            f"tok={total_gen_tokens} preempt={dispatch_res.total_preemptions} "
            f"peak_kv={dispatch_res.peak_kv_cache_mb:.2f}MiB parity={combined_parity_hash}"
        )

    return manifest


# ---------------------------------------------------------------------------
# Full benchmark campaign matrix
# ---------------------------------------------------------------------------

def run_campaign(
    config_path: str | Path = DEFAULT_CONFIG,
    model_profile: str | None = None,
    policies: list[str] | None = None,
    workloads: list[str] | None = None,
    concurrencies: list[int] | None = None,
    repetitions: int | None = None,
    num_requests: int | None = None,
    seed: int | None = None,
    output_dir: str | Path | None = None,
    env_label: str = "local",
    backend_override: str | None = None,
    device_override: str | None = None,
    token_scale: float = 1.0,
    max_new_tokens_cap: int | None = None,
    skip_cooldown: bool = False,
    real_time_arrivals: bool = False,
    ignore_eos: bool = False,
    local_files_only: bool = False,
    strict_exclusive_gpu: bool = False,
    verbose: bool = True,
) -> dict[str, Any]:
    """Run a full experiment matrix, randomizing policy order per repetition."""
    cfg = load_config(config_path)

    proj_cfg = cfg.get("project", {})
    models_cfg = cfg.get("models", {})
    engine_cfg = cfg.get("engine", {})
    sched_cfg = cfg.get("scheduler", {})
    wl_cfg = cfg.get("workload", {})
    tel_cfg = cfg.get("telemetry", {})
    out_cfg = cfg.get("output", {})

    profile = model_profile or str(models_cfg.get("active_profile", "baseline"))
    if profile not in models_cfg:
        raise ValueError(f"Unknown model profile {profile!r}. Available: {[k for k in models_cfg if k != 'active_profile']}")
    model_cfg = dict(models_cfg[profile])

    policy_list = list(policies or sched_cfg.get("policies", ["fifo", "rr", "cfs", "eevdf"]))
    workload_list = list(workloads or wl_cfg.get("profiles", ["mixed_short_long"]))
    conc_list = [int(c) for c in (concurrencies or wl_cfg.get("concurrency_levels", [4, 8, 16]))]
    n_reps = int(repetitions if repetitions is not None else proj_cfg.get("repetitions", 5))
    n_reqs = int(num_requests if num_requests is not None else wl_cfg.get("num_requests", 32))
    base_seed = int(seed if seed is not None else proj_cfg.get("seed", 42))
    randomize_order = bool(tel_cfg.get("randomize_policy_order", True))

    if not policy_list or not workload_list or not conc_list:
        raise ValueError("Campaign grid cannot be empty")
    if min(n_reps, n_reqs, *conc_list) < 1:
        raise ValueError("Repetitions, request count and concurrency must be positive")
    policy_list = [create_policy(p, sched_cfg).name for p in policy_list]
    for values in (policy_list, workload_list, conc_list):
        if len(set(values)) != len(values):
            raise ValueError(f"Duplicate campaign entries: {values}")
    if not engine_cfg.get("greedy", True):
        raise ValueError("Only greedy decoding is supported")
    backend_kind = (backend_override or engine_cfg.get("backend", "pytorch")).strip().lower()
    synthetic = model_cfg.get("synthetic") or backend_kind == "mock"
    if env_label == "final" and (skip_cooldown or synthetic):
        raise ValueError("Final runs require a real model and verified cooldown")
    campaign_ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    campaign_id = f"{campaign_ts}_{profile}_{uuid.uuid4().hex[:6]}"
    run_options = {
        "ignore_eos": ignore_eos,
        "local_files_only": local_files_only or bool(model_cfg.get("local_files_only")),
        "strict_exclusive_gpu": strict_exclusive_gpu,
        "token_scale": token_scale,
        "max_new_tokens_cap": max_new_tokens_cap,
        "policies": policy_list,
        "scheduler": sched_cfg,
        "telemetry": tel_cfg,
    }

    prompt_bank = Path(wl_cfg.get("prompt_bank_path", DEFAULT_PROMPT_BANK))
    if not prompt_bank.is_absolute():
        prompt_bank = _REPO_ROOT / prompt_bank

    out_dir = Path(output_dir or out_cfg.get("results_raw_dir", "results/raw"))
    if not out_dir.is_absolute():
        out_dir = _REPO_ROOT / out_dir
    if synthetic and out_dir.resolve().is_relative_to((_REPO_ROOT / "results/raw").resolve()):
        raise ValueError("Use a temporary --output-dir for synthetic or mock runs")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Pre-generate deterministic workloads once so every policy & repetition sees identical requests
    workload_specs: dict[str, WorkloadSpec] = {}
    for wl_name in workload_list:
        workload_specs[wl_name] = generate_workload(
            profile=wl_name,
            num_requests=n_reqs,
            seed=base_seed,
            workload_cfg=wl_cfg,
            prompt_bank_path=prompt_bank,
            token_scale=token_scale,
            max_new_tokens_cap=max_new_tokens_cap,
        )

    if verbose:
        print(f"Loading backend (profile={profile}, model_id={model_cfg.get('model_id')})...")

    backend = build_backend(
        engine_cfg=engine_cfg,
        model_cfg=model_cfg,
        backend_override=backend_override,
        device_override=device_override,
        ignore_eos=ignore_eos,
        local_files_only=local_files_only,
    )

    manifests: list[dict[str, Any]] = []
    parity_checks: list[dict[str, Any]] = []

    try:
        for rep in range(n_reps):
            for wl_name in workload_list:
                wl_spec = workload_specs[wl_name]
                for conc in conc_list:
                    order = list(policy_list)
                    if randomize_order:
                        order_seed = base_seed + rep * 1009 + conc * 37 + sum(ord(ch) for ch in wl_name)
                        random.Random(order_seed).shuffle(order)

                    if verbose:
                        print(
                            f"\n=== Rep {rep + 1}/{n_reps} | workload={wl_name} | "
                            f"concurrency={conc} | order={order} ==="
                        )

                    cell_hashes: dict[str, str] = {}
                    for pol in order:
                        man = run_single_experiment(
                            backend=backend,
                            cfg=cfg,
                            model_profile=profile,
                            workload_spec=wl_spec,
                            policy_name=pol,
                            concurrency=conc,
                            repetition=rep,
                            output_dir=out_dir,
                            env_label=env_label,
                            config_path=config_path,
                            skip_cooldown=skip_cooldown,
                            real_time_arrivals=real_time_arrivals,
                            strict_exclusive_gpu=strict_exclusive_gpu,
                            verbose=verbose,
                            campaign_id=campaign_id,
                            run_options=run_options,
                        )
                        manifests.append(man)
                        dispatch = man["dispatch_summary"]
                        valid = not (dispatch["failed_requests"] or dispatch["context_limited_requests"])
                        cell_hashes[pol] = man["output_parity_sha256"] if valid else ""

                    unique_hashes = set(cell_hashes.values())
                    parity_ok = len(unique_hashes) == 1 and "" not in unique_hashes
                    parity_checks.append(
                        {
                            "repetition": rep,
                            "workload_profile": wl_name,
                            "concurrency": conc,
                            "policy_order": order,
                            "parity_ok": parity_ok,
                            "hashes": cell_hashes,
                        }
                    )
                    if not parity_ok and verbose:
                        print(f"  [WARNING] Output parity mismatch across policies: {cell_hashes}")
    finally:
        backend.close()

    campaign_summary = {
        "schema_version": "1.1",
        "campaign_id": campaign_id,
        "env": env_label,
        "model_profile": profile,
        "policies": policy_list,
        "workloads": workload_list,
        "concurrencies": conc_list,
        "repetitions": n_reps,
        "num_requests": n_reqs,
        "seed": base_seed,
        "n_runs": len(manifests),
        "parity_all_ok": all(c["parity_ok"] for c in parity_checks),
        "parity_checks": parity_checks,
        "manifest_files": [m["files"]["manifest_json"] for m in manifests],
    }

    campaign_path = out_dir / f"campaign_{campaign_id}.json"
    with campaign_path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(_json_safe(campaign_summary), indent=2) + "\n")
    if verbose:
        print(
            f"\nCampaign complete: {len(manifests)} runs saved under {out_dir} "
            f"(parity_all_ok={campaign_summary['parity_all_ok']})"
        )
        print(f"Campaign index: {campaign_path}")
    return campaign_summary
