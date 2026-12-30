"""Structured JSON traces plus a human-readable log."""
from __future__ import annotations

import json
import logging
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from .config import output_dir


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def scrub(text: str) -> str:
    """Remove the API key from any string before it is stored or shown."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    return text.replace(key, "***") if key else text


def _logger() -> logging.Logger:
    logger = logging.getLogger("gemini_agent")
    path = output_dir() / "logs" / "gemini.log"
    if getattr(logger, "_path", None) != path:
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        path.parent.mkdir(parents=True, exist_ok=True)
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        for handler in (logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler(sys.stderr)):
            handler.setFormatter(fmt)
            logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger._path = path  # type: ignore[attr-defined]
    return logger


class Tracer:
    """Collects events for one run and writes them to traces/<id>.json."""

    def __init__(self, name: str, mode: str) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        self.id = f"{stamp}_{name}_{uuid.uuid4().hex[:6]}"
        self.name, self.mode = name, mode
        self.started = _now()
        self._t0 = time.perf_counter()
        self.events: list[dict[str, Any]] = []
        self.lines: list[str] = []

    def event(self, kind: str, message: str, level: int = logging.INFO, **data: Any) -> None:
        clean = json.loads(scrub(json.dumps(data, default=str)))
        self.events.append({"ts": _now(), "type": kind, "message": scrub(message), **clean})
        line = f"[{self.name}] [{self.mode}] {kind}: {scrub(message)}"
        self.lines.append(line)
        _logger().log(level, line)

    def save(self, status: str) -> str:
        folder = output_dir() / "traces"
        folder.mkdir(parents=True, exist_ok=True)
        body = {
            "trace_id": self.id, "task": self.name, "mode": self.mode, "status": status,
            "started": self.started, "duration_ms": round((time.perf_counter() - self._t0) * 1000, 1),
            "events": self.events,
        }
        (folder / f"{self.id}.json").write_text(json.dumps(body, indent=2), encoding="utf-8")
        return self.id
