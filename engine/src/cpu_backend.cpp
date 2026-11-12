// cpu_backend.cpp - Reference CPU implementation of every operator (T2.4).
//
// Plain loops, FP32 storage. Reductions accumulate in double where cheap so the
// CPU path is a stable reference for the CUDA kernels. Optional OpenMP only
// parallelises independent rows; it does not change results.
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <vector>

#include "backend.h"

namespace engine {
namespace {

class CpuBackend final : public Backend {
public:
    const char* name() const override { return "cpu"; }

    void* alloc_bytes(size_t bytes) override {
        void* p = std::calloc(bytes > 0 ? bytes : 1, 1);
        if (!p) throw std::runtime_error("cpu backend: out of memory");
        return p;
    }
    void free_bytes(void* p) override { std::free(p); }
    void copy_to_device(void* dst, const void* src, size_t bytes) override {
        std::memcpy(dst, src, bytes);
    }
    void copy_to_host(void* dst, const void* src, size_t bytes) override {
        std::memcpy(dst, src, bytes);
    }
    void synchronize() override {}
    size_t free_memory() const override { return std::numeric_limits<size_t>::max(); }

    void embedding(float* out, const float* table, const int* ids, int n, int dim) override {
        for (int i = 0; i < n; ++i)
            std::memcpy(out + (size_t)i * dim, table + (size_t)ids[i] * dim, dim * sizeof(float));
    }

    void rmsnorm(float* out, const float* x, const float* w, int n, int dim, float eps) override {
        for (int i = 0; i < n; ++i) {
            const float* xi = x + (size_t)i * dim;
            double ss = 0.0;
            for (int j = 0; j < dim; ++j) ss += (double)xi[j] * xi[j];
            float inv = 1.0f / std::sqrt((float)(ss / dim) + eps);
            for (int j = 0; j < dim; ++j) out[(size_t)i * dim + j] = xi[j] * inv * w[j];
        }
    }

    void matmul(float* out, const float* x, const float* w, int M, int N, int K) override {
#pragma omp parallel for collapse(2) schedule(static)
        for (int m = 0; m < M; ++m)
            for (int nn = 0; nn < N; ++nn) out[(size_t)m * N + nn] = dot(x + (size_t)m * K, w + (size_t)nn * K, K);
    }
    void matmul_naive(float* out, const float* x, const float* w, int M, int N, int K) override {
        matmul(out, x, w, M, N, K);
    }
    void matvec(float* out, const float* x, const float* w, int N, int K) override {
        matmul(out, x, w, 1, N, K);
    }

    void rope(float* x, int n, int n_heads, int head_dim, int pos0, float theta) override {
        const int half = head_dim / 2;
        for (int i = 0; i < n; ++i)
            for (int h = 0; h < n_heads; ++h) {
                float* v = x + ((size_t)i * n_heads + h) * head_dim;
                for (int j = 0; j < half; ++j) {
                    float c, s;
                    rope_cos_sin(pos0 + i, j, head_dim, theta, &c, &s);
                    float x1 = v[j], x2 = v[j + half];
                    v[j] = x1 * c - x2 * s;
                    v[j + half] = x2 * c + x1 * s;
                }
            }
    }

    void attention(float* out, const float* q, const float* kc, const float* vc, int n, int pos0,
                   int n_heads, int n_kv_heads, int hd) override {
        const int group = n_heads / n_kv_heads;
        const int kv_dim = n_kv_heads * hd;
        const float scale = 1.0f / std::sqrt((float)hd);
        std::vector<float> scores(pos0 + n);
#pragma omp parallel for collapse(2) firstprivate(scores) schedule(static)
        for (int i = 0; i < n; ++i)
            for (int h = 0; h < n_heads; ++h) {
                const int ctx = pos0 + i + 1;  // causal: keys 0..pos0+i
                const int kvh = h / group;
                const float* qi = q + ((size_t)i * n_heads + h) * hd;
                for (int t = 0; t < ctx; ++t)
                    scores[t] = dot(qi, kc + (size_t)t * kv_dim + kvh * hd, hd) * scale;
                softmax_row(scores.data(), ctx);
                float* o = out + ((size_t)i * n_heads + h) * hd;
                for (int d = 0; d < hd; ++d) {
                    double acc = 0.0;
                    for (int t = 0; t < ctx; ++t) acc += (double)scores[t] * vc[(size_t)t * kv_dim + kvh * hd + d];
                    o[d] = (float)acc;
                }
            }
    }

    void softmax(float* x, int rows, int cols) override {
        for (int r = 0; r < rows; ++r) softmax_row(x + (size_t)r * cols, cols);
    }

    void silu_mul(float* out, const float* g, const float* u, size_t n) override {
        for (size_t i = 0; i < n; ++i) out[i] = g[i] / (1.0f + std::exp(-g[i])) * u[i];
    }
    void add_inplace(float* x, const float* y, size_t n) override {
        for (size_t i = 0; i < n; ++i) x[i] += y[i];
    }
    void argmax(int* out_idx, const float* x, int n) override {
        int best = 0;
        for (int i = 1; i < n; ++i)
            if (x[i] > x[best]) best = i;  // strict '>' keeps the first max
        *out_idx = best;
    }

private:
    static float dot(const float* a, const float* b, int k) {
        double acc = 0.0;
        for (int i = 0; i < k; ++i) acc += (double)a[i] * b[i];
        return (float)acc;
    }
    static void softmax_row(float* x, int n) {
        float mx = -std::numeric_limits<float>::infinity();
        for (int i = 0; i < n; ++i) mx = std::fmax(mx, x[i]);
        double sum = 0.0;
        for (int i = 0; i < n; ++i) {
            x[i] = std::exp(x[i] - mx);
            sum += x[i];
        }
        const float inv = (float)(1.0 / sum);
        for (int i = 0; i < n; ++i) x[i] *= inv;
    }
    // Same float32 formula as HF LlamaRotaryEmbedding:
    // inv_freq = 1 / theta^(2j/hd); angle = pos * inv_freq (both float32).
    static void rope_cos_sin(int pos, int j, int hd, float theta, float* c, float* s) {
        float inv_freq = 1.0f / std::pow(theta, (float)(2 * j) / (float)hd);
        float angle = (float)pos * inv_freq;
        *c = std::cos(angle);
        *s = std::sin(angle);
    }
};

}  // namespace

std::unique_ptr<Backend> make_cpu_backend() { return std::make_unique<CpuBackend>(); }

std::unique_ptr<Backend> make_backend(const std::string& name, int device) {
    if (name == "cpu") return make_cpu_backend();
#ifdef ENGINE_WITH_CUDA
    if (name == "cuda") return make_cuda_backend(device);
#else
    (void)device;
    if (name == "cuda") throw std::runtime_error("this binary was built without CUDA (ENABLE_CUDA=OFF)");
#endif
    throw std::runtime_error("unknown backend: " + name);
}

}  // namespace engine
