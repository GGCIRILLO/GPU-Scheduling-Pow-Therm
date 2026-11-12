// reduce.cuh - Warp and block reductions used by several kernels.
//
// Warp level: __shfl_down_sync lets lane i read a register of lane i+offset without
// shared memory. After log2(32) = 5 halving steps lane 0 holds the warp result.
// Block level: each warp reduces its values, lane 0 of every warp stores its partial
// in shared memory, then warp 0 reduces the partials. The result is broadcast to all
// threads through shared memory. Requirements: blockDim.x is a multiple of 32 and
// <= 1024, and EVERY thread of the block calls the function (it contains
// __syncthreads()).
#pragma once

#include <cuda_runtime.h>

namespace engine {
namespace cuda {

constexpr unsigned kFullMask = 0xffffffffu;

__device__ __forceinline__ float warp_reduce_sum(float v) {
    for (int offset = 16; offset > 0; offset >>= 1) v += __shfl_down_sync(kFullMask, v, offset);
    return v;  // valid in lane 0
}

__device__ __forceinline__ float warp_reduce_max(float v) {
    for (int offset = 16; offset > 0; offset >>= 1) v = fmaxf(v, __shfl_down_sync(kFullMask, v, offset));
    return v;  // valid in lane 0
}

// is_max = false -> sum, true -> max. Returns the block-wide result to every thread.
template <bool kIsMax>
__device__ float block_reduce(float v) {
    __shared__ float partial[32];  // one slot per warp (max 1024 threads / 32)
    __shared__ float result;
    const int lane = threadIdx.x & 31;
    const int warp = threadIdx.x >> 5;
    const int n_warps = (blockDim.x + 31) >> 5;

    v = kIsMax ? warp_reduce_max(v) : warp_reduce_sum(v);
    if (lane == 0) partial[warp] = v;
    __syncthreads();  // all partials written before warp 0 reads them

    if (warp == 0) {
        const float identity = kIsMax ? -INFINITY : 0.0f;
        float p = (lane < n_warps) ? partial[lane] : identity;
        p = kIsMax ? warp_reduce_max(p) : warp_reduce_sum(p);
        if (lane == 0) result = p;
    }
    __syncthreads();  // result visible to all threads
    const float r = result;
    __syncthreads();  // protect partial/result from being overwritten by a following call
    return r;
}

__device__ __forceinline__ float block_reduce_sum(float v) { return block_reduce<false>(v); }
__device__ __forceinline__ float block_reduce_max(float v) { return block_reduce<true>(v); }

// In-place softmax of x[0:n] (shared or global memory) by the whole block.
__device__ inline void block_softmax(float* x, int n) {
    float mx = -INFINITY;
    for (int i = threadIdx.x; i < n; i += blockDim.x) mx = fmaxf(mx, x[i]);
    mx = block_reduce_max(mx);
    float sum = 0.0f;
    for (int i = threadIdx.x; i < n; i += blockDim.x) {
        const float e = expf(x[i] - mx);  // subtract max: avoids overflow
        x[i] = e;
        sum += e;
    }
    sum = block_reduce_sum(sum);  // contains __syncthreads(): all x[i] written
    const float inv = 1.0f / sum;
    for (int i = threadIdx.x; i < n; i += blockDim.x) x[i] *= inv;
    __syncthreads();  // normalised values visible before the caller reads them
}

}  // namespace cuda
}  // namespace engine
