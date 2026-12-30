import json

import pytest

from conftest import kinds
from gemini_agent import runner
from gemini_agent.fake_server import text_reply
from gemini_agent.guardrails import OutputRejected

GOOD = {"customer_name": "Asha", "order_id": None, "category": "other", "priority": "low",
        "summary": "A short summary.", "refund_requested": False}


def test_success_schema_is_sent_and_output_validated(make_client):
    client = make_client()
    ticket = runner.task3(client, {})["ticket"]
    assert ticket["order_id"] == "B200" and ticket["refund_requested"] is True
    sent = client.server.requests[0]["generationConfig"]
    assert sent["responseMimeType"] == "application/json"
    assert sent["responseJsonSchema"]["additionalProperties"] is False
    assert "validation_ok" in kinds(client)


@pytest.mark.parametrize("raw", [
    "not json",
    json.dumps({**GOOD, "priority": "urgent"}),
    json.dumps({**GOOD, "extra": 1}),
    json.dumps({**GOOD, "refund_requested": "no"}),
])
def test_failure_invalid_output_is_quarantined(make_client, isolated, raw):
    client = make_client(("json", text_reply(raw)))
    with pytest.raises(OutputRejected):
        runner.task3(client, {})
    assert "quarantine" in kinds(client)
    assert list((isolated / "quarantine").glob("*.json"))


def test_failure_truncated_output(make_client):
    client = make_client(("json", text_reply(json.dumps(GOOD), finish="MAX_TOKENS")))
    with pytest.raises(OutputRejected, match="MAX_TOKENS"):
        runner.task3(client, {})
