# Model Selection & RTX 4070 (12 GB VRAM) Memory Analysis

## 1. Target GPU Envelope

| Parameter | NVIDIA GeForce RTX 4070 (Desktop) |
| :--- | :--- |
| Architecture | Ada Lovelace (`sm_89`), 46 SMs (5,888 CUDA cores) |
| VRAM | 12 GB GDDR6X (12,288 MiB; ~11.0–11.4 GiB usable after CUDA context & PyTorch allocator overhead) |
| Memory Bus & Bandwidth | 192-bit, **504.2 GB/s** peak |
| L2 Cache | **36 MB** (36,864 KiB) |
| Native Tensor Core Precision | BF16 / FP16 / TF32 / FP8 |
| Board Power (TDP) | **200 W** |

---

## 2. Selected Model Pair (Verified from Hugging Face `config.json`)

Both models are **ungated**, decoder-only causal LMs using built-in Hugging Face `transformers` classes (no `trust_remote_code`), run in **native BF16** (2 bytes/parameter, 2 bytes/KV element) for a clean roofline comparison without quantization artifacts.

| Attribute | Baseline (`baseline`) | Stress (`stress`) |
| :--- | :--- | :--- |
| Hugging Face ID | `Qwen/Qwen2.5-3B-Instruct` | `Qwen/Qwen3-4B-Instruct-2507` |
| Architecture (`transformers`) | `Qwen2ForCausalLM` (`>=4.43.1`) | `Qwen3ForCausalLM` (`>=4.51.0`) |
| License / Gating | Qwen Research (ungated) | Apache 2.0 (ungated) |
| Exact Parameter Count | **3,085.9 M** (3.09B) | **4,022.5 M** (4.02B) |
| BF16 Weight Footprint | **5.75 GiB** (6.17 GB) | **7.49 GiB** (8.05 GB) |
| Hidden Size (`d_model`) | 2048 | 2560 |
| FFN Intermediate Size | 11008 | 9728 |
| Layers (`L`) | 36 | 36 |
| Query Heads (`H_q`) | 16 | 32 |
| KV Heads (`H_kv`, GQA) | **2** | **8** |
| Head Dim (`d_head`) | 128 | 128 |
| Vocab Size | 151,936 (tied embeddings) | 151,936 (tied embeddings) |
| **KV Cache / Token (BF16)** | **36.0 KiB** (`36,864 B`) | **144.0 KiB** (`147,456 B`) — **4.0× larger** |
| KV Cache / 1024-tok Request | **36.0 MiB** (1.0× RTX 4070 L2) | **144.0 MiB** (4.0× RTX 4070 L2) |
| KV Cache / 2048-tok Request | **72.0 MiB** (2.0× RTX 4070 L2) | **288.0 MiB** (8.0× RTX 4070 L2) |

Formula for BF16 KV cache per token:

$$
\text{Bytes/token} = 2\;(\text{K and V}) \times L \times H_{\text{kv}} \times d_{\text{head}} \times 2\;\text{bytes}
$$

- `Qwen2.5-3B-Instruct`: $$2 \times 36 \times 2 \times 128 \times 2 = 36{,}864\;\text{B} = 36.0\;\text{KiB/token}$$
- `Qwen3-4B-Instruct-2507`: $$2 \times 36 \times 8 \times 128 \times 2 = 147{,}456\;\text{B} = 144.0\;\text{KiB/token}$$

---

## 3. VRAM Budget Across Concurrency Levels

Assume ~0.80 GiB for CUDA context, cuBLAS workspace, single-step activations (chunk size 256), and PyTorch caching allocator overhead.

> **Key Scheduling Insight (FIFO vs. Preemptive Policies):**
> Under **FIFO** (run-to-completion), only **1 request** holds a live KV cache at any instant, so peak VRAM stays near `weights + 0.80 GiB + 1 × KV` regardless of concurrency! Under **RR, CFS, and EEVDF**, all `C` interleaved requests keep their KV caches resident in VRAM simultaneously until completion.

### Baseline Model: `Qwen/Qwen2.5-3B-Instruct` (5.75 GiB weights)

