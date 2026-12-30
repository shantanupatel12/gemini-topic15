"""Token budget, backoff and output validation."""
from __future__ import annotations

import json
import logging
import math
from typing import Any

from google.genai import types

from .config import output_dir
from .tracing import Tracer, scrub

IMAGE_TOKENS = 1120  # conservative per-image estimate
CHARS_PER_TOKEN = 3  # deliberately pessimistic
MAX_ANSWER_CHARS = 8000
TRANSIENT_CODES = {408, 429, 500, 502, 503, 504}


class GuardrailError(Exception):
    """Base class for expected, handled failures."""


class BudgetExceeded(GuardrailError):
    pass


class OutputRejected(GuardrailError):
    pass


class GeminiCallError(GuardrailError):
    pass


def estimate_tokens(contents: list[types.Content], config: types.GenerateContentConfig) -> int:
    """Upper-leaning local estimate, so oversize requests are refused before sending."""
    chars, images = 0, 0
    for content in contents:
        for part in content.parts or []:
            if part.inline_data is not None:
                images += 1
            else:
                chars += len(json.dumps(part.model_dump(mode="json", exclude_none=True)))
    extra = config.model_dump(mode="json", exclude_none=True, include={"tools", "system_instruction", "response_json_schema"})
    chars += len(json.dumps(extra)) if extra else 0
    return math.ceil(chars / CHARS_PER_TOKEN) + images * IMAGE_TOKENS


def backoff_delay(attempt: int, base: float, cap: float, jitter: float) -> float:
    """Exponential backoff: base * 2^(attempt-1), capped, plus jitter in [0, 25%]."""
    delay = min(cap, base * 2 ** (attempt - 1))
    return delay * (1 + 0.25 * jitter)


def quarantine(tracer: Tracer, reason: str, raw: str) -> None:
    """Store rejected model output for inspection; it is never returned to the caller."""
    folder = output_dir() / "quarantine"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{tracer.id}_{len(tracer.events)}.json"
    record: dict[str, Any] = {"trace_id": tracer.id, "reason": scrub(reason), "raw": scrub(raw)[:4000]}
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    tracer.event("quarantine", f"model output quarantined: {reason}", logging.WARNING, file=path.name, raw=raw[:500])


def block_reason(response: types.GenerateContentResponse) -> str | None:
    """Return why the response was safety-blocked, or None."""
    feedback = response.prompt_feedback
    if feedback and feedback.block_reason:
        return f"prompt_blocked:{feedback.block_reason.value}"
    if response.candidates:
        reason = response.candidates[0].finish_reason
        if reason and reason.value in {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "IMAGE_SAFETY"}:
            return f"response_blocked:{reason.value}"
    return None


def response_text(response: types.GenerateContentResponse) -> str:
    """Visible text of the first candidate (excludes thought parts)."""
    if not response.candidates or not response.candidates[0].content:
        return ""
    parts = response.candidates[0].content.parts or []
    return "".join(p.text for p in parts if p.text and not p.thought)


def validated_text(response: types.GenerateContentResponse, tracer: Tracer) -> str:
    """Return text only if it completed normally and passes basic checks."""
    text = response_text(response).strip()
    blocked = block_reason(response)
    finish = response.candidates[0].finish_reason if response.candidates else None
    problem = None
    if blocked:
        problem = blocked
    elif finish is None or finish.value != "STOP":
        problem = f"unexpected finish_reason {finish.value if finish else None}"
    elif not text:
        problem = "empty text"
    elif len(text) > MAX_ANSWER_CHARS:
        problem = "answer too long"
    if problem:
        quarantine(tracer, problem, text)
        raise OutputRejected(problem)
    return text
