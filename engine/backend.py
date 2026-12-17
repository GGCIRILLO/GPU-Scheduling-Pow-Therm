"""Abstract inference backend interface (M2).

All inference backends — the primary step-level PyTorch/HuggingFace engine,
the deterministic mock backend for tests, and the optional CUDA C++ backend
(M7) — implement :class:`InferenceBackend` so the scheduler, dispatcher,
telemetry, and harness remain completely backend-agnostic.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from engine.request import InferenceRequest


@dataclass
class StepResult:
    """Outcome of one scheduled inference step (prefill chunk or N decode tokens)."""

    request_id: str
    phase: str  # "prefill" | "decode"
    tokens_processed: int  # prompt tokens in prefill, or decode tokens generated
    tokens_generated: int  # 1 on final prefill chunk, or <= n_tokens in decode
    generated_token_ids: list[int] = field(default_factory=list)
    elapsed_s: float = 0.0
    completed: bool = False
    vram_allocated_mb: float = 0.0
    vram_reserved_mb: float = 0.0
    kv_cache_mb: float = 0.0


class InferenceBackend(ABC):
    """Pluggable step-level LLM inference backend."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        """Short identifier for logging (e.g. 'pytorch', 'mock', 'cuda')."""

    @property
    @abstractmethod
    def eos_token_id(self) -> int | None:
        """End-of-sequence token ID, or None if disabled/unavailable."""

    @abstractmethod
    def load_model(self, model_cfg: dict[str, Any]) -> None:
        """Load model weights and tokenizer according to ``model_cfg``."""

    @abstractmethod
    def tokenize(self, text: str) -> list[int]:
        """Convert prompt text into token IDs."""

    @abstractmethod
    def detokenize(self, token_ids: list[int]) -> str:
        """Convert generated token IDs back into text."""

    @abstractmethod
    def allocate_kv_cache(self, request: InferenceRequest) -> None:
        """Initialize isolated per-request KV cache state."""

    @abstractmethod
    def free_kv_cache(self, request: InferenceRequest) -> None:
        """Release the request's KV cache and reclaim memory accounting."""

    @abstractmethod
    def prefill_chunk(self, request: InferenceRequest, chunk_size: int) -> StepResult:
        """Process up to ``chunk_size`` prompt tokens for ``request``.

        On the final prefill chunk, the backend selects the first generated
        token from the last prompt position's logits (greedy argmax).
        Must synchronize the device before recording ``elapsed_s``.
        """

    @abstractmethod
    def decode_step(self, request: InferenceRequest, n_tokens: int) -> StepResult:
        """Generate up to ``n_tokens`` autoregressive decode tokens for ``request``.

        Stops early if EOS or ``request.max_new_tokens`` is reached.
        Must synchronize the device before recording ``elapsed_s``.
        """

    def run_step(
        self,
        request: InferenceRequest,
        prefill_chunk_size: int,
        decode_tokens: int,
    ) -> StepResult:
        """Execute the next appropriate step (prefill chunk or decode turn)."""
        if not request.is_prefill_done:
            return self.prefill_chunk(request, chunk_size=prefill_chunk_size)
        return self.decode_step(request, n_tokens=decode_tokens)

    @abstractmethod
    def synchronize(self) -> None:
        """Block until all queued device kernels have completed."""

    @abstractmethod
    def memory_stats(self) -> dict[str, float]:
        """Return memory snapshot (e.g. vram_allocated_mb, vram_reserved_mb, kv_cache_mb)."""

    def reset_memory_peaks(self) -> None:
        """Reset optional allocator counters before one measured run."""

    def allocator_peak_mib(self) -> float | None:
        """Return peak allocator usage including transient allocations when available."""
        return None

    def model_info(self) -> dict[str, Any]:
        """Return metadata describing the loaded model for run manifests."""
        return {"backend": self.backend_name}

    def close(self) -> None:
        """Release model weights and cached resources."""
