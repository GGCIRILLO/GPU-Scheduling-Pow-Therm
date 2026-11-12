# Workload

## Prompt set (T5.1)

| File | Content |
| --- | --- |
| `workload/prompts/short_v1.txt` | 12 short story openings (10-13 tokens with BOS) |
| `workload/prompts/long_v1.txt` | 12 long story paragraphs (118-131 tokens with BOS) |
| `workload/prompts/prompts_v1.jsonl` | Tokenized set: `id`, `class`, `text`, `ids`, `n_tokens` |
| `workload/build_prompts.py` | Builds the JSONL with the HF tokenizer (`Xenova/llama2.c-stories110M`) |

The JSONL is committed so the generator and the harness never load a tokenizer.
Released versions are immutable: a new prompt set is a new version (`*_v2.txt`,
`prompts_v2.jsonl`), and every run records the version it used.
`workload/prompts/validation_20.txt` is only for the T2.6 numerical validation.

```bash
python workload/build_prompts.py --version v1   # refuses to overwrite an existing set
```

## Generator (T5.2)

`workload/generate.py` writes the `serve` workload CSV (`docs/engine.md`), seeded and
byte-reproducible; it refuses to overwrite. Leading `#` lines record generator
version, profile, seed, prompt set + SHA-256, all parameters and the class/prompt of
every request.

| Profile | Classes | Arrivals |
| --- | --- | --- |
| `homogeneous` | all short, `--max-new-short` (32) | Poisson, `--rate` req/s (2.0) |
| `mixed` | long with prob. `--p-long` (0.5): long prompt + `--max-new-long` (256), else short + 32 | Poisson |
| `bursty` | as `mixed` | `--burst-size` (8) requests every `--burst-gap` s (4.0), jitter `[0, --burst-jitter)` (0.05 s) |

`--rate 0` puts every request at t = 0 (closed batch). `--weights 1,2,4` draws a
weight per request (default all 1). The first Poisson arrival is shifted to t = 0.
The long class needs at most 131 + 256 - 1 = 386 context positions, so
`serve --max-ctx 512` is enough for the v1 set.

```bash
python workload/generate.py --profile mixed --seed 1 --n 64 --out results/workloads/mixed_s1.csv
```
