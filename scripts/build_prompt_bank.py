#!/usr/bin/env python3
"""Reproducible prompt bank builder (M5 / T5.1).

Samples 256 unique, real English prompts (64 per length bucket) from two
ungated, open-license public Hugging Face datasets commonly used in LLM
serving benchmarks, measures exact token counts using the
``Qwen/Qwen2.5-3B-Instruct`` tokenizer, and freezes the result into
``workload/prompts.json`` for zero-download deterministic SSH runs:

- ``short``  (64 prompts,  24–96 Qwen tokens):  ``databricks/databricks-dolly-15k`` (CC-BY-SA-3.0)
- ``medium`` (64 prompts, 192–384 Qwen tokens): ``databricks/databricks-dolly-15k`` (CC-BY-SA-3.0)
- ``long``   (64 prompts, 512–900 Qwen tokens): ``abisee/cnn_dailymail`` 3.0.0 test (Apache-2.0)
- ``xlong``  (64 prompts, 900–1400 Qwen tokens): ``abisee/cnn_dailymail`` 3.0.0 test (Apache-2.0)

Usage::

    python scripts/build_prompt_bank.py --seed 42 --per-bucket 64 --output workload/prompts.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
from pathlib import Path
from typing import Any

import pandas as pd
from huggingface_hub import hf_hub_download
from transformers import AutoTokenizer

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = _REPO_ROOT / "workload" / "prompts.json"

DOLLY_REPO = "databricks/databricks-dolly-15k"
DOLLY_FILE = "databricks-dolly-15k.jsonl"
CNN_REPO = "abisee/cnn_dailymail"
CNN_FILE = "3.0.0/test-00000-of-00001.parquet"
TOKENIZER_ID = "Qwen/Qwen2.5-3B-Instruct"

BUCKET_BOUNDS: dict[str, tuple[int, int]] = {
    "short": (24, 96),
    "medium": (192, 384),
    "long": (512, 900),
    "xlong": (900, 1400),
}

_CNN_TEMPLATES = [
    "Summarize the main events and key takeaways of the following news article in clear bullet points:\n\n{article}",
    "Provide a concise executive summary of the article below, highlighting who is involved, what happened, and why it matters:\n\n{article}",
    "Read the news report below and write a structured summary covering the core facts and outcomes:\n\n{article}",
    "Extract the most important factual claims and summarize the following article in one short paragraph:\n\n{article}",
]


def _clean_text(text: str) -> str:
    return " ".join(text.replace("\r\n", "\n").split())


def _format_dolly_prompt(instruction: str, context: str) -> str:
    inst = instruction.strip()
    ctx = context.strip()
    if ctx:
        return f"{inst}\n\nContext:\n{ctx}"
    return inst


def _load_dolly_candidates(tokenizer: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Download Dolly-15k JSONL and partition valid prompts into short & medium candidates."""
    path = hf_hub_download(repo_id=DOLLY_REPO, filename=DOLLY_FILE, repo_type="dataset")
    short_lo, short_hi = BUCKET_BOUNDS["short"]
    med_lo, med_hi = BUCKET_BOUNDS["medium"]

    short_cands: list[dict[str, Any]] = []
    med_cands: list[dict[str, Any]] = []
    seen_texts: set[str] = set()

    with open(path, "r", encoding="utf-8") as f:
        for row_idx, line in enumerate(f):
            rec = json.loads(line)
            inst = str(rec.get("instruction", "")).strip()
            ctx = str(rec.get("context", "")).strip()
            cat = str(rec.get("category", "general")).strip()
            if not inst:
                continue

            text = _format_dolly_prompt(inst, ctx)
            norm = _clean_text(text)
            if norm in seen_texts:
                continue

            # Quick char pre-filter before running tokenizer for speed
            if not (60 <= len(text) <= 2600):
                continue

            n_toks = len(tokenizer.encode(text, add_special_tokens=False))
            entry = {
                "category": cat,
                "source_dataset": DOLLY_REPO,
                "source_split": "train",
                "source_row_idx": row_idx,
                "token_count_qwen": n_toks,
                "char_count": len(text),
                "text": text,
            }

            if short_lo <= n_toks <= short_hi and not ctx:
                seen_texts.add(norm)
                short_cands.append(entry)
            elif med_lo <= n_toks <= med_hi:
                seen_texts.add(norm)
                med_cands.append(entry)

    return short_cands, med_cands


