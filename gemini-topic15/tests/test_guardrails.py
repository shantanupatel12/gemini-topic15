import pytest

from conftest import kinds
from gemini_agent import runner
from gemini_agent.guardrails import BudgetExceeded, GeminiCallError, backoff_delay


def test_backoff_is_exponential_and_capped():
    assert [backoff_delay(n, 1, 5, 0) for n in (1, 2, 3, 4)] == [1, 2, 4, 5]


def test_retry_recovers_from_transient_errors(make_client):
    client = make_client(("status", 503), ("status", 429))
    assert runner.task1(client, {})["passed"]
    assert kinds(client).count("retry") == 2


def test_retry_is_capped(make_client):
    client = make_client(*[("status", 503)] * 5, max_attempts=3)
    with pytest.raises(GeminiCallError, match="3 attempts"):
        runner.task1(client, {})
    assert len(client.server.requests) == 3 and "retry_exhausted" in kinds(client)


def test_permanent_error_is_not_retried(make_client):
    client = make_client(("status", 400))
    with pytest.raises(GeminiCallError, match="400"):
        runner.task1(client, {})
    assert len(client.server.requests) == 1


def test_timeout_fires_and_is_retried(make_client):
    client = make_client(("delay", 1.0), timeout_s=0.3)
    assert runner.task1(client, {})["passed"]
    assert kinds(client).count("timeout") == 1


@pytest.mark.parametrize("changes", [{"max_input_tokens": 5}, {"max_run_tokens": 100}])
def test_budget_rejects_before_sending(make_client, changes):
    client = make_client(**changes)
    with pytest.raises(BudgetExceeded):
        runner.task1(client, {})
    assert not client.server.requests and "budget_rejected" in kinds(client)


def test_all_guardrail_demos_fire():
    result = runner.guardrail_demos("rehearsal")
    assert result["passed"], result
