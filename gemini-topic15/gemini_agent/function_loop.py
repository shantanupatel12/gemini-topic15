"""Execute returned function calls until the model answers or a limit is hit."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from google.genai import types

from . import tools
from .client import GeminiClient
from .guardrails import OutputRejected, block_reason, validated_text

MAX_CALLS_PER_HOP = 8


@dataclass
class LoopResult:
    status: str  # ok | step_limit
    answer: str
    hops: int
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def run_function_loop(client: GeminiClient, goal: str, max_hops: int | None = None) -> LoopResult:
    max_hops = max_hops if max_hops is not None else client.settings.max_hops
    contents = [types.Content(role="user", parts=[types.Part(text=goal)])]
    config = types.GenerateContentConfig(
        tools=[types.Tool(function_declarations=tools.declarations())],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
    made: list[dict[str, Any]] = []
    for hop in range(1, max_hops + 1):
        response = client.generate(contents, config, purpose=f"tool-loop hop {hop}/{max_hops}")
        calls = response.function_calls or []
        if not calls or block_reason(response):
            return LoopResult("ok", validated_text(response, client.tracer), hop, made)
        if len(calls) > MAX_CALLS_PER_HOP:
            raise OutputRejected(f"model requested {len(calls)} calls in one turn")
        replies = []
        for call in calls:
            result = tools.execute(call.name or "", call.args)
            made.append({"name": call.name, "args": call.args, "response": result})
            client.tracer.event("tool_call", f"{call.name}({call.args}) -> {result}", tool=call.name,
                                args=call.args, result=result)
            replies.append(types.Part(function_response=types.FunctionResponse(
                id=call.id, name=call.name, response=result)))
        # The model turn is appended unchanged so thought signatures survive.
        contents.append(response.candidates[0].content)
        contents.append(types.Content(role="user", parts=replies))
    message = f"STEP LIMIT reached: max_hops={max_hops}; loop stopped."
    client.tracer.event("step_limit", message, logging.WARNING)
    return LoopResult("step_limit", message, max_hops, made)
