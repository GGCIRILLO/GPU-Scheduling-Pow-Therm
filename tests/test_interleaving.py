"""Multi-request interleaving correctness tests (T3.6 / M3+M4).

Verifies that running 8 concurrent requests interleaved under FIFO, Round Robin,
CFS-like, and EEVDF produces bit-for-bit identical generated token sequences for
every single request compared to sequential Hugging Face ``model.generate()``,
proving complete per-request KV-cache isolation on BOTH Qwen2 and Qwen3.
"""
from __future__ import annotations

import pytest

from engine.dispatcher import Dispatcher
from engine.pytorch_backend import PyTorchStepBackend
from engine.request import InferenceRequest, RequestState
from scheduler import create_policy


def _tiny_model_cfg(arch: str) -> dict:
    return {
        "model_id": f"synthetic-tiny-{arch}",
        "synthetic": True,
        "architecture": arch,
        "seed": 77,
        "vocab_size": 128,
        "hidden_size": 32,
        "intermediate_size": 64,
        "num_hidden_layers": 2,
        "num_attention_heads": 4,
        "num_key_value_heads": 2,
        "head_dim": 8,
        "dtype": "float32",
        "max_seq_len": 256,
        "eos_token_id": None,
    }


@pytest.mark.parametrize("arch", ["qwen2", "qwen3"])
def test_8_requests_interleaved_match_sequential_generate_across_all_policies(arch: str):
    backend = PyTorchStepBackend(device="cpu", sync_after_step=False, ignore_eos=True)
    backend.load_model(_tiny_model_cfg(arch))

    # 8 distinct requests with varied prompt lengths, output lengths, weights, and EEVDF slices
    specs = [
        (f"req_{i}", [((i * 13 + j * 7) % 120) + 2 for j in range(6 + (i % 5) * 4)], 5 + (i % 4) * 3,
         [1.0, 2.0, 1.0, 4.0, 1.0, 2.0, 1.0, 3.0][i],
         [4, 8, 4, 12, 8, 4, 12, 8][i])
        for i in range(8)
    ]

    # Reference outputs from HF model.generate(do_sample=False)
    ref_outputs = {
        rid: backend.generate_reference(prompt_ids, max_new_tokens=max_new)
        for rid, prompt_ids, max_new, _, _ in specs
    }

    sched_cfg = {
        "fifo": {"step_tokens": 3},
        "round_robin": {"quantum_tokens": 3},
        "power_shaping_rr": {
            "decode_quantum_tokens": 3,
            "prefill_chunk_size": 5,
            "window_ms": 500.0,
            "prefill_density_threshold": 0.30,
            "bootstrap_enabled": True,
            "bootstrap_max_prefill_burst": 4,
            "symmetric_round_pacing": True,
        },
        "cfs": {"base_weight": 1024.0, "min_granularity_tokens": 3, "prefill_token_cost": 0.25},
        "eevdf": {"base_weight": 1024.0, "default_slice_tokens": 4, "min_granularity_tokens": 2, "prefill_token_cost": 0.25},
    }

    rr_step_seqs: dict[str, list[tuple[str, int, int]]] = {}
    for policy_name in ("fifo", "rr", "ps_rr", "cfs", "eevdf"):
        reqs = [
            InferenceRequest(
                request_id=rid,
                prompt_text="",
                prompt_token_ids=list(prompt_ids),
                max_new_tokens=max_new,
                weight=weight,
                slice_tokens=slice_toks,
            )
            for rid, prompt_ids, max_new, weight, slice_toks in specs
        ]
        policy = create_policy(policy_name, sched_cfg)
        dispatcher = Dispatcher(
            backend=backend,
            policy=policy,
            prefill_chunk_size=5,
            max_concurrency=8,
            real_time_arrivals=False,
        )
        res = dispatcher.run(reqs)

        assert res.failed_requests == 0, f"{policy_name} had failures"
        assert backend.kv_manager.active_requests == 0, f"{policy_name} leaked KV cache"

        if policy_name == "fifo":
            assert res.total_preemptions == 0
        else:
            assert res.total_preemptions > 0, f"{policy_name} should interleave concurrent requests"

        for r in res.requests:
            assert r.state == RequestState.COMPLETED
            assert r.generated_token_ids == ref_outputs[r.request_id], (
                f"Output mismatch on {arch}/{policy_name}/{r.request_id}"
            )

        if policy_name == "rr":
            for r in res.requests:
                rr_step_seqs[r.request_id] = [
                    (d.phase, d.tokens_processed, d.tokens_generated)
                    for d in res.decisions
                    if d.request_id == r.request_id
                ]
        elif policy_name == "ps_rr":
            # PS-RR must conserve exact per-request (phase, tokens_processed, tokens_generated) steps vs RR
            for r in res.requests:
                ps_seq = [
                    (d.phase, d.tokens_processed, d.tokens_generated)
                    for d in res.decisions
                    if d.request_id == r.request_id
                ]
                assert ps_seq == rr_step_seqs[r.request_id], (
                    f"Per-request step sequence mismatch on {arch}/{r.request_id}"
                )
