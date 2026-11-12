// rmsnorm.cu - RMSNorm: y = x / sqrt(mean(x^2) + eps) * w.
// Mapping: one block per row (token), 256 threads. Each thread accumulates a strided
// partial sum of squares; block_reduce_sum (warp shuffles + shared memory) gives the
// row total to every thread; then each thread writes its strided outputs.
#include "cuda_utils.h"
#include "kernels.h"
#include "reduce.cuh"

namespace engine {
namespace cuda {

__global__ void rmsnorm_kernel(float* __restrict__ out, const float* __restrict__ x,
                               const float* __restrict__ w, int dim, float eps) {
    const float* xr = x + (size_t)blockIdx.x * dim;
    float* yr = out + (size_t)blockIdx.x * dim;
    float ss = 0.0f;
    for (int j = threadIdx.x; j < dim; j += blockDim.x) ss += xr[j] * xr[j];
    ss = block_reduce_sum(ss);
    const float inv = rsqrtf(ss / dim + eps);
    for (int j = threadIdx.x; j < dim; j += blockDim.x) yr[j] = xr[j] * inv * w[j];
}

void rmsnorm(float* out, const float* x, const float* w, int n, int dim, float eps, cudaStream_t s) {
    rmsnorm_kernel<<<n, 256, 0, s>>>(out, x, w, dim, eps);
    CUDA_CHECK_LAST();
}

}  // namespace cuda
}  // namespace engine
