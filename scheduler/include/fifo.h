// fifo.h - FIFO, run-to-completion (T4.2).
// Runnable requests are ordered by arrival (arrival_seq). pick_next() always
// returns the oldest runnable request, so once a request starts it runs until
// on_complete(): no preemption, maximal head-of-line blocking.
#pragma once

#include <deque>

#include "policy.h"

namespace sched {

class FifoPolicy final : public Policy {
public:
    std::string name() const override { return "fifo"; }
    void on_arrival(Request* r, double now) override;
    Request* pick_next(double now) override;
    void on_step_done(Request* r, double service, double now) override;
    void on_complete(Request* r, double now) override;
    size_t runnable_count() const override { return queue_.size(); }
    std::string state_summary() const override;

private:
    std::deque<Request*> queue_;  // arrival order; front = running / next
};

}  // namespace sched
