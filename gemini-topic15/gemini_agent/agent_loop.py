"""Stretch task: an observe-plan-act agent loop with a swappable planner.

This is a minimal rebuild of a Topic 1 style loop. Replace `Agent` with your own
Topic 1 code if you have it; only `GeminiPlanner` needs to be plugged in.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .client import GeminiClient
from .function_loop import run_function_loop
from .guardrails import GuardrailError
from .tools import execute


@dataclass
class Outcome:
    completed: bool
    answer: str
    actions: list[str]


class Planner(Protocol):
    name: str

    def act(self, goal: str) -> Outcome: ...


class RulePlanner:
    """Baseline without a model: it can only look up a fixed order."""
    name = "rule-based (no model)"

    def act(self, goal: str) -> Outcome:
        result = execute("get_order_status", {"order_id": "A100"})
        return Outcome(False, f"Order record: {result}", ["get_order_status"])


class GeminiPlanner:
    name = "gemini"

    def __init__(self, client: GeminiClient) -> None:
        self.client = client

    def act(self, goal: str) -> Outcome:
        result = run_function_loop(self.client, goal)
        return Outcome(result.status == "ok", result.answer, [c["name"] for c in result.tool_calls])


class Agent:
    def __init__(self, planner: Planner) -> None:
        self.planner = planner

    def run(self, goal: str) -> Outcome:
        goal = goal.strip()  # observe
        if not goal:
            return Outcome(False, "empty goal", [])
        try:
            return self.planner.act(goal)  # plan + act
        except GuardrailError as exc:
            return Outcome(False, f"stopped safely: {exc}", [])
