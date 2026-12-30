import pytest

from gemini_agent.client import GeminiClient
from gemini_agent.config import rehearsal_settings
from gemini_agent.fake_server import FakeGemini
from gemini_agent.tracing import Tracer


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Keep test traces out of the project and hide any real configuration."""
    monkeypatch.setenv("GEMINI_OUTPUT_DIR", str(tmp_path))
    for name in ("GEMINI_MODEL", "GEMINI_TIMEOUT_S", "GEMINI_MAX_ATTEMPTS", "GEMINI_MAX_HOPS",
                 "GEMINI_MAX_INPUT_TOKENS", "GEMINI_MAX_OUTPUT_TOKENS", "GEMINI_MAX_RUN_TOKENS"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


@pytest.fixture
def make_client():
    """Real SDK client wired to a fake server with the given scripted replies."""
    servers = []

    def build(*script, **changes):
        server = FakeGemini(*script).__enter__()
        servers.append(server)
        tracer = Tracer("test", "rehearsal")
        client = GeminiClient(rehearsal_settings(server.url).with_(**changes), tracer, sleep=lambda _: None)
        client.server = server
        return client

    yield build
    for server in servers:
        server.__exit__()


def kinds(client) -> list[str]:
    return [event["type"] for event in client.tracer.events]
