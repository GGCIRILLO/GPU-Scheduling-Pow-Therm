// embedding.cu - Token embedding lookup.
// Mapping: grid = n blocks (one per token), block = 256 threads striding over dim.
// Consecutive threads read consecutive floats of the same table row -> coalesced.
#include "cuda_utils.h"
#include "kernels.h"

namespace engine {
namespace cuda {

__global__ void embedding_kernel(float* __restrict__ out, const float* __restrict__ table,
                                 const int* __restrict__ ids, int dim) {
    const int row = blockIdx.x;
    const float* src = table + (size_t)ids[row] * dim;
    float* dst = out + (size_t)row * dim;
    for (int j = threadIdx.x; j < dim; j += blockDim.x) dst[j] = src[j];
}

void embedding(float* out, const float* table, const int* ids, int n, int dim, cudaStream_t s) {
    embedding_kernel<<<n, 256, 0, s>>>(out, table, ids, dim);
    CUDA_CHECK_LAST();
}

}  // namespace cuda
}  // namespace engine
