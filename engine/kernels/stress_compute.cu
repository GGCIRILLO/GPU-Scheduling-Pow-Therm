/*
 * stress_compute.cu  — Compute-bound stress kernel (T1.5)
 *
 * Runs a dense FMA (fused multiply-add) loop on the GPU to drive compute
 * utilisation to 100 % and reach steady-state temperature/power.
 *
 * Usage (via the companion stress_runner binary):
 *   ./stress_runner compute --duration-s 60 --blocks 0 --threads 256
 *
 * Design
 * ------
 * Each thread executes a tight FMA chain over `iters` rounds on a small
 * register-resident array.  The result is conditionally stored to prevent
 * the compiler from optimising the loop away.
 *
 * Thread/block mapping:
 *   grid  = (num_blocks,  1, 1)   — configurable; 0 → auto (SMs × 2)
 *   block = (block_size,  1, 1)   — typically 256
 *   Each thread is fully independent; no __syncthreads() needed.
 */

#include <cuda_runtime.h>
#include <cstdio>
#include <cstdlib>

/*
 * fma_stress_kernel
 *
 * Performs `iters` rounds of FMA on 8 register floats per thread.
 * The dependency chain (a *= b; a += c;) prevents instruction-level
 * parallelism from masking the compute load.
 *
 * Parameters:
 *   sink  — device pointer; one element written per block to prevent DCE.
 *   iters — number of FMA rounds per thread.
 *   scale — small constant to keep values bounded (prevents NaN after many rounds).
 */
__global__ void fma_stress_kernel(float* __restrict__ sink,
                                   long long iters,
                                   float scale)
{
    /* Register-resident accumulator array — stays in RF, not shared/global */
    float a0 = 1.0f + (float)threadIdx.x * 0.001f;
    float a1 = a0 + 1.0f, a2 = a0 + 2.0f, a3 = a0 + 3.0f;
    float a4 = a0 + 4.0f, a5 = a0 + 5.0f, a6 = a0 + 6.0f, a7 = a0 + 7.0f;
    const float b = 1.0000001f;   /* slightly > 1 to exercise the multiplier */
    const float c = scale;

    for (long long i = 0; i < iters; ++i) {
        a0 = a0 * b + c;  a1 = a1 * b + c;
        a2 = a2 * b + c;  a3 = a3 * b + c;
        a4 = a4 * b + c;  a5 = a5 * b + c;
        a6 = a6 * b + c;  a7 = a7 * b + c;
    }

    /* Write one value per block to prevent DCE; cheap, one write total */
    if (threadIdx.x == 0)
        sink[blockIdx.x] = a0 + a1 + a2 + a3 + a4 + a5 + a6 + a7;
}

/*
 * launch_compute_stress
 *
 * Host helper: launch the compute stress kernel, block until it finishes,
 * and return the elapsed wall time in milliseconds.
 *
 * Parameters:
 *   num_blocks  — grid size (0 = auto: 2 × SM count)
 *   block_size  — block size (must divide evenly into warp size multiple; default 256)
 *   iters       — FMA iterations per thread
 */
float launch_compute_stress(int num_blocks, int block_size, long long iters)
{
    if (num_blocks <= 0) {
        int device; cudaGetDevice(&device);
        cudaDeviceProp prop;
        cudaGetDeviceProperties(&prop, device);
        num_blocks = prop.multiProcessorCount * 2;
    }

    float* d_sink = nullptr;
    cudaMalloc(&d_sink, num_blocks * sizeof(float));

    cudaEvent_t t_start, t_end;
    cudaEventCreate(&t_start);
    cudaEventCreate(&t_end);

    cudaEventRecord(t_start);
    fma_stress_kernel<<<num_blocks, block_size>>>(d_sink, iters, 1e-9f);
    cudaEventRecord(t_end);
    cudaEventSynchronize(t_end);

    float ms = 0.0f;
    cudaEventElapsedTime(&ms, t_start, t_end);

    cudaEventDestroy(t_start);
    cudaEventDestroy(t_end);
    cudaFree(d_sink);

    return ms;
}

