// kernels.h - Host launchers for the CUDA kernels in engine/kernels/ (T2.4).
//
// All pointers are DEVICE pointers. Each launcher enqueues one kernel on `stream`
// and checks the launch with CUDA_CHECK_LAST(). Shapes follow backend.h.
#pragma once

#include <cuda_runtime.h>

#include <cstddef>

namespace engine {
namespace cuda {

void embedding(float* out, const float* table, const int* ids, int n, int dim, cudaStream_t s);
void rmsnorm(float* out, const float* x, const float* w, int n, int dim, float eps, cudaStream_t s);
void matmul_tiled(float* out, const float* x, const float* w, int M, int N, int K, cudaStream_t s);
void matmul_naive(float* out, const float* x, const float* w, int M, int N, int K, cudaStream_t s);
void matvec(float* out, const float* x, const float* w, int N, int K, cudaStream_t s);
void rope(float* x, int n, int n_heads, int head_dim, int pos0, float theta, cudaStream_t s);
void attention(float* out, const float* q, const float* k_cache, const float* v_cache, int n,
               int pos0, int n_heads, int n_kv_heads, int head_dim, cudaStream_t s);
void softmax(float* x, int rows, int cols, cudaStream_t s);
void silu_mul(float* out, const float* gate, const float* up, size_t n, cudaStream_t s);
void add_inplace(float* x, const float* y, size_t n, cudaStream_t s);
void argmax(int* out_idx, const float* x, int n, cudaStream_t s);

}  // namespace cuda
}  // namespace engine
