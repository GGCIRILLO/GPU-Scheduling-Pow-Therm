// cfs.h - CFS-like proportional-share policy (T4.4).
//
// Request-level re-implementation of the ideas of the Linux CFS (not the kernel
// scheduler). Service is measured in tokens; weight 1.0 is the default share.
//   vruntime_i += service * (1 / weight_i)      (heavier requests age slower)
//   pick: runnable request with the smallest vruntime (ties: earlier arrival)
//   min_vruntime: monotonic lower bound of the runnable vruntimes; a new arrival is
//     placed at max(vruntime, min_vruntime) so it cannot monopolise the device by
//     starting from 0 (no START_DEBIT penalty).
// Preemption of the current request (mirrors check_preempt_tick):
//   ideal = max(min_granularity, sched_latency * w_cur / sum(w_runnable))
//   ran = service since it was picked
//   ran <  min_granularity                     -> keep running
//   ran >= ideal                               -> re-pick smallest vruntime
//   otherwise, preempt only if vruntime_cur - min(vruntime_others) > ideal
#pragma once

#include <vector>

#include "policy.h"

namespace sched {

class CfsPolicy final : public Policy {
public:
    CfsPolicy(double min_granularity, double sched_latency);
    std::string name() const override { return "cfs"; }
    void on_arrival(Request* r, double now) override;
    Request* pick_next(double now) override;
    void on_step_done(Request* r, double service, double now) override;
    void on_complete(Request* r, double now) override;
    size_t runnable_count() const override { return runnable_.size(); }
    std::string state_summary() const override;

    double min_vruntime() const { return min_vruntime_; }
    double ideal_slice(const Request* r) const;

private:
    Request* leftmost(const Request* exclude) const;  // smallest (vruntime, seq)
    void update_min_vruntime();

    double min_gran_, latency_;
    double min_vruntime_ = 0.0;
    std::vector<Request*> runnable_;  // includes the current request
    Request* current_ = nullptr;
};

}  // namespace sched
