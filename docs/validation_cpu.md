# End-to-end validation (cpu)

- date: 2026-11-12T21:37:20
- env: dev-cpu-reference (host `space-sandbox`, x86_64)
- git commit: a105c62
- model: `Xenova/llama2.c-stories110M`, weights `stories110M.bin`
- prompts: `validation_20.txt` (20), max_new = 32, greedy, no EOS stop
- reference: HF transformers 5.22.2, torch 2.15.0+cpu, FP32 CPU
- criterion: max |logit_engine - logit_hf| / max(1, |logit_hf|) <= 0.0001 at every step, and identical greedy tokens (divergence tolerated only at an HF near-tie < 1e-3)
- result: **PASS** (20/20 prompts)

Timings are wall-clock from the engine CLI on this machine, for sanity only (not a benchmark: no cooldown, no telemetry).

| # | tokens | max abs err (step 0) | max scaled err (all steps) | greedy match | ok | prefill ms | decode ms/tok |
|---|---|---|---|---|---|---|---|
| 0 | 5 | 6.68e-06 | 1.33e-05 | 32/32 | yes | 272.0 | 66.0 |
| 1 | 8 | 7.63e-06 | 8.49e-06 | 32/32 | yes | 404.7 | 65.7 |
| 2 | 10 | 1.43e-05 | 7.47e-06 | 32/32 | yes | 508.7 | 66.5 |
| 3 | 8 | 6.68e-06 | 7.12e-06 | 32/32 | yes | 406.0 | 66.2 |
| 4 | 10 | 1.14e-05 | 7.18e-06 | 32/32 | yes | 509.2 | 66.7 |
| 5 | 12 | 1.34e-05 | 1.86e-05 | 32/32 | yes | 608.1 | 65.8 |
| 6 | 10 | 1.72e-05 | 9.39e-06 | 32/32 | yes | 504.0 | 66.1 |
| 7 | 14 | 1.10e-05 | 8.23e-06 | 32/32 | yes | 719.3 | 66.7 |
| 8 | 11 | 7.63e-06 | 7.32e-06 | 32/32 | yes | 565.8 | 65.8 |
| 9 | 12 | 1.14e-05 | 9.89e-06 | 32/32 | yes | 598.7 | 68.1 |
| 10 | 9 | 6.68e-06 | 6.20e-06 | 32/32 | yes | 462.4 | 67.2 |
| 11 | 9 | 1.14e-05 | 6.14e-06 | 32/32 | yes | 452.3 | 66.5 |
| 12 | 13 | 8.58e-06 | 7.33e-06 | 32/32 | yes | 660.6 | 65.3 |
| 13 | 9 | 7.63e-06 | 9.92e-06 | 32/32 | yes | 459.8 | 65.6 |
| 14 | 11 | 6.20e-06 | 1.72e-05 | 32/32 | yes | 561.3 | 68.0 |
| 15 | 12 | 9.54e-06 | 1.72e-05 | 32/32 | yes | 619.9 | 70.5 |
| 16 | 10 | 1.00e-05 | 1.65e-05 | 32/32 | yes | 520.9 | 65.7 |
| 17 | 11 | 8.58e-06 | 1.44e-05 | 32/32 | yes | 561.2 | 65.8 |
| 18 | 8 | 7.15e-06 | 7.88e-06 | 32/32 | yes | 411.0 | 68.5 |
| 19 | 8 | 9.54e-06 | 1.97e-05 | 32/32 | yes | 420.9 | 66.6 |

## Sample completions (engine)

- **Once upon a time** -> , there was a little girl named Lily. She loved to play outside in the sunshine. One day, she saw a big, red apple on
- **The little dog was very happy because** -> he had a new toy. It was a big, red ball. He loved to play with it all day long. One day, he saw a big
- **Lily and Ben went to the park to** -> play. They saw a big pond with many ducks and swans. Lily liked the swans. They were white and graceful. She wanted
- **One day, a big red ball** -> went bounce, bounce, bounce down the street. It was a sunny day, and the ball was very happy. The ball saw a little
- **Tom wanted to fly like a bird, so** -> he made a big kite with paper and sticks. He ran outside with his kite and threw it in the air. The wind caught the kite
