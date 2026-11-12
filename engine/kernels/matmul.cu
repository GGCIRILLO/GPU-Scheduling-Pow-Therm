// matmul.cu - out[M, N] = x[M, K] @ W[N, K]^T  (Linear layer, prefill path).
//
// Tiled version (shared memory), TILE x TILE threads per block:
//   block (bx, by) computes the output tile rows [by*T, by*T+T) x cols [bx*T, bx*T+T)
//   thread (tx, ty) computes out[row = by*T + ty][col = bx*T + tx].
// The K dimension is walked in chunks of T. For each chunk, the block cooperatively
// loads a T x T tile of x (rows of the output) and a T x T tile of W (columns of
// the output) into shared memory, then every thread does T multiply-adds reading
// only shared memory. Each global element is therefore loaded once per tile instead
// of once per output element (T times fewer global reads).
//   __syncthreads() #1: tiles fully loaded before anyone reads them.
//   __syncthreads() #2: everyone finished reading before the next chunk overwrites.
// Ws is padded to T+1 columns: in the inner loop the threads of a warp (varying tx)
// read Ws[tx][k]; with stride T they would hit the same bank, +1 avoids conflicts.
#include "cuda_utils.h"
#include "kernels.h"

namespace engine {
namespace cuda {

constexpr int kTile = 16;

__global__ void matmul_tiled_kernel(float* __restrict__ out, const float* __restrict__ x,
                                    const float* __restrict__ w, int M, int N, int K) {
    __shared__ float xs[kTile][kTile];
    __shared__ float ws[kTile][kTile + 1];
    const int tx = threadIdx.x, ty = threadIdx.y;
    const int row = blockIdx.y * kTile + ty;      // output row (token)
    const int col = blockIdx.x * kTile + tx;      // output column (out feature)
    const int w_row = blockIdx.x * kTile + ty;    // W row loaded by this thread

    float acc = 0.0f;
    for (int k0 = 0; k0 < K; k0 += kTile) {
        // Coalesced loads: consecutive tx read consecutive k. Out-of-range -> 0.
        xs[ty][tx] = (row < M && k0 + tx < K) ? x[(size_t)row * K + k0 + tx] : 0.0f;
        ws[ty][tx] = (w_row < N && k0 + tx < K) ? w[(size_t)w_row * K + k0 + tx] : 0.0f;
        __syncthreads();
#pragma unroll
        for (int k = 0; k < kTile; ++k) acc += xs[ty][k] * ws[tx][k];
        __syncthreads();
    }
    if (row < M && col < N) out[(size_t)row * N + col] = acc;
}

// Reference kernel: one thread per output element, all reads from global memory.
__global__ void matmul_naive_kernel(float* __restrict__ out, const float* __restrict__ x,
                                    const float* __restrict__ w, int M, int N, int K) {
    const int col = blockIdx.x * blockDim.x + threadIdx.x;
    const int row = blockIdx.y * blockDim.y + threadIdx.y;
    if (row >= M || col >= N) return;
    float acc = 0.0f;
    for (int k = 0; k < K; ++k) acc += x[(size_t)row * K + k] * w[(size_t)col * K + k];
    out[(size_t)row * N + col] = acc;
}

void matmul_tiled(float* out, const float* x, const float* w, int M, int N, int K, cudaStream_t s) {
    dim3 block(kTile, kTile);
    dim3 grid(ceil_div(N, kTile), ceil_div(M, kTile));
    matmul_tiled_kernel<<<grid, block, 0, s>>>(out, x, w, M, N, K);
    CUDA_CHECK_LAST();
}

void matmul_naive(float* out, const float* x, const float* w, int M, int N, int K, cudaStream_t s) {
    dim3 block(16, 16);
    dim3 grid(ceil_div(N, 16), ceil_div(M, 16));
    matmul_naive_kernel<<<grid, block, 0, s>>>(out, x, w, M, N, K);
    CUDA_CHECK_LAST();
}

}  // namespace cuda
}  // namespace engine
