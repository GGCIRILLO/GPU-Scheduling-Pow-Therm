// ops_main.cpp - Runs ONE operator on raw float32/int32 files (T2.4 kernel tests).
//
//   llm_ops --backend cpu|cuda --op NAME --in a.bin,b.bin --out y.bin [dims...]
//
// Used by tests/test_kernels.py: Python writes random inputs, this binary runs the
// selected backend's operator, Python compares the output with a PyTorch reference.
// Ops and inputs (shapes as in backend.h):
//   embedding    --n --dim                 in: table[vocab,dim], ids(int32)[n]
//   rmsnorm      --n --dim --eps           in: x[n,dim], w[dim]
//   matmul / matmul_naive --M --N --K      in: x[M,K], W[N,K]
//   matvec       --N --K                   in: x[K], W[N,K]
//   rope         --n --heads --hd --pos0 --theta   in: x[n,heads*hd]
//   attention    --n --pos0 --heads --kv-heads --hd  in: q, k_cache, v_cache
//   softmax      --rows --cols             in: x
//   silu_mul     --len                     in: gate, up
//   add          --len                     in: x, y
//   argmax       --len                     in: x       (out: int32[1])
// --repeat R runs the op R times (for rough timing, printed on stderr).
#include <chrono>
#include <cstdio>
#include <fstream>
#include <functional>
#include <vector>

#include "backend.h"
#include "cli.h"

using namespace engine;

static std::vector<char> read_file(const std::string& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) throw std::runtime_error("cannot open " + path);
    std::vector<char> buf((size_t)f.tellg());
    f.seekg(0);
    f.read(buf.data(), buf.size());
    return buf;
}

int main(int argc, char** argv) {
    try {
        Args a(argc, argv);
        auto be = make_backend(a.str("backend", "cpu"), (int)a.integer("device", 0));
        const std::string op = a.required("op");
        const auto in_paths = split(a.str("in"), ',');

        // Upload every input to backend memory.
        std::vector<void*> in;
        for (const auto& p : in_paths) {
            auto buf = read_file(p);
            void* d = be->alloc_bytes(buf.size());
            be->copy_to_device(d, buf.data(), buf.size());
            in.push_back(d);
        }
        auto F = [&](size_t i) {
            if (i >= in.size()) throw std::runtime_error("op " + op + ": missing input #" + std::to_string(i));
            return static_cast<float*>(in[i]);
        };
        auto I = [&](const char* k) { return (int)a.integer(k, 0); };

        size_t out_bytes = 0;
        void* out = nullptr;
        std::function<void()> run;
        if (op == "embedding") {
            out_bytes = (size_t)I("n") * I("dim") * 4;
            out = be->alloc_bytes(out_bytes);
            run = [&] { be->embedding((float*)out, F(0), (const int*)in.at(1), I("n"), I("dim")); };
        } else if (op == "rmsnorm") {
            out_bytes = (size_t)I("n") * I("dim") * 4;
            out = be->alloc_bytes(out_bytes);
            run = [&] { be->rmsnorm((float*)out, F(0), F(1), I("n"), I("dim"), (float)a.real("eps", 1e-5)); };
        } else if (op == "matmul" || op == "matmul_naive") {
            out_bytes = (size_t)I("M") * I("N") * 4;
            out = be->alloc_bytes(out_bytes);
            const bool naive = op == "matmul_naive";
            run = [&, naive] {
                if (naive)
                    be->matmul_naive((float*)out, F(0), F(1), I("M"), I("N"), I("K"));
                else
                    be->matmul((float*)out, F(0), F(1), I("M"), I("N"), I("K"));
            };
        } else if (op == "matvec") {
            out_bytes = (size_t)I("N") * 4;
            out = be->alloc_bytes(out_bytes);
            run = [&] { be->matvec((float*)out, F(0), F(1), I("N"), I("K")); };
        } else if (op == "rope" || op == "softmax" || op == "add") {
            // In-place ops: operate on input 0 and download it.
            out = F(0);
            if (op == "rope") {
                out_bytes = (size_t)I("n") * I("heads") * I("hd") * 4;
                run = [&] { be->rope(F(0), I("n"), I("heads"), I("hd"), I("pos0"), (float)a.real("theta", 1e4)); };
            } else if (op == "softmax") {
                out_bytes = (size_t)I("rows") * I("cols") * 4;
                run = [&] { be->softmax(F(0), I("rows"), I("cols")); };
            } else {
                out_bytes = (size_t)I("len") * 4;
                run = [&] { be->add_inplace(F(0), F(1), (size_t)I("len")); };
            }
        } else if (op == "attention") {
            out_bytes = (size_t)I("n") * I("heads") * I("hd") * 4;
            out = be->alloc_bytes(out_bytes);
            run = [&] {
                be->attention((float*)out, F(0), F(1), F(2), I("n"), I("pos0"), I("heads"), I("kv-heads"), I("hd"));
            };
        } else if (op == "silu_mul") {
            out_bytes = (size_t)I("len") * 4;
            out = be->alloc_bytes(out_bytes);
            run = [&] { be->silu_mul((float*)out, F(0), F(1), (size_t)I("len")); };
        } else if (op == "argmax") {
            out_bytes = 4;
            out = be->alloc_bytes(out_bytes);
            run = [&] { be->argmax((int*)out, F(0), I("len")); };
        } else {
            throw std::runtime_error("unknown op " + op);
        }

        const int repeat = (int)a.integer("repeat", 1);
        if (repeat > 1 && (op == "rope" || op == "softmax" || op == "add"))
            throw std::runtime_error("--repeat > 1 not allowed for in-place ops");
        auto t0 = std::chrono::steady_clock::now();
        for (int r = 0; r < repeat; ++r) run();
        be->synchronize();
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        std::fprintf(stderr, "op=%s backend=%s avg_ms=%.4f\n", op.c_str(), be->name(), ms / repeat);

        std::vector<char> host(out_bytes);
        be->copy_to_host(host.data(), out, out_bytes);
        std::ofstream f(a.required("out"), std::ios::binary);
        f.write(host.data(), host.size());
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "llm_ops: error: %s\n", e.what());
        return 1;
    }
}
