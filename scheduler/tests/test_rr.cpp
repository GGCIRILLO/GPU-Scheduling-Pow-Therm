// Round Robin (T4.3): expected service order on hand-computed cases.
#include "check.h"
#include "sim.h"

using namespace sched;

static std::unique_ptr<Policy> rr(double q) {
    PolicyConfig c;
    c.rr_quantum = q;
    return make_policy("rr", c);
}

TEST(rr_rotates_every_quantum) {
    auto p = rr(4);
    // quantum 4 tokens, step 2 tokens -> each request runs 2 steps per turn.
    SimResult r = simulate(*p, {{0, 0, 8}, {1, 0, 8}, {2, 0, 8}}, 2.0);
    CHECK_EQ(r.order(), (std::vector<int>{0, 0, 1, 1, 2, 2, 0, 0, 1, 1, 2, 2}));
    CHECK_EQ(r.final_state[0].preemptions, 1);
    CHECK_EQ(r.final_state[2].preemptions, 1);
}

TEST(rr_quantum_not_multiple_of_step_overshoots_by_less_than_one_step) {
    auto p = rr(3);
    SimResult r = simulate(*p, {{0, 0, 8}, {1, 0, 8}}, 2.0);
    CHECK_EQ(r.order(), (std::vector<int>{0, 0, 1, 1, 0, 0, 1, 1}));
}

TEST(rr_new_arrival_runs_before_expired_request) {
    auto p = rr(4);
    // C arrives at t=1 while A runs; when A's quantum expires (t=4) the queue is B, C, A.
    SimResult r = simulate(*p, {{0, 0, 8}, {1, 0, 4}, {2, 1, 4}}, 2.0);
    CHECK_EQ(r.order(), (std::vector<int>{0, 0, 1, 1, 2, 2, 0, 0}));
}

TEST(rr_single_request_is_never_preempted) {
    auto p = rr(2);
    SimResult r = simulate(*p, {{7, 0, 20}}, 2.0);
    CHECK_EQ(r.switches, 0);
    CHECK_EQ(r.final_state[7].preemptions, 0);
}

TEST(rr_short_request_not_blocked_by_long_one) {
    auto p = rr(4);
    SimResult r = simulate(*p, {{0, 0, 100}, {1, 1, 1}}, 4.0);
    CHECK_NEAR(r.first_run[1], 4, 0);  // FIFO would give 100
}

TEST(rr_rejects_non_positive_quantum) {
    bool threw = false;
    try {
        rr(0);
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
}