def _load_cnn_candidates(tokenizer: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Download CNN/DailyMail test parquet and partition articles into long & xlong candidates."""
    path = hf_hub_download(repo_id=CNN_REPO, filename=CNN_FILE, repo_type="dataset")
    df = pd.read_parquet(path, columns=["article"])

    long_lo, long_hi = BUCKET_BOUNDS["long"]
    xlong_lo, xlong_hi = BUCKET_BOUNDS["xlong"]

    long_cands: list[dict[str, Any]] = []
    xlong_cands: list[dict[str, Any]] = []
    seen_prefixes: set[str] = set()

    for row_idx, raw_article in enumerate(df["article"].tolist()):
        article = str(raw_article or "").strip()
        if not (1600 <= len(article) <= 8500):
            continue
        prefix = article[:120]
        if prefix in seen_prefixes:
            continue

        tmpl = _CNN_TEMPLATES[row_idx % len(_CNN_TEMPLATES)]
        text = tmpl.format(article=article)
        n_toks = len(tokenizer.encode(text, add_special_tokens=False))

        if long_lo <= n_toks < long_hi:
            seen_prefixes.add(prefix)
            long_cands.append(
                {
                    "category": "news_summarization",
                    "source_dataset": CNN_REPO,
                    "source_split": "3.0.0/test",
                    "source_row_idx": row_idx,
                    "token_count_qwen": n_toks,
                    "char_count": len(text),
                    "text": text,
                }
            )
        elif xlong_lo <= n_toks <= xlong_hi:
            seen_prefixes.add(prefix)
            xlong_cands.append(
                {
                    "category": "news_summarization",
                    "source_dataset": CNN_REPO,
                    "source_split": "3.0.0/test",
                    "source_row_idx": row_idx,
                    "token_count_qwen": n_toks,
                    "char_count": len(text),
                    "text": text,
                }
            )

        # Collect generous candidate pools before stratified seeded sampling
        if len(long_cands) >= 1000 and len(xlong_cands) >= 1000:
            break

    return long_cands, xlong_cands


def _stratified_sample(
    candidates: list[dict[str, Any]],
    k: int,
    rng: random.Random,
    stratify_by_category: bool = True,
) -> list[dict[str, Any]]:
    """Deterministically sample ``k`` unique prompts, balancing categories when present."""
    if len(candidates) < k:
        raise RuntimeError(f"Not enough candidates: needed {k}, found {len(candidates)}")

    if not stratify_by_category:
        pool = list(candidates)
        rng.shuffle(pool)
        return pool[:k]

    by_cat: dict[str, list[dict[str, Any]]] = {}
    for c in candidates:
        by_cat.setdefault(c["category"], []).append(c)

    for cat_list in by_cat.values():
        rng.shuffle(cat_list)

    cats = sorted(by_cat.keys())
    selected: list[dict[str, Any]] = []
    idx = 0
    while len(selected) < k:
        progressed = False
        for cat in cats:
            if len(selected) >= k:
                break
            if idx < len(by_cat[cat]):
                selected.append(by_cat[cat][idx])
                progressed = True
        if not progressed:
            break
        idx += 1

    rng.shuffle(selected)
    return selected


def build_prompt_bank(
    seed: int = 42,
    per_bucket: int = 64,
    output_path: str | Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    """Download datasets, sample stratified buckets, and write ``workload/prompts.json``."""
    print(f"Loading tokenizer: {TOKENIZER_ID}")
    tokenizer = AutoTokenizer.from_pretrained(TOKENIZER_ID)

    print(f"Sampling short & medium prompts from {DOLLY_REPO}...")
    short_cands, med_cands = _load_dolly_candidates(tokenizer)
    print(f"  Candidates: short={len(short_cands)}, medium={len(med_cands)}")

    print(f"Sampling long & xlong prompts from {CNN_REPO}...")
    long_cands, xlong_cands = _load_cnn_candidates(tokenizer)
    print(f"  Candidates: long={len(long_cands)}, xlong={len(xlong_cands)}")

    rng = random.Random(seed)
    sampled = {
        "short": _stratified_sample(short_cands, per_bucket, rng, stratify_by_category=True),
        "medium": _stratified_sample(med_cands, per_bucket, rng, stratify_by_category=True),
        "long": _stratified_sample(long_cands, per_bucket, rng, stratify_by_category=False),
        "xlong": _stratified_sample(xlong_cands, per_bucket, rng, stratify_by_category=False),
    }

    prompts: list[dict[str, Any]] = []
    bucket_stats: dict[str, dict[str, Any]] = {}
    for bucket_name in ("short", "medium", "long", "xlong"):
        items = sampled[bucket_name]
        # Sort within bucket by source_row_idx for clean diffability while keeping random selection
        items.sort(key=lambda x: x["source_row_idx"])
        toks = [it["token_count_qwen"] for it in items]
        bucket_stats[bucket_name] = {
            "count": len(items),
            "target_token_range": list(BUCKET_BOUNDS[bucket_name]),
            "min_tokens": min(toks),
            "median_tokens": int(round(statistics.median(toks))),
            "max_tokens": max(toks),
        }
        for i, it in enumerate(items, start=1):
            prompts.append(
                {
                    "id": f"{bucket_name}_{i:03d}",
                    "bucket": bucket_name,
                    **it,
                }
            )

    payload = {
        "version": "2.0.0",
        "description": (
            "Stratified 256-prompt benchmark bank sampled from databricks/databricks-dolly-15k "
            "(short, medium) and abisee/cnn_dailymail 3.0.0/test (long, xlong) with exact "
            "Qwen2.5/Qwen3 token lengths."
        ),
        "seed": seed,
        "tokenizer": TOKENIZER_ID,
        "total_prompts": len(prompts),
        "sources": [
            {
                "dataset": DOLLY_REPO,
                "file": DOLLY_FILE,
                "license": "CC-BY-SA-3.0",
                "buckets": ["short", "medium"],
            },
            {
                "dataset": CNN_REPO,
                "file": CNN_FILE,
                "license": "Apache-2.0",
                "buckets": ["long", "xlong"],
            },
        ],
        "bucket_stats": bucket_stats,
        "prompts": prompts,
    }

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    out.write_text(raw, encoding="utf-8")
    sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    print(f"\nWrote {len(prompts)} prompts to {out} (sha256={sha})")
    for b, st in bucket_stats.items():
        print(
            f"  {b:6s}: n={st['count']:2d}  tokens min={st['min_tokens']:4d}  "
            f"med={st['median_tokens']:4d}  max={st['max_tokens']:4d}"
        )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Build frozen 256-prompt benchmark bank from HF datasets")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--per-bucket", type=int, default=64)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    build_prompt_bank(seed=args.seed, per_bucket=args.per_bucket, output_path=args.output)


if __name__ == "__main__":
    main()
