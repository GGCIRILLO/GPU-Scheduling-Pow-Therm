// M3 unit tests on the CPU backend with a tiny random in-memory model:
// KV cache pool (T3.2), step API (T3.3), dispatcher + metrics (T3.4/T3.5),
// interleaving correctness for every policy (T3.6).
#include <algorithm>
#include <random>
#include <sstream>

#include "check.h"
#include "dispatcher.h"

using namespace engine;

namespace {

HostWeights tiny_weights(unsigned seed = 7) {
    HostWeights hw;
    ModelConfig& c = hw.cfg;
    c.dim = 32;
    c.hidden_dim = 64;
    c.n_layers = 2;
    c.n_heads = 4;
    c.n_kv_heads = 2;
    c.vocab_size = 97;
    c.max_seq_len = 64;
    c.tie_embeddings = 0;
    hw.blob.resize(expected_num_floats(c));
    std::mt19937 rng(seed);
    std::normal_distribution<float> nd(0.f, 0.4f);
    for (auto& x : hw.blob) x = nd(rng);
    return hw;
}

struct Fixture {
    std::unique_ptr<Backend> be = make_cpu_backend();
    HostWeights hw = tiny_weights();
    Model model{*be, hw, 8};
};

std::vector<int> prompt_of(int id, int len, int vocab) {
    std::vector<int> p;
    for (int i = 0; i < len; ++i) p.push_back((id * 31 + i * 7 + 1) % vocab);
    return p;
}

// Reference: run one request alone with plain forward calls (chunk = whole prompt
// split by `chunk`, like the executor), no scheduler involved.
std::vector<int> reference_generate(Model& m, const std::vector<int>& prompt, int max_new, int chunk) {
    KvCachePool pool(m.backend(), m.config(), 1, m.config().max_seq_len);
    KvSlot& kv = pool.slot(pool.acquire());
    int next = -1;
    for (size_t p = 0; p < prompt.size(); p += chunk) {
        const int n = (int)std::min<size_t>(chunk, prompt.size() - p);
        next = m.forward(kv, prompt.data() + p, n, nullptr);
    }
    std::vector<int> out{next};
    while ((int)out.size() < max_new) out.push_back(m.forward(kv, &out.back(), 1, nullptr));
    return out;
}

std::vector<InferenceRequest> make_requests(int n, int vocab) {
    std::vector<InferenceRequest> v;
    for (int i = 0; i < n; ++i) {
        InferenceRequest r;
        r.id = i;
        r.arrival_time = 0.0;
        r.prompt = prompt_of(i, 3 + (i * 5) % 13, vocab);  // 3..15 tokens
        r.max_new_tokens = 4 + (i * 3) % 9;                // 4..12 tokens
        r.weight = 1.0 + (i % 3);
        v.push_back(r);
    }
    return v;
}

}  // namespace

TEST(kv_pool_acquire_release_and_exhaustion) {
    Fixture f;
    KvCachePool pool(*f.be, f.hw.cfg, 3, 16);
    CHECK_EQ(pool.capacity(), 3);
    int a = pool.acquire(), b = pool.acquire(), c = pool.acquire();
    CHECK(a >= 0 && b >= 0 && c >= 0 && a != b && b != c);
    CHECK_EQ(pool.acquire(), -1);  // exhausted: clean failure, no exception
    CHECK_EQ(pool.in_use(), 3);
    pool.slot(b).len = 5;
    pool.release(b);
    CHECK_EQ(pool.in_use(), 2);
    const int d = pool.acquire();
    CHECK_EQ(d, b);
    CHECK_EQ(pool.slot(d).len, 0);  // reused slot starts empty
    bool threw = false;
    try {
        pool.release(d);
        pool.release(d);
    } catch (const std::runtime_error&) {
        threw = true;
    }
    CHECK(threw);
}

TEST(kv_pool_rejects_context_above_model_limit) {
    Fixture f;
    bool threw = false;
    try {
        KvCachePool pool(*f.be, f.hw.cfg, 1, f.hw.cfg.max_seq_len + 1);
    } catch (const std::runtime_error&) {
        threw = true;
    }
    CHECK(threw);
}

TEST(step_api_prefill_chunks_then_decode_steps) {
    Fixture f;
    KvCachePool pool(*f.be, f.hw.cfg, 1, 64);
    StepExecutor ex(f.model, pool, 4, 3);
    InferenceRequest r;
    r.id = 1;
    r.prompt = prompt_of(1, 10, f.hw.cfg.vocab_size);
    r.max_new_tokens = 8;
    r.kv_slot = pool.acquire();
    std::vector<int> processed, generated;
    std::vector<bool> kinds;
    while (!r.done()) {
        StepResult s = ex.run_step(r);
        processed.push_back(s.tokens_processed);
        generated.push_back(s.tokens_generated);
        kinds.push_back(s.prefill);
        CHECK_EQ(pool.slot(r.kv_slot).len, r.kv_len());
        CHECK(s.elapsed_ms >= 0);
    }
    // prefill 4,4,2 (last chunk emits token #1), then decode 3,3,1 -> 8 tokens.
    CHECK_EQ(processed, (std::vector<int>{4, 4, 2, 3, 3, 1}));
    CHECK_EQ(generated, (std::vector<int>{0, 0, 1, 3, 3, 1}));
    CHECK(kinds[0] && kinds[2] && !kinds[3]);
    CHECK_EQ((int)r.generated.size(), 8);
    CHECK_EQ(r.generated, reference_generate(f.model, r.prompt, 8, 4));
    CHECK(r.phase == Phase::Finished);
}

