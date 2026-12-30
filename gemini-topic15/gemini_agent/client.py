"""The single guarded path to Gemini: budget, timeout, retry, trace."""
from __future__ import annotations

import logging
import math
import random
import time
from typing import Callable

import httpx2  # the HTTP library google-genai 3.x raises from
from google import genai
from google.genai import errors, types

from .config import PRICE_INPUT_PER_M, PRICE_OUTPUT_PER_M, Settings
from .guardrails import (TRANSIENT_CODES, BudgetExceeded, GeminiCallError, backoff_delay,
                         estimate_tokens)
from .tracing import Tracer, scrub


class GeminiClient:
    def __init__(self, settings: Settings, tracer: Tracer,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.settings, self.tracer, self._sleep = settings, tracer, sleep
        self.tokens_used = 0
        self._sdk = genai.Client(api_key=settings.api_key, vertexai=False, http_options=self._http_options())

    def _http_options(self) -> types.HttpOptions:
        s = self.settings
        return types.HttpOptions(
            base_url=s.base_url,
            timeout=max(1, int(s.timeout_s * 1000)),
            # The API rejects server deadlines under 10s; the local timeout still applies.
            headers={"X-Server-Timeout": str(max(10, math.ceil(s.timeout_s)))},
            retry_options=types.HttpRetryOptions(attempts=1),  # retries are ours, and logged
            client_args={"trust_env": False} if s.base_url else None,
        )

    def _check_budget(self, contents: list[types.Content], config: types.GenerateContentConfig) -> int:
        s = self.settings
        estimate = estimate_tokens(contents, config)
        projected = self.tokens_used + estimate + s.max_output_tokens
        if estimate > s.max_input_tokens or projected > s.max_run_tokens:
            message = (f"BUDGET REJECTED: estimated input {estimate} (limit {s.max_input_tokens}), "
                       f"projected run total {projected} (limit {s.max_run_tokens}). Request not sent.")
            self.tracer.event("budget_rejected", message, logging.WARNING, estimate=estimate)
            raise BudgetExceeded(message)
        return estimate

    def generate(self, contents: list[types.Content],
                 config: types.GenerateContentConfig | None = None,
                 purpose: str = "generate") -> types.GenerateContentResponse:
        s = self.settings
        config = (config or types.GenerateContentConfig()).model_copy(
            update={"max_output_tokens": s.max_output_tokens})
        estimate = self._check_budget(contents, config)
        for attempt in range(1, s.max_attempts + 1):
            self.tracer.event("model_request", f"{purpose}: model={s.model} attempt={attempt}/{s.max_attempts}",
                              estimated_input_tokens=estimate, timeout_s=s.timeout_s)
            started = time.perf_counter()
            try:
                response = self._sdk.models.generate_content(model=s.model, contents=contents, config=config)
            except httpx2.TimeoutException as exc:
                reason = f"TIMEOUT fired after {s.timeout_s}s ({type(exc).__name__})"
                self.tracer.event("timeout", reason, logging.WARNING, latency_ms=self._ms(started))
            except httpx2.TransportError as exc:
                reason = f"transport error {type(exc).__name__}"
                self.tracer.event("model_error", reason, logging.WARNING, latency_ms=self._ms(started))
            except errors.APIError as exc:
                reason = f"HTTP {exc.code} {exc.status}: {scrub(str(exc.message))[:300]}"
                self.tracer.event("model_error", reason, logging.WARNING, latency_ms=self._ms(started))
                if exc.code not in TRANSIENT_CODES:
                    raise GeminiCallError(reason) from exc
            else:
                self._record(response, purpose, self._ms(started))
                return response
            self._wait_or_give_up(attempt, reason)
        raise GeminiCallError(f"gave up after {s.max_attempts} attempts: {reason}")

    def _wait_or_give_up(self, attempt: int, reason: str) -> None:
        s = self.settings
        if attempt >= s.max_attempts:
            self.tracer.event("retry_exhausted", f"RETRY CAP reached ({s.max_attempts} attempts): {reason}", logging.ERROR)
            raise GeminiCallError(f"gave up after {s.max_attempts} attempts: {reason}")
        delay = backoff_delay(attempt, s.backoff_base_s, s.backoff_max_s, random.random())
        self.tracer.event("retry", f"RETRY {attempt}/{s.max_attempts - 1} in {delay:.2f}s after {reason}",
                          logging.WARNING, delay_s=round(delay, 3))
        self._sleep(delay)

    @staticmethod
    def _ms(started: float) -> float:
        return round((time.perf_counter() - started) * 1000, 1)

    def _record(self, response: types.GenerateContentResponse, purpose: str, latency_ms: float) -> None:
        usage = response.usage_metadata
        tokens_in = (usage.prompt_token_count or 0) if usage else 0
        tokens_out = ((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)) if usage else 0
        self.tokens_used += tokens_in + tokens_out
        cost = (tokens_in * PRICE_INPUT_PER_M + tokens_out * PRICE_OUTPUT_PER_M) / 1_000_000
        finish = response.candidates[0].finish_reason if response.candidates else None
        self.tracer.event(
            "model_response", f"{purpose}: {latency_ms} ms, {tokens_in} in / {tokens_out} out tokens",
            latency_ms=latency_ms, input_tokens=tokens_in, output_tokens=tokens_out,
            est_cost_usd=round(cost, 8), finish_reason=finish.value if finish else None,
            model_version=response.model_version)
