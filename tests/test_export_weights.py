"""Tests for scripts/export_weights.py (T2.1).

Verifies that LLaMA-style Hugging Face checkpoints are exported to binary format
strictly matching the engine's expected header layout and tensor sequencing.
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


def _check_exported_file(bin_path: Path, cfg, sd, expected_max_seq: int | None = None):
    """Deserialize header and all tensors from binary, asserting correctness."""
    file_size = os.path.getsize(bin_path)

    with open(bin_path, "rb") as f:
        hdr_bytes = f.read(HEADER_SIZE_BYTES)
        assert len(hdr_bytes) == HEADER_SIZE_BYTES, "Header truncated"
        hdr = struct.unpack(HEADER_FORMAT, hdr_bytes)

        (
            magic,
            version,
            dim,
            hidden_dim,
            n_layers,
            n_heads,
            n_kv_heads,
            vocab_size,
            max_seq_len,
            dtype_code,
            tie_embeddings,
            reserved,
            rope_theta,
            rms_eps,
        ) = hdr

        # 1. Header checks
        assert magic == MAGIC_EXPECTED, f"Invalid magic: {hex(magic)}"
        assert version == VERSION_EXPECTED, f"Unsupported version: {version}"
        assert dim == cfg.hidden_size
        assert hidden_dim == cfg.intermediate_size
        assert n_layers == cfg.num_hidden_layers
        assert n_heads == cfg.num_attention_heads

        expected_n_kv = getattr(cfg, "num_key_value_heads", cfg.num_attention_heads)
        assert n_kv_heads == expected_n_kv

        assert vocab_size == cfg.vocab_size

        target_max_seq = (
            expected_max_seq
            if expected_max_seq is not None
            else cfg.max_position_embeddings
        )
        assert max_seq_len == target_max_seq

        assert dtype_code == 0  # FP32
        expected_tie = int(bool(getattr(cfg, "tie_word_embeddings", False)))
        assert tie_embeddings == expected_tie
        assert reserved == 0

        expected_rope_theta = float(getattr(cfg, "rope_theta", 10000.0))
        assert np.isclose(rope_theta, expected_rope_theta, rtol=1e-4)

        expected_rms_eps = float(getattr(cfg, "rms_norm_eps", 1e-5))
        assert np.isclose(rms_eps, expected_rms_eps, rtol=1e-4)

        # 2. Sequential tensor verification with np.frombuffer and state_dict
        def read_tensor(expected_shape):
            numel = int(np.prod(expected_shape))
            n_bytes = numel * 4  # FP32
            raw = f.read(n_bytes)
            assert len(raw) == n_bytes, f"Unexpected EOF reading tensor of shape {expected_shape}"
            arr = np.frombuffer(raw, dtype="<f4").reshape(expected_shape)
            return arr

        # Token embeddings: [vocab_size, dim]
        tok_emb_sd = sd["model.embed_tokens.weight"].detach().cpu().numpy().astype("<f4", copy=False)
        assert tok_emb_sd.shape == (vocab_size, dim)
        tok_emb_bin = read_tensor(tok_emb_sd.shape)
        assert np.array_equal(tok_emb_bin, tok_emb_sd), "Mismatch in model.embed_tokens.weight"

        layer_tensor_names = [
            "input_layernorm.weight",
            "self_attn.q_proj.weight",
            "self_attn.k_proj.weight",
            "self_attn.v_proj.weight",
            "self_attn.o_proj.weight",
            "post_attention_layernorm.weight",
            "mlp.gate_proj.weight",
            "mlp.up_proj.weight",
            "mlp.down_proj.weight",
        ]

        for layer_idx in range(n_layers):
            prefix = f"model.layers.{layer_idx}."
            for name in layer_tensor_names:
                full_name = prefix + name
                t_sd = sd[full_name].detach().cpu().numpy().astype("<f4", copy=False)
                t_bin = read_tensor(t_sd.shape)
                assert np.array_equal(t_bin, t_sd), f"Mismatch in {full_name}"

        # Final norm: [dim]
        final_norm_sd = sd["model.norm.weight"].detach().cpu().numpy().astype("<f4", copy=False)
        assert final_norm_sd.shape == (dim,)
        final_norm_bin = read_tensor(final_norm_sd.shape)
        assert np.array_equal(final_norm_bin, final_norm_sd), "Mismatch in model.norm.weight"

        # LM head: [vocab_size, dim] (only present if not tied)
        if not tie_embeddings:
            lm_head_sd = sd["lm_head.weight"].detach().cpu().numpy().astype("<f4", copy=False)
            assert lm_head_sd.shape == (vocab_size, dim)
            lm_head_bin = read_tensor(lm_head_sd.shape)
            assert np.array_equal(lm_head_bin, lm_head_sd), "Mismatch in lm_head.weight"

        # Verify no trailing bytes
        remaining_bytes = f.read()
        assert len(remaining_bytes) == 0, f"Found {len(remaining_bytes)} extra bytes after expected tensors"

    # 3. File size calculation strictly from header metadata
    head_dim = dim // n_heads
    kv_dim = n_kv_heads * head_dim
    calc_elements = (
        vocab_size * dim  # tok_emb
        + n_layers
        * (
            dim  # input_layernorm
            + dim * dim  # q_proj
            + kv_dim * dim  # k_proj
            + kv_dim * dim  # v_proj
            + dim * dim  # o_proj
            + dim  # post_attention_layernorm
            + hidden_dim * dim  # gate_proj
            + hidden_dim * dim  # up_proj
            + dim * hidden_dim  # down_proj
        )
        + dim  # final_norm
        + (vocab_size * dim if not tie_embeddings else 0)  # lm_head
    )
    expected_file_size = HEADER_SIZE_BYTES + calc_elements * 4
    assert file_size == expected_file_size, (
        f"File size mismatch: actual {file_size} bytes vs calculated {expected_file_size} bytes"
    )


def test_export_weights_default_model(tmp_path):
    """Test exporting the default stories110M model, skipping if transformers is missing or download fails."""
    pytest.importorskip("transformers")
    torch = pytest.importorskip("torch")
    from transformers import AutoModelForCausalLM

    model_name = "Xenova/llama2.c-stories110M"
    out_bin = tmp_path / "stories110M.bin"

    # Pre-check model availability / downloadability
    try:
        model = AutoModelForCausalLM.from_pretrained(model_name, torch_dtype=torch.float32)
    except Exception as exc:
        pytest.skip(f"Model {model_name} could not be downloaded or loaded: {exc}")

    cfg = model.config
    sd = model.state_dict()

    # Execute the export script via CLI
    cmd = [
        sys.executable,
        str(SCRIPT_PATH),
        "--model",
        model_name,
        "--out",
        str(out_bin),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        err_lower = proc.stderr.lower()
        if any(term in err_lower for term in ["connection", "timeout", "offline", "resolve", "http", "download"]):
            pytest.skip(f"Export script failed due to network/download issue: {proc.stderr}")
        pytest.fail(f"export_weights.py failed with exit code {proc.returncode}:\n{proc.stderr}")

    assert out_bin.exists(), "Export script did not create output file"
    _check_exported_file(out_bin, cfg, sd)


def test_export_weights_synthetic_untied_with_context_override(tmp_path):
    """Test with a small local synthetic model (untied lm_head, custom context length)."""
    pytest.importorskip("transformers")
    torch = pytest.importorskip("torch")
    from transformers import LlamaConfig, LlamaForCausalLM

    tiny_cfg = LlamaConfig(
        hidden_size=64,
        intermediate_size=128,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=2,
        vocab_size=100,
        max_position_embeddings=256,
        tie_word_embeddings=False,
        rms_norm_eps=1e-5,
    )
    tiny_model = LlamaForCausalLM(tiny_cfg)

    model_dir = tmp_path / "tiny_llama"
    tiny_model.save_pretrained(model_dir)

    out_bin = tmp_path / "tiny_llama.bin"
    override_seq_len = 128

    cmd = [
        sys.executable,
        str(SCRIPT_PATH),
        "--model",
        str(model_dir),
        "--out",
        str(out_bin),
        "--max-seq-len",
        str(override_seq_len),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 0, f"Script failed on synthetic model: {proc.stderr}"

    _check_exported_file(out_bin, tiny_cfg, tiny_model.state_dict(), expected_max_seq=override_seq_len)

