#!/usr/bin/env python3
"""T5.1: build the fixed, versioned prompt set used by every experiment.

Reads workload/prompts/{short,long}_<version>.txt (one prompt per line), tokenizes
with the model's HF tokenizer (BOS prepended, as the engine expects) and writes
workload/prompts/prompts_<version>.jsonl with one object per prompt:
  {"id": "short-00", "class": "short", "text": ..., "ids": [...], "n_tokens": N}
The JSONL is committed, so the generator and harness never need the tokenizer.
Never edit a released version: add short_v2.txt/long_v2.txt and bump --version.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", default="v1")
    ap.add_argument("--model", default=None, help="HF tokenizer (default: tokenizer_bridge.DEFAULT_MODEL)")
    ap.add_argument("--force", action="store_true", help="rewrite an existing prompts_<version>.jsonl")
    a = ap.parse_args()
    import tokenizer_bridge as tb

    model = a.model or tb.DEFAULT_MODEL
    out = HERE / "prompts" / f"prompts_{a.version}.jsonl"
    if out.exists() and not a.force:
        print(f"{out} exists (released prompt sets are immutable; use --force only before release)", file=sys.stderr)
        return 1
    rows = []
    for cls in ("short", "long"):
        lines = [l.strip() for l in (HERE / "prompts" / f"{cls}_{a.version}.txt").read_text().splitlines() if l.strip()]
        for i, text in enumerate(lines):
            ids = tb.encode(text, model)
            rows.append({"id": f"{cls}-{i:02d}", "class": cls, "text": text, "ids": ids, "n_tokens": len(ids)})
    body = "".join(json.dumps(r) + "\n" for r in rows)
    out.write_text(body)
    for cls in ("short", "long"):
        n = [r["n_tokens"] for r in rows if r["class"] == cls]
        print(f"{cls}: {len(n)} prompts, tokens min {min(n)} mean {sum(n)/len(n):.1f} max {max(n)}")
    print(f"wrote {out} (sha256 {hashlib.sha256(body.encode()).hexdigest()[:12]}, tokenizer {model})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
