#include "dispatcher.h"

#include <algorithm>
#include <chrono>
#include <deque>
#include <iomanip>
#include <set>
#include <sstream>
#include <stdexcept>
#include <thread>

namespace engine {

Dispatcher::Dispatcher(StepExecutor& exec, KvCachePool& pool, sched::Policy& policy, sched::DecisionLog* log)
    : exec_(exec), pool_(pool), policy_(policy), log_(log) {}

RunSummary Dispatcher::run(std::vector<InferenceRequest>& reqs) {
    std::set<int> ids;
    for (const auto& r : reqs) {
        if (!ids.insert(r.id).second) throw std::runtime_error("dispatcher: duplicate request id " + std::to_string(r.id));
        if (r.prompt.empty()) throw std::runtime_error("dispatcher: request " + std::to_string(r.id) + " has an empty prompt");
        if (r.max_new_tokens < 1) throw std::runtime_error("dispatcher: max_new_tokens must be >= 1");
        if (r.context_needed() > pool_.max_ctx())
            throw std::runtime_error("dispatcher: request " + std::to_string(r.id) + " needs " +
                                     std::to_string(r.context_needed()) + " positions > max_ctx " +
                                     std::to_string(pool_.max_ctx()));
    }
    // Arrival order (stable: equal arrival times keep the input order).
    std::vector<InferenceRequest*> order;
    for (auto& r : reqs) order.push_back(&r);
    std::stable_sort(order.begin(), order.end(),
                     [](const InferenceRequest* a, const InferenceRequest* b) { return a->arrival_time < b->arrival_time; });

    using clk = std::chrono::steady_clock;
    const auto start = clk::now();
    auto now = [&] { return std::chrono::duration<double>(clk::now() - start).count(); };

    RunSummary sum;
    sum.policy = policy_.name();
    sum.n_requests = (int)reqs.size();
    steps_.clear();
    std::deque<InferenceRequest*> waiting;  // arrived, no KV slot yet
    size_t next_arrival = 0, done = 0;
    int prev_id = -1;

    while (done < reqs.size()) {
        double t = now();
        while (next_arrival < order.size() && order[next_arrival]->arrival_time <= t)
            waiting.push_back(order[next_arrival++]);
        while (!waiting.empty()) {
            const int slot = pool_.acquire();
            if (slot < 0) break;  // pool exhausted: keep waiting (no failure)
            InferenceRequest* r = waiting.front();
            waiting.pop_front();
            r->kv_slot = slot;
            r->t_admit = t;
            r->phase = Phase::Prefill;
            policy_.on_arrival(r, t);
        }

        auto* r = static_cast<InferenceRequest*>(policy_.pick_next(t));
        if (log_) log_->record(t, policy_, r);
        if (!r) {
            if (!waiting.empty()) throw std::logic_error("dispatcher: requests waiting but nothing runnable");
            if (next_arrival >= order.size()) throw std::logic_error("dispatcher: no runnable request and no arrivals left");
            sum.idle_waits++;
            std::this_thread::sleep_until(start + std::chrono::duration_cast<clk::duration>(
                                                      std::chrono::duration<double>(order[next_arrival]->arrival_time)));
            continue;
        }
        if (prev_id >= 0 && prev_id != r->id) sum.switches++;
        prev_id = r->id;
        if (r->t_first_run < 0) r->t_first_run = t;

        const StepResult res = exec_.run_step(*r);
        const double t_end = now();
        r->busy_s += t_end - t;
        if (r->t_first_token < 0 && !r->generated.empty()) r->t_first_token = t_end;
        steps_.push_back({t, t_end, r->id, res.prefill, res.tokens_processed, res.tokens_generated, r->kv_len(),
                          (int)policy_.runnable_count()});
        policy_.on_step_done(r, res.tokens_processed, t_end);
        if (res.finished) {
            r->t_complete = t_end;
            policy_.on_complete(r, t_end);
            pool_.release(r->kv_slot);
            r->kv_slot = -1;
            ++done;
        }
    }

    double first_arrival = order.empty() ? 0 : order.front()->arrival_time, last = 0;
    for (const auto& r : reqs) {
        sum.prompt_tokens += (long)r.prompt.size();
        sum.generated_tokens += (long)r.generated.size();
        sum.busy_s += r.busy_s;
        last = std::max(last, r.t_complete);
    }
    sum.steps = (long)steps_.size();
    sum.makespan_s = last - first_arrival;
    sum.throughput_tok_s = sum.makespan_s > 0 ? sum.generated_tokens / sum.makespan_s : 0;
    return sum;
}

// ---- output -------------------------------------------------------------------

void write_requests_csv(std::ostream& out, const std::vector<InferenceRequest>& reqs) {
    out << std::setprecision(9);
    out << "id,arrival_s,admit_s,first_run_s,first_token_s,complete_s,queue_wait_s,ttft_s,latency_s,"
           "prompt_tokens,generated_tokens,decode_tok_s,steps,preemptions,service,busy_s,weight,slice,"
           "final_vruntime,output_ids\n";
    for (const auto& r : reqs) {
        const double ttft = r.t_first_token - r.arrival_time;
        const double latency = r.t_complete - r.arrival_time;
        const double decode_time = r.t_complete - r.t_first_token;
        const double decode_tps = (r.generated.size() > 1 && decode_time > 0) ? (r.generated.size() - 1) / decode_time : 0;
        out << r.id << ',' << r.arrival_time << ',' << r.t_admit << ',' << r.t_first_run << ',' << r.t_first_token
            << ',' << r.t_complete << ',' << (r.t_first_run - r.arrival_time) << ',' << ttft << ',' << latency << ','
            << r.prompt.size() << ',' << r.generated.size() << ',' << decode_tps << ',' << r.steps << ','
            << r.preemptions << ',' << r.service << ',' << r.busy_s << ',' << r.weight << ',' << r.slice << ','
            << r.vruntime << ',';
        for (size_t i = 0; i < r.generated.size(); ++i) out << (i ? " " : "") << r.generated[i];
        out << '\n';
    }
}

void write_steps_csv(std::ostream& out, const std::vector<StepRecord>& steps) {
    out << std::setprecision(9);
    out << "t_start,t_end,request_id,kind,tokens_processed,tokens_generated,kv_len_after,runnable\n";
    for (const auto& s : steps)
        out << s.t_start << ',' << s.t_end << ',' << s.request_id << ',' << (s.prefill ? "prefill" : "decode") << ','
            << s.tokens_processed << ',' << s.tokens_generated << ',' << s.kv_len_after << ',' << s.runnable << '\n';
}

std::string summary_json(const RunSummary& s) {
    std::ostringstream j;
    j << std::setprecision(9) << "{\"policy\":\"" << s.policy << "\",\"n_requests\":" << s.n_requests << ",\"makespan_s\":" << s.makespan_s
      << ",\"prompt_tokens\":" << s.prompt_tokens << ",\"generated_tokens\":" << s.generated_tokens
      << ",\"steps\":" << s.steps << ",\"switches\":" << s.switches << ",\"idle_waits\":" << s.idle_waits
      << ",\"busy_s\":" << s.busy_s << ",\"throughput_tok_s\":" << s.throughput_tok_s << "}";
    return j.str();
}

}  // namespace engine
