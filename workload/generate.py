"""Deterministic seeded workload generator for GPU scheduling experiments (M5 / T5.2).

Generates reproducible request sets from the versioned prompt bank
(``workload/prompts.json``) across four benchmark profiles:

- ``homogeneous``: uniform medium prompts and target output lengths, burst arrival
- ``mixed_short_long``: bimodal short & long requests with staggered arrivals
  (exposes FIFO head-of-line blocking vs. preemptive policies)
- ``bursty``: periodic bursts separated by idle gaps (tests thermal cycles)
- ``weighted``: heterogeneous weights & EEVDF slices (tests CFS/EEVDF fairness)

Every policy and repetition receives fresh :class:`engine.request.InferenceRequest`
copies constructed from the exact same :class:`WorkloadSpec` so total work is
strictly conserved across policies.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from engine.request import InferenceRequest

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROMPT_BANK = _REPO_ROOT / "workload" / "prompts.json"


@dataclass
class RequestSpec:
    """Immutable specification of one request within a benchmark workload."""

    request_id: str
    prompt_id: str
    bucket: str
    prompt_text: str
    max_new_tokens: int
    arrival_time_s: float = 0.0
    weight: float = 1.0
    slice_tokens: int = 16
    priority_class: str = "normal"


@dataclass
class WorkloadSpec:
    """Complete deterministic workload definition, serializable to JSON."""

    profile: str
    seed: int
    num_requests: int
    prompt_bank_version: str
    prompt_bank_sha256: str
    requests: list[RequestSpec] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "seed": self.seed,
            "num_requests": self.num_requests,
            "prompt_bank_version": self.prompt_bank_version,
            "prompt_bank_sha256": self.prompt_bank_sha256,
            "requests": [asdict(r) for r in self.requests],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WorkloadSpec":
        reqs = [RequestSpec(**r) for r in data.get("requests", [])]
        return cls(
            profile=str(data["profile"]),
            seed=int(data["seed"]),
            num_requests=int(data["num_requests"]),
            prompt_bank_version=str(data.get("prompt_bank_version", "unknown")),
            prompt_bank_sha256=str(data.get("prompt_bank_sha256", "unknown")),
            requests=reqs,
        )

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: str | Path) -> "WorkloadSpec":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)

    def to_inference_requests(self) -> list[InferenceRequest]:
        """Instantiate fresh mutable ``InferenceRequest`` objects for one policy run."""
        return [
            InferenceRequest(
                request_id=r.request_id,
                prompt_text=r.prompt_text,
                max_new_tokens=r.max_new_tokens,
                arrival_time_s=r.arrival_time_s,
                weight=r.weight,
                slice_tokens=r.slice_tokens,
                priority_class=r.priority_class,
            )
            for r in self.requests
        ]

    @property
    def spec_sha256(self) -> str:
        canonical = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def load_prompt_bank(
    path: str | Path = DEFAULT_PROMPT_BANK,
) -> tuple[str, str, dict[str, list[dict[str, Any]]]]:
    """Load the versioned prompt bank and return ``(version, sha256, by_bucket)``."""
    bank_path = Path(path)
    raw_bytes = bank_path.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()[:16]
    data = json.loads(raw_bytes.decode("utf-8"))

    version = str(data.get("version", "1.0.0"))
    by_bucket: dict[str, list[dict[str, Any]]] = {
        "short": [],
        "medium": [],
        "long": [],
        "xlong": [],
    }
    for entry in data.get("prompts", []):
        bucket = str(entry.get("bucket", "medium"))
        by_bucket.setdefault(bucket, []).append(entry)
    return version, digest, by_bucket


def _pick_prompt(rng: random.Random, pool: list[dict[str, Any]], idx: int) -> dict[str, Any]:
    if not pool:
        raise ValueError("Prompt pool for requested bucket is empty.")
    return pool[(idx + rng.randrange(len(pool))) % len(pool)]


def _scale_tokens(n: int, scale: float, cap: int | None = None) -> int:
    val = max(1, int(round(n * scale)))
    if cap is not None:
        val = min(val, cap)
    return val


def generate_workload(
    profile: str,
    num_requests: int = 32,
    seed: int = 42,
    workload_cfg: dict[str, Any] | None = None,
    prompt_bank_path: str | Path = DEFAULT_PROMPT_BANK,
    token_scale: float = 1.0,
    max_new_tokens_cap: int | None = None,
) -> WorkloadSpec:
    """Generate a deterministic :class:`WorkloadSpec` for ``profile``."""
    cfg = workload_cfg or {}
    version, bank_sha, by_bucket = load_prompt_bank(prompt_bank_path)
    rng = random.Random(seed)

    key = profile.strip().lower()
    specs: list[RequestSpec] = []

    if key == "homogeneous":
        p_cfg = cfg.get("homogeneous", {})
        base_gen = int(p_cfg.get("max_new_tokens", 128))
        arrival_mode = str(p_cfg.get("arrival_mode", "burst"))
        rate = float(p_cfg.get("arrival_rate_rps", 2.0))
        pool = list(by_bucket["medium"])
        rng.shuffle(pool)

        t = 0.0
        for i in range(num_requests):
            if i > 0 and arrival_mode in ("staggered", "poisson"):
                t += rng.expovariate(max(rate, 1e-6))
            prompt = pool[i % len(pool)]
            specs.append(
                RequestSpec(
                    request_id=f"req_{i:03d}",
                    prompt_id=prompt["id"],
                    bucket="medium",
                    prompt_text=prompt["text"],
                    max_new_tokens=_scale_tokens(base_gen, token_scale, max_new_tokens_cap),
                    arrival_time_s=round(t, 4),
                    weight=1.0,
                    slice_tokens=16,
                    priority_class="normal",
                )
            )

    elif key == "mixed_short_long":
        p_cfg = cfg.get("mixed_short_long", {})
        short_frac = float(p_cfg.get("short_fraction", 0.6))
        short_gen = int(p_cfg.get("short_max_new_tokens", 32))
        long_gen = int(p_cfg.get("long_max_new_tokens", 256))
        arrival_mode = str(p_cfg.get("arrival_mode", "staggered"))
        rate = float(p_cfg.get("arrival_rate_rps", 2.0))

        n_short = max(1, min(num_requests - 1, int(round(num_requests * short_frac)))) if num_requests > 1 else 1
        classes = ["short"] * n_short + ["long"] * (num_requests - n_short)
        rng.shuffle(classes)
        # Ensure at least one long request lands early to expose head-of-line blocking
        if "long" in classes and classes[0] != "long":
            idx_long = classes.index("long")
            classes[0], classes[idx_long] = classes[idx_long], classes[0]

        short_pool = list(by_bucket["short"])
        long_pool = list(by_bucket["long"])
        rng.shuffle(short_pool)
        rng.shuffle(long_pool)

        t = 0.0
        s_idx = 0
        l_idx = 0
        for i, cls in enumerate(classes):
            if i > 0 and arrival_mode in ("staggered", "poisson"):
                t += rng.expovariate(max(rate, 1e-6))
            if cls == "short":
                prompt = short_pool[s_idx % len(short_pool)]
                s_idx += 1
                gen = _scale_tokens(short_gen, token_scale, max_new_tokens_cap)
                sl = 8
            else:
                prompt = long_pool[l_idx % len(long_pool)]
                l_idx += 1
                gen = _scale_tokens(long_gen, token_scale, max_new_tokens_cap)
                sl = 32
            specs.append(
                RequestSpec(
                    request_id=f"req_{i:03d}",
                    prompt_id=prompt["id"],
                    bucket=cls,
                    prompt_text=prompt["text"],
                    max_new_tokens=gen,
                    arrival_time_s=round(t, 4),
                    weight=1.0,
                    slice_tokens=sl,
                    priority_class=cls,
                )
            )

    elif key == "bursty":
        p_cfg = cfg.get("bursty", {})
        burst_size = max(1, int(p_cfg.get("burst_size", 8)))
        inter_burst_s = float(p_cfg.get("inter_burst_s", 2.0))
        lo, hi = p_cfg.get("max_new_tokens_range", [48, 192])
        lo_i, hi_i = int(lo), int(hi)
        all_prompts = list(by_bucket["short"]) + list(by_bucket["medium"]) + list(by_bucket["long"])
        rng.shuffle(all_prompts)

        for i in range(num_requests):
            burst_idx = i // burst_size
            t = burst_idx * inter_burst_s
            prompt = all_prompts[i % len(all_prompts)]
            raw_gen = rng.randint(lo_i, hi_i)
            specs.append(
                RequestSpec(
                    request_id=f"req_{i:03d}",
                    prompt_id=prompt["id"],
                    bucket=prompt["bucket"],
                    prompt_text=prompt["text"],
                    max_new_tokens=_scale_tokens(raw_gen, token_scale, max_new_tokens_cap),
                    arrival_time_s=round(t, 4),
                    weight=1.0,
                    slice_tokens=16,
                    priority_class=f"burst_{burst_idx}",
                )
            )

    elif key == "weighted":
        p_cfg = cfg.get("weighted", {})
        weights = [float(w) for w in p_cfg.get("weights", [1.0, 2.0, 4.0])]
        slices = [int(s) for s in p_cfg.get("slices", [8, 16, 32])]
        base_gen = int(p_cfg.get("max_new_tokens", 128))
        arrival_mode = str(p_cfg.get("arrival_mode", "burst"))
        rate = float(p_cfg.get("arrival_rate_rps", 2.0))
        pool = list(by_bucket["medium"])
        rng.shuffle(pool)

        # Pair higher weight with tighter or varied slices deterministically
        combos = [(w, slices[idx % len(slices)]) for idx, w in enumerate(weights)]
        assigned = [combos[i % len(combos)] for i in range(num_requests)]
        rng.shuffle(assigned)

        t = 0.0
        for i in range(num_requests):
            if i > 0 and arrival_mode in ("staggered", "poisson"):
                t += rng.expovariate(max(rate, 1e-6))
            w, sl = assigned[i]
            prompt = pool[i % len(pool)]
            specs.append(
                RequestSpec(
                    request_id=f"req_{i:03d}",
                    prompt_id=prompt["id"],
                    bucket="medium",
                    prompt_text=prompt["text"],
                    max_new_tokens=_scale_tokens(base_gen, token_scale, max_new_tokens_cap),
                    arrival_time_s=round(t, 4),
                    weight=w,
                    slice_tokens=sl,
                    priority_class=f"w{w:g}_s{sl}",
                )
            )

    elif key == "vram_stress":
        p_cfg = cfg.get("vram_stress", {})
        base_gen = int(p_cfg.get("max_new_tokens", 256))
        arrival_mode = str(p_cfg.get("arrival_mode", "burst"))
        rate = float(p_cfg.get("arrival_rate_rps", 4.0))
        pool = list(by_bucket.get("xlong") or by_bucket["long"])
        rng.shuffle(pool)

        t = 0.0
        for i in range(num_requests):
            if i > 0 and arrival_mode in ("staggered", "poisson"):
                t += rng.expovariate(max(rate, 1e-6))
            prompt = pool[i % len(pool)]
            specs.append(
                RequestSpec(
                    request_id=f"req_{i:03d}",
                    prompt_id=prompt["id"],
                    bucket=prompt.get("bucket", "xlong"),
                    prompt_text=prompt["text"],
                    max_new_tokens=_scale_tokens(base_gen, token_scale, max_new_tokens_cap),
                    arrival_time_s=round(t, 4),
                    weight=1.0,
                    slice_tokens=32,
                    priority_class="xlong",
                )
            )

    else:
        raise ValueError(
            f"Unknown workload profile: {profile!r}. "
            "Expected one of: homogeneous, mixed_short_long, bursty, weighted, vram_stress."
        )

    return WorkloadSpec(
        profile=key,
        seed=seed,
        num_requests=num_requests,
        prompt_bank_version=version,
        prompt_bank_sha256=bank_sha,
        requests=specs,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seeded workload generator (M5)")
    parser.add_argument(
        "--profile",
        default="mixed_short_long",
        choices=["homogeneous", "mixed_short_long", "bursty", "weighted", "vram_stress"],
    )
    parser.add_argument("--num-requests", type=int, default=32)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--prompt-bank", default=str(DEFAULT_PROMPT_BANK))
    parser.add_argument("--output", required=True, help="Output JSON path")
    args = parser.parse_args()

    spec = generate_workload(
        profile=args.profile,
        num_requests=args.num_requests,
        seed=args.seed,
        prompt_bank_path=args.prompt_bank,
    )
    out = spec.save(args.output)
    print(f"Saved workload ({spec.profile}, n={spec.num_requests}, sha={spec.spec_sha256}) -> {out}")


if __name__ == "__main__":
    main()
