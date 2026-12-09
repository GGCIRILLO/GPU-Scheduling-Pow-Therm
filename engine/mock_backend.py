"""Deterministic mock inference backend for fast unit and pipeline testing."""
from __future__ import annotations

import hashlib
import time
from typing import Any

from engine.backend import InferenceBackend, StepResult
from engine.request import InferenceRequest, RequestState


class MockInferenceBackend(InferenceBackend):
    """Fast, deterministic step-level backend with optional simulated latency.

    Generates deterministic token IDs purely as a function of
    ``(prompt_token_ids, step_index)`` so multi-request interleaving invariance
    and harness/analysis pipelines can be tested in milliseconds without loading
    real model weights.
    """

    def __init__(
        self,
        vocab_size: int = 256,
        eos_token_id: int | None = 0,
        prefill_ms_per_token: float = 0.0,
        decode_ms_per_token: float = 0.0,
        kv_bytes_per_token: int = 36_864,
        max_kv_bytes: int | None = None,
    ) -> None:
        self._vocab_size = vocab_size
        self._eos_token_id = eos_token_id
        self._prefill_ms_per_token = prefill_ms_per_token
        self._decode_ms_per_token = decode_ms_per_token
        self._kv_bytes_per_token = kv_bytes_per_token
        self._max_kv_bytes = max_kv_bytes
        self._active_kv_tokens: dict[str, int] = {}
        self._model_id = "mock-llm"

    @property
    def backend_name(self) -> str:
        return "mock"

    @property
    def eos_token_id(self) -> int | None:
        return self._eos_token_id

    def load_model(self, model_cfg: dict[str, Any]) -> None:
        self._model_id = str(model_cfg.get("model_id", "mock-llm"))
        if "vocab_size" in model_cfg:
            self._vocab_size = int(model_cfg["vocab_size"])
        if "max_kv_cache_gb" in model_cfg and self._max_kv_bytes is None:
            self._max_kv_bytes = int(float(model_cfg["max_kv_cache_gb"]) * (1024 ** 3))

    def tokenize(self, text: str) -> list[int]:
        # Simple deterministic byte-level tokenization (avoids eos=0)
        raw = text.encode("utf-8")
        tokens = [1 + (b % max(1, self._vocab_size - 1)) for b in raw]
        return tokens if tokens else [1]

    def detokenize(self, token_ids: list[int]) -> str:
        return " ".join(str(t) for t in token_ids)

    def _next_token(self, prompt_ids: list[int], gen_index: int) -> int:
        h = hashlib.sha256(f"{prompt_ids}:{gen_index}".encode("utf-8")).digest()
        val = int.from_bytes(h[:4], "little")
        # Avoid accidental EOS so tests control exact generation length via max_new_tokens
        low = 1 if self._eos_token_id == 0 else 0
        span = max(1, self._vocab_size - low)
        tok = low + (val % span)
        if self._eos_token_id is not None and tok == self._eos_token_id:
            tok = (tok + 1) % self._vocab_size
        return tok

    def allocate_kv_cache(self, request: InferenceRequest) -> None:
        if request.request_id not in self._active_kv_tokens:
            self._active_kv_tokens[request.request_id] = 0
            request.kv_cache = {"tokens": 0}

    def free_kv_cache(self, request: InferenceRequest) -> None:
        self._active_kv_tokens.pop(request.request_id, None)
        request.kv_cache = None

    def _check_kv_budget(self, extra_tokens: int) -> None:
        if self._max_kv_bytes is None:
            return
        total_bytes = (sum(self._active_kv_tokens.values()) + extra_tokens) * self._kv_bytes_per_token
        if total_bytes > self._max_kv_bytes:
            raise MemoryError(
                f"KV cache budget exceeded: {total_bytes / (1024 ** 2):.2f} MiB > "
                f"{self._max_kv_bytes / (1024 ** 2):.2f} MiB"
            )

    def prefill_chunk(self, request: InferenceRequest, chunk_size: int) -> StepResult:
        if request.kv_cache is None:
            self.allocate_kv_cache(request)

        t0 = time.perf_counter()
        remaining = request.remaining_prefill_tokens
        step_tokens = min(max(1, chunk_size), remaining)
        self._check_kv_budget(step_tokens)

        if self._prefill_ms_per_token > 0:
            time.sleep((self._prefill_ms_per_token * step_tokens) / 1000.0)

        request.prompt_pos += step_tokens
        request.prefill_steps += 1
        self._active_kv_tokens[request.request_id] = request.total_tokens
        request.kv_cache["tokens"] = request.total_tokens

        gen_ids: list[int] = []
        completed = False

        if request.is_prefill_done:
            if request.max_new_tokens > 0:
                tok = self._next_token(request.prompt_token_ids, 0)
                request.generated_token_ids.append(tok)
                gen_ids.append(tok)
                self._active_kv_tokens[request.request_id] = request.total_tokens
                request.kv_cache["tokens"] = request.total_tokens
            if request.remaining_decode_tokens == 0:
                request.state = RequestState.COMPLETED
                completed = True
            else:
                request.state = RequestState.DECODING
        else:
            request.state = RequestState.PREFILLING

        elapsed = time.perf_counter() - t0
        request.prefill_gpu_time_s += elapsed
        request.total_gpu_time_s += elapsed
        mem = self.memory_stats()

        return StepResult(
            request_id=request.request_id,
            phase="prefill",
            tokens_processed=step_tokens,
            tokens_generated=len(gen_ids),
            generated_token_ids=gen_ids,
            elapsed_s=elapsed,
            completed=completed,
            vram_allocated_mb=mem["vram_allocated_mb"],
            vram_reserved_mb=mem["vram_reserved_mb"],
            kv_cache_mb=mem["kv_cache_mb"],
        )

    def decode_step(self, request: InferenceRequest, n_tokens: int) -> StepResult:
        if request.kv_cache is None:
            self.allocate_kv_cache(request)

        t0 = time.perf_counter()
        to_gen = min(max(1, n_tokens), request.remaining_decode_tokens)
        self._check_kv_budget(to_gen)

        gen_ids: list[int] = []
        for _ in range(to_gen):
            if self._decode_ms_per_token > 0:
                time.sleep(self._decode_ms_per_token / 1000.0)
            tok = self._next_token(request.prompt_token_ids, request.num_generated)
            request.generated_token_ids.append(tok)
            gen_ids.append(tok)
            if self._eos_token_id is not None and tok == self._eos_token_id:
                request.eos_reached = True
                break

        request.decode_steps += 1
        self._active_kv_tokens[request.request_id] = request.total_tokens
        request.kv_cache["tokens"] = request.total_tokens

        completed = request.remaining_decode_tokens == 0 or request.eos_reached
        request.state = RequestState.COMPLETED if completed else RequestState.DECODING

        elapsed = time.perf_counter() - t0
        request.decode_gpu_time_s += elapsed
        request.total_gpu_time_s += elapsed
        mem = self.memory_stats()

        return StepResult(
            request_id=request.request_id,
            phase="decode",
            tokens_processed=len(gen_ids),
            tokens_generated=len(gen_ids),
            generated_token_ids=gen_ids,
            elapsed_s=elapsed,
            completed=completed,
            vram_allocated_mb=mem["vram_allocated_mb"],
            vram_reserved_mb=mem["vram_reserved_mb"],
            kv_cache_mb=mem["kv_cache_mb"],
        )

    def synchronize(self) -> None:
        return None

    def memory_stats(self) -> dict[str, float]:
        kv_mb = (sum(self._active_kv_tokens.values()) * self._kv_bytes_per_token) / (1024 ** 2)
        return {
            "vram_allocated_mb": kv_mb,
            "vram_reserved_mb": kv_mb,
            "kv_cache_mb": kv_mb,
            "active_kv_requests": float(len(self._active_kv_tokens)),
        }

    def model_info(self) -> dict[str, Any]:
        return {
            "backend": self.backend_name,
            "model_id": self._model_id,
            "dtype": "mock",
            "device": "cpu",
            "kv_bytes_per_token": self._kv_bytes_per_token,
        }
