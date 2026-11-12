#!/usr/bin/env python3
"""End-to-end validation of the engine against HF transformers (T2.6).

For each prompt in the prompt file:
  1. tokenise (BOS + text), run engine/llm (greedy, fixed number of new tokens,
     no EOS stop), dump the logits of every step;
  2. run HF greedy decoding (manual loop with KV cache, FP32) for the same steps;
  3. compare: first-token logits (max abs / max rel error), logits at every step
     with HF teacher-forced on the ENGINE tokens, and the greedy token sequences.

Writes a Markdown report (default docs/validation_<backend>.md) and exits non-zero
if any check fails. Usage:
  python scripts/validate_e2e.py --weights results/weights/stories110M.bin \
      --engine build/engine/llm --backend cuda --max-new 32
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))


def git_commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO), "describe", "--always", "--dirty"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Xenova/llama2.c-stories110M")
    ap.add_argument("--weights", required=True)
    ap.add_argument("--engine", default=str(REPO / "build" / "engine" / "llm"))
    ap.add_argument("--backend", default="cpu", choices=["cpu", "cuda"])
    ap.add_argument("--prompts", default=str(REPO / "workload" / "prompts" / "validation_20.txt"))
    ap.add_argument("--max-new", type=int, default=32)
    ap.add_argument("--tol", type=float, default=1e-4, help="max abs logit error allowed (scaled by |logit|)")
    ap.add_argument("--env", default="dev", help="label: dev | cloud | final")
    ap.add_argument("--report", default=None)
    args = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float32).eval()
    prompts = [p.strip() for p in Path(args.prompts).read_text().splitlines() if p.strip()]

    rows, all_ok = [], True
    with tempfile.TemporaryDirectory() as td:
        for idx, text in enumerate(prompts):
            ids = [tok.bos_token_id] + tok(text, add_special_tokens=False)["input_ids"]
            dump = Path(td) / f"l{idx}.bin"
            proc = subprocess.run([args.engine, "--model", args.weights, "--ids", " ".join(map(str, ids)),
                                   "--backend", args.backend, "--max-new", str(args.max_new),
                                   "--dump-logits", str(dump)], capture_output=True, text=True)
            if proc.returncode != 0:
                print(proc.stderr, file=sys.stderr)
                return 2
            out = json.loads(proc.stdout)
            gen = out["generated"]
            eng = np.fromfile(dump, dtype="<f4").reshape(len(gen), -1)

            # HF greedy (independent of the engine tokens).
            with torch.no_grad():
                res = model(torch.tensor([ids]), use_cache=True)
                past, nxt, hf_gen = res.past_key_values, int(res.logits[0, -1].argmax()), []
                for _ in range(args.max_new):
                    hf_gen.append(nxt)
                    res = model(torch.tensor([[nxt]]), past_key_values=past, use_cache=True)
                    past, nxt = res.past_key_values, int(res.logits[0, -1].argmax())
                # Teacher-forced logits on the engine's own tokens.
                ref = model(torch.tensor([ids + gen[:-1]])).logits[0, len(ids) - 1:].numpy()

            err = np.abs(eng - ref)
            scale = np.maximum(1.0, np.abs(ref))
            max_abs_first = float(err[0].max())
            max_scaled = float((err / scale).max())
            n_match = next((i for i, (a, b) in enumerate(zip(gen, hf_gen)) if a != b), len(gen))
            # A divergence is tolerated only if HF itself had a near-tie at that step.
            tie_margin = None
            if n_match < len(gen):
                top2 = np.sort(ref[n_match])[-2:]
                tie_margin = float(top2[1] - top2[0])
            ok = max_scaled <= args.tol and (n_match == len(gen) or (tie_margin is not None and tie_margin < 1e-3))
            all_ok &= ok
            rows.append(dict(idx=idx, prompt=text, prompt_tokens=len(ids), max_abs_first=max_abs_first,
                             max_scaled_all=max_scaled, greedy_match=f"{n_match}/{len(gen)}", tie_margin=tie_margin,
                             ok=ok, prefill_ms=out["prefill_ms"],
                             decode_ms_per_tok=out["decode_ms_total"] / max(1, out["decode_steps"]),
                             completion=tok.decode(gen, skip_special_tokens=True)))
            print(f"[{idx:2d}] ok={ok} first_abs={max_abs_first:.2e} all_scaled={max_scaled:.2e} "
                  f"greedy={n_match}/{len(gen)}", flush=True)

    report = Path(args.report or REPO / "docs" / f"validation_{args.backend}.md")
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# End-to-end validation ({args.backend})", "",
        f"- date: {dt.datetime.now().isoformat(timespec='seconds')}",
        f"- env: {args.env} (host `{platform.node()}`, {platform.machine()})",
        f"- git commit: {git_commit()}",
        f"- model: `{args.model}`, weights `{Path(args.weights).name}`",
        f"- prompts: `{Path(args.prompts).name}` ({len(prompts)}), max_new = {args.max_new}, greedy, no EOS stop",
        f"- reference: HF transformers {__import__('transformers').__version__}, torch {torch.__version__}, FP32 CPU",
        f"- criterion: max |logit_engine - logit_hf| / max(1, |logit_hf|) <= {args.tol} at every step, "
        "and identical greedy tokens (divergence tolerated only at an HF near-tie < 1e-3)",
        f"- result: **{'PASS' if all_ok else 'FAIL'}** ({sum(r['ok'] for r in rows)}/{len(rows)} prompts)", "",
        "Timings are wall-clock from the engine CLI on this machine, for sanity only "
        "(not a benchmark: no cooldown, no telemetry).", "",
        "| # | tokens | max abs err (step 0) | max scaled err (all steps) | greedy match | ok | prefill ms "
        "| decode ms/tok |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['idx']} | {r['prompt_tokens']} | {r['max_abs_first']:.2e} | {r['max_scaled_all']:.2e} "
                     f"| {r['greedy_match']} | {'yes' if r['ok'] else 'NO'} | {r['prefill_ms']:.1f} "
                     f"| {r['decode_ms_per_tok']:.1f} |")
    lines += ["", "## Sample completions (engine)", ""]
    for r in rows[:5]:
        lines.append(f"- **{r['prompt']}** -> {r['completion'].strip()}")
    report.write_text("\n".join(lines) + "\n")
    print(f"report: {report}  overall: {'PASS' if all_ok else 'FAIL'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
