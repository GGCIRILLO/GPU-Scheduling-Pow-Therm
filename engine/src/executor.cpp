#include "executor.h"

#include <chrono>
#include <stdexcept>

namespace engine {

StepExecutor::StepExecutor(Model& model, KvCachePool& pool, int prefill_chunk, int decode_tokens)
    : model_(model), pool_(pool), prefill_chunk_(prefill_chunk), decode_tokens_(decode_tokens) {
    if (prefill_chunk_ <= 0 || prefill_chunk_ > model_.max_chunk())
        throw std::runtime_error("executor: prefill_chunk must be in [1, model max_chunk]");
    if (decode_tokens_ <= 0) throw std::runtime_error("executor: decode_tokens must be >= 1");
}

StepResult StepExecutor::run_step(InferenceRequest& r) {
    if (r.kv_slot < 0) throw std::runtime_error("run_step: request " + std::to_string(r.id) + " has no KV slot");
    if (r.done()) throw std::runtime_error("run_step: request " + std::to_string(r.id) + " already finished");
    KvSlot& kv = pool_.slot(r.kv_slot);
    if (kv.len != r.kv_len()) throw std::logic_error("run_step: KV length out of sync with request state");

    using clk = std::chrono::steady_clock;
    const auto t0 = clk::now();
    StepResult res;
    const int prompt_len = (int)r.prompt.size();
    if (r.prefilled < prompt_len) {
        res.prefill = true;
        r.phase = Phase::Prefill;
        const int n = std::min(prefill_chunk_, prompt_len - r.prefilled);
        const int next = model_.forward(kv, r.prompt.data() + r.prefilled, n, nullptr);
        r.prefilled += n;
        res.tokens_processed = n;
        if (r.prefilled == prompt_len) {  // logits of the last prompt token -> first output token
            r.generated.push_back(next);
            res.tokens_generated = 1;
        }
    } else {
        r.phase = Phase::Decode;
        for (int i = 0; i < decode_tokens_ && !r.done(); ++i) {
            const int next = model_.forward(kv, &r.generated.back(), 1, nullptr);
            r.generated.push_back(next);
            res.tokens_processed++;
            res.tokens_generated++;
        }
    }
    model_.backend().synchronize();
    res.elapsed_ms = std::chrono::duration<double, std::milli>(clk::now() - t0).count();
    res.finished = r.done();
    if (res.finished) r.phase = Phase::Finished;
    return res;
}

}  // namespace engine
