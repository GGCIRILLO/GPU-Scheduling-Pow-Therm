// FIFO (T4.2): expected service order on hand-computed cases.
#include "check.h"
#include "sim.h"

using namespace sched;

TEST(fifo_runs_in_arrival_order_to_completion) {
    auto p = make_policy("fifo");
    // B arrives while A runs; C arrives at the same time as A but later in sequence.
    SimResult r = simulate(*p, {{0, 0, 6}, {2, 0, 2}, {1, 3, 4}}, 2.0);
    CHECK_EQ(r.order(), (std::vector<int>{0, 0, 0, 2, 1, 1}));
    CHECK_EQ(r.switches, 2);  // only at completions
    CHECK_NEAR(r.completion[0], 6, 0);
    CHECK_NEAR(r.completion[2], 8, 0);
    CHECK_NEAR(r.completion[1], 12, 0);
    for (auto& [id, st] : r.final_state) CHECK_EQ(st.preemptions, 0);
}

TEST(fifo_head_of_line_blocking) {
    auto p = make_policy("fifo");
    SimResult r = simulate(*p, {{0, 0, 100}, {1, 1, 1}}, 4.0);
    CHECK_NEAR(r.first_run[1], 100, 0);  // the short request waits for the long one
}

TEST(fifo_idle_gap_then_new_arrival) {
    auto p = make_policy("fifo");
    SimResult r = simulate(*p, {{0, 0, 2}, {1, 10, 2}}, 2.0);
    CHECK_NEAR(r.first_run[1], 10, 0);
    CHECK_NEAR(r.completion[1], 12, 0);
}
