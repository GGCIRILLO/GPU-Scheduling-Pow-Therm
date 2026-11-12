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
