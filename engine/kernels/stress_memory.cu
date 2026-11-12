/*
 * stress_memory.cu  — Memory-bandwidth stress kernel (T1.5)
 *
 * Saturates global-memory bandwidth with a streaming copy pattern to drive
 * the GPU into a memory-bound steady state.  Useful for calibrating the
 * power and temperature profile of a decode-phase-like workload.
 *
 * Usage (via the companion stress_runner binary):
 *   ./stress_runner memory --duration-s 60 --size-mb 512 --blocks 0 --threads 256
 *
 * Design
 * ------
 * The kernel copies a large source buffer to a destination buffer.  Each
 * thread reads and writes consecutive 128-bit words (float4), giving coalesced
 * memory accesses.
 *
 * Thread/block mapping:
 *   grid  = (ceil(n_elements / block_size), 1, 1)
 *   block = (block_size, 1, 1)   — typically 256
 *   Each thread processes one float4 element; no __syncthreads() needed.
 *
 * The copy is repeated `rounds` times so the kernel runs long enough to
 * reach thermal steady state without allocating an impractically large buffer.
 */

#include <cuda_runtime.h>
#include <cstdio>
#include <cstdlib>
#include <cstdint>

/*
 * streaming_copy_kernel
 *
 * Copies `n` float4 elements from `src` to `dst`, repeated `rounds` times.
 * Using float4 gives 128-bit wide loads/stores, which saturates the L2→DRAM
 * bandwidth on Ampere/Ada/Hopper class devices.
 */
__global__ void streaming_copy_kernel(const float4* __restrict__ src,
                                       float4* __restrict__       dst,
                                       long long                  n,
                                       int                        rounds)
{
    long long idx = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (idx >= n) return;

    float4 val = src[idx];   /* load once into registers */
    for (int r = 0; r < rounds; ++r) {
        dst[idx] = val;      /* store back every round */
        /* read the value back to prevent the compiler from folding the loop */
        val = dst[idx];
    }
}

/*
 * launch_memory_stress
 *
 * Allocates two device buffers of `size_bytes` bytes, runs the streaming copy
 * kernel, blocks until completion, and returns elapsed time in milliseconds.
 *
 * Parameters:
 *   size_bytes  — total buffer size in bytes (should be a multiple of 16 for float4)
 *   block_size  — CUDA block size (default 256)
 *   rounds      — number of copy repetitions per kernel launch (controls duration)
 */
float launch_memory_stress(size_t size_bytes, int block_size, int rounds)
{
    if (size_bytes % sizeof(float4) != 0)
        size_bytes += sizeof(float4) - (size_bytes % sizeof(float4));

    long long n = (long long)(size_bytes / sizeof(float4));
    int num_blocks = (int)((n + block_size - 1) / block_size);

    float4* d_src = nullptr;
    float4* d_dst = nullptr;
    cudaMalloc(&d_src, size_bytes);
    cudaMalloc(&d_dst, size_bytes);

    /* Initialise source to non-zero values so the reads are real */
    cudaMemset(d_src, 1, size_bytes);
    cudaMemset(d_dst, 0, size_bytes);

    cudaEvent_t t_start, t_end;
    cudaEventCreate(&t_start);
    cudaEventCreate(&t_end);

    cudaEventRecord(t_start);
    streaming_copy_kernel<<<num_blocks, block_size>>>(d_src, d_dst, n, rounds);
    cudaEventRecord(t_end);
    cudaEventSynchronize(t_end);

    float ms = 0.0f;
    cudaEventElapsedTime(&ms, t_start, t_end);

    cudaEventDestroy(t_start);
    cudaEventDestroy(t_end);
    cudaFree(d_src);
    cudaFree(d_dst);

    return ms;
}

