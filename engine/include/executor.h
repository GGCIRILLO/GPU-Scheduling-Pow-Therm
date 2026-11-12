// executor.h - Step API (T3.3): advance ONE request by one scheduling step.
//
//   prefill step: the next chunk of up to `prefill_chunk` prompt tokens (one forward
//                 call, matmul path). The last chunk also yields the first
//                 generated token (TTFT).
//   decode step : up to `decode_tokens` tokens, one forward call each (matvec path),
//                 stopping early at max_new_tokens or EOS.
// The step is synchronous: it returns after the backend has finished, so
// elapsed_ms is the wall time of the step (kernels + launch + copies).
#pragma once

#include "model.h"
#include "request.h"

namespace engine {

struct StepResult {
    bool prefill = false;
    int tokens_processed = 0;   // tokens pushed through the model (= scheduler service)
    int tokens_generated = 0;   // new output tokens
    double elapsed_ms = 0;
    bool finished = false;
};

class StepExecutor {
public:
    StepExecutor(Model& model, KvCachePool& pool, int prefill_chunk, int decode_tokens);
    StepResult run_step(InferenceRequest& r);
    int prefill_chunk() const { return prefill_chunk_; }
    int decode_tokens() const { return decode_tokens_; }

private:
    Model& model_;
    KvCachePool& pool_;
    int prefill_chunk_, decode_tokens_;
};

}  // namespace engine
