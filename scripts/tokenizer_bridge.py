#!/usr/bin/env python3
"""Tokenizer bridge between Python (HF tokenizer) and the C++/CUDA engine (T2.2).

Tokenisation stays in Python; the engine only sees integer ids.

  encode : text -> ids (space separated, BOS included by default)
      python scripts/tokenizer_bridge.py encode --text "Once upon a time"
  decode : ids -> text
      python scripts/tokenizer_bridge.py decode --ids "1 9038 2501 263 931"
  run    : encode, call the engine binary, decode, print JSON
      python scripts/tokenizer_bridge.py run --engine build/engine/llm \
          --weights results/weights/stories110M.bin --text "Once upon a time" \
          --backend cuda --max-new 64
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from functools import lru_cache

DEFAULT_MODEL = "Xenova/llama2.c-stories110M"


@lru_cache(maxsize=4)
def get_tokenizer(name: str = DEFAULT_MODEL):
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(name)


def encode(text: str, model: str = DEFAULT_MODEL, add_bos: bool = True) -> list[int]:
    tok = get_tokenizer(model)
    ids = tok(text, add_special_tokens=False)["input_ids"]
    if add_bos and tok.bos_token_id is not None:
        ids = [tok.bos_token_id] + ids
    return list(ids)


def decode(ids: list[int], model: str = DEFAULT_MODEL) -> str:
    return get_tokenizer(model).decode(ids, skip_special_tokens=True)


def parse_ids(text: str) -> list[int]:
    return [int(t) for t in text.replace(",", " ").split()]


def run_engine(engine: str, weights: str, ids: list[int], backend: str = "cpu",
               max_new: int = 32, eos: int | None = None, extra: list[str] | None = None) -> dict:
    """Runs the engine CLI and returns its JSON output (dict)."""
    cmd = [engine, "--model", weights, "--ids", " ".join(map(str, ids)),
           "--backend", backend, "--max-new", str(max_new)]
    if eos is not None:
        cmd += ["--eos", str(eos)]
    cmd += extra or []
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"engine failed ({proc.returncode}): {proc.stderr.strip()}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=DEFAULT_MODEL, help="HF tokenizer name or path")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("encode")
    e.add_argument("--text", required=True)
    e.add_argument("--no-bos", action="store_true")
    d = sub.add_parser("decode")
    d.add_argument("--ids", required=True)
    r = sub.add_parser("run")
    r.add_argument("--engine", default="build/engine/llm")
    r.add_argument("--weights", required=True)
    r.add_argument("--text", required=True)
    r.add_argument("--backend", default="cpu", choices=["cpu", "cuda"])
    r.add_argument("--max-new", type=int, default=32)
    r.add_argument("--stop-at-eos", action="store_true")
    args = ap.parse_args()

    if args.cmd == "encode":
        print(" ".join(map(str, encode(args.text, args.model, not args.no_bos))))
    elif args.cmd == "decode":
        print(decode(parse_ids(args.ids), args.model))
    else:
        ids = encode(args.text, args.model)
        eos = get_tokenizer(args.model).eos_token_id if args.stop_at_eos else None
        out = run_engine(args.engine, args.weights, ids, args.backend, args.max_new, eos)
        out["prompt"] = args.text
        out["completion"] = decode(out["generated"], args.model)
        print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
