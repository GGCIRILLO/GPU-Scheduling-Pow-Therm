// dispatcher.h - Multi-request dispatcher loop (T3.4) and per-request metrics (T3.5).
//
// Loop (single host thread, one step on the GPU at a time):
//   1. requests whose arrival time has passed join the admission queue (FIFO);
//   2. while a KV slot is free, the oldest waiting request is admitted
//      (acquire slot, policy.on_arrival) -> at most `max_concurrent` in flight;
//   3. policy.pick_next() -> decision logged;  nothing runnable -> sleep until the
//      next arrival;
//   4. executor.run_step(r) (synchronous), policy.on_step_done(r, tokens_processed);
//   5. finished -> policy.on_complete(r), release the KV slot.
// Time is wall-clock seconds since run() started (steady_clock).
#pragma once

#include <functional>
#include <ostream>
#include <string>
#include <vector>

#include "decision_log.h"
#include "executor.h"
#include "model.h"
#include "policy.h"
#include "request.h"

namespace engine {

struct StepRecord {
    double t_start, t_end;
    int request_id;
    bool prefill;
    int tokens_processed, tokens_generated;
    int kv_len_after;
    int runnable;
};

struct RunSummary {
    std::string policy;
    int n_requests = 0;
    double makespan_s = 0;           // first arrival -> last completion
    long prompt_tokens = 0, generated_tokens = 0;
    long steps = 0, switches = 0, idle_waits = 0;
    double busy_s = 0;               // sum of step durations
    double throughput_tok_s = 0;     // generated tokens / makespan
};

class Dispatcher {
public:
    Dispatcher(StepExecutor& exec, KvCachePool& pool, sched::Policy& policy, sched::DecisionLog* log = nullptr);
    // Runs every request to completion. Requests must have unique ids and
    // context_needed() <= pool max_ctx (checked up front).
    RunSummary run(std::vector<InferenceRequest>& reqs);
    const std::vector<StepRecord>& steps() const { return steps_; }

private:
    StepExecutor& exec_;
    KvCachePool& pool_;
    sched::Policy& policy_;
    sched::DecisionLog* log_;
    std::vector<StepRecord> steps_;
};

// CSV writers (header + rows). Columns documented in docs/engine.md.
void write_requests_csv(std::ostream& out, const std::vector<InferenceRequest>& reqs);
void write_steps_csv(std::ostream& out, const std::vector<StepRecord>& steps);
std::string summary_json(const RunSummary& s);

}  // namespace engine
