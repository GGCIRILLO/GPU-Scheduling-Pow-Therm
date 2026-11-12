# Inference engine (M2)

Single-request Llama-style inference engine in C++17/CUDA, FP32. Model used for
M2: `Xenova/llama2.c-stories110M` (dim 768, 12 layers, 12 heads, MHA, vocab 32000,
context 1024). The engine itself is model-agnostic for Llama-style checkpoints
(GQA/MQA via `n_kv_heads`, tied or untied `lm_head`).

## Layout

| Path | Content |
| --- | --- |
| `engine/include/backend.h` | Abstract `Backend`: memory + one virtual method per operator |
| `engine/include/model.h`, `src/model.cpp` | Weight-file loader, `Model::forward` (prefill/decode), KV cache |
| `engine/src/cpu_backend.cpp` | Reference CPU implementation of every operator |
| `engine/src/cuda_backend.cu` | `Backend` that launches the CUDA kernels on one stream |
| `engine/kernels/*.cu`, `kernels.h` | CUDA kernels + host launchers |
| `engine/kernels/reduce.cuh` | Warp/block reductions and block softmax |
| `engine/include/cuda_utils.h` | `CUDA_CHECK`, `CUDA_CHECK_LAST`, `DeviceBuffer<T>`, `CudaTimer` |
| `engine/src/llm_main.cpp` | `llm` CLI: greedy generation, logits dump, timings (JSON on stdout) |
| `engine/src/ops_main.cpp` | `llm_ops` CLI: runs one operator on raw files (kernel tests) |
| `scripts/tokenizer_bridge.py` | HF tokenizer <-> ids; `run` wraps the engine |
| `scripts/validate_e2e.py` | T2.6 validation on the 20 prompts in `workload/prompts/validation_20.txt` |

### Why a Backend interface

The forward pass is written once (`model.cpp`) against `Backend`. The CPU backend
uses plain loops (double accumulation in reductions) and is the numerical
reference; the CUDA backend runs exactly the same sequence of operators on the
GPU. This lets the whole pipeline (weight format, forward graph, KV cache, RoPE
convention, tokenizer bridge) be validated against PyTorch on any machine, while
the CUDA kernels are validated with the same tests on the GPU machine.

## Forward pass

For `n` tokens starting at absolute position `pos0` (`n > 1` = prefill chunk,
`n == 1` = decode step):

```
x = embedding(ids)
for each layer:
    h = rmsnorm(x, attn_norm)
    q = h Wq^T ;  K_cache[pos0:pos0+n] = h Wk^T ;  V_cache[pos0:pos0+n] = h Wv^T
    rope(q), rope(K_cache rows)            # HF rotate_half convention
    a = causal_attention(q, K_cache[0:pos0+n], V_cache[0:pos0+n])
    x += a Wo^T
    h = rmsnorm(x, ffn_norm)
    x += (silu(h Wgate^T) * (h Wup^T)) Wdown^T
logits = lm_head(rmsnorm(x[last]))  ;  next = argmax(logits)
```

Linear layers use the tiled matmul when `n > 1` (compute-bound prefill) and the
warp-per-row matvec when `n == 1` (memory-bound decode). The final norm and
`lm_head` are computed for the last token only.

KV cache: one buffer for K and one for V, `[n_layers, max_ctx, kv_dim]`, allocated
once (`--max-ctx`, default = model limit). The engine checks free device memory
before allocating and fails with a clear message (`reduce --max-ctx`).

RoPE: the HF Llama checkpoint uses the "rotate_half" layout (pairs `(j, j+hd/2)`),
not the interleaved layout of the original llama2.c. The kernels use the same
float32 formula as `LlamaRotaryEmbedding` (`inv_freq = 1/theta^(2j/hd)`,
`angle = pos * inv_freq`) and precise `powf/cosf/sinf` (no `--use_fast_math`).

## CUDA kernels (thread mapping)

| Kernel | Grid / block | Notes |
| --- | --- | --- |
| `embedding` | n blocks x 256 | coalesced row copy |
| `rmsnorm` | one block (256) per row | block reduction: warp shuffles + shared memory |
| `matmul_tiled` | 16x16 tiles, block 16x16 | shared-memory tiles of x and W, W tile padded to 17 cols (no bank conflicts) |
| `matmul_naive` | one thread per output | kept as reference (AGENTS.md) |
| `matvec` | one warp per row, 8 rows / block | coalesced streaming of W, warp-shuffle reduction |
| `rope` | one thread per rotated pair | in place |
| `attention` | block (head, query) x 128 | scores in dynamic shared memory, block softmax; GQA by `h / (n_heads/n_kv_heads)` |
| `softmax` | one block per row | used standalone (tests) and inside attention via `block_softmax` |
| `silu_mul`, `add` | grid-stride | |
| `argmax` | 1 block x 1024 | (value, index) warp-shuffle reduction, first index on ties |

Known limits (to be addressed in M7): attention keeps all scores of a query in
shared memory (context bounded by the per-block shared-memory opt-in limit,
~25k tokens on Ada; the model limit is 1024), each thread computes a full
head_dim dot product, matmul uses 16x16 tiles without register blocking.

## Build

```bash
# GPU machine (e.g. RTX 4070 = compute capability 8.9; "native" also works)
cmake -S . -B build -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
# CPU-only (Mac, CI): CUDA targets are skipped, llm/llm_ops have only --backend cpu
cmake -S . -B build -DENABLE_CUDA=OFF -DCMAKE_BUILD_TYPE=Release && cmake --build build -j
# Debug: synchronise after every kernel to localise faults
cmake -S . -B build-dbg -DENGINE_DEBUG_SYNC=ON
```

## Run

```bash
python scripts/export_weights.py --out results/weights/stories110M.bin
python scripts/tokenizer_bridge.py run --engine build/engine/llm \
    --weights results/weights/stories110M.bin --backend cuda --text "Once upon a time" --max-new 64
```

## Tests

```bash
pytest -q                                   # CPU backend (builds build-test/ automatically)
ENGINE_BUILD_DIR=build pytest -q            # reuse a CUDA build: also runs every test on --backend cuda
python scripts/validate_e2e.py --weights results/weights/stories110M.bin \
    --engine build/engine/llm --backend cuda --env final     # T2.6, writes docs/validation_cuda.md
```

* `tests/test_kernels.py`: every operator vs PyTorch, FP32 tolerance `rtol = atol = 1e-4`,
  parametrised over `cpu` and `cuda` (CUDA cases skip without a GPU).
* `tests/test_engine_e2e.py`: tiny random Llama (GQA, tied/untied) exported and run
  end to end; logits of every step vs HF (teacher forcing) within `1e-4`, identical
  greedy tokens, chunked prefill equals single prefill, error handling.
