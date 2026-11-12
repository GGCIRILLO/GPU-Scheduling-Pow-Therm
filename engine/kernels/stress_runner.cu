/*
 * stress_runner.cu  — CLI driver for stress kernels (T1.5)
 *
 * Usage:
 *   ./stress_runner compute --duration-s <N> [--blocks <B>] [--threads <T>] [--iters-per-launch <I>]
 *   ./stress_runner memory  --duration-s <N> [--size-mb <M>] [--threads <T>] [--rounds <R>]
 *
 * The runner loops kernel launches until the requested wall-clock duration
 * has elapsed.  This avoids a single launch with a huge iteration count that
 * would block the CUDA watchdog on consumer GPUs.
 *
 * Exit codes: 0 on success, 1 on argument/CUDA error.
 */

#include <cuda_runtime.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>

/* Forward declarations from the stress kernel files */
float launch_compute_stress(int num_blocks, int block_size, long long iters);
float launch_memory_stress(size_t size_bytes, int block_size, int rounds);

/* ---------------------------------------------------------------------------
 * CUDA error-check macro (also used by other engine files)
 * --------------------------------------------------------------------------- */
#define CUDA_CHECK(expr)                                                       \
    do {                                                                       \
        cudaError_t _err = (expr);                                             \
        if (_err != cudaSuccess) {                                             \
            fprintf(stderr, "CUDA error at %s:%d: %s\n",                      \
                    __FILE__, __LINE__, cudaGetErrorString(_err));             \
            exit(1);                                                           \
        }                                                                      \
    } while (0)

static void print_usage(const char* prog) {
    fprintf(stderr,
        "Usage:\n"
        "  %s compute --duration-s <N> [--blocks <B>] [--threads <T>] "
                                       "[--iters-per-launch <I>]\n"
        "  %s memory  --duration-s <N> [--size-mb <M>] [--threads <T>] "
                                       "[--rounds <R>]\n", prog, prog);
}

static int parse_int(const char* s, int def) {
    return s ? atoi(s) : def;
}
static long long parse_ll(const char* s, long long def) {
    return s ? atoll(s) : def;
}
static double parse_double(const char* s, double def) {
    return s ? atof(s) : def;
}

/* Simple arg scanner: returns the value after --key, or nullptr */
static const char* get_arg(int argc, char** argv, const char* key) {
    for (int i = 1; i < argc - 1; ++i)
        if (strcmp(argv[i], key) == 0) return argv[i + 1];
    return nullptr;
}

int main(int argc, char** argv) {
    if (argc < 2) { print_usage(argv[0]); return 1; }

    const char* mode = argv[1];
    double duration_s = parse_double(get_arg(argc, argv, "--duration-s"), 30.0);

    /* Print device info */
    int device = 0;
    CUDA_CHECK(cudaGetDevice(&device));
    cudaDeviceProp prop;
    CUDA_CHECK(cudaGetDeviceProperties(&prop, device));
    printf("Device %d: %s (SM %d.%d, %d SMs, %.0f MB)\n",
           device, prop.name,
           prop.major, prop.minor,
           prop.multiProcessorCount,
           prop.totalGlobalMem / (1024.0 * 1024.0));
    printf("Mode: %s  Duration: %.1f s\n\n", mode, duration_s);

    using clock_t_ = std::chrono::steady_clock;
    auto t_start = clock_t_::now();
    double elapsed = 0.0;
    long long launches = 0;
    float total_kernel_ms = 0.0f;

    if (strcmp(mode, "compute") == 0) {
        int blocks      = parse_int(get_arg(argc, argv, "--blocks"),  0);
        int threads     = parse_int(get_arg(argc, argv, "--threads"), 256);
        long long iters = parse_ll( get_arg(argc, argv, "--iters-per-launch"), 1000000LL);

        while (elapsed < duration_s) {
            float ms = launch_compute_stress(blocks, threads, iters);
            total_kernel_ms += ms;
            ++launches;
            elapsed = std::chrono::duration<double>(clock_t_::now() - t_start).count();
            printf("\r  launches=%-6lld  kernel_time=%.1f s  wall=%.1f s",
                   launches, total_kernel_ms / 1000.0, elapsed);
            fflush(stdout);
        }

    } else if (strcmp(mode, "memory") == 0) {
        int    threads  = parse_int(get_arg(argc, argv, "--threads"),  256);
        int    size_mb  = parse_int(get_arg(argc, argv, "--size-mb"),  256);
        int    rounds   = parse_int(get_arg(argc, argv, "--rounds"),   64);
        size_t size_bytes = (size_t)size_mb * 1024 * 1024;

        while (elapsed < duration_s) {
            float ms = launch_memory_stress(size_bytes, threads, rounds);
            total_kernel_ms += ms;
            ++launches;
            elapsed = std::chrono::duration<double>(clock_t_::now() - t_start).count();
            printf("\r  launches=%-6lld  kernel_time=%.1f s  wall=%.1f s",
                   launches, total_kernel_ms / 1000.0, elapsed);
            fflush(stdout);
        }

    } else {
        fprintf(stderr, "Unknown mode: %s\n", mode);
        print_usage(argv[0]);
        return 1;
    }

    printf("\nDone. Total kernel time: %.2f s over %lld launches.\n",
           total_kernel_ms / 1000.0, launches);
    return 0;
}

