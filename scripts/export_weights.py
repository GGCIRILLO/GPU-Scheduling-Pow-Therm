#!/usr/bin/env python3
"""Export a Llama-style HF checkpoint to a simple binary for the CUDA engine.

Layout (little endian):
  header: 12 x int32  = magic, version, dim, hidden_dim, n_layers, n_heads,
                        n_kv_heads, vocab_size, max_seq_len, dtype(0=fp32),
                        tie_embeddings, reserved
          2 x float32 = rope_theta, rms_eps          (total 56 bytes)
  tensors (FP32, row-major, Linear weights are [out_features, in_features]):
    tok_emb [vocab, dim]
    for each layer:
      attn_norm [dim], wq [dim, dim], wk [kv_dim, dim], wv [kv_dim, dim],
      wo [dim, dim], ffn_norm [dim],
      w_gate [hidden, dim], w_up [hidden, dim], w_down [dim, hidden]
    final_norm [dim]
    lm_head [vocab, dim]   (only if tie_embeddings == 0)
"""
import argparse
import os
import struct

import torch
from transformers import AutoModelForCausalLM

MAGIC = 0x47505753  # "GPWS"
VERSION = 1


def get_rope_theta(cfg) -> float:
    """Return rope_theta or fail: a silent default would corrupt RoPE."""
    if getattr(cfg, "rope_theta", None) is not None:
        return float(cfg.rope_theta)
    rp = getattr(cfg, "rope_parameters", None) or {}
    if rp.get("rope_theta") is not None:
        return float(rp["rope_theta"])
    raise ValueError("rope_theta not found in config; refusing to guess")


def get_rms_eps(cfg) -> float:
    eps = getattr(cfg, "rms_norm_eps", None)
    if eps is None:
        raise ValueError("rms_norm_eps not found in config; refusing to guess")
    return float(eps)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Xenova/llama2.c-stories110M")
    ap.add_argument("--out", default="results/weights/stories110M.bin")
    ap.add_argument("--max-seq-len", type=int, default=None,
                    help="override context length (<= model limit)")
    args = ap.parse_args()

    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float32)
    cfg, sd = model.config, model.state_dict()

    max_seq = args.max_seq_len or cfg.max_position_embeddings
    assert max_seq <= cfg.max_position_embeddings, "context exceeds model limit"
    n_kv = getattr(cfg, "num_key_value_heads", cfg.num_attention_heads)
    tie = int(bool(cfg.tie_word_embeddings))
    rope_theta = get_rope_theta(cfg)
    rms_eps = get_rms_eps(cfg)

    def w(name):
        return sd[name].detach().cpu().numpy().astype("<f4", copy=False)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "wb") as f:
        f.write(struct.pack("<12i", MAGIC, VERSION, cfg.hidden_size,
            cfg.intermediate_size, cfg.num_hidden_layers, cfg.num_attention_heads,
            n_kv, cfg.vocab_size, max_seq, 0, tie, 0))
        f.write(struct.pack("<2f", rope_theta, rms_eps))
        f.write(w("model.embed_tokens.weight").tobytes())
        for i in range(cfg.num_hidden_layers):
            p = f"model.layers.{i}."
            for n in ["input_layernorm.weight", "self_attn.q_proj.weight",
                      "self_attn.k_proj.weight", "self_attn.v_proj.weight",
                      "self_attn.o_proj.weight", "post_attention_layernorm.weight",
                      "mlp.gate_proj.weight", "mlp.up_proj.weight",
                      "mlp.down_proj.weight"]:
                f.write(w(p + n).tobytes())
        f.write(w("model.norm.weight").tobytes())
        if not tie:
            f.write(w("lm_head.weight").tobytes())
    print(f"wrote {args.out} ({os.path.getsize(args.out)/1e6:.1f} MB)")


if __name__ == "__main__":
    main()