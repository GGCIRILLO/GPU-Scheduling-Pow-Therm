// policy.h - Request-level scheduling policy interface (M4, T4.1).
//
// IMPORTANT: these are user-space, request-level policies. They decide WHICH
// request the engine advances next (one prefill chunk or one decode step); they do
// not replace the GPU hardware scheduler, and CFS/EEVDF here are re-implementations
// of the ideas of the Linux schedulers, not the kernel schedulers themselves.
//
// Contract with the dispatcher (M3):
//   on_arrival(r)            request becomes runnable
//   pick_next(now)           choose the request to run next (nullptr if none)
//   on_step_done(r, service) r ran one step and received `service` units
//                            (default: tokens processed = prefill chunk or decode tokens)
//   on_complete(r)           r finished; it is removed from the runnable set
// The dispatcher calls pick_next() before EVERY step, so a policy preempts simply by
// returning a different request. Requests are owned by the dispatcher; policies keep
// non-owning pointers and must not use them after on_complete().
#pragma once

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace sched {

enum class RequestState { Waiting, Runnable, Running, Done };

struct Request {
    int id = 0;
    double arrival_time = 0.0;  // seconds (or any monotonic unit) - logging and FIFO order
    uint64_t arrival_seq = 0;   // set by the policy on arrival: total order for ties
    double weight = 1.0;        // > 0; 1.0 = default share (CFS/EEVDF)
    double slice = 0.0;         // EEVDF request size in service units (0 -> policy default)
    RequestState state = RequestState::Waiting;

    // Accounting (updated by the policies in on_step_done).
    double service = 0.0;       // total service received (tokens)
    int steps = 0;              // steps executed
    int preemptions = 0;        // times it was runnable-and-started then switched away

    // Policy state (meaning depends on the policy; logged for analysis).
    double vruntime = 0.0;      // CFS/EEVDF virtual runtime
    double deadline = 0.0;      // EEVDF virtual deadline
    double quantum_used = 0.0;  // RR: service in the current quantum; CFS/EEVDF: since picked
};

struct PolicyConfig {
    double rr_quantum = 16.0;              // RR: tokens per quantum
    double cfs_min_granularity = 4.0;      // CFS: min service before preemption (tokens)
    double cfs_sched_latency = 32.0;       // CFS: target period shared by runnable requests (tokens)
    double eevdf_default_slice = 16.0;     // EEVDF: default request size (tokens)
    bool eevdf_run_to_parity = true;       // EEVDF: keep current until its slice is consumed
};

class Policy {
public:
    virtual ~Policy() = default;
    virtual std::string name() const = 0;

    virtual void on_arrival(Request* r, double now) = 0;
    virtual Request* pick_next(double now) = 0;
    virtual void on_step_done(Request* r, double service, double now) = 0;
    virtual void on_complete(Request* r, double now) = 0;

    virtual size_t runnable_count() const = 0;
    // Compact, machine-parsable policy state for the decision log (key=value;...).
    virtual std::string state_summary() const = 0;

protected:
    uint64_t next_seq_ = 0;
    Request* last_picked_ = nullptr;
    // Shared bookkeeping: arrival sequencing and preemption counting.
    void base_arrival(Request* r) {
        r->arrival_seq = next_seq_++;
        r->state = RequestState::Runnable;
    }
    Request* base_pick(Request* chosen) {
        if (last_picked_ && last_picked_ != chosen && last_picked_->state == RequestState::Running) {
            last_picked_->state = RequestState::Runnable;
            last_picked_->preemptions++;
        }
        if (chosen) chosen->state = RequestState::Running;
        last_picked_ = chosen;
        return chosen;
    }
    void base_step(Request* r, double service) {
        r->service += service;
        r->steps++;
    }
    void base_complete(Request* r) {
        r->state = RequestState::Done;
        if (last_picked_ == r) last_picked_ = nullptr;
    }
};

// Factory by name: "fifo" | "rr" | "cfs" | "eevdf". Throws std::invalid_argument.
std::unique_ptr<Policy> make_policy(const std::string& name, const PolicyConfig& cfg = {});
std::vector<std::string> available_policies();

}  // namespace sched