TEST(step_api_stops_at_eos) {
    Fixture f;
    auto ref = reference_generate(f.model, prompt_of(2, 5, f.hw.cfg.vocab_size), 6, 8);
    KvCachePool pool(*f.be, f.hw.cfg, 1, 64);
    StepExecutor ex(f.model, pool, 8, 4);
    InferenceRequest r;
    r.prompt = prompt_of(2, 5, f.hw.cfg.vocab_size);
    r.max_new_tokens = 6;
    r.eos = ref[2];  // third generated token acts as EOS
    r.kv_slot = pool.acquire();
    while (!r.done()) ex.run_step(r);
    const size_t first = std::find(ref.begin(), ref.end(), ref[2]) - ref.begin();
    CHECK_EQ(r.generated.size(), first + 1);
}

TEST(interleaved_equals_sequential_for_every_policy) {
    // T3.6: 8 requests interleaved under each policy (small quanta -> many switches,
    // KV slots shared by a pool of 3) must produce exactly the tokens of running
    // each request alone.
    Fixture f;
    auto base = make_requests(8, f.hw.cfg.vocab_size);
    std::vector<std::vector<int>> ref;
    for (auto& r : base) ref.push_back(reference_generate(f.model, r.prompt, r.max_new_tokens, 4));
    for (const auto& name : sched::available_policies()) {
        sched::PolicyConfig pc;
        pc.rr_quantum = 2;
        pc.cfs_min_granularity = 1;
        pc.cfs_sched_latency = 4;
        pc.eevdf_default_slice = 2;
        auto pol = sched::make_policy(name, pc);
        KvCachePool pool(*f.be, f.hw.cfg, 3, 32);
        StepExecutor ex(f.model, pool, 4, 1);
        std::ostringstream log_out;
        sched::DecisionLog log(log_out);
        Dispatcher d(ex, pool, *pol, &log);
        auto reqs = base;
        RunSummary s = d.run(reqs);
        for (size_t i = 0; i < reqs.size(); ++i) CHECK_EQ(reqs[i].generated, ref[i]);
        CHECK_EQ(s.n_requests, 8);
        CHECK_EQ(pool.in_use(), 0);
        CHECK_EQ(log.rows(), s.steps);  // no idle picks: every request arrives at t=0
        for (const auto& st : d.steps()) CHECK(st.runnable <= 3);  // never more than the pool
        if (name == "fifo") {
            for (auto& r : reqs) CHECK_EQ(r.preemptions, 0);
        } else {
            CHECK(s.switches > 8);
        }
        for (auto& r : reqs) {
            CHECK(r.t_admit >= r.arrival_time);
            CHECK(r.t_first_run >= r.t_admit);
            CHECK(r.t_first_token >= r.t_first_run);
            CHECK(r.t_complete >= r.t_first_token);
            CHECK_NEAR(r.service, (double)(r.prompt.size() + r.generated.size() - 1), 1e-9);
        }
    }
}

TEST(dispatcher_rejects_request_exceeding_context) {
    Fixture f;
    auto pol = sched::make_policy("fifo");
    KvCachePool pool(*f.be, f.hw.cfg, 1, 8);
    StepExecutor ex(f.model, pool, 4, 1);
    Dispatcher d(ex, pool, *pol);
    std::vector<InferenceRequest> reqs(1);
    reqs[0].prompt = prompt_of(0, 6, f.hw.cfg.vocab_size);
    reqs[0].max_new_tokens = 4;  // needs 9 > 8
    bool threw = false;
    try {
        d.run(reqs);
    } catch (const std::runtime_error&) {
        threw = true;
    }
    CHECK(threw);
}

TEST(dispatcher_waits_for_arrivals_and_logs_idle) {
    Fixture f;
    auto pol = sched::make_policy("rr");
    KvCachePool pool(*f.be, f.hw.cfg, 2, 32);
    StepExecutor ex(f.model, pool, 8, 1);
    std::ostringstream log_out;
    sched::DecisionLog log(log_out);
    Dispatcher d(ex, pool, *pol, &log);
    auto reqs = make_requests(2, f.hw.cfg.vocab_size);
    reqs[1].arrival_time = 0.15;
    RunSummary s = d.run(reqs);
    CHECK(reqs[1].t_admit >= 0.15);
    CHECK(s.idle_waits >= 1);
    CHECK(log.rows() == s.steps + s.idle_waits);
    std::ostringstream csv;
    write_requests_csv(csv, reqs);
    CHECK(csv.str().rfind("id,arrival_s,admit_s", 0) == 0);
}
