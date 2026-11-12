// rr.h - Round Robin with a quantum measured in tokens (T4.3).
// The runnable queue is FIFO; the front request runs until it has received at
// least `quantum` tokens of service in the current turn, then it is moved to the
// tail and its counter is reset. Steps are atomic, so a turn may exceed the quantum
// by less than one step (e.g. quantum 3, step 2 -> turns of 4 tokens).
// New arrivals are appended at the tail; they are admitted before the expired
// request is re-queued, so they run before it.
#pragma once

#include <deque>

#include "policy.h"

namespace sched {

class RoundRobinPolicy final : public Policy {
public:
    explicit RoundRobinPolicy(double quantum);
    std::string name() const override { return "rr"; }
    void on_arrival(Request* r, double now) override;
    Request* pick_next(double now) override;
    void on_step_done(Request* r, double service, double now) override;
    void on_complete(Request* r, double now) override;
    size_t runnable_count() const override { return queue_.size(); }
    std::string state_summary() const override;

private:
    double quantum_;
    std::deque<Request*> queue_;  // front = current turn
};

}  // namespace sched
