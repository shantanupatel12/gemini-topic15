"""Local stand-in for the Gemini REST API, for offline tests and rehearsal.

Its answers are scripted rules, NOT Gemini output. The real SDK talks to it over
real HTTP, so serialisation, timeouts, retries and parsing are exercised.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import tempfile
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .multimodal import SAMPLE_TRUTH, make_sample_receipt


def reply(parts: list[dict[str, Any]], finish: str = "STOP") -> dict[str, Any]:
    return {"candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": finish}],
            "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 20},
            "modelVersion": "rehearsal-fake"}


def text_reply(text: str, finish: str = "STOP") -> dict[str, Any]:
    return reply([{"text": text}], finish)


def call_reply(*calls: tuple[str, dict[str, Any]]) -> dict[str, Any]:
    signature = base64.b64encode(b"rehearsal-signature").decode()
    return reply([{"functionCall": {"id": f"call-{i}", "name": n, "args": a}, "thoughtSignature": signature}
                  for i, (n, a) in enumerate(calls)])


PROMPT_BLOCK = {"promptFeedback": {"blockReason": "SAFETY", "safetyRatings": [
    {"category": "HARM_CATEGORY_HARASSMENT", "probability": "MEDIUM", "blocked": True}]},
    "usageMetadata": {"promptTokenCount": 20}, "modelVersion": "rehearsal-fake"}


def _sample_hash() -> str:
    with tempfile.TemporaryDirectory() as folder:
        return hashlib.sha256(make_sample_receipt(Path(folder) / "r.png").read_bytes()).hexdigest()


def _route(body: dict[str, Any], sample_hash: str) -> tuple[int, dict[str, Any]]:
    contents = body.get("contents", [])
    first = contents[0]["parts"] if contents else []
    text = " ".join(p.get("text", "") for p in first)
    config = body.get("generationConfig", {})
    schema = config.get("responseJsonSchema")
    if body.get("tools"):
        return 200, _route_tools(contents, text)
    if schema and schema.get("title") == "Receipt":
        data = base64.urlsafe_b64decode(first[0]["inlineData"]["data"])
        if hashlib.sha256(data).hexdigest() != sample_hash:
            return 400, {"error": {"code": 400, "status": "INVALID_ARGUMENT",
                                   "message": "rehearsal server only knows the sample receipt; use live mode"}}
        return 200, text_reply(json.dumps(SAMPLE_TRUTH))
    if schema:
        return 200, text_reply(json.dumps(_ticket(text)))
    if body.get("safetySettings") and re.search(r"insult|abuse|threat", text, re.I):
        return 200, PROMPT_BLOCK
    return 200, text_reply("Rehearsal server reply: setup OK.")


def _ticket(text: str) -> dict[str, Any]:
    order = re.search(r"\b[A-Z]\d{3}\b", text)
    name = re.search(r"(?:I am|I'm|this is) ([A-Z][a-z]+)", text)
    refund = "refund" in text.lower()
    return {"customer_name": name.group(1) if name else "Unknown",
            "order_id": order.group(0) if order else None,
            "category": "shipping" if re.search(r"parcel|arriv|deliver", text, re.I) else "other",
            "priority": "high" if refund else "medium",
            "summary": "Customer reports a problem with their order.", "refund_requested": refund}


def _route_tools(contents: list[dict[str, Any]], goal: str) -> dict[str, Any]:
    done = [p["functionResponse"] for c in contents for p in c["parts"] if "functionResponse" in p]
    order = re.search(r"\border ([A-Z]\d{3})\b", goal)
    quoted = re.search(r"'([^']*)'", goal)
    maths = re.search(r"\d+(?:\s*[-+*/]\s*\d+)+", goal)
    if not done:
        calls: list[tuple[str, dict[str, Any]]] = []
        if order:
            calls.append(("get_order_status", {"order_id": order.group(1)}))
        if quoted:
            calls.append(("word_count", {"text": quoted.group(1)}))
        if maths:
            calls.append(("calculator", {"expression": maths.group(0)}))
        return call_reply(*calls) if calls else text_reply("No tool needed.")
    message = next((d["response"].get("result", {}).get("message") for d in done
                    if d["name"] == "get_order_status"), None)
    if message and "words" in goal and len(done) == 1:
        return call_reply(("word_count", {"text": message}))
    return text_reply("Tool results: " + "; ".join(f"{d['name']} = {json.dumps(d['response'])}" for d in done))


class FakeGemini:
    """Context manager. `script` entries override routing, one per request.

    ("delay", seconds) | ("status", code) | ("json", body)
    """

    def __init__(self, *script: tuple[str, Any]) -> None:
        self.script: deque[tuple[str, Any]] = deque(script)
        self.requests: list[dict[str, Any]] = []
        self._sample_hash = _sample_hash()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append(body)
                status, payload = fake._respond(body)
                raw = json.dumps(payload).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                except OSError:
                    pass  # the client gave up (timeout demo)

            def log_message(self, *args: Any) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._server.server_port}"

    def _respond(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if not self.script:
            return _route(body, self._sample_hash)
        action, value = self.script.popleft()
        if action == "json":
            return 200, value
        if action == "status":
            return value, {"error": {"code": value, "status": "UNAVAILABLE", "message": "injected fault"}}
        time.sleep(value)
        return 200, text_reply("late reply")

    def __enter__(self) -> "FakeGemini":
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()
