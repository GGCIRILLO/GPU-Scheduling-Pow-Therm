// factory.cpp - make_policy() by name (T4.1). Policies register here as they land.
#include <stdexcept>

#include "fifo.h"
#include "rr.h"
#include "policy.h"

namespace sched {

std::unique_ptr<Policy> make_policy(const std::string& name, const PolicyConfig& cfg) {
    if (name == "fifo") return std::make_unique<FifoPolicy>();
    if (name == "rr") return std::make_unique<RoundRobinPolicy>(cfg.rr_quantum);
    throw std::invalid_argument("unknown policy '" + name + "'");
}

std::vector<std::string> available_policies() { return {"fifo", "rr"}; }

}  // namespace sched