| Active Concurrent Requests (`C`) | Context / Req | Live KV Cache | Est. Total VRAM | % of 12.0 GiB | Regime |
| :---: | :---: | :---: | :---: | :---: | :--- |
| 1 (FIFO effective) | 1024 | 0.04 GiB | ~6.59 GiB | 55% | Comfortable |
| 4 | 1024 | 0.14 GiB | ~6.69 GiB | 56% | Comfortable |
| 8 | 1024 | 0.28 GiB | ~6.83 GiB | 57% | Comfortable |
| 16 | 1024 | 0.56 GiB | ~7.11 GiB | 59% | Comfortable |
| 32 | 1024 | 1.13 GiB | ~7.68 GiB | 64% | Comfortable |
| 16 | 2048 | 1.13 GiB | ~7.68 GiB | 64% | Comfortable |

### Stress Model: `Qwen/Qwen3-4B-Instruct-2507` (7.49 GiB weights)

| Active Concurrent Requests (`C`) | Context / Req | Live KV Cache | Est. Total VRAM | % of 12.0 GiB | Regime |
| :---: | :---: | :---: | :---: | :---: | :--- |
| 1 (FIFO effective) | 1024 | 0.14 GiB | ~8.43 GiB | 70% | Moderate |
| 4 | 1024 | 0.56 GiB | ~8.85 GiB | 74% | Moderate–High |
| 8 | 1024 | 1.13 GiB | ~9.42 GiB | 79% | High |
| 16 | 1024 | 2.25 GiB | **~10.54 GiB** | **88%** | **VRAM & Bandwidth Stress** |
| 16 | 1536 | 3.38 GiB | **~11.67 GiB** | **97%** | **Near OOM / Allocator Stress** |
| 24 | 1024 | 3.38 GiB | **~11.67 GiB** | **97%** | **Near OOM (guarded by `max_kv_cache_gb`)** |

---

## 4. Why This Pair Tests RQ1–RQ4 Effectively

1. **Why not a 7B 4-bit quantized model as the stress model?**
   - A 7B model in BF16 (~14.2 GiB) does not fit in 12 GB VRAM.
   - Quantizing 7B to 4-bit NF4 reduces weight memory to ~4.5 GiB — *less* VRAM and *less* memory traffic per decode token than `Qwen2.5-3B-Instruct` in BF16, while introducing `bitsandbytes` dequantization kernels that confound the prefill/decode roofline.
   - By contrast, `Qwen3-4B-Instruct-2507` in native BF16 stays in the exact same numerical regime as `Qwen2.5-3B-Instruct` while pushing **weights (+30%), KV cache per token (+300%), GDDR6X traffic, L2 cache thrashing (144 MiB/req vs. 36 MB L2), and sustained TDP power**.

2. **Expected Roofline Signatures on RTX 4070:**
   - **Prefill (chunk size = 256):** Arithmetic intensity is ~256 FLOP/element (above the RTX 4070 BF16 Tensor Core ridge point), driving high SM utilization and power draw toward 180–200 W.
   - **Decode (batch = 1 per step):** Arithmetic intensity is ~1 FLOP/element, strictly memory-bandwidth bound at 504.2 GB/s. Streaming 5.75–7.49 GiB of weights + KV cache takes ~11.5–15.5 ms/token (~65–87 tok/s theoretical ceiling, lower in eager PyTorch due to kernel launch overhead).
   - **Interleaving hypothesis:** Comparing `baseline` vs. `stress` under identical scheduling policies reveals whether larger per-request KV caches (exceeding the 36 MB L2 cache by 4×) and tighter VRAM headroom amplify power/thermal/latency differences between FIFO, RR, CFS, and EEVDF.

3. **Offline Debug Profile (`debug`):**
   - A tiny synthetic 2-layer `Qwen2ForCausalLM` (`hidden_size=64`, `vocab_size=256`, `<1M` params) defined in `config.yaml` allows all parity, interleaving, scheduler, harness, and analysis tests to run deterministically on CPU in seconds with zero network access.
