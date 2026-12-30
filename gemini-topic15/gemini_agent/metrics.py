"""Aggregate numbers from saved traces."""
from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any

from .config import output_dir

COUNTED = {"tool_call": "tool_calls", "retry": "retries", "timeout": "timeouts",
           "quarantine": "quarantined", "safety_block": "safety_blocks"}


def load_traces(folder: Path | None = None) -> list[dict[str, Any]]:
    folder = folder or output_dir() / "traces"
    traces = []
    for path in sorted(folder.glob("*.json")):
        try:
            traces.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return traces


def summarise(traces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per (mode, task)."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for trace in traces:
        groups.setdefault((trace["mode"], trace["task"]), []).append(trace)
    rows = []
    for (mode, task), runs in sorted(groups.items()):
        events = [e for run in runs for e in run["events"]]
        responses = [e for e in events if e["type"] == "model_response"]
        latency = [e["latency_ms"] for e in responses]
        row: dict[str, Any] = {
            "mode": mode, "task": task, "runs": len(runs),
            "success_rate": f"{sum(r['status'] == 'ok' for r in runs)}/{len(runs)}",
            "model_attempts": sum(e["type"] == "model_request" for e in events),
            "p50_ms": round(statistics.median(latency), 1) if latency else None,
            "max_ms": max(latency) if latency else None,
            "input_tokens": sum(e["input_tokens"] for e in responses),
            "output_tokens": sum(e["output_tokens"] for e in responses),
            "est_cost_usd": round(sum(e["est_cost_usd"] for e in responses), 6),
        }
        for kind, label in COUNTED.items():
            row[label] = sum(e["type"] == kind for e in events)
        rows.append(row)
    return rows


def markdown_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No traces yet."
    head = list(rows[0])
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join("-" if r[h] is None else str(r[h]) for h in head) + " |" for r in rows]
    return "\n".join(lines)
