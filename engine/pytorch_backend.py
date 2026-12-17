"""Custom step-level PyTorch + Hugging Face inference backend (M2).

Bypasses ``model.generate()`` to expose explicit ``prefill_chunk`` and
``decode_step`` primitives with isolated per-request KV caches and mandatory
GPU synchronization at step boundaries so timing and NVML telemetry align
accurately.

Output correctness is validated directly against ``model.generate(do_sample=False)``.
"""
from __future__ import annotations

import inspect
import time
from typing import Any

import torch
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    Qwen2Config,
    Qwen2ForCausalLM,
    Qwen3Config,
    Qwen3ForCausalLM,
)

from engine.backend import InferenceBackend, StepResult
from engine.kv_cache import KVCacheManager, estimate_kv_bytes_per_token, kv_cache_seq_len
from engine.request import InferenceRequest, RequestState


def _transformers_supports_dtype_kwarg() -> bool:
    """Return True when ``from_pretrained`` accepts the ``dtype`` kwarg.

    transformers >= 4.56 renamed ``torch_dtype`` to ``dtype``. The Auto-class
    ``from_pretrained`` signature hides both names behind ``**kwargs``, so
    dispatch on the installed version instead of introspecting the signature.
    """
    from packaging.version import Version

    import transformers

    return Version(transformers.__version__) >= Version("4.56")


_DTYPE_MAP: dict[str, torch.dtype] = {
    "bfloat16": torch.bfloat16,
    "bf16": torch.bfloat16,
    "float16": torch.float16,
    "fp16": torch.float16,
    "float32": torch.float32,
    "fp32": torch.float32,
}


class _SyntheticTokenizer:
    """Offline byte-level tokenizer used only with synthetic debug models."""

    def __init__(self, vocab_size: int, eos_token_id: int | None = 0) -> None:
        self.vocab_size = vocab_size
        self.eos_token_id = eos_token_id
        self.pad_token_id = eos_token_id if eos_token_id is not None else 0

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        # Deterministic 4-byte-chunk encoding (~4 chars/token, matching typical BPE ratios)
        raw = text.encode("utf-8")
        low = 1 if self.eos_token_id == 0 else 0
        span = max(1, self.vocab_size - low)
        ids = []
        for i in range(0, len(raw), 4):
            chunk = raw[i : i + 4]
            val = int.from_bytes(chunk, "little")
            ids.append(low + (val % span))
        return ids if ids else [low]

    def decode(self, token_ids: list[int], skip_special_tokens: bool = True) -> str:
        filtered = [
            t
            for t in token_ids
            if not (skip_special_tokens and self.eos_token_id is not None and t == self.eos_token_id)
        ]
        return " ".join(str(t) for t in filtered)


def _resolve_device(device_spec: str) -> torch.device:
    if device_spec == "auto":
        return torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    dev = torch.device(device_spec)
    if dev.type == "cuda" and not torch.cuda.is_available():
        return torch.device("cpu")
    return dev


def _resolve_dtype(dtype_spec: str, device: torch.device) -> torch.dtype:
    dtype = _DTYPE_MAP.get(dtype_spec.lower(), torch.bfloat16)
    if device.type == "cpu" and dtype == torch.float16:
        # CPU float16 matmul lacks universal kernel support; use float32 on CPU
        return torch.float32
    if device.type == "cuda" and dtype == torch.bfloat16 and not torch.cuda.is_bf16_supported():
        return torch.float16
    return dtype


