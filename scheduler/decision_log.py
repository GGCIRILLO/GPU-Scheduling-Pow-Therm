"""Append-only CSV writer and reader for scheduling decision logs (M4 / T4.6)."""
from __future__ import annotations

import csv
import io
from dataclasses import fields
from pathlib import Path
from typing import Any

from engine.dispatcher import DecisionRecord

_BASE_DECISION_FIELDS = [
    "t_ns",
    "rel_t_s",
    "step_idx",
    "policy",
    "request_id",
    "phase",
    "quantum_tokens",
    "tokens_processed",
    "tokens_generated",
    "step_elapsed_s",
    "queue_len",
    "vruntime",
    "virtual_deadline",
    "lag",
    "avg_vruntime",
    "vram_allocated_mb",
    "kv_cache_mb",
    "preempted_prev",
    "completed",
    "vruntime_after",
    "virtual_deadline_after",
    "lag_after",
    "avg_vruntime_after",
]

_PS_RR_EXTRA_FIELDS = [
    "logical_round_id",
    "scheduling_mode",
    "prefill_density",
    "density_threshold",
    "window_ms",
    "promoted_decode",
    "original_rr_request_id",
    "pending_decode_turns",
    "promotion_unavailable",
]

_DECISION_FIELDS = [f.name for f in fields(DecisionRecord)]


def write_decisions_csv(
    decisions: list[DecisionRecord],
    path: str | Path,
    metadata: dict[str, Any] | None = None,
) -> Path:
    """Write scheduling decisions to a CSV with ``# key: value`` comment headers.

    Preserves the exact 23-column V1 schema for non-PS-RR policies and appends
    the 9 optional PS-RR diagnostic columns when present.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    include_ps_rr = any(bool(d.scheduling_mode) for d in decisions)
    header = (_BASE_DECISION_FIELDS + _PS_RR_EXTRA_FIELDS) if include_ps_rr else _BASE_DECISION_FIELDS

    with path.open("x", newline="", encoding="utf-8") as f:
        if metadata:
            for k, v in metadata.items():
                f.write(f"# {k}: {v}\n")
        f.write(f"# n_decisions: {len(decisions)}\n")

        writer = csv.writer(f)
        writer.writerow(header)
        for d in decisions:
            row = [
                d.t_ns,
                f"{d.rel_t_s:.6f}",
                d.step_idx,
                d.policy,
                d.request_id,
                d.phase,
                d.quantum_tokens,
                d.tokens_processed,
                d.tokens_generated,
                f"{d.step_elapsed_s:.6f}",
                d.queue_len,
                f"{d.vruntime:.6f}",
                f"{d.virtual_deadline:.6f}",
                f"{d.lag:.6f}",
                f"{d.avg_vruntime:.6f}",
                f"{d.vram_allocated_mb:.3f}",
                f"{d.kv_cache_mb:.3f}",
                int(d.preempted_prev),
                int(d.completed),
                f"{d.vruntime_after:.6f}",
                f"{d.virtual_deadline_after:.6f}",
                f"{d.lag_after:.6f}",
                f"{d.avg_vruntime_after:.6f}",
            ]
            if include_ps_rr:
                row.extend(
                    [
                        "" if d.logical_round_id is None else int(d.logical_round_id),
                        d.scheduling_mode,
                        "" if d.prefill_density is None else f"{d.prefill_density:.6f}",
                        "" if d.density_threshold is None else f"{d.density_threshold:.6f}",
                        "" if d.window_ms is None else f"{d.window_ms:.3f}",
                        "" if d.promoted_decode is None else int(d.promoted_decode),
                        d.original_rr_request_id,
                        "" if d.pending_decode_turns is None else int(d.pending_decode_turns),
                        "" if d.promotion_unavailable is None else int(d.promotion_unavailable),
                    ]
                )
            writer.writerow(row)
    return path


def load_decisions_csv(path: str | Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Load a decision log written by :func:`write_decisions_csv`."""
    path = Path(path)
    meta: dict[str, str] = {}
    comment_lines: list[str] = []
    data_lines: list[str] = []

    with path.open("r", encoding="utf-8") as f:
        for line in f.read().splitlines():
            if line.startswith("#"):
                comment_lines.append(line[1:].strip())
            else:
                data_lines.append(line)

    for cl in comment_lines:
        if ": " in cl:
            k, _, v = cl.partition(": ")
            meta[k.strip()] = v.strip()

    rows = list(csv.DictReader(io.StringIO("\n".join(data_lines))))
    return meta, rows
