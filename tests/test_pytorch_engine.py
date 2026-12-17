"""Tests for PyTorch step-level inference engine & KV cache manager (M2-M3).

Validates:
1. Exact greedy token parity against Hugging Face ``model.generate(do_sample=False)``
   across multiple prefill chunk sizes and decode step sizes on BOTH Qwen2 and Qwen3.
2. Edge cases: max_new_tokens=1, chunk_size larger than prompt, chunk_size=1.
3. Exact KV cache byte accounting and VRAM budget MemoryError enforcement.
4. Dispatcher execution with MockInferenceBackend.
"""
from __future__ import annotations

import pytest

from engine.dispatcher import Dispatcher
from engine.kv_cache import estimate_kv_bytes_per_token, kv_cache_nbytes, kv_cache_seq_len
from engine.mock_backend import MockInferenceBackend
from engine.pytorch_backend import PyTorchStepBackend
from engine.request import InferenceRequest, RequestState


def _synthetic_cfg(arch: str = "qwen2", **overrides) -> dict:
    cfg = {
        "model_id": f"synthetic-tiny-{arch}",
        "synthetic": True,
        "architecture": arch,
        "seed": 123,
        "vocab_size": 128,
        "hidden_size": 32,
        "intermediate_size": 64,
        "num_hidden_layers": 2,
        "num_attention_heads": 4,
        "num_key_value_heads": 2,
        "head_dim": 8,
        "dtype": "float32",
        "max_seq_len": 256,
        "eos_token_id": 0,
    }
    cfg.update(overrides)
    return cfg


@pytest.mark.parametrize("arch", ["qwen2", "qwen3"])
@pytest.mark.parametrize("chunk_size,decode_n", [(64, 1), (5, 3), (1, 7), (16, 16)])
def test_step_engine_matches_model_generate_exactly(arch: str, chunk_size: int, decode_n: int):
    """Chunked prefill + step decode must match model.generate(do_sample=False) token-for-token."""
    backend = PyTorchStepBackend(device="cpu", sync_after_step=False, ignore_eos=True)
    backend.load_model(_synthetic_cfg(arch=arch, eos_token_id=None))

    prompt_ids = [5, 12, 33, 47, 8, 91, 22, 64, 19, 77, 11, 55, 3]
    max_new = 14

    ref_tokens = backend.generate_reference(prompt_ids, max_new_tokens=max_new)
    assert len(ref_tokens) == max_new

    req = InferenceRequest(
        request_id=f"req-{arch}-{chunk_size}-{decode_n}",
        prompt_text="",
        prompt_token_ids=list(prompt_ids),
        max_new_tokens=max_new,
    )

    while not req.is_finished:
        backend.run_step(req, prefill_chunk_size=chunk_size, decode_tokens=decode_n)

    assert req.state == RequestState.COMPLETED
    assert len(req.generated_token_ids) == max_new
    assert req.generated_token_ids == ref_tokens
    # KV cache holds prompt + (generated - 1) tokens (last generated token is not fed back)
    expected_kv_len = len(prompt_ids) + max(0, len(ref_tokens) - 1)
    assert kv_cache_seq_len(req.kv_cache) == expected_kv_len
    backend.free_kv_cache(req)
    assert backend.kv_manager.active_requests == 0


def test_max_new_tokens_one_completes_on_prefill():
    backend = PyTorchStepBackend(device="cpu", sync_after_step=False)
    backend.load_model(_synthetic_cfg(arch="qwen2"))
    prompt_ids = [4, 15, 29, 41, 7]

    ref = backend.generate_reference(prompt_ids, max_new_tokens=1)
    req = InferenceRequest("r1", "", prompt_token_ids=list(prompt_ids), max_new_tokens=1)
    res = backend.prefill_chunk(req, chunk_size=16)

    assert res.completed is True
    assert req.decode_steps == 0
    assert req.generated_token_ids == ref
    backend.free_kv_cache(req)


def test_kv_cache_byte_accounting_matches_formula():
    cfg = _synthetic_cfg(
        arch="qwen3", num_hidden_layers=3, num_key_value_heads=2, head_dim=8, eos_token_id=None
    )
    backend = PyTorchStepBackend(device="cpu", sync_after_step=False, ignore_eos=True)
    backend.load_model(cfg)

    prompt_ids = [2, 3, 4, 5, 6, 7, 8, 9]
    req = InferenceRequest("kv-test", "", prompt_token_ids=prompt_ids, max_new_tokens=5)
    backend.prefill_chunk(req, chunk_size=8)

    bytes_per_tok = estimate_kv_bytes_per_token(
        num_layers=3, num_kv_heads=2, head_dim=8, dtype_bytes=4
    )
    assert kv_cache_nbytes(req.kv_cache) == len(prompt_ids) * bytes_per_tok

    backend.decode_step(req, n_tokens=4)
    # Prefill cached 8 prompt tokens (produced gen[0]); 4 decode steps feed gen[0..3] -> 12 cached tokens
    assert kv_cache_seq_len(req.kv_cache) == len(prompt_ids) + 4
    assert kv_cache_nbytes(req.kv_cache) == (len(prompt_ids) + 4) * bytes_per_tok

    backend.free_kv_cache(req)
    assert backend.kv_manager.total_kv_bytes() == 0


