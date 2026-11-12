// model.h - Llama-style model description, weight file loader, forward pass (T2.1, T2.5).
//
// The weight file is produced by scripts/export_weights.py (see its docstring for
// the exact layout). All tensors are FP32, row-major; Linear weights are stored as
// [out_features, in_features], so y = x @ W^T.
#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "backend.h"

namespace engine {

constexpr int32_t kWeightMagic = 0x47505753;  // "GPWS"
constexpr int32_t kWeightVersion = 1;

struct ModelConfig {
    int dim = 0;          // hidden size (d_model)
    int hidden_dim = 0;   // FFN intermediate size
    int n_layers = 0;
    int n_heads = 0;
    int n_kv_heads = 0;   // == n_heads for MHA, < n_heads for GQA
    int vocab_size = 0;
    int max_seq_len = 0;  // limit stored in the file (model limit or export override)
    int tie_embeddings = 0;
    float rope_theta = 10000.0f;
    float rms_eps = 1e-5f;

    int head_dim() const { return dim / n_heads; }
    int kv_dim() const { return n_kv_heads * head_dim(); }
};

// Host-side copy of the whole weight file (one contiguous FP32 blob).
struct HostWeights {
    ModelConfig cfg;
    std::vector<float> blob;
};

// Reads header + tensors; throws std::runtime_error on any inconsistency
// (bad magic/version, truncated file, extra bytes, invalid dims).
HostWeights load_weights(const std::string& path);

// Pointers into a weight blob (host or device memory, depending on the backend).
struct LayerWeights {
    const float* attn_norm;  // [dim]
    const float* wq;         // [dim, dim]
    const float* wk;         // [kv_dim, dim]
    const float* wv;         // [kv_dim, dim]
    const float* wo;         // [dim, dim]
    const float* ffn_norm;   // [dim]
    const float* w_gate;     // [hidden, dim]
    const float* w_up;       // [hidden, dim]
    const float* w_down;     // [dim, hidden]
};

struct WeightView {
    const float* tok_emb;     // [vocab, dim]
    std::vector<LayerWeights> layers;
    const float* final_norm;  // [dim]
    const float* lm_head;     // [vocab, dim] (== tok_emb when tied)
};

// Computes tensor offsets for a blob starting at `base` (same order as the exporter).
WeightView make_weight_view(const ModelConfig& cfg, const float* base);
size_t expected_num_floats(const ModelConfig& cfg);

// One request's KV cache: K and V buffers [n_layers, max_ctx, kv_dim] in backend
// memory, plus the number of positions already stored (T3.2).
struct KvSlot {
    float* k = nullptr;
    float* v = nullptr;
    int len = 0;      // cached positions; the next token goes to position `len`
    int max_ctx = 0;
};

// Fixed pool of KV slots, preallocated once (T3.2). Each admitted request owns one
// slot until completion. acquire() returns -1 when every slot is in use, so the
// caller can keep the request waiting instead of failing. Construction checks free
// backend memory and throws a clear error if the pool does not fit.
class KvCachePool {
public:
    KvCachePool(Backend& be, const ModelConfig& cfg, int n_slots, int max_ctx);
    ~KvCachePool();
    KvCachePool(const KvCachePool&) = delete;
    KvCachePool& operator=(const KvCachePool&) = delete;

    int acquire();             // slot index, or -1 if exhausted
    void release(int slot);    // resets len to 0; throws on double release
    KvSlot& slot(int i);
    int capacity() const { return (int)slots_.size(); }
    int in_use() const;
    int max_ctx() const { return max_ctx_; }
    static size_t bytes_per_slot(const ModelConfig& cfg, int max_ctx);

private:
    Backend& be_;
    int max_ctx_;
    std::vector<KvSlot> slots_;
    std::vector<bool> used_;
};

// Llama forward pass on top of an abstract Backend. Owns the device copy of the
// weights and the activation buffers (shared by all requests: steps run one at a
// time); the KV cache is passed per call, so many requests can be interleaved.
class Model {
public:
    // max_chunk = max number of tokens per forward call (prefill chunk size).
    Model(Backend& be, const HostWeights& hw, int max_chunk);
    ~Model();
    Model(const Model&) = delete;
    Model& operator=(const Model&) = delete;

    // Runs `n` tokens at positions kv.len .. kv.len+n-1 and appends their K/V to `kv`.
    // n > 1 uses the matmul (prefill) path, n == 1 the matvec (decode) path.
    // Writes the logits of the LAST token into `logits_host` (vocab floats) if
    // non-null and returns argmax (greedy next token).
    int forward(KvSlot& kv, const int* tokens_host, int n, float* logits_host);

    const ModelConfig& config() const { return cfg_; }
    int max_chunk() const { return max_chunk_; }
    Backend& backend() { return be_; }

private:
    void linear(float* out, const float* x, const float* w, int n, int out_f, int in_f);

    Backend& be_;
    ModelConfig cfg_;
    int max_chunk_;
    float* d_weights_ = nullptr;
    WeightView w_;
    // Activations sized for max_chunk tokens.
    float *x_, *h_, *q_, *att_, *ffn_g_, *ffn_u_, *logits_;
    int* d_tokens_ = nullptr;
    int* d_argmax_ = nullptr;
};

}  // namespace engine
