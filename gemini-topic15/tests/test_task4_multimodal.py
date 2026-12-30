import io
import json

import pytest
from PIL import Image

from conftest import kinds
from gemini_agent import multimodal, runner
from gemini_agent.fake_server import text_reply
from gemini_agent.guardrails import OutputRejected


def test_success_image_and_text_are_sent_and_fields_extracted(make_client):
    client = make_client()
    result = runner.task4(client, {})
    assert result["receipt"]["total"] == 670.0 and result["field_accuracy"] == "13/13"
    parts = client.server.requests[0]["contents"][0]["parts"]
    assert parts[0]["inlineData"]["mime_type"] == "image/png" and parts[1]["text"]


@pytest.mark.parametrize("data", [b"", b"not an image", b"x" * (5 * 1024 * 1024)])
def test_failure_invalid_image_is_refused_before_any_call(make_client, data):
    client = make_client()
    with pytest.raises(multimodal.InvalidImage):
        multimodal.extract_receipt(client, data)
    assert not client.server.requests


def test_failure_unsupported_format(make_client):
    buffer = io.BytesIO()
    Image.new("RGB", (5, 5)).save(buffer, "GIF")
    with pytest.raises(multimodal.InvalidImage, match="GIF"):
        multimodal.extract_receipt(make_client(), buffer.getvalue())


def test_failure_inconsistent_total_is_quarantined(make_client, tmp_path):
    wrong = {**multimodal.SAMPLE_TRUTH, "total": 9999.0}
    client = make_client(("json", text_reply(json.dumps(wrong))))
    image = multimodal.make_sample_receipt(tmp_path / "r.png").read_bytes()
    with pytest.raises(OutputRejected, match="does not equal"):
        multimodal.extract_receipt(client, image)
    assert "quarantine" in kinds(client)
