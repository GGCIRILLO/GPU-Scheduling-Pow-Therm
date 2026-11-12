// matvec.cu - out[N] = W[N, K] @ x[K]  (decode path, memory-bound).
// Mapping: one WARP per output row. Block = 256 threads = 8 warps -> 8 rows/block,
// grid = ceil(N / 8). Lane l reads W[row][l], W[row][l+32], ... : the 32 lanes read
// 32 consecutive floats (one 128-byte transaction) -> fully coalesced streaming of W.
// The 32 partial sums are combined with warp shuffles (no shared memory, no
// __syncthreads: a warp executes in lockstep and __shfl_down_sync synchronises it).
#include "cuda_utils.h"
#include "kernels.h"
#include "reduce.cuh"

namespace engine {
namespace cuda {

constexpr int kMatvecThreads = 256;
constexpr int kWarpsPerBlock = kMatvecThreads / 32;

__global__ void matvec_kernel(float* __restrict__ out, const float* __restrict__ x,
                              const float* __restrict__ w, int N, int K) {
    const int warp = threadIdx.x >> 5;
    const int lane = threadIdx.x & 31;
    const int row = blockIdx.x * kWarpsPerBlock + warp;
    if (row >= N) return;  // whole warp exits together: shuffles stay well-defined
    const float* wr = w + (size_t)row * K;
    float acc = 0.0f;
    for (int k = lane; k < K; k += 32) acc += wr[k] * x[k];
    acc = warp_reduce_sum(acc);
    if (lane == 0) out[row] = acc;
}

void matvec(float* out, const float* x, const float* w, int N, int K, cudaStream_t s) {
    matvec_kernel<<<ceil_div(N, kWarpsPerBlock), kMatvecThreads, 0, s>>>(out, x, w, N, K);
    CUDA_CHECK_LAST();
}

}  // namespace cuda
}  // namespace engine
