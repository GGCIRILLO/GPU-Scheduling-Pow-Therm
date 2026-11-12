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


# ---- T5.2 generator --------------------------------------------------------
import subprocess
import sys

import numpy as np
import pytest

sys.path.insert(0, str(REPO / "workload"))
import generate as gen  # noqa: E402


@pytest.fixture(scope="module")
def prompts():
    return gen.load_prompt_set("v1")[0]


@pytest.mark.parametrize("profile", gen.PROFILES)
def test_generator_deterministic(tmp_path, profile):
    outs = []
    for name in ("a.csv", "b.csv"):
        p = tmp_path / name
        assert gen.main(["--profile", profile, "--seed", "7", "--n", "20", "--out", str(p)]) == 0
        outs.append(p.read_bytes())
    assert outs[0] == outs[1]
    assert gen.main(["--profile", profile, "--seed", "7", "--n", "20", "--out", str(tmp_path / "a.csv")]) == 1
    p = tmp_path / "c.csv"
    gen.main(["--profile", profile, "--seed", "8", "--n", "20", "--out", str(p)])
    assert p.read_bytes() != outs[0]


def test_generator_profiles(prompts):
    h = gen.generate("homogeneous", 50, 1, prompts, rate=2.0)
    assert all(r["cls"] == "short" and r["max_new"] == 32 for r in h)
    arr = np.array([r["arrival_s"] for r in h])
    assert arr[0] == 0 and np.all(np.diff(arr) >= 0)
    assert 0.25 < np.mean(np.diff(arr)) < 1.0  # mean gap ~ 1/rate = 0.5 s
    m = gen.generate("mixed", 400, 1, prompts, p_long=0.5)
    frac = np.mean([r["cls"] == "long" for r in m])
    assert 0.4 < frac < 0.6
    assert all(r["max_new"] == (256 if r["cls"] == "long" else 32) for r in m)
    b = gen.generate("bursty", 24, 1, prompts, burst_size=8, burst_gap=4.0, burst_jitter=0.05)
    starts = sorted({int(r["arrival_s"] // 4.0) for r in b})
    assert starts == [0, 1, 2]
    assert all((r["arrival_s"] % 4.0) < 0.05 for r in b)
    z = gen.generate("mixed", 10, 1, prompts, rate=0)
    assert all(r["arrival_s"] == 0 for r in z)
    w = gen.generate("mixed", 300, 1, prompts, weights=(1, 2, 4))
    assert {r["weight"] for r in w} == {1.0, 2.0, 4.0}
    assert [r["id"] for r in w] == list(range(300))


def test_generator_csv_matches_serve_format(tmp_path, prompts):
    p = tmp_path / "w.csv"
    gen.main(["--profile", "mixed", "--seed", "3", "--n", "5", "--out", str(p)])
    body = [l for l in p.read_text().splitlines() if not l.startswith("#")]
    assert body[0] == "id,arrival_s,max_new_tokens,weight,slice,prompt_ids"  # serve_main.cpp header
    ids = {tuple(x["ids"]) for x in prompts}
    for line in body[1:]:
        cols = line.split(",")
        assert len(cols) == 6 and tuple(map(int, cols[5].split())) in ids
        # prompt + max_new - 1 must fit the stories110M context (1024)
        assert len(cols[5].split()) + int(cols[2]) - 1 <= 1024
