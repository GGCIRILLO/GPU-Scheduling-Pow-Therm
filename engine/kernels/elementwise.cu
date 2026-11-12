// elementwise.cu - Row softmax, SiLU-gated product (SwiGLU), residual add, argmax.
#include <cfloat>
#include <climits>

#include "cuda_utils.h"
#include "kernels.h"
#include "reduce.cuh"

namespace engine {
namespace cuda {

// Row softmax: one block per row, block_softmax does max/exp/sum/normalise.
__global__ void softmax_kernel(float* x, int cols) { block_softmax(x + (size_t)blockIdx.x * cols, cols); }

void softmax(float* x, int rows, int cols, cudaStream_t s) {
    softmax_kernel<<<rows, 256, 0, s>>>(x, cols);
    CUDA_CHECK_LAST();
}

// Grid-stride loops: a fixed-size grid covers any n; thread i handles i, i+stride, ...
__global__ void silu_mul_kernel(float* out, const float* gate, const float* up, size_t n) {
    for (size_t i = (size_t)blockIdx.x * blockDim.x + threadIdx.x; i < n; i += (size_t)gridDim.x * blockDim.x) {
        const float g = gate[i];
        out[i] = g / (1.0f + expf(-g)) * up[i];
    }
}

__global__ void add_kernel(float* x, const float* y, size_t n) {
    for (size_t i = (size_t)blockIdx.x * blockDim.x + threadIdx.x; i < n; i += (size_t)gridDim.x * blockDim.x)
        x[i] += y[i];
}

static unsigned elementwise_blocks(size_t n) {
    const size_t b = (n + 255) / 256;
    return (unsigned)(b < 4096 ? (b > 0 ? b : 1) : 4096);
}

void silu_mul(float* out, const float* gate, const float* up, size_t n, cudaStream_t s) {
    silu_mul_kernel<<<elementwise_blocks(n), 256, 0, s>>>(out, gate, up, n);
    CUDA_CHECK_LAST();
}

void add_inplace(float* x, const float* y, size_t n, cudaStream_t s) {
    add_kernel<<<elementwise_blocks(n), 256, 0, s>>>(x, y, n);
    CUDA_CHECK_LAST();
}

// Greedy sampling. Single block of 1024 threads: each thread scans a strided subset
// keeping (best value, best index); then (value, index) pairs are reduced inside each
// warp with shuffles, warp winners go to shared memory, warp 0 reduces them.
// Tie-break: smaller index wins (same as torch.argmax returning the first max).
__device__ __forceinline__ void argmax_combine(float& v, int& i, float ov, int oi) {
    if (ov > v || (ov == v && oi < i)) {
        v = ov;
        i = oi;
    }
}

__global__ void argmax_kernel(int* out_idx, const float* x, int n) {
    __shared__ float sv[32];
    __shared__ int si[32];
    float best_v = -FLT_MAX;
    int best_i = INT_MAX;
    for (int k = threadIdx.x; k < n; k += blockDim.x) argmax_combine(best_v, best_i, x[k], k);
    for (int off = 16; off > 0; off >>= 1) {
        const float ov = __shfl_down_sync(kFullMask, best_v, off);
        const int oi = __shfl_down_sync(kFullMask, best_i, off);
        argmax_combine(best_v, best_i, ov, oi);
    }
    const int lane = threadIdx.x & 31, warp = threadIdx.x >> 5;
    if (lane == 0) {
        sv[warp] = best_v;
        si[warp] = best_i;
    }
    __syncthreads();  // warp winners visible to warp 0
    if (warp == 0) {
        const int n_warps = blockDim.x >> 5;
        best_v = lane < n_warps ? sv[lane] : -FLT_MAX;
        best_i = lane < n_warps ? si[lane] : INT_MAX;
        for (int off = 16; off > 0; off >>= 1) {
            const float ov = __shfl_down_sync(kFullMask, best_v, off);
            const int oi = __shfl_down_sync(kFullMask, best_i, off);
            argmax_combine(best_v, best_i, ov, oi);
        }
        if (lane == 0) *out_idx = best_i;
    }
}

void argmax(int* out_idx, const float* x, int n, cudaStream_t s) {
    argmax_kernel<<<1, 1024, 0, s>>>(out_idx, x, n);
    CUDA_CHECK_LAST();
}

}  // namespace cuda
}  // namespace engine
