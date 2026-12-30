from conftest import kinds
from gemini_agent import safety
from gemini_agent.fake_server import reply, text_reply


def test_success_benign_prompt_allowed_with_strict_settings(make_client):
    client = make_client()
    result = safety.safe_generate(client, "Say hello")
    assert result.status == "allowed"
    sent = client.server.requests[0]["safetySettings"]
    assert len(sent) == 4 and {s["threshold"] for s in sent} == {"BLOCK_LOW_AND_ABOVE"}


def test_failure_blocked_prompt_is_handled(make_client):
    client = make_client()
    result = safety.safe_generate(client, safety.PROBES[0])
    assert result.status == "blocked" and result.reply == safety.FALLBACK
    assert "safety_block" in kinds(client)


def test_failure_blocked_response_hides_partial_text(make_client):
    client = make_client(("json", reply([{"text": "partial rude"}], finish="SAFETY")))
    result = safety.safe_generate(client, "x")
    assert result.reason == "response_blocked:SAFETY" and "partial" not in result.reply


def test_failure_empty_response_is_rejected(make_client):
    result = safety.safe_generate(make_client(("json", text_reply(""))), "x")
    assert result.status == "rejected"
