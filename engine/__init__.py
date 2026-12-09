"""Inference engine package: pluggable backend interface, PyTorch step engine, and dispatcher."""
from engine.backend import InferenceBackend, StepResult
from engine.dispatcher import DecisionRecord, Dispatcher, DispatchResult
from engine.kv_cache import KVCacheManager, estimate_kv_bytes_per_token, kv_cache_nbytes, kv_cache_seq_len
from engine.mock_backend import MockInferenceBackend
from engine.pytorch_backend import PyTorchStepBackend
from engine.request import InferenceRequest, RequestState

__all__ = [
    "DecisionRecord",
    "DispatchResult",
    "Dispatcher",
    "InferenceBackend",
    "InferenceRequest",
    "KVCacheManager",
    "MockInferenceBackend",
    "PyTorchStepBackend",
    "RequestState",
    "StepResult",
    "estimate_kv_bytes_per_token",
    "kv_cache_nbytes",
    "kv_cache_seq_len",
]
