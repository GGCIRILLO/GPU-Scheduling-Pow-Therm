// eevdf.h - EEVDF: Earliest Eligible Virtual Deadline First (T4.5).
//
// Request-level re-implementation of the EEVDF algorithm (Stoica & Abdel-Wahab,
// 1995), following the structure of the Linux 6.6+ fair class. It is NOT the
// kernel scheduler. Service is measured in tokens, weight 1.0 = default share.
//   v_i      virtual runtime, v_i += service / w_i
//   V        virtual time = weighted average of v_i over runnable requests
//            (avg_vruntime); kept at its last value when the queue is empty
//   lag_i    = w_i * (V - v_i); sum of lags is 0 by construction
//   eligible <=> lag_i >= 0 <=> v_i <= V
//   d_i      virtual deadline = v_i + slice_i / w_i, set on arrival and renewed when
//            the request has consumed its slice (v_i >= d_i)
//   pick     eligible request with the earliest deadline (ties: earlier arrival)
//   arrival  placed with zero lag: v_i = V (a request cannot bank credit before
//            arriving and does not start with a debt)
//   run_to_parity (default on, like the Linux RUN_TO_PARITY feature): the current
//            request keeps running until its deadline is renewed (slice consumed),
//            which avoids switching every step.
// A smaller slice gives earlier deadlines -> lower latency, with the same long-run
// share (share depends only on weight).
#pragma once

#include <vector>

#include "policy.h"

namespace sched {

class EevdfPolicy final : public Policy {
public:
    EevdfPolicy(double default_slice, bool run_to_parity);
    std::string name() const override { return "eevdf"; }
    void on_arrival(Request* r, double now) override;
    Request* pick_next(double now) override;
    void on_step_done(Request* r, double service, double now) override;
    void on_complete(Request* r, double now) override;
    size_t runnable_count() const override { return runnable_.size(); }
    std::string state_summary() const override;

    double virtual_time() const;  // V
    double lag(const Request* r) const { return r->weight * (virtual_time() - r->vruntime); }
    bool eligible(const Request* r) const;

private:
    double slice_of(const Request* r) const { return r->slice > 0 ? r->slice : default_slice_; }

    double default_slice_;
    bool run_to_parity_;
    double last_v_ = 0.0;             // V when the queue became empty
    std::vector<Request*> runnable_;  // includes the current request
    Request* current_ = nullptr;
    double deadline_at_pick_ = 0.0;
};

}  // namespace sched
