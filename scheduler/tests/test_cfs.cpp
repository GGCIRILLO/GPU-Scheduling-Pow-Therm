// CFS-like policy (T4.4): hand-computed orders, weighted shares, arrival placement.
#include <algorithm>

#include "cfs.h"
#include "check.h"
#include "sim.h"

using namespace sched;

static std::unique_ptr<Policy> cfs(double min_gran, double latency) {
    PolicyConfig c;
    c.cfs_min_granularity = min_gran;
    c.cfs_sched_latency = latency;
    return make_policy("cfs", c);
}

// Longest run of consecutive steps of request `id`, in tokens.
static double longest_burst(const SimResult& r, int id) {
    double best = 0, cur = 0;
    for (const auto& s : r.steps) {
        cur = s.id == id ? cur + s.service : 0;
        best = std::max(best, cur);
    }
    return best;
}

TEST(cfs_equal_weights_alternate_every_ideal_slice) {
    // min_gran 4, latency 8, two requests -> ideal = max(4, 8 * 1/2) = 4 tokens.
    // A runs 4 (vruntime 4), B (vruntime 0) runs 4, tie at 4 -> A (earlier arrival)...
    auto p = cfs(4, 8);
    SimResult r = simulate(*p, {{0, 0, 8}, {1, 0, 8}}, 2.0);
    CHECK_EQ(r.order(), (std::vector<int>{0, 0, 1, 1, 0, 0, 1, 1}));
}

TEST(cfs_weighted_vruntime_update) {
    auto p = cfs(4, 8);
    SimResult r = simulate(*p, {{0, 0, 30, 2.0}, {1, 0, 30, 0.5}}, 2.0);
    CHECK_NEAR(r.final_state[0].vruntime, 30 / 2.0, 1e-12);
    CHECK_NEAR(r.final_state[1].vruntime, 30 / 0.5, 1e-12);
}

TEST(cfs_service_proportional_to_weight) {
    // Three always-runnable requests with weights 1, 2, 3: in a long window the
    // service shares must approach 1/6, 2/6, 3/6.
    auto p = cfs(2, 24);
    SimResult r = simulate(*p, {{0, 0, 10000, 1.0}, {1, 0, 10000, 2.0}, {2, 0, 10000, 3.0}}, 1.0);
    auto s = r.service_in(0, 6000);  // all three still runnable in this window
    const double total = s[0] + s[1] + s[2];
    CHECK_NEAR(s[0] / total, 1.0 / 6, 0.01);
    CHECK_NEAR(s[1] / total, 2.0 / 6, 0.01);
    CHECK_NEAR(s[2] / total, 3.0 / 6, 0.01);
}

TEST(cfs_new_arrival_placed_at_min_vruntime) {
    // A runs alone for 100 tokens. B arrives at t = 100: placed at min_vruntime = 100,
    // so it does NOT get 100 tokens in a row to "catch up".
    auto p = cfs(4, 8);
    SimResult r = simulate(*p, {{0, 0, 300}, {1, 100, 100}}, 2.0);
    CHECK_NEAR(r.final_state[1].vruntime, 100 + 100, 1e-12);
    CHECK(longest_burst(r, 1) <= 8);
    CHECK_NEAR(r.first_run[1], 100, 4);
}

TEST(cfs_respects_min_granularity) {
    // 8 requests, latency 8 -> latency*w/sum(w) = 1 < min_gran 4: every turn >= 4 tokens.
    auto p = cfs(4, 8);
    std::vector<SimRequest> reqs;
    for (int i = 0; i < 8; ++i) reqs.push_back({i, 0, 16});
    SimResult r = simulate(*p, reqs, 1.0);
    double cur = 0;
    for (size_t i = 0; i < r.steps.size(); ++i) {
        cur += r.steps[i].service;
        const bool last = i + 1 == r.steps.size() || r.steps[i + 1].id != r.steps[i].id;
        if (last) {
            CHECK(cur >= 4);
            cur = 0;
        }
    }
}

TEST(cfs_min_vruntime_is_monotonic) {
    CfsPolicy p(2, 8);
    std::vector<Request> rs(3);
    for (int i = 0; i < 3; ++i) {
        rs[i].id = i;
        p.on_arrival(&rs[i], 0);
    }
    double last = p.min_vruntime();
    for (int step = 0; step < 40; ++step) {
        Request* r = p.pick_next(step);
        p.on_step_done(r, 1, step + 1);
        if (step == 20) p.on_complete(&rs[0], step + 1);  // removing a request never lowers it
        CHECK(p.min_vruntime() >= last);
        last = p.min_vruntime();
    }
}
