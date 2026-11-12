"""End-to-end forward-pass tests against HF transformers (T2.5, T2.6).

A tiny random Llama (GQA, tied and untied lm_head) is exported with
scripts/export_weights.py and run by engine/llm. For every generation step the
engine logits are compared with HF logits computed by teacher-forcing the same
token sequence, and the greedy tokens must be identical.
Tolerance on logits: rtol = atol = 1e-4 (FP32).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from engine_build import BACKENDS, REPO_ROOT, binary, require_backend

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

TOL = 1e-4
EXPORT = REPO_ROOT / "scripts" / "export_weights.py"


@pytest.fixture(scope="module", params=[False, True], ids=["untied", "tied"])
def tiny_model(request, tmp_path_factory):
    from transformers import LlamaConfig, LlamaForCausalLM

    torch.manual_seed(0)
    cfg = LlamaConfig(hidden_size=64, intermediate_size=172, num_hidden_layers=3, num_attention_heads=8,
                      num_key_value_heads=2, vocab_size=300, max_position_embeddings=128,
                      tie_word_embeddings=request.param, rms_norm_eps=1e-5)
    model = LlamaForCausalLM(cfg).eval()
    # Random init has tiny weights -> nearly uniform logits and fragile argmax.
    # Scale up so greedy decisions have clear margins.
    with torch.no_grad():
        for p in model.parameters():
            if p.dim() == 2:
                p.mul_(2.5)
    d = tmp_path_factory.mktemp("tiny")
    model.save_pretrained(d / "hf")
    out = d / "tiny.bin"
    subprocess.run([sys.executable, str(EXPORT), "--model", str(d / "hf"), "--out", str(out)], check=True,
                   capture_output=True)
    return model, out


def run_llm(weights: Path, ids, backend, max_new, tmp: Path, extra=()):
    dump = tmp / f"logits_{backend}.bin"
    cmd = [str(binary("llm")), "--model", str(weights), "--ids", " ".join(map(str, ids)), "--backend", backend,
           "--max-new", str(max_new), "--dump-logits", str(dump), *extra]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout), np.fromfile(dump, dtype="<f4")


def hf_step_logits(model, prompt, generated):
    """Logits predicting generated[s] for every step s (teacher forcing)."""
    full = torch.tensor([prompt + generated[:-1]])
    with torch.no_grad():
        logits = model(full).logits[0]
    return logits[len(prompt) - 1:].numpy()


@pytest.fixture(params=BACKENDS)
def backend(request):
    require_backend(request.param)
    return request.param


@pytest.mark.parametrize("prompt_len", [1, 7, 20])
def test_logits_and_greedy_match_hf(tiny_model, backend, tmp_path, prompt_len):
    model, weights = tiny_model
    rng = np.random.default_rng(prompt_len)
    prompt = rng.integers(0, model.config.vocab_size, prompt_len).tolist()
    max_new = 12
    out, logits = run_llm(weights, prompt, backend, max_new, tmp_path)
    gen = out["generated"]
    assert len(gen) == max_new
    ref = hf_step_logits(model, prompt, gen)
    logits = logits.reshape(max_new, -1)
    np.testing.assert_allclose(logits, ref, rtol=TOL, atol=TOL)
    # Greedy: each engine token must be the HF argmax given the same prefix.
    assert gen == ref.argmax(-1).tolist()


def test_chunked_prefill_equals_single_prefill(tiny_model, backend, tmp_path):
    model, weights = tiny_model
    prompt = list(range(3, 26))
    a, la = run_llm(weights, prompt, backend, 6, tmp_path)
    b, lb = run_llm(weights, prompt, backend, 6, tmp_path, extra=["--prefill-chunk", "5"])
    assert a["generated"] == b["generated"]
    np.testing.assert_allclose(la, lb, rtol=TOL, atol=TOL)


def test_rejects_context_overflow(tiny_model, tmp_path):
    _, weights = tiny_model
    p = subprocess.run([str(binary("llm")), "--model", str(weights), "--ids", "1 2 3", "--max-new", "10",
                        "--max-ctx", "8"], capture_output=True, text=True)
    assert p.returncode != 0 and "max-ctx" in p.stderr


def test_rejects_bad_weight_file(tmp_path):
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"\0" * 100)
    p = subprocess.run([str(binary("llm")), "--model", str(bad), "--ids", "1"], capture_output=True, text=True)
    assert p.returncode != 0 and "magic" in p.stderr


def test_rejects_out_of_vocab_token(tiny_model, tmp_path):
    _, weights = tiny_model
    p = subprocess.run([str(binary("llm")), "--model", str(weights), "--ids", "1 99999"], capture_output=True,
                       text=True)
    assert p.returncode != 0 and "vocabulary" in p.stderr
