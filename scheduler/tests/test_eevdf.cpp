// EEVDF (T4.5): hand-computed orders, eligibility, deadlines, shares, placement.
#include <algorithm>

#include "check.h"
#include "eevdf.h"
#include "sim.h"

using namespace sched;

static std::unique_ptr<Policy> eevdf(double slice, bool parity) {
    PolicyConfig c;
    c.eevdf_default_slice = slice;
    c.eevdf_run_to_parity = parity;
    return make_policy("eevdf", c);
}

TEST(eevdf_equal_requests_hand_computed) {
    // slice 4, step 2, run-to-parity. t=0: V=0, v=(0,0), d=(4,4) -> A (tie, earlier).
    // A runs 2+2 -> v_A=4 >= d_A -> d_A=8. V=2: A not eligible (4 > 2) -> B.
    // B runs 4 -> v_B=4, d_B=8. V=4, both eligible, d tie -> A ...
    auto p = eevdf(4, true);
    SimResult r = simulate(*p, {{0, 0, 8}, {1, 0, 8}}, 2.0);
    CHECK_EQ(r.order(), (std::vector<int>{0, 0, 1, 1, 0, 0, 1, 1}));
}

TEST(eevdf_eligibility_overrides_earlier_deadline) {
    // No run-to-parity, step 1. A slice 1, B slice 10.
    // t=0: d_A=1 < d_B=10 -> A. After: v_A=1, d_A=2, V=0.5 -> A ineligible -> B.
    // After B: v=(1,1), V=1, both eligible, d_A=2 < d_B=10 -> A. Then again B...
    // Without the eligibility check A would run continuously (its deadline stays < 10).
    auto p = eevdf(10, false);
    SimResult r = simulate(*p, {{0, 0, 20, 1.0, 1.0}, {1, 0, 20, 1.0, 10.0}}, 1.0);
    auto o = r.order();
    CHECK_EQ(std::vector<int>(o.begin(), o.begin() + 6), (std::vector<int>{0, 1, 0, 1, 0, 1}));
    auto s = r.service_in(0, 30);
    CHECK_NEAR(s[0], s[1], 1.0);
}

TEST(eevdf_smaller_slice_lower_latency_same_share) {
    // Same weight, slices 16 (A) vs 2 (B). B has the earlier deadline and runs first;
    // its wait between two runs is bounded by A's slice. Bursts are bounded by lag,
    // not by slice: after A's 16-token slice, B is eligible and runs until v_B
    // reaches V. Long-run shares stay equal (share depends only on weight).
    auto p = eevdf(16, true);
    SimResult r = simulate(*p, {{0, 0, 4000, 1.0, 16.0}, {1, 0, 4000, 1.0, 2.0}}, 1.0);
    CHECK_NEAR(r.first_run[1], 0, 0);
    auto s = r.service_in(0, 4000);
    CHECK_NEAR(s[0] / (s[0] + s[1]), 0.5, 0.01);
    double last_end = -1, max_gap = 0;
    for (auto& st : r.steps) {
        if (st.start >= 4000) break;
        if (st.id != 1) continue;
        if (last_end >= 0) max_gap = std::max(max_gap, st.start - last_end);
        last_end = st.start + st.service;
    }
    CHECK(max_gap <= 16 + 1e-9);

    // Reference: with equal slices (16, 16) B waits a whole slice before its first run.
    auto q = eevdf(16, true);
    SimResult r2 = simulate(*q, {{0, 0, 100, 1.0, 16.0}, {1, 0, 100, 1.0, 16.0}}, 1.0);
    CHECK_NEAR(r2.first_run[1], 16, 0);
}

TEST(eevdf_service_proportional_to_weight) {
    auto p = eevdf(4, true);
    SimResult r = simulate(*p, {{0, 0, 10000, 1.0}, {1, 0, 10000, 2.0}, {2, 0, 10000, 3.0}}, 1.0);
    auto s = r.service_in(0, 6000);
    const double total = s[0] + s[1] + s[2];
    CHECK_NEAR(s[0] / total, 1.0 / 6, 0.01);
    CHECK_NEAR(s[1] / total, 2.0 / 6, 0.01);
    CHECK_NEAR(s[2] / total, 3.0 / 6, 0.01);
}

TEST(eevdf_arrival_placed_at_virtual_time_with_zero_lag) {
    EevdfPolicy p(4, true);
    Request a, b;
    a.id = 0;
    b.id = 1;
    p.on_arrival(&a, 0);
    for (int i = 0; i < 10; ++i) p.on_step_done(p.pick_next(i), 1, i + 1);
    CHECK_NEAR(p.virtual_time(), 10, 1e-12);
    p.on_arrival(&b, 10);
    CHECK_NEAR(b.vruntime, 10, 1e-12);
    CHECK_NEAR(p.lag(&b), 0, 1e-12);
    CHECK_NEAR(b.deadline, 14, 1e-12);
}

TEST(eevdf_lags_sum_to_zero_and_min_vruntime_is_eligible) {
    EevdfPolicy p(3, false);
    std::vector<Request> rs(4);
    const double w[4] = {1, 2, 0.5, 3};
    for (int i = 0; i < 4; ++i) {
        rs[i].id = i;
        rs[i].weight = w[i];
        p.on_arrival(&rs[i], 0);
    }
    for (int step = 0; step < 200; ++step) {
        Request* r = p.pick_next(step);
        CHECK(p.eligible(r));
        p.on_step_done(r, 1 + step % 3, step + 1);
        double lag_sum = 0, vmin = 1e300;
        for (auto& x : rs) {
            lag_sum += p.lag(&x);
            vmin = std::min(vmin, x.vruntime);
        }
        CHECK_NEAR(lag_sum, 0, 1e-6);
        CHECK(vmin <= p.virtual_time() + 1e-9);
    }
}

TEST(eevdf_virtual_time_survives_empty_queue) {
    auto p = eevdf(4, true);
    SimResult r = simulate(*p, {{0, 0, 10}, {1, 50, 4}}, 2.0);
    // B arrives after A finished: V = last v = 10 -> v_B starts at 10.
    CHECK_NEAR(r.final_state[1].vruntime, 10 + 4, 1e-12);
}
