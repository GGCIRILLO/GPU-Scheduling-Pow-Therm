// sim.h - Deterministic discrete-step simulator for scheduling policies (T4.6).
//
// Models the dispatcher loop of M3 without a GPU: time is measured in service
// units (1 token = 1 time unit). Before every step the dispatcher admits the
// requests that have arrived, asks the policy for the next request, runs it for
// min(step_tokens, remaining work) units and reports the service. Used by the unit
// tests and handy for reasoning about a policy on a synthetic queue.
#pragma once

#include <algorithm>
#include <map>
#include <stdexcept>
#include <vector>

#include "decision_log.h"
#include "policy.h"

namespace sched {

struct SimRequest {
    int id;
    double arrival;  // time units
    double work;     // total service needed (tokens)
    double weight = 1.0;
    double slice = 0.0;
};

struct SimStep {
    int id;
    double start, service;
};

struct SimResult {
    std::vector<SimStep> steps;
    std::map<int, double> first_run, completion;
    std::map<int, Request> final_state;
    int switches = 0;

    // Ids in execution order, one entry per step.
    std::vector<int> order() const {
        std::vector<int> o;
        for (const auto& s : steps) o.push_back(s.id);
        return o;
    }
    // Service received by each request within [t0, t1).
    std::map<int, double> service_in(double t0, double t1) const {
        std::map<int, double> m;
        for (const auto& s : steps) {
            const double a = std::max(t0, s.start), b = std::min(t1, s.start + s.service);
            if (b > a) m[s.id] += b - a;
        }
        return m;
    }
};

inline SimResult simulate(Policy& p, std::vector<SimRequest> reqs, double step_tokens, DecisionLog* log = nullptr,
                          long max_steps = 1000000) {
    std::stable_sort(reqs.begin(), reqs.end(), [](const SimRequest& a, const SimRequest& b) { return a.arrival < b.arrival; });
    std::vector<Request> state(reqs.size());
    std::map<int, double> remaining;
    for (size_t i = 0; i < reqs.size(); ++i) {
        state[i].id = reqs[i].id;
        state[i].arrival_time = reqs[i].arrival;
        state[i].weight = reqs[i].weight;
        state[i].slice = reqs[i].slice;
        remaining[reqs[i].id] = reqs[i].work;
    }
    SimResult res;
    size_t next = 0, done = 0;
    double t = 0.0;
    int prev = -1;
    for (long it = 0; done < reqs.size(); ++it) {
        if (it > max_steps) throw std::runtime_error("simulate: step limit exceeded (starvation or livelock?)");
        while (next < reqs.size() && reqs[next].arrival <= t) p.on_arrival(&state[next++], t);
        Request* r = p.pick_next(t);
        if (log) log->record(t, p, r);
        if (!r) {
            if (next >= reqs.size()) throw std::runtime_error("simulate: policy returned no request but work remains");
            t = reqs[next].arrival;  // idle until the next arrival
            continue;
        }
        if (prev >= 0 && prev != r->id) res.switches++;
        prev = r->id;
        double& rem = remaining.at(r->id);
        const double run = std::min(step_tokens, rem);
        if (!res.first_run.count(r->id)) res.first_run[r->id] = t;
        res.steps.push_back({r->id, t, run});
        t += run;
        rem -= run;
        p.on_step_done(r, run, t);
        if (rem <= 0.0) {
            p.on_complete(r, t);
            res.completion[r->id] = t;
            ++done;
        }
    }
    for (const auto& s : state) res.final_state[s.id] = s;
    return res;
}

}  // namespace sched
