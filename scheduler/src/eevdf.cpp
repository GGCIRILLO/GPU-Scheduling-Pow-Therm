#include "eevdf.h"

#include <sstream>
#include <stdexcept>

namespace sched {

// Tolerance for the eligibility test: V is an average of sums of doubles, so a
// request whose v_i equals V mathematically may differ by rounding.
constexpr double kEps = 1e-9;

EevdfPolicy::EevdfPolicy(double default_slice, bool run_to_parity)
    : default_slice_(default_slice), run_to_parity_(run_to_parity) {
    if (!(default_slice_ > 0)) throw std::invalid_argument("eevdf: slice must be > 0");
}

double EevdfPolicy::virtual_time() const {
    if (runnable_.empty()) return last_v_;
    double wv = 0, w = 0;
    for (const Request* r : runnable_) {
        wv += r->weight * r->vruntime;
        w += r->weight;
    }
    return wv / w;
}

bool EevdfPolicy::eligible(const Request* r) const { return r->vruntime <= virtual_time() + kEps; }

void EevdfPolicy::on_arrival(Request* r, double) {
    if (!(r->weight > 0)) throw std::invalid_argument("eevdf: weight must be > 0");
    if (r->slice < 0) throw std::invalid_argument("eevdf: slice must be >= 0 (0 = default)");
    r->vruntime = virtual_time();  // zero lag; V computed before adding r
    r->deadline = r->vruntime + slice_of(r) / r->weight;
    r->quantum_used = 0;
    base_arrival(r);
    runnable_.push_back(r);
}

Request* EevdfPolicy::pick_next(double) {
    if (runnable_.empty()) return base_pick(current_ = nullptr);
    // RUN_TO_PARITY: deadline unchanged since the pick -> slice not consumed yet.
    if (run_to_parity_ && current_ && current_->deadline == deadline_at_pick_) return base_pick(current_);

    const double V = virtual_time();
    Request* best = nullptr;
    for (Request* r : runnable_) {
        if (r->vruntime > V + kEps) continue;  // not eligible (negative lag)
        if (!best || r->deadline < best->deadline ||
            (r->deadline == best->deadline && r->arrival_seq < best->arrival_seq))
            best = r;
    }
    if (!best) throw std::logic_error("eevdf: no eligible request (the min-vruntime one must be eligible)");
    if (best != current_) best->quantum_used = 0;
    current_ = best;
    deadline_at_pick_ = best->deadline;
    return base_pick(best);
}

void EevdfPolicy::on_step_done(Request* r, double service, double) {
    base_step(r, service);
    r->vruntime += service / r->weight;
    r->quantum_used += service;
    // Slice consumed: issue a new request of size slice (renew the deadline).
    if (r->vruntime >= r->deadline) r->deadline = r->vruntime + slice_of(r) / r->weight;
}

void EevdfPolicy::on_complete(Request* r, double) {
    bool found = false;
    for (size_t i = 0; i < runnable_.size(); ++i)
        if (runnable_[i] == r) {
            runnable_.erase(runnable_.begin() + (long)i);
            found = true;
            break;
        }
    if (!found) throw std::logic_error("eevdf: on_complete for unknown request");
    if (runnable_.empty()) last_v_ = r->vruntime;  // V of a single-request queue = its v
    if (current_ == r) current_ = nullptr;
    base_complete(r);
}

std::string EevdfPolicy::state_summary() const {
    std::ostringstream s;
    s << "V=" << virtual_time() << ";cur=" << (current_ ? current_->id : -1) << ";rq=";
    for (size_t i = 0; i < runnable_.size(); ++i) {
        const Request* r = runnable_[i];
        s << (i ? "," : "") << r->id << ":" << r->vruntime << "/" << r->deadline << (eligible(r) ? "e" : "n");
    }
    return s.str();
}

}  // namespace sched
