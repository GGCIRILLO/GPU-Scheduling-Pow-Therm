#include "rr.h"

#include <algorithm>
#include <sstream>
#include <stdexcept>

namespace sched {

RoundRobinPolicy::RoundRobinPolicy(double quantum) : quantum_(quantum) {
    if (!(quantum_ > 0)) throw std::invalid_argument("rr: quantum must be > 0");
}

void RoundRobinPolicy::on_arrival(Request* r, double) {
    base_arrival(r);
    r->quantum_used = 0;
    queue_.push_back(r);
}

Request* RoundRobinPolicy::pick_next(double) {
    if (queue_.empty()) return base_pick(nullptr);
    if (queue_.front()->quantum_used >= quantum_) {  // quantum expired: rotate
        Request* r = queue_.front();
        queue_.pop_front();
        r->quantum_used = 0;
        queue_.push_back(r);
    }
    return base_pick(queue_.front());
}

void RoundRobinPolicy::on_step_done(Request* r, double service, double) {
    base_step(r, service);
    r->quantum_used += service;
}

void RoundRobinPolicy::on_complete(Request* r, double) {
    auto it = std::find(queue_.begin(), queue_.end(), r);
    if (it == queue_.end()) throw std::logic_error("rr: on_complete for unknown request");
    queue_.erase(it);
    base_complete(r);
}

std::string RoundRobinPolicy::state_summary() const {
    std::ostringstream s;
    s << "quantum=" << quantum_ << ";queue=";
    for (size_t i = 0; i < queue_.size(); ++i) s << (i ? "," : "") << queue_[i]->id << ":" << queue_[i]->quantum_used;
    return s.str();
}

}  // namespace sched
