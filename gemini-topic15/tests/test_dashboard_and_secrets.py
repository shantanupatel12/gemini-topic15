from fastapi.testclient import TestClient

from dashboard.app import app
from scripts.check_secrets import scan

web = TestClient(app)
HEADER = {"X-Dashboard": "1"}


def test_run_and_read_trace():
    result = web.post("/api/run", json={"task": "task2"}, headers=HEADER).json()
    assert result["passed"]
    assert web.get(f"/api/traces/{result['trace_id']}").json()["task"] == "task2"
    assert web.get("/api/metrics").json()[0]["tool_calls"] == 2
    assert web.get("/api/logs").json()["lines"]


def test_failure_cross_site_post_and_bad_input_rejected():
    assert web.post("/api/run", json={"task": "task1"}).status_code == 403
    assert web.post("/api/run", json={"task": "rm"}, headers=HEADER).status_code == 422
    bad = {"task": "task4", "image_base64": "!!!"}
    assert web.post("/api/run", json=bad, headers=HEADER).status_code == 400
    assert web.get("/api/traces/..%5Csecret").status_code in (400, 404)
    assert web.get("/", headers={"host": "evil.example"}).status_code == 400


def test_secret_scan_success_and_failure(tmp_path):
    assert scan()[1] == []
    (tmp_path / "leak.py").write_text("k = '" + "AIza" + "x" * 35 + "'")
    assert scan(tmp_path)[1] == ["leak.py"]
