"""End-to-end tests of the multi-request `serve` binary (M3, T3.4-T3.6).

A tiny random Llama is exported once; a workload of 8 requests is served under
every policy with small quanta (many context switches) and a shared KV pool.
Interleaved outputs must equal the single-request `llm` outputs token by token.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from engine_build import BACKENDS, REPO_ROOT, binary, build_dir, require_backend

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

EXPORT = REPO_ROOT / "scripts" / "export_weights.py"
CHUNK = 3


@pytest.fixture(scope="module")
def tiny_weights(tmp_path_factory):
    from transformers import LlamaConfig, LlamaForCausalLM

    torch.manual_seed(1)
    cfg = LlamaConfig(hidden_size=64, intermediate_size=172, num_hidden_layers=2, num_attention_heads=8,
                      num_key_value_heads=2, vocab_size=300, max_position_embeddings=128,
                      tie_word_embeddings=False, rms_norm_eps=1e-5)
    model = LlamaForCausalLM(cfg).eval()
    with torch.no_grad():
        for p in model.parameters():
            if p.dim() == 2:
                p.mul_(2.5)
    d = tmp_path_factory.mktemp("tiny_serve")
    model.save_pretrained(d / "hf")
    out = d / "tiny.bin"
    subprocess.run([sys.executable, str(EXPORT), "--model", str(d / "hf"), "--out", str(out)], check=True,
                   capture_output=True)
    return out


def make_workload(n=8, seed=0, arrivals=None):
    rng = np.random.default_rng(seed)
    reqs = []
    for i in range(n):
        reqs.append(dict(id=i, arrival_s=0.0 if arrivals is None else arrivals[i],
                         max_new=int(rng.integers(4, 14)), weight=float(1 + i % 3),
                         prompt=rng.integers(0, 300, int(rng.integers(1, 12))).tolist()))
    return reqs


def write_workload(path: Path, reqs):
    with open(path, "w") as f:
        f.write("id,arrival_s,max_new_tokens,weight,slice,prompt_ids\n")
        for r in reqs:
            f.write(f"{r['id']},{r['arrival_s']},{r['max_new']},{r['weight']},0,{' '.join(map(str, r['prompt']))}\n")


def read_csv(path: Path):
    with open(path) as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def run_serve(weights, workload, out_dir, run_id, policy, backend, extra=(), check=True):
    cmd = [str(binary("serve")), "--model", str(weights), "--workload", str(workload), "--policy", policy,
           "--backend", backend, "--out-dir", str(out_dir), "--run-id", run_id, "--prefill-chunk", str(CHUNK),
           *map(str, extra)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if check:
        assert p.returncode == 0, p.stderr
    return p


def run_llm(weights, prompt, max_new, backend):
    p = subprocess.run([str(binary("llm")), "--model", str(weights), "--ids", " ".join(map(str, prompt)),
                        "--max-new", str(max_new), "--backend", backend, "--prefill-chunk", str(CHUNK)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["generated"]


@pytest.fixture(params=BACKENDS)
def backend(request):
    require_backend(request.param)
    return request.param


POLICY_ARGS = {
    "fifo": [],
    "rr": ["--rr-quantum", 2],
    "cfs": ["--cfs-min-granularity", 1, "--cfs-sched-latency", 4],
    "eevdf": ["--eevdf-slice", 2],
}


def test_engine_m3_cpp():
    exe = build_dir() / "engine" / "test_engine_m3"
    p = subprocess.run([str(exe)], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr


def test_interleaved_outputs_equal_single_request(tiny_weights, backend, tmp_path):
    """T3.6: same tokens under every policy as running each request alone."""
    reqs = make_workload()
    wl = tmp_path / "wl.csv"
    write_workload(wl, reqs)
    ref = {r["id"]: run_llm(tiny_weights, r["prompt"], r["max_new"], backend) for r in reqs}
    for policy, extra in POLICY_ARGS.items():
        run_serve(tiny_weights, wl, tmp_path, policy, policy, backend, ["--max-concurrent", 8, *extra])
        rows = read_csv(tmp_path / f"{policy}_requests.csv")
        assert len(rows) == len(reqs)
        for row in rows:
            out = list(map(int, row["output_ids"].split()))
            assert out == ref[int(row["id"])], (policy, row["id"])
            assert int(row["generated_tokens"]) == len(out)
            assert float(row["ttft_s"]) <= float(row["latency_s"])
            assert float(row["queue_wait_s"]) >= 0
        pre = sum(int(r["preemptions"]) for r in rows)
        if policy == "fifo":
            assert pre == 0
        else:
            assert pre > 0, policy
        dec = read_csv(tmp_path / f"{policy}_decisions.csv")
        steps = read_csv(tmp_path / f"{policy}_steps.csv")
        assert len(dec) >= len(steps) > 0
    # Sequential run (one KV slot) gives the same outputs too.
    run_serve(tiny_weights, wl, tmp_path, "seq", "fifo", backend, ["--max-concurrent", 1])
    for row in read_csv(tmp_path / "seq_requests.csv"):
        assert list(map(int, row["output_ids"].split())) == ref[int(row["id"])]


def test_kv_pool_limits_concurrency(tiny_weights, backend, tmp_path):
    wl = tmp_path / "wl.csv"
    write_workload(wl, make_workload(n=5, seed=3))
    p = run_serve(tiny_weights, wl, tmp_path, "pool", "rr", backend, ["--max-concurrent", 2, "--rr-quantum", 1])
    summary = json.loads(p.stdout)
    assert summary["n_requests"] == 5
    steps = read_csv(tmp_path / "pool_steps.csv")
    assert max(int(s["runnable"]) for s in steps) <= 2
    rows = read_csv(tmp_path / "pool_requests.csv")
    assert any(float(r["admit_s"]) > float(r["arrival_s"]) for r in rows)  # someone waited for a slot


def test_arrivals_respected(tiny_weights, backend, tmp_path):
    wl = tmp_path / "wl.csv"
    write_workload(wl, make_workload(n=3, seed=4, arrivals=[0.0, 0.1, 0.2]))
    run_serve(tiny_weights, wl, tmp_path, "arr", "eevdf", backend)
    for r in read_csv(tmp_path / "arr_requests.csv"):
        assert float(r["admit_s"]) >= float(r["arrival_s"])
        assert float(r["first_token_s"]) >= float(r["admit_s"])


def test_rejects_context_overflow_and_overwrite(tiny_weights, tmp_path):
    reqs = make_workload(n=2, seed=5)
    reqs[1]["max_new"] = 200
    wl = tmp_path / "wl.csv"
    write_workload(wl, reqs)
    p = run_serve(tiny_weights, wl, tmp_path, "ovf", "fifo", "cpu", ["--max-ctx", 64], check=False)
    assert p.returncode != 0 and "ctx" in p.stderr.lower()
    write_workload(wl, make_workload(n=2, seed=5))
    run_serve(tiny_weights, wl, tmp_path, "once", "fifo", "cpu")
    p = run_serve(tiny_weights, wl, tmp_path, "once", "fifo", "cpu", check=False)
    assert p.returncode != 0 and "overwrite" in p.stderr


def test_eos_stops_generation(tiny_weights, tmp_path):
    reqs = make_workload(n=1, seed=6)
    reqs[0]["max_new"] = 10
    ref = run_llm(tiny_weights, reqs[0]["prompt"], 10, "cpu")
    eos = ref[3]
    wl = tmp_path / "wl.csv"
    write_workload(wl, reqs)
    run_serve(tiny_weights, wl, tmp_path, "eos", "fifo", "cpu", ["--eos", eos])
    out = list(map(int, read_csv(tmp_path / "eos_requests.csv")[0]["output_ids"].split()))
    assert out == ref[:ref.index(eos) + 1]
