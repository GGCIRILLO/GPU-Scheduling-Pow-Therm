"""Per-operator numerical tests against PyTorch (T2.4).

Each test writes random inputs, runs ONE operator through engine/llm_ops on the
selected backend, and compares with a PyTorch reference.
  * backend "cpu"  : reference C++ implementation (runs everywhere, also in CI).
  * backend "cuda" : the CUDA kernels; skipped automatically without a GPU.
Tolerance: FP32, rtol = atol = 1e-4 (AGENTS.md). Inputs are scaled so outputs are
O(1), which keeps the absolute tolerance meaningful.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from engine_build import BACKENDS, binary, require_backend

torch = pytest.importorskip("torch")

RTOL = ATOL = 1e-4


def run_op(tmp: Path, backend: str, op: str, inputs: list[np.ndarray], out_dtype="<f4", **dims) -> np.ndarray:
    paths = []
    for i, arr in enumerate(inputs):
        p = tmp / f"in{i}.bin"
        np.ascontiguousarray(arr).tofile(p)
        paths.append(str(p))
    out = tmp / "out.bin"
    cmd = [str(binary("llm_ops")), "--backend", backend, "--op", op, "--in", ",".join(paths), "--out", str(out)]
    for k, v in dims.items():
        cmd += [f"--{k.replace('_', '-')}", str(v)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return np.fromfile(out, dtype=out_dtype)


def rnd(rng, *shape, scale=1.0):
    return (rng.standard_normal(shape) * scale).astype("<f4")


@pytest.fixture(params=BACKENDS)
def backend(request):
    require_backend(request.param)
    return request.param


@pytest.fixture
def rng():
    return np.random.default_rng(1234)


def test_embedding(tmp_path, backend, rng):
    vocab, dim, n = 50, 37, 9
    table = rnd(rng, vocab, dim)
    ids = rng.integers(0, vocab, n).astype("<i4")
    got = run_op(tmp_path, backend, "embedding", [table, ids], n=n, dim=dim)
    ref = torch.nn.functional.embedding(torch.from_numpy(ids).long(), torch.from_numpy(table)).numpy()
    np.testing.assert_array_equal(got.reshape(n, dim), ref)


@pytest.mark.parametrize("n,dim", [(1, 768), (5, 64), (3, 1000)])
def test_rmsnorm(tmp_path, backend, rng, n, dim):
    x, w, eps = rnd(rng, n, dim), rnd(rng, dim), 1e-5
    got = run_op(tmp_path, backend, "rmsnorm", [x, w], n=n, dim=dim, eps=eps).reshape(n, dim)
    xt = torch.from_numpy(x)
    ref = (xt * torch.rsqrt(xt.pow(2).mean(-1, keepdim=True) + eps) * torch.from_numpy(w)).numpy()
    np.testing.assert_allclose(got, ref, rtol=RTOL, atol=ATOL)


@pytest.mark.parametrize("op", ["matmul", "matmul_naive"])
@pytest.mark.parametrize("M,N,K", [(7, 33, 768), (16, 16, 16), (40, 100, 129), (2, 2048, 768)])
def test_matmul(tmp_path, backend, rng, op, M, N, K):
    x, w = rnd(rng, M, K, scale=K ** -0.5), rnd(rng, N, K)
    got = run_op(tmp_path, backend, op, [x, w], M=M, N=N, K=K).reshape(M, N)
    ref = torch.nn.functional.linear(torch.from_numpy(x).double(), torch.from_numpy(w).double()).numpy()
    np.testing.assert_allclose(got, ref, rtol=RTOL, atol=ATOL)


@pytest.mark.parametrize("N,K", [(1, 32), (33, 768), (2048, 768), (100, 2049)])
def test_matvec(tmp_path, backend, rng, N, K):
    x, w = rnd(rng, K, scale=K ** -0.5), rnd(rng, N, K)
    got = run_op(tmp_path, backend, "matvec", [x, w], N=N, K=K)
    ref = (torch.from_numpy(w).double() @ torch.from_numpy(x).double()).numpy()
    np.testing.assert_allclose(got, ref, rtol=RTOL, atol=ATOL)


def hf_rope_reference(x: np.ndarray, n, heads, hd, pos0, theta) -> np.ndarray:
    """RoPE exactly as transformers' Llama (float32 inv_freq, rotate_half)."""
    from transformers.models.llama.modeling_llama import apply_rotary_pos_emb

    inv_freq = 1.0 / (theta ** (torch.arange(0, hd, 2, dtype=torch.int64).float() / hd))
    pos = torch.arange(pos0, pos0 + n, dtype=torch.float32)
    freqs = pos[:, None] * inv_freq[None, :]
    emb = torch.cat((freqs, freqs), dim=-1)
    cos, sin = emb.cos()[None], emb.sin()[None]             # [1, n, hd]
    t = torch.from_numpy(x).view(1, n, heads, hd).transpose(1, 2)  # [1, heads, n, hd]
    out, _ = apply_rotary_pos_emb(t, t, cos, sin)
    return out.transpose(1, 2).reshape(n, heads * hd).numpy()


