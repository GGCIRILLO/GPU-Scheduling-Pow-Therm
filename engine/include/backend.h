// backend.h - Abstract compute backend (T2.4).
//
// Every operator of the forward pass is a virtual method with the same contract
// on both backends:
//   * CpuBackend : pointers are host memory, plain C++ loops (numerical reference).
//   * CudaBackend: pointers are device memory, each op launches one CUDA kernel.
// The forward pass (model.cpp) is written once against this interface, so the two
// backends execute exactly the same sequence of operations.
//
// Conventions: all tensors FP32 row-major; "x[n, d]" means n rows of d floats.
#pragma once

#include <cstddef>
#include <memory>
#include <string>

namespace engine {

class Backend {
public:
    virtual ~Backend() = default;
    virtual const char* name() const = 0;

    // ---- memory -----------------------------------------------------------
    virtual void* alloc_bytes(size_t bytes) = 0;  // zero-initialised
    virtual void free_bytes(void* p) = 0;
    virtual void copy_to_device(void* dst, const void* src_host, size_t bytes) = 0;
    virtual void copy_to_host(void* dst_host, const void* src, size_t bytes) = 0;
    virtual void synchronize() = 0;
    // Bytes that can still be allocated (CPU backend: SIZE_MAX).
    virtual size_t free_memory() const = 0;

    float* alloc_floats(size_t n) { return static_cast<float*>(alloc_bytes(n * sizeof(float))); }
    int* alloc_ints(size_t n) { return static_cast<int*>(alloc_bytes(n * sizeof(int))); }

    // ---- operators --------------------------------------------------------
    // out[n, dim] = table[ids[i], :]
    virtual void embedding(float* out, const float* table, const int* ids, int n, int dim) = 0;
    // out[i, :] = x[i, :] / sqrt(mean(x[i, :]^2) + eps) * w
    virtual void rmsnorm(float* out, const float* x, const float* w, int n, int dim, float eps) = 0;
    // out[M, N] = x[M, K] @ W[N, K]^T   (prefill path; CUDA: shared-memory tiled)
    virtual void matmul(float* out, const float* x, const float* w, int M, int N, int K) = 0;
    // Same contract, naive one-thread-per-output kernel (kept as reference, AGENTS.md).
    virtual void matmul_naive(float* out, const float* x, const float* w, int M, int N, int K) = 0;
    // out[N] = W[N, K] @ x[K]          (decode path; CUDA: one warp per row)
    virtual void matvec(float* out, const float* x, const float* w, int N, int K) = 0;
    // In-place rotary embedding (HF "rotate_half" convention: pairs (i, i + hd/2)).
    // x[n, n_heads * head_dim]; row i has absolute position pos0 + i.
    virtual void rope(float* x, int n, int n_heads, int head_dim, int pos0, float theta) = 0;
    // Causal attention with KV cache (prefill n > 1, decode n == 1).
    // q[n, n_heads*hd]; k_cache/v_cache[pos0 + n, n_kv_heads*hd] (already contain the
    // new tokens). Query i (position pos0+i) attends keys 0..pos0+i. Head h uses
    // kv head h / (n_heads / n_kv_heads) (GQA). out[n, n_heads*hd].
    virtual void attention(float* out, const float* q, const float* k_cache, const float* v_cache,
                           int n, int pos0, int n_heads, int n_kv_heads, int head_dim) = 0;
    // In-place numerically stable softmax over each row of x[rows, cols].
    virtual void softmax(float* x, int rows, int cols) = 0;
    // out[i] = silu(gate[i]) * up[i],  silu(g) = g / (1 + exp(-g))
    virtual void silu_mul(float* out, const float* gate, const float* up, size_t n) = 0;
    // x[i] += y[i]   (residual connection)
    virtual void add_inplace(float* x, const float* y, size_t n) = 0;
    // *out_idx = argmax(x[0:n]) (first index on ties, like torch.argmax).
    virtual void argmax(int* out_idx, const float* x, int n) = 0;
};

std::unique_ptr<Backend> make_cpu_backend();
#ifdef ENGINE_WITH_CUDA
std::unique_ptr<Backend> make_cuda_backend(int device);
#endif
// Factory by name ("cpu" | "cuda"); throws if the backend is not compiled in.
std::unique_ptr<Backend> make_backend(const std::string& name, int device);

}  // namespace engine
