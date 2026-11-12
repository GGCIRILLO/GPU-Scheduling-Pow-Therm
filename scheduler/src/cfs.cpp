#include "cfs.h"

#include <algorithm>
#include <sstream>
#include <stdexcept>

namespace sched {

CfsPolicy::CfsPolicy(double min_granularity, double sched_latency)
    : min_gran_(min_granularity), latency_(sched_latency) {
    if (!(min_gran_ > 0) || !(latency_ > 0)) throw std::invalid_argument("cfs: granularity/latency must be > 0");
}

static bool before(const Request* a, const Request* b) {
    return a->vruntime < b->vruntime || (a->vruntime == b->vruntime && a->arrival_seq < b->arrival_seq);
}

Request* CfsPolicy::leftmost(const Request* exclude) const {
    Request* best = nullptr;
    for (Request* r : runnable_)
        if (r != exclude && (!best || before(r, best))) best = r;
    return best;
}

void CfsPolicy::update_min_vruntime() {
    if (const Request* l = leftmost(nullptr)) min_vruntime_ = std::max(min_vruntime_, l->vruntime);
}

double CfsPolicy::ideal_slice(const Request* r) const {
    double total_w = 0;
    for (const Request* x : runnable_) total_w += x->weight;
    return std::max(min_gran_, latency_ * r->weight / total_w);
}

void CfsPolicy::on_arrival(Request* r, double) {
    if (!(r->weight > 0)) throw std::invalid_argument("cfs: weight must be > 0");
    base_arrival(r);
    r->vruntime = std::max(r->vruntime, min_vruntime_);
    r->quantum_used = 0;
    runnable_.push_back(r);
}

Request* CfsPolicy::pick_next(double) {
    if (runnable_.empty()) return base_pick(current_ = nullptr);
    if (current_) {
        const double ran = current_->quantum_used;
        const double ideal = ideal_slice(current_);
        if (ran < min_gran_) return base_pick(current_);
        if (ran < ideal) {
            const Request* other = leftmost(current_);
            if (!other || current_->vruntime - other->vruntime <= ideal) return base_pick(current_);
        }
    }
    Request* next = leftmost(nullptr);
    next->quantum_used = 0;  // a new slice starts (also when the current is re-picked)
    current_ = next;
    return base_pick(next);
}

void CfsPolicy::on_step_done(Request* r, double service, double) {
    base_step(r, service);
    r->vruntime += service / r->weight;
    r->quantum_used += service;
    update_min_vruntime();
}

void CfsPolicy::on_complete(Request* r, double) {
    auto it = std::find(runnable_.begin(), runnable_.end(), r);
    if (it == runnable_.end()) throw std::logic_error("cfs: on_complete for unknown request");
    runnable_.erase(it);
    if (current_ == r) current_ = nullptr;
    update_min_vruntime();
    base_complete(r);
}

std::string CfsPolicy::state_summary() const {
    std::ostringstream s;
    s << "min_vruntime=" << min_vruntime_ << ";cur=" << (current_ ? current_->id : -1) << ";rq=";
    for (size_t i = 0; i < runnable_.size(); ++i)
        s << (i ? "," : "") << runnable_[i]->id << ":" << runnable_[i]->vruntime;
    return s.str();
}

}  // namespace sched
