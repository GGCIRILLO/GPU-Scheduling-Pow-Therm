"""Per-request KV cache management and byte-level VRAM accounting (M3).

Supports both Hugging Face ``transformers`` 4.x (``key_cache``/``value_cache``)
and 5.x (``layers[i].keys``/``layers[i].values``) :class:`DynamicCache` layouts,
as well as legacy tuple caches.
"""
from __future__ import annotations

from typing import Any


def kv_cache_nbytes(cache: Any) -> int:
    """Return exact tensor memory footprint (bytes) of a KV cache object."""
    if cache is None:
        return 0

    total = 0

    # transformers >= 5.x DynamicCache: cache.layers[i].keys / .values
    layers = getattr(cache, "layers", None)
    if layers is not None:
        for layer in layers:
            for attr in ("keys", "values"):
                tensor = getattr(layer, attr, None)
                if tensor is not None and hasattr(tensor, "numel"):
                    total += int(tensor.numel() * tensor.element_size())
        return total

    # transformers 4.x DynamicCache: cache.key_cache / cache.value_cache
    key_cache = getattr(cache, "key_cache", None)
    value_cache = getattr(cache, "value_cache", None)
    if key_cache is not None and value_cache is not None:
        for tensor in key_cache:
            if tensor is not None and hasattr(tensor, "numel"):
                total += int(tensor.numel() * tensor.element_size())
        for tensor in value_cache:
            if tensor is not None and hasattr(tensor, "numel"):
                total += int(tensor.numel() * tensor.element_size())
        return total

    # Legacy tuple-of-tuples format: tuple[(k, v), ...]
    if isinstance(cache, (tuple, list)):
        for pair in cache:
            if isinstance(pair, (tuple, list)):
                for tensor in pair:
                    if tensor is not None and hasattr(tensor, "numel"):
                        total += int(tensor.numel() * tensor.element_size())
        return total

    return 0


def kv_cache_seq_len(cache: Any) -> int:
    """Return the number of cached sequence positions stored in ``cache``."""
    if cache is None:
        return 0
    get_seq = getattr(cache, "get_seq_length", None)
    if callable(get_seq):
        try:
            return int(get_seq())
        except Exception:
            pass
    layers = getattr(cache, "layers", None)
    if layers:
        keys = getattr(layers[0], "keys", None)
        if keys is not None and keys.ndim >= 3:
            return int(keys.shape[-2])
    key_cache = getattr(cache, "key_cache", None)
    if key_cache and key_cache[0] is not None and key_cache[0].ndim >= 3:
        return int(key_cache[0].shape[-2])
    if isinstance(cache, (tuple, list)) and cache and cache[0]:
        return int(cache[0][0].shape[-2])
    return 0


def estimate_kv_bytes_per_token(
    num_layers: int,
    num_kv_heads: int,
    head_dim: int,
    dtype_bytes: int = 2,
) -> int:
    """Exact BF16/FP16/FP32 KV-cache byte cost per cached token."""
    return 2 * num_layers * num_kv_heads * head_dim * dtype_bytes


class KVCacheManager:
    """Manages isolated per-request KV caches with explicit memory accounting.

    Parameters
    ----------
    max_kv_bytes:
        Optional hard ceiling (bytes) on total live KV cache memory across all
        active requests. When set, :meth:`check_budget` raises ``MemoryError``
        before an allocation would exceed the configured budget.
    bytes_per_token:
        Analytical KV byte cost per token (used for pre-step headroom checks).
    empty_cache_on_free:
        If True and CUDA is active, call ``torch.cuda.empty_cache()`` after
        releasing a request's KV cache. Disabled by default to avoid allocator
        sync stalls distorting step latency.
    """

    def __init__(
        self,
        max_kv_bytes: int | None = None,
        bytes_per_token: int = 0,
        empty_cache_on_free: bool = False,
    ) -> None:
        self.max_kv_bytes = max_kv_bytes
        self.bytes_per_token = bytes_per_token
        self.empty_cache_on_free = empty_cache_on_free

        self._caches: dict[str, Any] = {}
        self.peak_kv_bytes: int = 0
        self.peak_active_requests: int = 0

    def allocate(self, request_id: str) -> Any:
        """Create and register a fresh ``DynamicCache`` for ``request_id``."""
        if request_id in self._caches:
            return self._caches[request_id]

        from transformers import DynamicCache

        cache = DynamicCache()
        self._caches[request_id] = cache
        if len(self._caches) > self.peak_active_requests:
            self.peak_active_requests = len(self._caches)
        return cache

    def get(self, request_id: str) -> Any:
        """Return the registered cache for ``request_id``, or ``None``."""
        return self._caches.get(request_id)

    def update(self, request_id: str, cache: Any) -> None:
        """Store an updated cache reference and refresh peak memory stats."""
        self._caches[request_id] = cache
        cur = self.total_kv_bytes()
        if cur > self.peak_kv_bytes:
            self.peak_kv_bytes = cur
        if len(self._caches) > self.peak_active_requests:
            self.peak_active_requests = len(self._caches)

    def check_budget(self, additional_tokens: int) -> None:
        """Raise ``MemoryError`` if adding ``additional_tokens`` exceeds budget."""
        if self.max_kv_bytes is None or self.bytes_per_token <= 0:
            return
        projected = self.total_kv_bytes() + additional_tokens * self.bytes_per_token
        if projected > self.max_kv_bytes:
            raise MemoryError(
                f"KV cache budget exceeded: projected {projected / (1024 ** 2):.2f} MiB "
                f"> limit {self.max_kv_bytes / (1024 ** 2):.2f} MiB "
                f"(active requests={len(self._caches)})"
            )

    def free(self, request_id: str) -> None:
        """Remove and release the KV cache owned by ``request_id``."""
        cache = self._caches.pop(request_id, None)
        if cache is not None:
            del cache
            if self.empty_cache_on_free:
                try:
                    import torch

                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                except Exception:
                    pass

    def free_all(self) -> None:
        """Release all active KV caches."""
        self._caches.clear()
        if self.empty_cache_on_free:
            try:
                import torch

                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass

    def reset_peaks(self) -> None:
        """Reset cumulative peak tracking before a new benchmark run."""
        self.peak_kv_bytes = self.total_kv_bytes()
        self.peak_active_requests = len(self._caches)

    def total_kv_bytes(self) -> int:
        """Sum of live KV-cache tensor bytes across all active requests."""
        return sum(kv_cache_nbytes(c) for c in self._caches.values())

    @property
    def active_requests(self) -> int:
        return len(self._caches)

    def stats(self) -> dict[str, float]:
        """Return current and peak KV cache statistics in MiB."""
        mib = 1024.0 ** 2
        return {
            "kv_cache_mb": self.total_kv_bytes() / mib,
            "peak_kv_cache_mb": self.peak_kv_bytes / mib,
            "active_kv_requests": float(self.active_requests),
            "peak_active_kv_requests": float(self.peak_active_requests),
        }
