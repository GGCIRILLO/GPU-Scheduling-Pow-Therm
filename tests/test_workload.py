"""Workload tests (M5): prompt set integrity (T5.1)."""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PROMPTS = REPO / "workload" / "prompts"


def load_prompts(version="v1"):
    return [json.loads(l) for l in (PROMPTS / f"prompts_{version}.jsonl").read_text().splitlines()]


def test_prompt_set_v1_consistent():
    rows = load_prompts()
    for cls in ("short", "long"):
        src = [l.strip() for l in (PROMPTS / f"{cls}_v1.txt").read_text().splitlines() if l.strip()]
        got = [r for r in rows if r["class"] == cls]
        assert [r["text"] for r in got] == src  # jsonl regenerated from the txt files
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert r["n_tokens"] == len(r["ids"]) > 1
        assert r["ids"][0] == 1  # BOS
        assert all(0 <= t < 32000 for t in r["ids"])
    short = [r["n_tokens"] for r in rows if r["class"] == "short"]
    long_ = [r["n_tokens"] for r in rows if r["class"] == "long"]
    assert max(short) < min(long_)
