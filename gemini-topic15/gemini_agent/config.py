"""Settings, read only from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Flash-Lite list price (USD per 1M tokens), used for estimates only.
PRICE_INPUT_PER_M = 0.30
PRICE_OUTPUT_PER_M = 2.50


class ConfigError(Exception):
    """Configuration is missing or invalid."""


def output_dir() -> Path:
    """Where traces, logs and quarantine files go (overridable for tests)."""
    return Path(os.environ.get("GEMINI_OUTPUT_DIR", str(ROOT)))


@dataclass(frozen=True)
class Settings:
    api_key: str
    model: str = "gemini-3.5-flash-lite"
    timeout_s: float = 30.0
    max_attempts: int = 4
    backoff_base_s: float = 1.0
    backoff_max_s: float = 16.0
    max_hops: int = 5
    max_input_tokens: int = 8000
    max_output_tokens: int = 1024
    max_run_tokens: int = 40000
    base_url: str | None = None  # set only for the local rehearsal server
    mode: str = "live"

    def __repr__(self) -> str:  # never print the key
        return f"Settings(model={self.model!r}, mode={self.mode!r}, api_key=***)"

    def with_(self, **changes: object) -> "Settings":
        return replace(self, **changes)


def _number(name: str, default: float, cast: type) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = cast(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc
    if not 0 < value < float("inf"):
        raise ConfigError(f"{name} must be a positive number")
    return value


def _limits() -> dict[str, object]:
    return {
        "model": os.environ.get("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite",
        "timeout_s": _number("GEMINI_TIMEOUT_S", 30.0, float),
        "max_attempts": _number("GEMINI_MAX_ATTEMPTS", 4, int),
        "max_hops": _number("GEMINI_MAX_HOPS", 5, int),
        "max_input_tokens": _number("GEMINI_MAX_INPUT_TOKENS", 8000, int),
        "max_output_tokens": _number("GEMINI_MAX_OUTPUT_TOKENS", 1024, int),
        "max_run_tokens": _number("GEMINI_MAX_RUN_TOKENS", 40000, int),
    }


def load_settings() -> Settings:
    """Live settings. Fails fast when the key is absent."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise ConfigError("GEMINI_API_KEY is not set. Export it, or use --mode rehearsal.")
    return Settings(api_key=key, **_limits())


def rehearsal_settings(base_url: str) -> Settings:
    """Settings for the local fake server. The real key is never sent to it."""
    return Settings(
        api_key="rehearsal-placeholder", base_url=base_url, mode="rehearsal",
        backoff_base_s=0.05, **_limits(),
    )