class PyTorchStepBackend(InferenceBackend):
    """Step-level PyTorch LLM backend supporting chunked prefill and N-token decode."""

    def __init__(
        self,
        device: str = "auto",
        sync_after_step: bool = True,
        empty_cache_on_complete: bool = False,
        ignore_eos: bool = False,
    ) -> None:
        self._device_spec = device
        self._device = _resolve_device(device)
        self._sync_after_step = sync_after_step
        self._empty_cache_on_complete = empty_cache_on_complete
        self._ignore_eos = ignore_eos

        self.model: Any = None
        self.tokenizer: Any = None
        self.kv_manager: KVCacheManager | None = None

        self._dtype: torch.dtype = torch.float32
        self._model_id: str = ""
        self._max_seq_len: int = 2048
        self._eos_token_ids: set[int] = set()
        self._primary_eos_id: int | None = None
        self._cache_kwarg: str = "past_key_values"
        self._kv_bytes_per_token: int = 0
        self._is_synthetic: bool = False

    @property
    def backend_name(self) -> str:
        return "pytorch"

    @property
    def device(self) -> torch.device:
        return self._device

    @property
    def dtype(self) -> torch.dtype:
        return self._dtype

    @property
    def eos_token_id(self) -> int | None:
        return self._primary_eos_id

    # ------------------------------------------------------------------
    # Model loading
    # ------------------------------------------------------------------

    def load_model(self, model_cfg: dict[str, Any]) -> None:
        """Load a Hugging Face model or offline synthetic debug model."""
        if "device" in model_cfg:
            self._device = _resolve_device(str(model_cfg["device"]))

        self._dtype = _resolve_dtype(str(model_cfg.get("dtype", "bfloat16")), self._device)
        self._model_id = str(model_cfg.get("model_id", "unknown"))
        self._max_seq_len = int(model_cfg.get("max_seq_len", 2048))
        self._is_synthetic = bool(model_cfg.get("synthetic", False))

        if self._is_synthetic:
            self._load_synthetic_model(model_cfg)
        else:
            self._load_hf_model(model_cfg)

        self.model.eval()
        self._detect_forward_cache_kwarg()
        self._init_eos_ids()
        self._init_kv_manager(model_cfg)

    def _load_synthetic_model(self, model_cfg: dict[str, Any]) -> None:
        arch = str(model_cfg.get("architecture", "qwen2")).lower()
        seed = int(model_cfg.get("seed", 42))
        vocab_size = int(model_cfg.get("vocab_size", 256))
        hidden_size = int(model_cfg.get("hidden_size", 64))
        intermediate_size = int(model_cfg.get("intermediate_size", 128))
        num_layers = int(model_cfg.get("num_hidden_layers", 2))
        num_heads = int(model_cfg.get("num_attention_heads", 4))
        num_kv_heads = int(model_cfg.get("num_key_value_heads", 2))
        head_dim = int(model_cfg.get("head_dim", hidden_size // num_heads))
        eos_id = model_cfg.get("eos_token_id", 0)

        torch.manual_seed(seed)
        if arch == "qwen3":
            cfg = Qwen3Config(
                vocab_size=vocab_size,
                hidden_size=hidden_size,
                intermediate_size=intermediate_size,
                num_hidden_layers=num_layers,
                num_attention_heads=num_heads,
                num_key_value_heads=num_kv_heads,
                head_dim=head_dim,
                max_position_embeddings=self._max_seq_len,
                eos_token_id=eos_id,
                bos_token_id=1,
            )
            self.model = Qwen3ForCausalLM(cfg).to(device=self._device, dtype=self._dtype)
        else:
            cfg = Qwen2Config(
                vocab_size=vocab_size,
                hidden_size=hidden_size,
                intermediate_size=intermediate_size,
                num_hidden_layers=num_layers,
                num_attention_heads=num_heads,
                num_key_value_heads=num_kv_heads,
                max_position_embeddings=self._max_seq_len,
                eos_token_id=eos_id,
                bos_token_id=1,
            )
            self.model = Qwen2ForCausalLM(cfg).to(device=self._device, dtype=self._dtype)

        self.tokenizer = _SyntheticTokenizer(vocab_size=vocab_size, eos_token_id=eos_id)

    def _load_hf_model(self, model_cfg: dict[str, Any]) -> None:
        local_only = bool(model_cfg.get("local_files_only", False))
        attn_impl = model_cfg.get("attn_implementation", "sdpa")

        self.tokenizer = AutoTokenizer.from_pretrained(
            self._model_id,
            local_files_only=local_only,
        )

        load_kwargs: dict[str, Any] = {
            "local_files_only": local_only,
        }
        if attn_impl:
            load_kwargs["attn_implementation"] = attn_impl

        # transformers >= 4.56 renamed torch_dtype -> dtype; older 4.x only
        # accepts torch_dtype. The Auto-class signature exposes neither (it
        # ends in **kwargs), so dispatch on the installed version.
        if _transformers_supports_dtype_kwarg():
            load_kwargs["dtype"] = self._dtype
        else:
            load_kwargs["torch_dtype"] = self._dtype

        self.model = AutoModelForCausalLM.from_pretrained(
            self._model_id,
            **load_kwargs,
        ).to(self._device)

    def _detect_forward_cache_kwarg(self) -> None:
        """Use ``cache=`` on transformers 5.x when supported, else ``past_key_values=``."""
        try:
            params = inspect.signature(self.model.forward).parameters
            if "cache" in params:
                self._cache_kwarg = "cache"
            else:
                self._cache_kwarg = "past_key_values"
        except Exception:
            self._cache_kwarg = "past_key_values"

    def _init_eos_ids(self) -> None:
        self._eos_token_ids = set()
        if self._ignore_eos:
            self._primary_eos_id = None
            return
        raw_eos = getattr(self.model.config, "eos_token_id", None)
        if raw_eos is None and self.tokenizer is not None:
            raw_eos = getattr(self.tokenizer, "eos_token_id", None)
        if isinstance(raw_eos, (list, tuple, set)):
            self._eos_token_ids = {int(x) for x in raw_eos if x is not None}
            self._primary_eos_id = next(iter(self._eos_token_ids), None)
        elif raw_eos is not None:
            self._eos_token_ids = {int(raw_eos)}
            self._primary_eos_id = int(raw_eos)
        else:
            self._primary_eos_id = None

    def _init_kv_manager(self, model_cfg: dict[str, Any]) -> None:
        cfg = self.model.config
        num_layers = int(getattr(cfg, "num_hidden_layers", 1))
        num_heads = int(getattr(cfg, "num_attention_heads", 1))
        num_kv_heads = int(getattr(cfg, "num_key_value_heads", num_heads))
        head_dim = int(getattr(cfg, "head_dim", getattr(cfg, "hidden_size", 64) // num_heads))
        dtype_bytes = torch.tensor([], dtype=self._dtype).element_size()

        self._kv_bytes_per_token = estimate_kv_bytes_per_token(
            num_layers=num_layers,
            num_kv_heads=num_kv_heads,
            head_dim=head_dim,
            dtype_bytes=dtype_bytes,
        )

        max_kv_gb = model_cfg.get("max_kv_cache_gb")
        max_kv_bytes = int(float(max_kv_gb) * (1024 ** 3)) if max_kv_gb is not None else None

        self.kv_manager = KVCacheManager(
            max_kv_bytes=max_kv_bytes,
            bytes_per_token=self._kv_bytes_per_token,
            empty_cache_on_free=self._empty_cache_on_complete,
        )

    # ------------------------------------------------------------------
    # Tokenization & KV cache lifecycle
    # ------------------------------------------------------------------

    def tokenize(self, text: str) -> list[int]:
        if self.tokenizer is None:
            raise RuntimeError("Model/tokenizer not loaded. Call load_model() first.")
        ids = self.tokenizer.encode(text, add_special_tokens=False)
        if not ids:
            fallback = getattr(self.tokenizer, "bos_token_id", None) or 1
            return [int(fallback)]
        return [int(t) for t in ids]

    def detokenize(self, token_ids: list[int]) -> str:
        if self.tokenizer is None:
            raise RuntimeError("Model/tokenizer not loaded. Call load_model() first.")
        return str(self.tokenizer.decode(token_ids, skip_special_tokens=True))

    def allocate_kv_cache(self, request: InferenceRequest) -> None:
        if self.kv_manager is None:
            raise RuntimeError("Model not loaded.")
        cache = self.kv_manager.allocate(request.request_id)
        request.kv_cache = cache

    def free_kv_cache(self, request: InferenceRequest) -> None:
        if self.kv_manager is not None:
            self.kv_manager.free(request.request_id)
        request.kv_cache = None

    # ------------------------------------------------------------------
    # Core forward step
    # ------------------------------------------------------------------

    def _forward_tokens(
        self,
        token_ids: list[int],
        kv_cache: Any,
        start_pos: int,
    ) -> tuple[torch.Tensor, Any]:
        """Run one forward pass over ``token_ids`` starting at ``start_pos``."""
        seq_len = len(token_ids)
        input_ids = torch.tensor([token_ids], dtype=torch.long, device=self._device)
        cache_position = torch.arange(
            start_pos, start_pos + seq_len, dtype=torch.long, device=self._device
        )
        position_ids = cache_position.unsqueeze(0)

        kwargs: dict[str, Any] = {
            "input_ids": input_ids,
            "position_ids": position_ids,
            "cache_position": cache_position,
            "use_cache": True,
            self._cache_kwarg: kv_cache,
        }

        with torch.inference_mode():
            outputs = self.model(**kwargs)

        # transformers 5.x renamed the ModelOutput field to ``cache``; reading
        # ``past_key_values`` there emits a deprecation warning, so prefer the
        # modern attribute and fall back for transformers 4.x.
        updated_cache = getattr(outputs, "cache", None)
        if updated_cache is None:
            updated_cache = getattr(outputs, "past_key_values", None)
        if updated_cache is None:
            updated_cache = kv_cache
        return outputs.logits, updated_cache

    def run_step(self, request: InferenceRequest, prefill_chunk_size: int, decode_tokens: int) -> StepResult:
        try:
            return super().run_step(request, prefill_chunk_size, decode_tokens)
        except torch.cuda.OutOfMemoryError as exc:
            raise MemoryError(f"CUDA OOM: {exc}") from exc

    def prefill_chunk(self, request: InferenceRequest, chunk_size: int) -> StepResult:
        """Process one prompt chunk and emit the first token on the final chunk."""
        if self.model is None or self.kv_manager is None:
            raise RuntimeError("Model not loaded. Call load_model() first.")

        if request.kv_cache is None:
            self.allocate_kv_cache(request)

        remaining = request.remaining_prefill_tokens
        if remaining <= 0:
            raise ValueError(f"Request {request.request_id} has already completed prefill.")

        step_tokens = min(max(1, int(chunk_size)), remaining)
        start_pos = request.prompt_pos
        end_pos = start_pos + step_tokens

        if end_pos > self._max_seq_len:
            raise ValueError(
                f"Request {request.request_id} prompt exceeds max_seq_len ({end_pos} > {self._max_seq_len})"
            )

        self.kv_manager.check_budget(step_tokens)

        t0 = time.perf_counter()
        chunk_ids = request.prompt_token_ids[start_pos:end_pos]
        logits, updated_cache = self._forward_tokens(chunk_ids, request.kv_cache, start_pos)
        self.kv_manager.update(request.request_id, updated_cache)
        request.kv_cache = updated_cache
        request.prompt_pos = end_pos
        request.prefill_steps += 1

        gen_ids: list[int] = []
        completed = False

        if request.is_prefill_done:
            if request.max_new_tokens > 0:
                next_tok = int(torch.argmax(logits[0, -1, :]).item())
                request.generated_token_ids.append(next_tok)
                gen_ids.append(next_tok)
                if next_tok in self._eos_token_ids:
                    request.eos_reached = True

            if request.remaining_decode_tokens == 0 or request.eos_reached:
                request.state = RequestState.COMPLETED
                completed = True
            else:
                request.state = RequestState.DECODING
        else:
            request.state = RequestState.PREFILLING

        if self._sync_after_step:
            self.synchronize()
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
        """Run up to ``n_tokens`` autoregressive 1-token decode steps."""
        if self.model is None or self.kv_manager is None:
            raise RuntimeError("Model not loaded. Call load_model() first.")
        if not request.is_prefill_done:
            raise ValueError(f"Request {request.request_id} must finish prefill before decode.")
        if request.kv_cache is None:
            raise RuntimeError(f"Request {request.request_id} has no allocated KV cache.")

        to_gen = min(max(1, int(n_tokens)), request.remaining_decode_tokens)
        if to_gen <= 0:
            request.state = RequestState.COMPLETED
            mem = self.memory_stats()
            return StepResult(
                request_id=request.request_id,
                phase="decode",
                tokens_processed=0,
                tokens_generated=0,
                elapsed_s=0.0,
                completed=True,
                vram_allocated_mb=mem["vram_allocated_mb"],
                vram_reserved_mb=mem["vram_reserved_mb"],
                kv_cache_mb=mem["kv_cache_mb"],
            )

        # Only reserve space for positions that can actually be processed.
        available = max(0, self._max_seq_len - kv_cache_seq_len(request.kv_cache))
        self.kv_manager.check_budget(min(to_gen, available))

        t0 = time.perf_counter()
        gen_ids: list[int] = []

        for _ in range(to_gen):
            cur_pos = kv_cache_seq_len(request.kv_cache)
            if cur_pos >= self._max_seq_len:
                request.context_limit_reached = True
                break
            last_token = request.generated_token_ids[-1]
            logits, updated_cache = self._forward_tokens([last_token], request.kv_cache, cur_pos)
            self.kv_manager.update(request.request_id, updated_cache)
            request.kv_cache = updated_cache

            next_tok = int(torch.argmax(logits[0, -1, :]).item())
            request.generated_token_ids.append(next_tok)
            gen_ids.append(next_tok)

            if next_tok in self._eos_token_ids:
                request.eos_reached = True
                break

        request.decode_steps += 1
        completed = request.remaining_decode_tokens == 0 or request.eos_reached
        request.state = RequestState.COMPLETED if completed else RequestState.DECODING

        if self._sync_after_step:
            self.synchronize()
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

    # ------------------------------------------------------------------
    # Reference validation helper (only for tests, never used in serving)
    # ------------------------------------------------------------------

    def generate_reference(self, prompt_token_ids: list[int], max_new_tokens: int) -> list[int]:
        """Run standard HF ``model.generate(do_sample=False)`` for parity testing."""
        if self.model is None:
            raise RuntimeError("Model not loaded.")
        input_ids = torch.tensor([prompt_token_ids], dtype=torch.long, device=self._device)
        attention_mask = torch.ones_like(input_ids)
        gen_kwargs: dict[str, Any] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "max_new_tokens": max_new_tokens,
            "do_sample": False,
            "use_cache": True,
        }
        if self._primary_eos_id is not None:
            gen_kwargs["pad_token_id"] = self._primary_eos_id
            gen_kwargs["eos_token_id"] = list(self._eos_token_ids)
        else:
            gen_kwargs["eos_token_id"] = None
            gen_kwargs["pad_token_id"] = 0
        with torch.inference_mode():
            out = self.model.generate(**gen_kwargs)
        return [int(t) for t in out[0, len(prompt_token_ids) :].tolist()]

    # ------------------------------------------------------------------
    # Synchronization & memory stats
    # ------------------------------------------------------------------

    def synchronize(self) -> None:
        if self._device.type == "cuda" and torch.cuda.is_available():
            torch.cuda.synchronize(self._device)

    def reset_memory_peaks(self) -> None:
        if self._device.type == "cuda":
            torch.cuda.reset_peak_memory_stats(self._device)

    def allocator_peak_mib(self) -> float | None:
        if self._device.type == "cuda":
            return torch.cuda.max_memory_allocated(self._device) / (1024 ** 2)
        return None

    def memory_stats(self) -> dict[str, float]:
        mib = 1024.0 ** 2
        if self._device.type == "cuda" and torch.cuda.is_available():
            vram_alloc = torch.cuda.memory_allocated(self._device) / mib
            vram_res = torch.cuda.memory_reserved(self._device) / mib
        else:
            vram_alloc = 0.0
            vram_res = 0.0

        kv_stats = self.kv_manager.stats() if self.kv_manager is not None else {
            "kv_cache_mb": 0.0,
            "peak_kv_cache_mb": 0.0,
            "active_kv_requests": 0.0,
            "peak_active_kv_requests": 0.0,
        }
        return {
            "vram_allocated_mb": vram_alloc,
            "vram_reserved_mb": vram_res,
            **kv_stats,
        }

    def model_info(self) -> dict[str, Any]:
        param_count = (
            sum(p.numel() for p in self.model.parameters()) if self.model is not None else 0
        )
        return {
            "backend": self.backend_name,
            "model_id": self._model_id,
            "dtype": str(self._dtype),
            "device": str(self._device),
            "parameters": int(param_count),
            "max_seq_len": self._max_seq_len,
            "kv_bytes_per_token": self._kv_bytes_per_token,
            "synthetic": self._is_synthetic,
        }

    def close(self) -> None:
        if self.kv_manager is not None:
            self.kv_manager.free_all()
        self.model = None
        self.tokenizer = None
        if self._device.type == "cuda" and torch.cuda.is_available():
            torch.cuda.empty_cache()
