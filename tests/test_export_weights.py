"""Tests for scripts/export_weights.py (T2.1).

Round-trips the exported binary against the HF state dict and checks the header,
tensor order and total file size. Expected rope_theta / rms_eps are passed in as
hand-written constants, NOT recomputed with the script's own logic.
"""
from __future__ import annotations

import os
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "export_weights.py"
MAGIC_EXPECTED = 0x47505753  # "GPWS"
VERSION_EXPECTED = 1
HEADER_FORMAT = "<12i2f"
HEADER_SIZE_BYTES = 56

LAYER_TENSORS = [
    "input_layernorm.weight", "self_attn.q_proj.weight", "self_attn.k_proj.weight",
    "self_attn.v_proj.weight", "self_attn.o_proj.weight",
    "post_attention_layernorm.weight", "mlp.gate_proj.weight",
    "mlp.up_proj.weight", "mlp.down_proj.weight",
]


def _np(sd, name):
    return sd[name].detach().cpu().numpy().astype("<f4", copy=False)


def _check_exported_file(bin_path: Path, cfg, sd, *, expected_rope_theta: float,
                         expected_rms_eps: float, expected_max_seq: int | None = None):
    file_size = os.path.getsize(bin_path)
    with open(bin_path, "rb") as f:
        hdr_bytes = f.read(HEADER_SIZE_BYTES)
        assert len(hdr_bytes) == HEADER_SIZE_BYTES, "Header truncated"
        (magic, version, dim, hidden_dim, n_layers, n_heads, n_kv_heads,
         vocab_size, max_seq_len, dtype_code, tie_embeddings, reserved,
         rope_theta, rms_eps) = struct.unpack(HEADER_FORMAT, hdr_bytes)

        assert magic == MAGIC_EXPECTED, f"Invalid magic: {hex(magic)}"
        assert version == VERSION_EXPECTED
        assert dim == cfg.hidden_size
        assert hidden_dim == cfg.intermediate_size
        assert n_layers == cfg.num_hidden_layers
        assert n_heads == cfg.num_attention_heads
        assert n_kv_heads == getattr(cfg, "num_key_value_heads", cfg.num_attention_heads)
        assert vocab_size == cfg.vocab_size
        assert max_seq_len == (expected_max_seq or cfg.max_position_embeddings)
        assert dtype_code == 0
        assert tie_embeddings == int(bool(getattr(cfg, "tie_word_embeddings", False)))
        assert reserved == 0
        assert np.isclose(rope_theta, expected_rope_theta, rtol=1e-6)
        assert np.isclose(rms_eps, expected_rms_eps, rtol=1e-6)

        def read_tensor(shape):
            n_bytes = int(np.prod(shape)) * 4
            raw = f.read(n_bytes)
            assert len(raw) == n_bytes, f"Unexpected EOF reading tensor {shape}"
            return np.frombuffer(raw, dtype="<f4").reshape(shape)

        emb = _np(sd, "model.embed_tokens.weight")
        assert emb.shape == (vocab_size, dim)
        assert np.array_equal(read_tensor(emb.shape), emb), "tok_emb mismatch"

        for i in range(n_layers):
            for name in LAYER_TENSORS:
                full = f"model.layers.{i}.{name}"
                ref = _np(sd, full)
                assert np.array_equal(read_tensor(ref.shape), ref), f"Mismatch in {full}"

        fn = _np(sd, "model.norm.weight")
        assert fn.shape == (dim,)
        assert np.array_equal(read_tensor(fn.shape), fn), "final norm mismatch"

        if not tie_embeddings:
            lm = _np(sd, "lm_head.weight")
            assert lm.shape == (vocab_size, dim)
            assert np.array_equal(read_tensor(lm.shape), lm), "lm_head mismatch"

        assert len(f.read()) == 0, "Extra bytes after expected tensors"

    kv_dim = n_kv_heads * (dim // n_heads)
    elements = (
        vocab_size * dim
        + n_layers * (dim + dim * dim + 2 * kv_dim * dim + dim * dim + dim
                      + 3 * hidden_dim * dim)
        + dim
        + (0 if tie_embeddings else vocab_size * dim)
    )
    assert file_size == HEADER_SIZE_BYTES + elements * 4


@pytest.mark.slow
def test_export_weights_stories110m(tmp_path):
    """Full stories110M export (~440 MB, needs network). Run with -m slow."""
    pytest.importorskip("transformers")
    torch = pytest.importorskip("torch")
    from transformers import AutoModelForCausalLM

    name = "Xenova/llama2.c-stories110M"
    try:
        model = AutoModelForCausalLM.from_pretrained(name, dtype=torch.float32)
    except (OSError, ConnectionError) as exc:
        pytest.skip(f"Model {name} not available: {exc}")

    out_bin = tmp_path / "stories110M.bin"
    proc = subprocess.run([sys.executable, str(SCRIPT_PATH), "--model", name,
                           "--out", str(out_bin)], capture_output=True, text=True)
    assert proc.returncode == 0, f"export failed:\n{proc.stderr}"

    # Constants taken from the model's config.json (hand-written on purpose).
    _check_exported_file(out_bin, model.config, model.state_dict(),
                         expected_rope_theta=10000.0, expected_rms_eps=1e-5)


@pytest.mark.parametrize("tie", [False, True], ids=["untied", "tied"])
def test_export_weights_synthetic(tmp_path, tie):
    """Tiny random GQA model; covers tied/untied lm_head and context override."""
    pytest.importorskip("transformers")
    pytest.importorskip("torch")
    from transformers import LlamaConfig, LlamaForCausalLM

    tiny_cfg = LlamaConfig(
        hidden_size=64, intermediate_size=128, num_hidden_layers=2,
        num_attention_heads=4, num_key_value_heads=2, vocab_size=100,
        max_position_embeddings=256, tie_word_embeddings=tie, rms_norm_eps=1e-5,
    )
    tiny_model = LlamaForCausalLM(tiny_cfg)
    model_dir = tmp_path / "tiny_llama"
    tiny_model.save_pretrained(model_dir)

    out_bin = tmp_path / "tiny_llama.bin"
    proc = subprocess.run([sys.executable, str(SCRIPT_PATH), "--model", str(model_dir),
                           "--out", str(out_bin), "--max-seq-len", "128"],
                          capture_output=True, text=True)
    assert proc.returncode == 0, f"export failed:\n{proc.stderr}"

    _check_exported_file(out_bin, tiny_cfg, tiny_model.state_dict(),
                         expected_rope_theta=10000.0,  # LlamaConfig default
                         expected_rms_eps=1e-5, expected_max_seq=128)