#!/usr/bin/env python3
"""CLI entrypoint for running GPU scheduling experiment campaigns (M5).

Examples
--------
Fast offline CPU dry-run (writes to /tmp, never touches results/raw/):

    python -m harness.run --model debug --workloads mixed_short_long \\
        --concurrency 4 --num-requests 8 --token-scale 0.15 \\
        --repetitions 2 --skip-cooldown --ignore-eos \\
        --output-dir /tmp/dry_run --env local

Full RTX 4070 benchmark (baseline or stress model):

    python -m harness.run --model baseline --env final
    python -m harness.run --model stress --env final
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from harness.runner import DEFAULT_CONFIG, run_campaign


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="GPU Scheduling Power & Thermal Experiment Harness (M5)"
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Path to config.yaml")
    parser.add_argument(
        "--model",
        default=None,
        help="Model profile in config.yaml (baseline, stress, debug)",
    )
    parser.add_argument(
        "--policies",
        nargs="+",
        default=None,
        help="Scheduling policies to evaluate (default: from config.yaml)",
    )
    parser.add_argument(
        "--workloads",
        nargs="+",
        default=None,
        help="Workload profiles to run (homogeneous, mixed_short_long, bursty, weighted)",
    )
    parser.add_argument(
        "--concurrency",
        nargs="+",
        type=int,
        default=None,
        help="Concurrency levels to sweep (e.g. 4 8 16)",
    )
    parser.add_argument("--repetitions", type=int, default=None, help="Repetitions per config")
    parser.add_argument("--num-requests", type=int, default=None, help="Requests per workload")
    parser.add_argument("--seed", type=int, default=None, help="Deterministic RNG seed")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Append-only directory for raw telemetry/requests/decisions/manifests",
    )
    parser.add_argument(
        "--env",
        default="local",
        choices=["local", "cloud", "final"],
        help="Environment tag written into all raw files (use 'final' only on target RTX 4070)",
    )
    parser.add_argument(
        "--backend",
        default=None,
        choices=["pytorch", "mock"],
        help="Override inference backend (default: from config.yaml)",
    )
    parser.add_argument(
        "--device",
        default=None,
        help="Override device (auto, cuda:0, cpu)",
    )
    parser.add_argument(
        "--token-scale",
        type=float,
        default=1.0,
        help="Scale target max_new_tokens (e.g. 0.15 for fast CPU dry-runs)",
    )
    parser.add_argument(
        "--max-new-tokens-cap",
        type=int,
        default=None,
        help="Optional upper bound on max_new_tokens per request",
    )
    parser.add_argument(
        "--real-time-arrivals",
        action="store_true",
        help="Honor wall-clock request arrival_time_s spacing instead of immediate admission",
    )
    parser.add_argument(
        "--ignore-eos",
        action="store_true",
        help="Ignore EOS token so every request decodes exact max_new_tokens",
    )
    parser.add_argument(
        "--skip-cooldown",
        action="store_true",
        help="Skip GPU thermal cooldown wait (for debugging/CPU dry-runs only)",
    )
    parser.add_argument(
        "--local-files-only",
        action="store_true",
        help="Load Hugging Face weights/tokenizer strictly from local cache (offline SSH mode)",
    )
    parser.add_argument(
        "--strict-exclusive-gpu",
        action="store_true",
        help="Abort if any other compute process is active on the target GPU",
    )
    parser.add_argument("--quiet", action="store_true", help="Reduce stdout verbosity")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    summary = run_campaign(
        config_path=args.config,
        model_profile=args.model,
        policies=args.policies,
        workloads=args.workloads,
        concurrencies=args.concurrency,
        repetitions=args.repetitions,
        num_requests=args.num_requests,
        seed=args.seed,
        output_dir=args.output_dir,
        env_label=args.env,
        backend_override=args.backend,
        device_override=args.device,
        token_scale=args.token_scale,
        max_new_tokens_cap=args.max_new_tokens_cap,
        skip_cooldown=args.skip_cooldown,
        real_time_arrivals=args.real_time_arrivals,
        ignore_eos=args.ignore_eos,
        local_files_only=args.local_files_only,
        strict_exclusive_gpu=args.strict_exclusive_gpu,
        verbose=not args.quiet,
    )
    if not summary["parity_all_ok"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
