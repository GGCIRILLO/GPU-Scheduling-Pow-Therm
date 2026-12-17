"""Append-only CSV writer and reader for scheduling decision logs (M4 / T4.6)."""
from __future__ import annotations

import csv
import io
from dataclasses import fields
from pathlib import Path
from typing import Any

from engine.dispatcher import DecisionRecord

_DECISION_FIELDS = [f.name for f in fields(DecisionRecord)]


def write_decisions_csv(
    decisions: list[DecisionRecord],
    path: str | Path,
    metadata: dict[str, Any] | None = None,
) -> Path:
    """Write scheduling decisions to a CSV with ``# key: value`` comment headers."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("x", newline="", encoding="utf-8") as f:
        if metadata:
            for k, v in metadata.items():
                f.write(f"# {k}: {v}\n")
        f.write(f"# n_decisions: {len(decisions)}\n")

        writer = csv.writer(f)
        writer.writerow(_DECISION_FIELDS)
        for d in decisions:
            writer.writerow(
                [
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
            )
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
