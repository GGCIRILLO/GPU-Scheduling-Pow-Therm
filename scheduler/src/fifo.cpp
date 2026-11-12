#include "fifo.h"

#include <algorithm>
#include <sstream>
#include <stdexcept>

namespace sched {

void FifoPolicy::on_arrival(Request* r, double) {
    base_arrival(r);
    queue_.push_back(r);  // arrivals come in arrival order -> queue stays sorted
}

Request* FifoPolicy::pick_next(double) { return base_pick(queue_.empty() ? nullptr : queue_.front()); }

void FifoPolicy::on_step_done(Request* r, double service, double) { base_step(r, service); }

void FifoPolicy::on_complete(Request* r, double) {
    auto it = std::find(queue_.begin(), queue_.end(), r);
    if (it == queue_.end()) throw std::logic_error("fifo: on_complete for unknown request");
    queue_.erase(it);
    base_complete(r);
}

std::string FifoPolicy::state_summary() const {
    std::ostringstream s;
    s << "queue=";
    for (size_t i = 0; i < queue_.size(); ++i) s << (i ? "," : "") << queue_[i]->id;
    return s.str();
}

}  // namespace sched
