// llm_main.cpp - Single-request greedy generation CLI (T2.2, T2.5, T2.6).
//
//   llm --model W.bin --ids "1 15043 3186" [--ids-file f] [--backend cpu|cuda]
//       [--device 0] [--max-new 32] [--max-ctx N] [--prefill-chunk N] [--eos -1]
//       [--dump-logits out.bin]
//
// Token ids come from scripts/tokenizer_bridge.py (tokenisation stays in Python).
// Prints one JSON object on stdout: generated ids and timings. --dump-logits writes
// the logits of every generation step as float32 [steps, vocab] (step 0 = logits
// after the prompt, i.e. the distribution of the first generated token).
#include <chrono>
#include <cstdio>
#include <algorithm>
#include <fstream>
#include <iostream>
#include <sstream>
#include <vector>

#include "backend.h"
#include "cli.h"
#include "model.h"

using namespace engine;

static std::vector<int> parse_ids(const std::string& text) {
    std::vector<int> ids;
    std::stringstream ss(text);
    for (std::string tok; ss >> tok;) {
        for (char& c : tok)
            if (c == ',') c = ' ';
        std::stringstream inner(tok);
        for (int v; inner >> v;) ids.push_back(v);
    }
    return ids;
}

int main(int argc, char** argv) {
    try {
        Args a(argc, argv);
        if (a.has("help")) {
            std::fprintf(stderr, "usage: llm --model W.bin --ids \"1 2 3\" [--backend cpu|cuda] [--max-new N] "
                                 "[--max-ctx N] [--prefill-chunk N] [--eos ID] [--dump-logits f.bin]\n");
            return 0;
        }
        std::vector<int> prompt;
        if (a.has("ids-file")) {
            std::ifstream f(a.str("ids-file"));
            std::stringstream ss;
            ss << f.rdbuf();
            prompt = parse_ids(ss.str());
        } else {
            prompt = parse_ids(a.required("ids"));
        }
        if (prompt.empty()) throw std::runtime_error("empty prompt");

        const HostWeights hw = load_weights(a.required("model"));
        const int max_new = (int)a.integer("max-new", 32);
        const int max_ctx = (int)a.integer("max-ctx", hw.cfg.max_seq_len);
        const int chunk = (int)a.integer("prefill-chunk", (long long)prompt.size());
        const int eos = (int)a.integer("eos", -1);
        if ((int)prompt.size() + max_new > max_ctx) throw std::runtime_error("prompt + max-new exceeds --max-ctx");

        auto be = make_backend(a.str("backend", "cpu"), (int)a.integer("device", 0));
        Model model(*be, hw, chunk);
        KvCachePool pool(*be, hw.cfg, 1, max_ctx);
        KvSlot& kv = pool.slot(pool.acquire());
        const int vocab = hw.cfg.vocab_size;
        std::vector<float> logits(vocab), all_logits;
        const bool dump = a.has("dump-logits");
        using clk = std::chrono::steady_clock;

        // Prefill, possibly in chunks of --prefill-chunk tokens.
        auto t0 = clk::now();
        int next = -1;
        for (size_t p = 0; p < prompt.size(); p += chunk) {
            const int n = (int)std::min<size_t>(chunk, prompt.size() - p);
            const bool last = p + n >= prompt.size();
            next = model.forward(kv, prompt.data() + p, n, last && dump ? logits.data() : nullptr);
        }
        be->synchronize();
        const double prefill_ms = std::chrono::duration<double, std::milli>(clk::now() - t0).count();
        if (dump) all_logits.insert(all_logits.end(), logits.begin(), logits.end());

        std::vector<int> gen;
        std::vector<double> step_ms;
        for (int s = 0; s < max_new; ++s) {
            gen.push_back(next);
            if (next == eos || s + 1 == max_new) break;
            auto ts = clk::now();
            next = model.forward(kv, &gen.back(), 1, dump ? logits.data() : nullptr);
            be->synchronize();
            step_ms.push_back(std::chrono::duration<double, std::milli>(clk::now() - ts).count());
            if (dump) all_logits.insert(all_logits.end(), logits.begin(), logits.end());
        }

        if (dump) {
            std::ofstream f(a.str("dump-logits"), std::ios::binary);
            f.write(reinterpret_cast<const char*>(all_logits.data()), all_logits.size() * sizeof(float));
        }
        double decode_total = 0;
        for (double v : step_ms) decode_total += v;
        std::ostringstream js;
        js << "{\"backend\":\"" << be->name() << "\",\"prompt_tokens\":" << prompt.size() << ",\"generated\":[";
        for (size_t i = 0; i < gen.size(); ++i) js << (i ? "," : "") << gen[i];
        js << "],\"prefill_ms\":" << prefill_ms << ",\"decode_ms_total\":" << decode_total
           << ",\"decode_steps\":" << step_ms.size() << "}";
        std::cout << js.str() << std::endl;
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "llm: error: %s\n", e.what());
        return 1;
    }
}
