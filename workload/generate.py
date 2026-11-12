#!/usr/bin/env python3
"""T5.2: seeded workload generator. Output is the `serve` workload CSV.

Profiles (all draw prompts from the fixed prompt set, workload/prompts/prompts_<v>.jsonl):
  homogeneous  every request = short prompt + --max-new-short tokens; Poisson arrivals (--rate)
  mixed        each request is long with probability --p-long (long prompt + --max-new-long),
               otherwise short; Poisson arrivals
  bursty       mixed classes; --burst-size requests per burst, bursts every --burst-gap s,
               uniform jitter in [0, --burst-jitter) inside a burst
--rate 0 means every request arrives at t = 0 (closed batch).
Weights: --weights "1,2,4" draws a weight uniformly per request (default all 1).

Same arguments + same seed -> byte-identical file. The CSV begins with '#' metadata
lines (profile, seed, prompt set + sha256, parameters) that `serve` ignores.
Refuses to overwrite an existing file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PROFILES = ("homogeneous", "mixed", "bursty")
HEADER = "id,arrival_s,max_new_tokens,weight,slice,prompt_ids"
GENERATOR_VERSION = 1


def load_prompt_set(version: str = "v1") -> tuple[list[dict], str]:
    path = HERE / "prompts" / f"prompts_{version}.jsonl"
    raw = path.read_bytes()
    return [json.loads(l) for l in raw.decode().splitlines()], hashlib.sha256(raw).hexdigest()


def generate(profile: str, n: int, seed: int, prompts: list[dict], rate: float = 2.0, p_long: float = 0.5,
             max_new_short: int = 32, max_new_long: int = 256, burst_size: int = 8, burst_gap: float = 4.0,
             burst_jitter: float = 0.05, weights: tuple[float, ...] = (1.0,)) -> list[dict]:
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}; choose from {PROFILES}")
    if n <= 0:
        raise ValueError("n must be positive")
    rng = np.random.default_rng(seed)
    by_class = {c: [p for p in prompts if p["class"] == c] for c in ("short", "long")}
    # Classes first, then arrivals, then prompts, then weights: each draw sequence is
    # fixed by (seed, n), independent of the other parameters' values.
    if profile == "homogeneous":
        is_long = np.zeros(n, dtype=bool)
    else:
        is_long = rng.random(n) < p_long
    if profile == "bursty":
        k = np.arange(n) // burst_size
        arrivals = k * burst_gap + rng.uniform(0.0, burst_jitter, n)
    elif rate > 0:
        arrivals = np.cumsum(rng.exponential(1.0 / rate, n))
        arrivals -= arrivals[0]  # first request at t = 0
    else:
        arrivals = np.zeros(n)
    order = np.argsort(arrivals, kind="stable")
    pick = rng.random(n)
    w = rng.choice(np.asarray(weights, dtype=float), n)
    reqs = []
    for rid, i in enumerate(order):
        cls = "long" if is_long[i] else "short"
        pool = by_class[cls]
        p = pool[int(pick[i] * len(pool))]
        reqs.append(dict(id=rid, arrival_s=round(float(arrivals[i]), 6), cls=cls, prompt_id=p["id"], ids=p["ids"],
                         max_new=max_new_long if cls == "long" else max_new_short, weight=float(w[i])))
    return reqs


def to_csv(reqs: list[dict], meta: dict) -> str:
    lines = [f"# {k}={v}" for k, v in meta.items()]
    lines.append(f"# request_classes={' '.join(r['cls'] + ':' + r['prompt_id'] for r in reqs)}")
    lines.append(HEADER)
    for r in reqs:
        lines.append(f"{r['id']},{r['arrival_s']:.6f},{r['max_new']},{r['weight']:g},0,{' '.join(map(str, r['ids']))}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", required=True, choices=PROFILES)
    ap.add_argument("--n", type=int, default=64)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--prompt-set", default="v1")
    ap.add_argument("--rate", type=float, default=2.0, help="Poisson rate in req/s (0 = all at t=0)")
    ap.add_argument("--p-long", type=float, default=0.5)
    ap.add_argument("--max-new-short", type=int, default=32)
    ap.add_argument("--max-new-long", type=int, default=256)
    ap.add_argument("--burst-size", type=int, default=8)
    ap.add_argument("--burst-gap", type=float, default=4.0)
    ap.add_argument("--burst-jitter", type=float, default=0.05)
    ap.add_argument("--weights", default="1")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    if out.exists():
        print(f"refusing to overwrite {out}", file=sys.stderr)
        return 1
    prompts, sha = load_prompt_set(a.prompt_set)
    weights = tuple(float(x) for x in a.weights.split(","))
    reqs = generate(a.profile, a.n, a.seed, prompts, a.rate, a.p_long, a.max_new_short, a.max_new_long,
                    a.burst_size, a.burst_gap, a.burst_jitter, weights)
    meta = dict(generator_version=GENERATOR_VERSION, profile=a.profile, n=a.n, seed=a.seed,
                prompt_set=a.prompt_set, prompt_set_sha256=sha, rate=a.rate, p_long=a.p_long,
                max_new_short=a.max_new_short, max_new_long=a.max_new_long, burst_size=a.burst_size,
                burst_gap=a.burst_gap, burst_jitter=a.burst_jitter, weights=a.weights)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(to_csv(reqs, meta))
    n_long = sum(r["cls"] == "long" for r in reqs)
    print(f"wrote {out}: {len(reqs)} requests ({n_long} long), last arrival {reqs[-1]['arrival_s']:.3f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
