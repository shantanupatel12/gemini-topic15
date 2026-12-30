import pytest

from conftest import kinds
from gemini_agent import runner, tools
from gemini_agent.fake_server import call_reply, text_reply
from gemini_agent.function_loop import run_function_loop


def test_success_loop_executes_calls_and_returns_ids(make_client):
    client = make_client()
    result = run_function_loop(client, runner.DEFAULT_GOAL)
    assert result.status == "ok"
    assert [c["name"] for c in result.tool_calls] == ["get_order_status", "word_count"]
    assert result.tool_calls[1]["response"] == {"result": {"count": 7}}
    second = client.server.requests[1]["contents"]
    assert second[1]["parts"][0]["thoughtSignature"]  # model turn preserved
    assert second[2]["parts"][0]["functionResponse"]["id"] == "call-0"


def test_failure_step_limit(make_client):
    loop = ("json", call_reply(("word_count", {"text": "a"})))
    client = make_client(loop, loop)
    result = run_function_loop(client, "go", max_hops=2)
    assert result.status == "step_limit" and "STEP LIMIT" in result.answer
    assert "step_limit" in kinds(client) and len(client.server.requests) == 2


def test_failure_bad_call_is_reported_to_model_not_raised(make_client):
    client = make_client(("json", call_reply(("delete_disk", {}), ("word_count", {"text": 5}))),
                         ("json", text_reply("sorry")))
    result = run_function_loop(client, "go")
    assert all("error" in call["response"] for call in result.tool_calls)
    assert result.answer == "sorry"


@pytest.mark.parametrize("expression", ["__import__('os')", "2**9999", "1/0", "(" * 90])
def test_failure_calculator_rejects_unsafe_input(expression):
    assert "error" in tools.execute("calculator", {"expression": expression})


def test_calculator_success():
    assert tools.execute("calculator", {"expression": "(2+3)*4"}) == {"result": {"value": 20}}
