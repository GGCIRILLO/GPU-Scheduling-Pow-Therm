// model.cpp - Weight loading and the single-request Llama forward pass (T2.1, T2.5).
#include "model.h"

#include <cstdio>
#include <cstring>
#include <fstream>
#include <stdexcept>
#include <string>

namespace engine {

namespace {
#pragma pack(push, 1)
struct FileHeader {
    int32_t magic, version, dim, hidden_dim, n_layers, n_heads, n_kv_heads, vocab_size,
        max_seq_len, dtype, tie_embeddings, reserved;
    float rope_theta, rms_eps;
};
#pragma pack(pop)
static_assert(sizeof(FileHeader) == 56, "header must match scripts/export_weights.py (<12i2f)");

void fail(const std::string& msg) { throw std::runtime_error("load_weights: " + msg); }
}  // namespace

size_t expected_num_floats(const ModelConfig& c) {
    const size_t d = c.dim, h = c.hidden_dim, kv = c.kv_dim(), v = c.vocab_size;
    size_t per_layer = d + d * d + 2 * kv * d + d * d + d + 3 * h * d;
    return v * d + c.n_layers * per_layer + d + (c.tie_embeddings ? 0 : v * d);
}

HostWeights load_weights(const std::string& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) fail("cannot open " + path);
    const size_t file_size = static_cast<size_t>(f.tellg());
    f.seekg(0);
    FileHeader hd{};
    if (file_size < sizeof(hd) || !f.read(reinterpret_cast<char*>(&hd), sizeof(hd)))
        fail("file too small for header");
    if (hd.magic != kWeightMagic) fail("bad magic (not an export_weights.py file)");
    if (hd.version != kWeightVersion) fail("unsupported version " + std::to_string(hd.version));
    if (hd.dtype != 0) fail("only dtype 0 (fp32) is supported");

    HostWeights hw;
    ModelConfig& c = hw.cfg;
    c.dim = hd.dim;
    c.hidden_dim = hd.hidden_dim;
    c.n_layers = hd.n_layers;
    c.n_heads = hd.n_heads;
    c.n_kv_heads = hd.n_kv_heads;
    c.vocab_size = hd.vocab_size;
    c.max_seq_len = hd.max_seq_len;
    c.tie_embeddings = hd.tie_embeddings;
    c.rope_theta = hd.rope_theta;
    c.rms_eps = hd.rms_eps;
    if (c.dim <= 0 || c.n_heads <= 0 || c.n_kv_heads <= 0 || c.n_layers <= 0 || c.vocab_size <= 0 ||
        c.hidden_dim <= 0 || c.max_seq_len <= 0)
        fail("non-positive dimension in header");
    if (c.dim % c.n_heads != 0) fail("dim not divisible by n_heads");
    if (c.n_heads % c.n_kv_heads != 0) fail("n_heads not divisible by n_kv_heads");
    if (c.head_dim() % 2 != 0) fail("head_dim must be even for RoPE");

    const size_t n = expected_num_floats(c);
    if (file_size != sizeof(hd) + n * sizeof(float))
        fail("size mismatch: file " + std::to_string(file_size) + " B, expected " +
             std::to_string(sizeof(hd) + n * sizeof(float)) + " B");
    hw.blob.resize(n);
    if (!f.read(reinterpret_cast<char*>(hw.blob.data()), n * sizeof(float))) fail("truncated tensors");
    return hw;
}

WeightView make_weight_view(const ModelConfig& c, const float* base) {
    const size_t d = c.dim, h = c.hidden_dim, kv = c.kv_dim(), v = c.vocab_size;
    const float* p = base;
    auto take = [&p](size_t count) {
        const float* r = p;
        p += count;
        return r;
    };
    WeightView w;
    w.tok_emb = take(v * d);
    w.layers.resize(c.n_layers);
    for (auto& L : w.layers) {
        L.attn_norm = take(d);
        L.wq = take(d * d);
        L.wk = take(kv * d);
        L.wv = take(kv * d);
        L.wo = take(d * d);
        L.ffn_norm = take(d);
        L.w_gate = take(h * d);
        L.w_up = take(h * d);
        L.w_down = take(d * h);
    }
    w.final_norm = take(d);
    w.lm_head = c.tie_embeddings ? w.tok_emb : take(v * d);
    return w;
}

