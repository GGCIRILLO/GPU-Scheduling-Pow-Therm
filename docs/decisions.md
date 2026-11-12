# Decisions

Design and protocol decisions (AGENTS.md: protocol or metric changes must be recorded here).

| Date | Decision | Reason |
| --- | --- | --- |
| 2026-11-12 | T2.7: no fallback to PyTorch; the custom engine is the engine for M3-M6 | CPU reference matches HF on the 20 validation prompts; CUDA kernels compile (nvcc 13.5, sm_89) and share the same tests. Revisit only if the CUDA tests fail on the GPU machine. |
| 2026-11-12 | Forward pass written once against an abstract `Backend` (CPU reference + CUDA) | Development machine has no NVIDIA GPU; the CPU backend validates the full pipeline against PyTorch, the CUDA backend reuses the same graph and tests. |
| 2026-11-12 | RoPE follows the HF "rotate_half" convention | The exported HF checkpoint has q/k weights permuted for it; using the interleaved llama2.c layout would be wrong. |
| 2026-11-12 | Validation criterion: per-step logits within 1e-4 (scaled by max(1, abs(logit))) and identical greedy tokens | FP32 everywhere; a divergence is tolerated only at an HF near-tie (< 1e-3). |
