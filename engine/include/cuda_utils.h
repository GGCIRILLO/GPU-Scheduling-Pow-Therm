// cuda_utils.h - CUDA helpers (T2.3): error checking, RAII device buffer, event timer.
#pragma once

#include <cuda_runtime.h>

#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <stdexcept>
#include <string>

// Check the return code of every CUDA API call. Throws so the caller can clean up
// (and so tests see a readable error instead of a silent wrong result).
#define CUDA_CHECK(expr)                                                                   \
    do {                                                                                   \
        cudaError_t _err = (expr);                                                         \
        if (_err != cudaSuccess) {                                                         \
            throw std::runtime_error(std::string("CUDA error at ") + __FILE__ + ":" +     \
                                     std::to_string(__LINE__) + ": " +                     \
                                     cudaGetErrorString(_err) + " (" #expr ")");           \
        }                                                                                  \
    } while (0)

// Call right after a kernel launch: catches invalid launch configurations.
// With ENGINE_DEBUG_SYNC defined it also synchronises, so asynchronous faults
// (out-of-bounds accesses...) are reported at the kernel that caused them.
#ifdef ENGINE_DEBUG_SYNC
#define CUDA_CHECK_LAST()                          \
    do {                                           \
        CUDA_CHECK(cudaGetLastError());            \
        CUDA_CHECK(cudaDeviceSynchronize());       \
    } while (0)
#else
#define CUDA_CHECK_LAST() CUDA_CHECK(cudaGetLastError())
#endif

namespace engine {

// Owning, move-only device allocation of `count` elements of T.
template <typename T>
class DeviceBuffer {
public:
    DeviceBuffer() = default;
    explicit DeviceBuffer(size_t count) : count_(count) {
        if (count_ > 0) {
            CUDA_CHECK(cudaMalloc(&ptr_, count_ * sizeof(T)));
            CUDA_CHECK(cudaMemset(ptr_, 0, count_ * sizeof(T)));
        }
    }
    ~DeviceBuffer() {
        if (ptr_) cudaFree(ptr_);  // no throw in destructor
    }
    DeviceBuffer(const DeviceBuffer&) = delete;
    DeviceBuffer& operator=(const DeviceBuffer&) = delete;
    DeviceBuffer(DeviceBuffer&& o) noexcept : ptr_(o.ptr_), count_(o.count_) {
        o.ptr_ = nullptr;
        o.count_ = 0;
    }
    DeviceBuffer& operator=(DeviceBuffer&& o) noexcept {
        if (this != &o) {
            if (ptr_) cudaFree(ptr_);
            ptr_ = o.ptr_;
            count_ = o.count_;
            o.ptr_ = nullptr;
            o.count_ = 0;
        }
        return *this;
    }
    void upload(const T* host, size_t count) {
        CUDA_CHECK(cudaMemcpy(ptr_, host, count * sizeof(T), cudaMemcpyHostToDevice));
    }
    void download(T* host, size_t count) const {
        CUDA_CHECK(cudaMemcpy(host, ptr_, count * sizeof(T), cudaMemcpyDeviceToHost));
    }
    T* get() { return ptr_; }
    const T* get() const { return ptr_; }
    size_t size() const { return count_; }

private:
    T* ptr_ = nullptr;
    size_t count_ = 0;
};

// Measures GPU time between start() and stop() on a stream using cudaEvents.
class CudaTimer {
public:
    explicit CudaTimer(cudaStream_t stream = 0) : stream_(stream) {
        CUDA_CHECK(cudaEventCreate(&start_));
        CUDA_CHECK(cudaEventCreate(&stop_));
    }
    ~CudaTimer() {
        cudaEventDestroy(start_);
        cudaEventDestroy(stop_);
    }
    CudaTimer(const CudaTimer&) = delete;
    CudaTimer& operator=(const CudaTimer&) = delete;
    void start() { CUDA_CHECK(cudaEventRecord(start_, stream_)); }
    // Blocks until the stop event completes; returns elapsed milliseconds.
    float stop() {
        CUDA_CHECK(cudaEventRecord(stop_, stream_));
        CUDA_CHECK(cudaEventSynchronize(stop_));
        float ms = 0.f;
        CUDA_CHECK(cudaEventElapsedTime(&ms, start_, stop_));
        return ms;
    }

private:
    cudaStream_t stream_;
    cudaEvent_t start_{}, stop_{};
};

inline int ceil_div(int a, int b) { return (a + b - 1) / b; }

}  // namespace engine
