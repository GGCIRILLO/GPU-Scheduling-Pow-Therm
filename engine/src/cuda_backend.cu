// cuda_backend.cu - Backend implementation that launches the CUDA kernels (T2.4/T2.5).
// All work is enqueued on one stream; synchronisation happens only on copies to host
// (cudaMemcpy is blocking) and on synchronize().
#include <memory>
#include <string>

#include "backend.h"
#include "cuda_utils.h"
#include "kernels.h"

namespace engine {
namespace {

class CudaBackend final : public Backend {
public:
    explicit CudaBackend(int device) {
        int count = 0;
        CUDA_CHECK(cudaGetDeviceCount(&count));
        if (device < 0 || device >= count)
            throw std::runtime_error("cuda backend: device " + std::to_string(device) + " not found (" +
                                     std::to_string(count) + " devices)");
        CUDA_CHECK(cudaSetDevice(device));
        CUDA_CHECK(cudaStreamCreate(&stream_));
    }
    ~CudaBackend() override { cudaStreamDestroy(stream_); }
    const char* name() const override { return "cuda"; }

    void* alloc_bytes(size_t bytes) override {
        void* p = nullptr;
        CUDA_CHECK(cudaMalloc(&p, bytes > 0 ? bytes : 1));
        CUDA_CHECK(cudaMemset(p, 0, bytes > 0 ? bytes : 1));
        return p;
    }
    void free_bytes(void* p) override { cudaFree(p); }
    void copy_to_device(void* dst, const void* src, size_t bytes) override {
        CUDA_CHECK(cudaMemcpyAsync(dst, src, bytes, cudaMemcpyHostToDevice, stream_));
        CUDA_CHECK(cudaStreamSynchronize(stream_));  // src may be a temporary host buffer
    }
    void copy_to_host(void* dst, const void* src, size_t bytes) override {
        CUDA_CHECK(cudaMemcpyAsync(dst, src, bytes, cudaMemcpyDeviceToHost, stream_));
        CUDA_CHECK(cudaStreamSynchronize(stream_));
    }
    void synchronize() override { CUDA_CHECK(cudaStreamSynchronize(stream_)); }
    size_t free_memory() const override {
        size_t free_b = 0, total_b = 0;
        CUDA_CHECK(cudaMemGetInfo(&free_b, &total_b));
        return free_b;
    }

    void embedding(float* o, const float* t, const int* ids, int n, int d) override {
        cuda::embedding(o, t, ids, n, d, stream_);
    }
    void rmsnorm(float* o, const float* x, const float* w, int n, int d, float eps) override {
        cuda::rmsnorm(o, x, w, n, d, eps, stream_);
    }
    void matmul(float* o, const float* x, const float* w, int M, int N, int K) override {
        cuda::matmul_tiled(o, x, w, M, N, K, stream_);
    }
    void matmul_naive(float* o, const float* x, const float* w, int M, int N, int K) override {
        cuda::matmul_naive(o, x, w, M, N, K, stream_);
    }
    void matvec(float* o, const float* x, const float* w, int N, int K) override {
        cuda::matvec(o, x, w, N, K, stream_);
    }
    void rope(float* x, int n, int nh, int hd, int pos0, float theta) override {
        cuda::rope(x, n, nh, hd, pos0, theta, stream_);
    }
    void attention(float* o, const float* q, const float* kc, const float* vc, int n, int pos0, int nh,
                   int nkv, int hd) override {
        cuda::attention(o, q, kc, vc, n, pos0, nh, nkv, hd, stream_);
    }
    void softmax(float* x, int rows, int cols) override { cuda::softmax(x, rows, cols, stream_); }
    void silu_mul(float* o, const float* g, const float* u, size_t n) override {
        cuda::silu_mul(o, g, u, n, stream_);
    }
    void add_inplace(float* x, const float* y, size_t n) override { cuda::add_inplace(x, y, n, stream_); }
    void argmax(int* out, const float* x, int n) override { cuda::argmax(out, x, n, stream_); }

private:
    cudaStream_t stream_{};
};

}  // namespace

std::unique_ptr<Backend> make_cuda_backend(int device) { return std::make_unique<CudaBackend>(device); }

}  // namespace engine
