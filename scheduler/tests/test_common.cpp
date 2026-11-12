// Tests shared by all policies: factory, decision log, no starvation, work conservation.
#include <sstream>

#include "check.h"
#include "sim.h"

using namespace sched;

TEST(factory_rejects_unknown_policy) {
    bool threw = false;
    try {
        make_policy("lottery");
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);
}

TEST(all_policies_complete_all_work_without_starvation) {
    // Mixed short/long, staggered arrivals, unequal weights.
    std::vector<SimRequest> reqs = {{0, 0, 200, 1.0}, {1, 0, 10, 1.0}, {2, 5, 60, 2.0},
                                    {3, 20, 5, 0.5},  {4, 21, 90, 1.0}, {5, 300, 30, 1.0}};
    double total = 0;
    for (auto& r : reqs) total += r.work;
    for (const auto& name : available_policies()) {
        auto p = make_policy(name);
        SimResult res = simulate(*p, reqs, 4.0);
        CHECK_EQ(res.completion.size(), reqs.size());
        double served = 0;
        for (auto& s : res.steps) served += s.service;
        CHECK_NEAR(served, total, 1e-9);
        for (auto& r : reqs) CHECK_NEAR(res.final_state[r.id].service, r.work, 1e-9);
        CHECK_EQ(p->runnable_count(), (size_t)0);
    }
}

TEST(decision_log_has_one_row_per_pick) {
    for (const auto& name : available_policies()) {
        auto p = make_policy(name);
        std::ostringstream out;
        DecisionLog log(out);
        SimResult res = simulate(*p, {{0, 0, 8}, {1, 0, 8}, {2, 100, 4}}, 2.0, &log);
        // One row per executed step plus one idle row (gap before t = 100).
        CHECK_EQ(log.rows(), (long)res.steps.size() + 1);
        CHECK_EQ(log.switches(), (long)res.switches);
        std::string text = out.str();
        CHECK(text.rfind("t,policy,chosen_id", 0) == 0);
        CHECK(text.find("," + name + ",-1,") != std::string::npos);  // the idle decision
    }
}