Model::Model(Backend& be, const HostWeights& hw, int max_ctx, int max_chunk)
    : be_(be), cfg_(hw.cfg), max_ctx_(max_ctx), max_chunk_(max_chunk) {
    if (max_ctx_ <= 0 || max_ctx_ > cfg_.max_seq_len)
        throw std::runtime_error("max_ctx must be in [1, " + std::to_string(cfg_.max_seq_len) + "]");
    if (max_chunk_ <= 0 || max_chunk_ > max_ctx_) max_chunk_ = max_ctx_;

    const size_t d = cfg_.dim, kv = cfg_.kv_dim(), h = cfg_.hidden_dim, c = max_chunk_;
    const size_t weight_bytes = hw.blob.size() * sizeof(float);
    const size_t kv_bytes = 2 * (size_t)cfg_.n_layers * max_ctx_ * kv * sizeof(float);
    const size_t act_bytes = (c * (3 * d + d + 2 * h) + cfg_.vocab_size) * sizeof(float);
    const size_t need = weight_bytes + kv_bytes + act_bytes;
    if (need > be_.free_memory())
        throw std::runtime_error("not enough " + std::string(be_.name()) + " memory: need " +
                                 std::to_string(need >> 20) + " MiB (weights " +
                                 std::to_string(weight_bytes >> 20) + ", KV " +
                                 std::to_string(kv_bytes >> 20) + "); reduce --max-ctx");

    d_weights_ = be_.alloc_floats(hw.blob.size());
    be_.copy_to_device(d_weights_, hw.blob.data(), weight_bytes);
    w_ = make_weight_view(cfg_, d_weights_);

    k_cache_ = be_.alloc_floats((size_t)cfg_.n_layers * max_ctx_ * kv);
    v_cache_ = be_.alloc_floats((size_t)cfg_.n_layers * max_ctx_ * kv);
    x_ = be_.alloc_floats(c * d);
    h_ = be_.alloc_floats(c * d);
    q_ = be_.alloc_floats(c * d);
    att_ = be_.alloc_floats(c * d);
    ffn_g_ = be_.alloc_floats(c * h);
    ffn_u_ = be_.alloc_floats(c * h);
    logits_ = be_.alloc_floats(cfg_.vocab_size);
    d_tokens_ = be_.alloc_ints(c);
    d_argmax_ = be_.alloc_ints(1);
}

Model::~Model() {
    for (void* p : {(void*)d_weights_, (void*)k_cache_, (void*)v_cache_, (void*)x_, (void*)h_,
                    (void*)q_, (void*)att_, (void*)ffn_g_, (void*)ffn_u_, (void*)logits_,
                    (void*)d_tokens_, (void*)d_argmax_})
        if (p) be_.free_bytes(p);
}

// y[n, out_f] = x[n, in_f] @ W^T. Decode (n == 1) is memory-bound -> matvec kernel;
// prefill (n > 1) is compute-bound -> tiled matmul kernel.
void Model::linear(float* out, const float* x, const float* w, int n, int out_f, int in_f) {
    if (n == 1)
        be_.matvec(out, x, w, out_f, in_f);
    else
        be_.matmul(out, x, w, n, out_f, in_f);
}

int Model::forward(const int* tokens_host, int n, int pos0, float* logits_host) {
    if (n <= 0 || n > max_chunk_) throw std::runtime_error("forward: n out of range [1, max_chunk]");
    if (pos0 != cached_len_) throw std::runtime_error("forward: pos0 must equal cached length");
    if (pos0 + n > max_ctx_) throw std::runtime_error("forward: context overflow (max_ctx)");
    for (int i = 0; i < n; ++i)
        if (tokens_host[i] < 0 || tokens_host[i] >= cfg_.vocab_size)
            throw std::runtime_error("forward: token id out of vocabulary");

    const int d = cfg_.dim, kv = cfg_.kv_dim(), hid = cfg_.hidden_dim, hd = cfg_.head_dim();
    be_.copy_to_device(d_tokens_, tokens_host, n * sizeof(int));
    be_.embedding(x_, w_.tok_emb, d_tokens_, n, d);

    for (int l = 0; l < cfg_.n_layers; ++l) {
        const LayerWeights& L = w_.layers[l];
        float* kc = k_cache_ + (size_t)l * max_ctx_ * kv;
        float* vc = v_cache_ + (size_t)l * max_ctx_ * kv;
        // --- attention block ---
        be_.rmsnorm(h_, x_, L.attn_norm, n, d, cfg_.rms_eps);
        linear(q_, h_, L.wq, n, d, d);
        // K and V are written straight into the cache rows pos0..pos0+n-1.
        linear(kc + (size_t)pos0 * kv, h_, L.wk, n, kv, d);
        linear(vc + (size_t)pos0 * kv, h_, L.wv, n, kv, d);
        be_.rope(q_, n, cfg_.n_heads, hd, pos0, cfg_.rope_theta);
        be_.rope(kc + (size_t)pos0 * kv, n, cfg_.n_kv_heads, hd, pos0, cfg_.rope_theta);
        be_.attention(att_, q_, kc, vc, n, pos0, cfg_.n_heads, cfg_.n_kv_heads, hd);
        linear(h_, att_, L.wo, n, d, d);
        be_.add_inplace(x_, h_, (size_t)n * d);
        // --- feed-forward block (SwiGLU) ---
        be_.rmsnorm(h_, x_, L.ffn_norm, n, d, cfg_.rms_eps);
        linear(ffn_g_, h_, L.w_gate, n, hid, d);
        linear(ffn_u_, h_, L.w_up, n, hid, d);
        be_.silu_mul(ffn_g_, ffn_g_, ffn_u_, (size_t)n * hid);
        linear(h_, ffn_g_, L.w_down, n, d, hid);
        be_.add_inplace(x_, h_, (size_t)n * d);
    }
    cached_len_ = pos0 + n;

    // Only the last position is needed for next-token prediction.
    const float* x_last = x_ + (size_t)(n - 1) * d;
    be_.rmsnorm(h_, x_last, w_.final_norm, 1, d, cfg_.rms_eps);
    be_.matvec(logits_, h_, w_.lm_head, cfg_.vocab_size, d);
    be_.argmax(d_argmax_, logits_, cfg_.vocab_size);

    int next = -1;
    be_.copy_to_host(&next, d_argmax_, sizeof(int));
    if (logits_host) be_.copy_to_host(logits_host, logits_, cfg_.vocab_size * sizeof(float));
    return next;
}

}  // namespace engine