def test_kv_cache_budget_raises_memory_error():
    # Tight limit: allow only 10 tokens total
    bytes_per_tok = estimate_kv_bytes_per_token(num_layers=2, num_kv_heads=2, head_dim=8, dtype_bytes=4)
    tiny_gb = (10 * bytes_per_tok) / (1024 ** 3)
    backend = PyTorchStepBackend(device="cpu", sync_after_step=False)
    backend.load_model(_synthetic_cfg(arch="qwen2", max_kv_cache_gb=tiny_gb))

    req = InferenceRequest("oom-req", "", prompt_token_ids=list(range(1, 21)), max_new_tokens=4)
    with pytest.raises(MemoryError, match="KV cache budget exceeded"):
        backend.prefill_chunk(req, chunk_size=20)
    backend.free_kv_cache(req)


class _StubRoundRobinPolicy:
    """Minimal policy stub to test Dispatcher independently of scheduler/."""

    name = "stub_rr"

    def __init__(self, quantum: int = 3) -> None:
        self.quantum = quantum
        self.queue: list[InferenceRequest] = []

    def on_arrival(self, request: InferenceRequest) -> None:
        self.queue.append(request)

    def pick_next(self):
        return (self.queue[0], self.quantum) if self.queue else None

    def on_step_done(self, request: InferenceRequest, tokens_run: int, phase: str) -> None:
        if self.queue and self.queue[0] is request:
            self.queue.append(self.queue.pop(0))

    def on_complete(self, request: InferenceRequest) -> None:
        self.queue = [r for r in self.queue if r is not request]

    def snapshot_state(self, request=None) -> dict:
        return {"vruntime": 0.0, "virtual_deadline": 0.0, "lag": 0.0, "avg_vruntime": 0.0}


def test_dispatcher_with_mock_backend_tracks_preemptions_and_metrics():
    backend = MockInferenceBackend(vocab_size=128)
    backend.load_model({"model_id": "mock-test"})
    policy = _StubRoundRobinPolicy(quantum=4)
    dispatcher = Dispatcher(backend=backend, policy=policy, prefill_chunk_size=8, max_concurrency=4)

    reqs = [
        InferenceRequest(f"r{i}", f"hello prompt number {i} with some text", max_new_tokens=10)
        for i in range(4)
    ]
    result = dispatcher.run(reqs)

    assert result.failed_requests == 0
    assert all(r.state == RequestState.COMPLETED for r in result.requests)
    assert all(r.num_generated == 10 for r in result.requests)
    assert all(r.ttft_s is not None and r.ttft_s >= 0 for r in result.requests)
    assert all(r.latency_s is not None and r.latency_s >= r.ttft_s for r in result.requests)
    assert result.total_preemptions > 0
    assert len(result.decisions) == result.total_steps
    assert backend.memory_stats()["active_kv_requests"] == 0.0


def test_context_limit_is_not_eos():
    backend = PyTorchStepBackend(device="cpu", ignore_eos=True)
    backend.load_model(_synthetic_cfg(arch="qwen2", max_seq_len=4))
    req = InferenceRequest("limited", "", prompt_token_ids=[2, 3, 4], max_new_tokens=8)
    backend.run_step(req, 3, 8)
    result = backend.run_step(req, 3, 8)
    assert result.completed and req.context_limit_reached and not req.eos_reached
    assert req.remaining_decode_tokens == 0
    backend.free_kv_cache(req)


def test_cuda_oom_releases_request_and_continues(monkeypatch):
    import torch
    from scheduler import FIFOPolicy

    backend = PyTorchStepBackend(device="cpu", ignore_eos=True)
    backend.load_model(_synthetic_cfg(arch="qwen2"))
    original = backend._forward_tokens

    def fail_once(*args):
        monkeypatch.setattr(backend, "_forward_tokens", original)
        raise torch.cuda.OutOfMemoryError("simulated")

    monkeypatch.setattr(backend, "_forward_tokens", fail_once)
    requests = [InferenceRequest(str(i), "", prompt_token_ids=[4, 5], max_new_tokens=2)
                for i in range(2)]
    result = Dispatcher(backend, FIFOPolicy()).run(requests)
    assert result.failed_requests == 1
    assert "CUDA OOM" in requests[0].error
    assert requests[1].state == RequestState.COMPLETED
    assert backend.kv_manager.active_requests == 0
