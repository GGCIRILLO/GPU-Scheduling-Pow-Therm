// attention.cu - Causal multi-head attention over the KV cache (prefill and decode).
//
// Mapping: grid = (n_heads, n): block (h, i) computes head h of query token i,
// whose absolute position is p = pos0 + i; it attends keys 0..p (ctx = p + 1).
// Block = 128 threads. Dynamic shared memory: q vector [head_dim] + scores [ctx].
//   1) threads load q into shared memory               -> __syncthreads()
//   2) thread t computes scores[t'] for t' = t, t+128, ... (dot(q, K[t']) / sqrt(hd))
//                                                       -> __syncthreads()
//   3) block_softmax(scores)  (max/sum block reductions, ends with __syncthreads())
//   4) thread d computes out[d] = sum_t scores[t] * V[t][d] for d = t, t+128, ...
// GQA: query head h reads kv head h / (n_heads / n_kv_heads).
// Simple and correct, not fast: each thread does a full head_dim dot product and the
// context length is limited by shared memory (checked on the host). Faster
// warp-cooperative / flash-style variants are M7 (T7.3).
#include "cuda_utils.h"
#include "kernels.h"
#include "reduce.cuh"

namespace engine {
namespace cuda {

constexpr int kAttnThreads = 128;

__global__ void attention_kernel(float* __restrict__ out, const float* __restrict__ q,
                                 const float* __restrict__ k_cache, const float* __restrict__ v_cache,
                                 int pos0, int n_heads, int n_kv_heads, int head_dim) {
    extern __shared__ float smem[];
    float* qs = smem;                 // [head_dim]
    float* scores = smem + head_dim;  // [ctx]
    const int h = blockIdx.x;
    const int i = blockIdx.y;
    const int ctx = pos0 + i + 1;
    const int kvh = h / (n_heads / n_kv_heads);
    const int kv_dim = n_kv_heads * head_dim;
    const float scale = rsqrtf((float)head_dim);

    const float* qi = q + ((size_t)i * n_heads + h) * head_dim;
    for (int d = threadIdx.x; d < head_dim; d += blockDim.x) qs[d] = qi[d];
    __syncthreads();

    for (int t = threadIdx.x; t < ctx; t += blockDim.x) {
        const float* kt = k_cache + (size_t)t * kv_dim + kvh * head_dim;
        float acc = 0.0f;
        for (int d = 0; d < head_dim; ++d) acc += qs[d] * kt[d];
        scores[t] = acc * scale;
    }
    __syncthreads();

    block_softmax(scores, ctx);

    float* oi = out + ((size_t)i * n_heads + h) * head_dim;
    for (int d = threadIdx.x; d < head_dim; d += blockDim.x) {
        float acc = 0.0f;
        // Consecutive threads (d) read consecutive V elements of row t -> coalesced.
        for (int t = 0; t < ctx; ++t) acc += scores[t] * v_cache[(size_t)t * kv_dim + kvh * head_dim + d];
        oi[d] = acc;
    }
}

void attention(float* out, const float* q, const float* k_cache, const float* v_cache, int n, int pos0,
               int n_heads, int n_kv_heads, int head_dim, cudaStream_t s) {
    const size_t smem = (size_t)(head_dim + pos0 + n) * sizeof(float);
    static size_t configured = 48 * 1024;  // default dynamic shared memory limit
    if (smem > configured) {
        int dev = 0, optin = 0;
        CUDA_CHECK(cudaGetDevice(&dev));
        CUDA_CHECK(cudaDeviceGetAttribute(&optin, cudaDevAttrMaxSharedMemoryPerBlockOptin, dev));
        if (smem > (size_t)optin)
            throw std::runtime_error("attention: context too long for shared-memory scores (" +
                                     std::to_string(smem) + " B > " + std::to_string(optin) +
                                     " B); reduce --max-ctx");
        CUDA_CHECK(cudaFuncSetAttribute(attention_kernel, cudaFuncAttributeMaxDynamicSharedMemorySize, optin));
        configured = (size_t)optin;
    }
    dim3 grid(n_heads, n);
    attention_kernel<<<grid, kAttnThreads, smem, s>>>(out, q, k_cache, v_cache, pos0, n_heads, n_kv_heads,
                                                      head_dim);
    CUDA_CHECK_LAST();
}

}  // namespace cuda
}  // namespace engine
