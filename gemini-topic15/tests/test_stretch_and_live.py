"""Stretch behaviour, plus optional tests against the real API (RUN_LIVE=1)."""
import os

import pytest

from gemini_agent import runner
from gemini_agent.agent_loop import Agent, GeminiPlanner


def test_stretch_changes_behaviour():
    result = runner.run_task("stretch", "rehearsal")
    assert result["passed"] and result["behaviour_changed"]


def test_stretch_failure_is_contained(make_client):
    outcome = Agent(GeminiPlanner(make_client(("status", 400)))).run("check order A100")
    assert not outcome.completed and "stopped safely" in outcome.answer


def test_empty_goal(make_client):
    assert not Agent(GeminiPlanner(make_client())).run("  ").completed


@pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1" or not os.environ.get("GEMINI_API_KEY"),
                    reason="live test: set GEMINI_API_KEY and RUN_LIVE=1")
@pytest.mark.parametrize("task", ["task1", "task2", "task3", "task4"])
def test_live(task):
    result = runner.run_task(task, "live")
    assert result["passed"], result
