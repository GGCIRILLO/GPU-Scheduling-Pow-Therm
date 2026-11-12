// rope.cu - Rotary position embedding, in place, HF Llama "rotate_half" convention:
//   for head h of token i (position p = pos0 + i), j in [0, hd/2):
//     inv_freq = 1 / theta^(2j/hd), angle = p * inv_freq
//     (x[j], x[j+hd/2]) <- (x[j] c - x[j+hd/2] s,  x[j+hd/2] c + x[j] s)
// Mapping: one thread per rotated PAIR; flat index -> (token, head, j). Each thread
// reads and writes only its own two elements, so no synchronisation is needed.
// Uses precise powf/cosf/sinf (no fast-math) to match the float32 PyTorch formula.
#include "cuda_utils.h"
#include "kernels.h"

namespace engine {
namespace cuda {

__global__ void rope_kernel(float* __restrict__ x, int n, int n_heads, int head_dim, int pos0,
                            float theta) {
    const int half = head_dim / 2;
    const long long total = (long long)n * n_heads * half;
    const long long idx = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (idx >= total) return;
    const int j = (int)(idx % half);
    const long long th = idx / half;          // token * n_heads + head
    const int token = (int)(th / n_heads);
    float* v = x + th * head_dim;
    const float inv_freq = 1.0f / powf(theta, (float)(2 * j) / (float)head_dim);
    const float angle = (float)(pos0 + token) * inv_freq;
    const float c = cosf(angle), s = sinf(angle);
    const float x1 = v[j], x2 = v[j + half];
    v[j] = x1 * c - x2 * s;
    v[j + half] = x2 * c + x1 * s;
}

void rope(float* x, int n, int n_heads, int head_dim, int pos0, float theta, cudaStream_t s) {
    const long long total = (long long)n * n_heads * (head_dim / 2);
    const int threads = 256;
    rope_kernel<<<(unsigned)((total + threads - 1) / threads), threads, 0, s>>>(x, n, n_heads, head_dim,
                                                                               pos0, theta);
    CUDA_CHECK_LAST();
}

}  // namespace cuda
}  // namespace engine
