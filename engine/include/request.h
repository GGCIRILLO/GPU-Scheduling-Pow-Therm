// request.h - Inference request: scheduling state + generation state (T3.1).
//
// Extends sched::Request (id, arrival, weight, slice, vruntime, deadline, state,
// service, steps, preemptions) with what the engine needs to run it: prompt,
// generated tokens, KV slot, phase and timestamps. Policies only see the
// sched::Request part.
#pragma once

#include <algorithm>
#include <string>
#include <vector>

#include "policy.h"

namespace engine {

enum class Phase { Pending, Prefill, Decode, Finished };

inline const char* phase_name(Phase p) {
    switch (p) {
        case Phase::Pending: return "pending";
        case Phase::Prefill: return "prefill";
        case Phase::Decode: return "decode";
        default: return "finished";
    }
}

struct InferenceRequest : sched::Request {
    std::vector<int> prompt;      // token ids (BOS included by the tokenizer bridge)
    int max_new_tokens = 1;       // >= 1
    int eos = -1;                 // stop token (-1 = none)

    std::vector<int> generated;   // output tokens so far
    int prefilled = 0;            // prompt tokens already in the KV cache
    int kv_slot = -1;             // KvCachePool slot while admitted, else -1
    Phase phase = Phase::Pending;

    // Timestamps in seconds since the start of the run (-1 = not reached).
    // arrival_time (from sched::Request) is the scheduled arrival.
    double t_admit = -1;          // got a KV slot and became runnable
    double t_first_run = -1;      // first step started
    double t_first_token = -1;    // first generated token available (end of prefill)
    double t_complete = -1;
    double busy_s = 0;            // sum of the durations of its steps

    // Positions held in the KV cache: the prompt plus every generated token except
    // the last one (which has not been fed back yet).
    int kv_len() const { return prefilled + std::max(0, (int)generated.size() - 1); }
    // KV capacity needed to finish: prompt + max_new - 1.
    int context_needed() const { return (int)prompt.size() + max_new_tokens - 1; }
    bool done() const {
        return (int)generated.size() >= max_new_tokens || (!generated.empty() && generated.back() == eos);
    }
};

}  // namespace engine