@pytest.mark.parametrize("n,heads,hd,pos0", [(1, 12, 64, 0), (6, 4, 16, 0), (1, 12, 64, 1000), (5, 2, 32, 17)])
def test_rope(tmp_path, backend, rng, n, heads, hd, pos0):
    theta = 10000.0
    x = rnd(rng, n, heads * hd)
    got = run_op(tmp_path, backend, "rope", [x], n=n, heads=heads, hd=hd, pos0=pos0, theta=theta)
    ref = hf_rope_reference(x, n, heads, hd, pos0, theta)
    np.testing.assert_allclose(got.reshape(n, -1), ref, rtol=RTOL, atol=ATOL)


@pytest.mark.parametrize("n,pos0,heads,kv_heads,hd", [
    (1, 0, 4, 4, 16),      # decode, first token
    (1, 300, 12, 12, 64),  # decode with long cache
    (8, 0, 4, 2, 16),      # prefill, GQA
    (5, 11, 6, 3, 32),     # chunked prefill (cache already holds 11 tokens)
    (3, 0, 4, 1, 8),       # MQA
])
def test_attention(tmp_path, backend, rng, n, pos0, heads, kv_heads, hd):
    ctx = pos0 + n
    q = rnd(rng, n, heads * hd)
    k = rnd(rng, ctx, kv_heads * hd)
    v = rnd(rng, ctx, kv_heads * hd)
    got = run_op(tmp_path, backend, "attention", [q, k, v], n=n, pos0=pos0, heads=heads,
                 kv_heads=kv_heads, hd=hd).reshape(n, heads * hd)
    qt = torch.from_numpy(q).double().view(n, heads, hd).transpose(0, 1)          # [H, n, hd]
    kt = torch.from_numpy(k).double().view(ctx, kv_heads, hd).transpose(0, 1)
    vt = torch.from_numpy(v).double().view(ctx, kv_heads, hd).transpose(0, 1)
    group = heads // kv_heads
    kt, vt = kt.repeat_interleave(group, 0), vt.repeat_interleave(group, 0)
    # Query i sits at absolute position pos0 + i and may see keys 0..pos0+i.
    mask = torch.arange(ctx)[None, :] <= (pos0 + torch.arange(n))[:, None]
    ref = torch.nn.functional.scaled_dot_product_attention(qt, kt, vt, attn_mask=mask)
    ref = ref.transpose(0, 1).reshape(n, heads * hd).numpy()
    np.testing.assert_allclose(got, ref, rtol=RTOL, atol=ATOL)


@pytest.mark.parametrize("rows,cols", [(1, 32000), (4, 7), (3, 1025)])
def test_softmax(tmp_path, backend, rng, rows, cols):
    x = rnd(rng, rows, cols, scale=5.0)
    got = run_op(tmp_path, backend, "softmax", [x], rows=rows, cols=cols).reshape(rows, cols)
    ref = torch.softmax(torch.from_numpy(x).double(), dim=-1).numpy()
    np.testing.assert_allclose(got, ref, rtol=RTOL, atol=1e-6)


def test_silu_mul(tmp_path, backend, rng):
    n = 2048 * 3 + 5
    g, u = rnd(rng, n, scale=3.0), rnd(rng, n)
    got = run_op(tmp_path, backend, "silu_mul", [g, u], len=n)
    ref = (torch.nn.functional.silu(torch.from_numpy(g)) * torch.from_numpy(u)).numpy()
    np.testing.assert_allclose(got, ref, rtol=RTOL, atol=ATOL)


def test_add(tmp_path, backend, rng):
    n = 1_000_003
    x, y = rnd(rng, n), rnd(rng, n)
    got = run_op(tmp_path, backend, "add", [x, y], len=n)
    np.testing.assert_allclose(got, x + y, rtol=0, atol=0)


@pytest.mark.parametrize("n", [1, 7, 32000, 50257])
def test_argmax(tmp_path, backend, rng, n):
    x = rnd(rng, n)
    got = run_op(tmp_path, backend, "argmax", [x], out_dtype="<i4", len=n)
    assert int(got[0]) == int(torch.argmax(torch.from_numpy(x)))


def test_argmax_tie_takes_first(tmp_path, backend):
    x = np.zeros(5000, dtype="<f4")
    x[[4000, 1234, 4999]] = 3.0
    got = run_op(tmp_path, backend, "argmax", [x], out_dtype="<i4", len=x.size)
    assert int(got[0]) == 1234 == int(torch.argmax(torch.from_numpy(x)))
