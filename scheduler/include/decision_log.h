// decision_log.h - CSV log of every scheduling decision (T4.7).
//
// One row per pick_next() call:
//   t, policy, chosen_id (-1 = idle), prev_id, switch (1 if chosen != prev and both
//   valid), runnable, chosen_service, chosen_vruntime, chosen_deadline, state
// `state` is Policy::state_summary(), quoted. The dispatcher (M3/M5) writes the file
// under results/raw/ (append-only, never overwritten).
#pragma once

#include <fstream>
#include <ostream>
#include <stdexcept>
#include <string>

#include "policy.h"

namespace sched {

class DecisionLog {
public:
    explicit DecisionLog(std::ostream& out) : out_(&out) { header(); }
    // Opens `path` for writing; refuses to overwrite an existing file (append-only rule).
    explicit DecisionLog(const std::string& path) {
        if (std::ifstream(path).good()) throw std::runtime_error("decision log exists, refusing to overwrite: " + path);
        file_.open(path);
        if (!file_) throw std::runtime_error("cannot open decision log " + path);
        out_ = &file_;
        header();
    }

    void record(double t, const Policy& p, const Request* chosen) {
        const int cid = chosen ? chosen->id : -1;
        const bool sw = chosen && prev_ >= 0 && cid != prev_;
        *out_ << t << ',' << p.name() << ',' << cid << ',' << prev_ << ',' << (sw ? 1 : 0) << ','
              << p.runnable_count() << ',' << (chosen ? chosen->service : 0.0) << ','
              << (chosen ? chosen->vruntime : 0.0) << ',' << (chosen ? chosen->deadline : 0.0) << ",\""
              << p.state_summary() << "\"\n";
        if (chosen) prev_ = cid;
        ++rows_;
        switches_ += sw ? 1 : 0;
    }
    long rows() const { return rows_; }
    long switches() const { return switches_; }

private:
    void header() {
        *out_ << "t,policy,chosen_id,prev_id,switch,runnable,chosen_service,chosen_vruntime,chosen_deadline,state\n";
    }
    std::ofstream file_;
    std::ostream* out_ = nullptr;
    int prev_ = -1;
    long rows_ = 0, switches_ = 0;
};

}  // namespace sched
