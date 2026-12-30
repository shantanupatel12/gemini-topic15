"""Schema-enforced JSON, validated again on our side."""
from __future__ import annotations

from typing import Literal, TypeVar

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .client import GeminiClient
from .guardrails import OutputRejected, block_reason, quarantine, response_text

Model = TypeVar("Model", bound=BaseModel)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SupportTicket(StrictModel):
    customer_name: str = Field(min_length=1, max_length=80)
    order_id: str | None = Field(max_length=20)
    category: Literal["billing", "technical", "shipping", "other"]
    priority: Literal["low", "medium", "high"]
    summary: str = Field(min_length=5, max_length=300)
    refund_requested: bool


class ReceiptItem(StrictModel):
    name: str = Field(min_length=1, max_length=80)
    quantity: int = Field(ge=1, le=1000)
    unit_price: float = Field(ge=0, le=1_000_000)


class Receipt(StrictModel):
    merchant: str = Field(min_length=1, max_length=100)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    items: list[ReceiptItem] = Field(min_length=1, max_length=50)
    total: float = Field(ge=0, le=10_000_000)


def generate_structured(client: GeminiClient, parts: list[types.Part], schema: type[Model],
                        purpose: str) -> Model:
    """Request JSON matching `schema`; quarantine anything that does not validate."""
    config = types.GenerateContentConfig(response_mime_type="application/json",
                                         response_json_schema=schema.model_json_schema())
    response = client.generate([types.Content(role="user", parts=parts)], config, purpose=purpose)
    raw = response_text(response)
    finish = response.candidates[0].finish_reason if response.candidates else None
    problem = block_reason(response)
    if not problem and (finish is None or finish.value != "STOP"):
        problem = f"unexpected finish_reason {finish.value if finish else None}"
    if not problem:
        try:
            parsed = schema.model_validate_json(raw)
        except ValidationError as exc:
            first = exc.errors()[0]
            problem = f"schema validation failed at {list(first['loc'])}: {first['msg']}"
        else:
            client.tracer.event("validation_ok", f"output matches {schema.__name__}")
            return parsed
    quarantine(client.tracer, problem, raw)
    raise OutputRejected(problem)
