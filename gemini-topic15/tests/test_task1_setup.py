import pytest

from gemini_agent import config, runner


def test_success_client_answers(make_client):
    result = runner.task1(make_client(), {})
    assert result["passed"] and result["answer"]
    assert result["model"] == "gemini-3.5-flash-lite"


def test_failure_missing_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(config.ConfigError, match="GEMINI_API_KEY"):
        config.load_settings()
    result = runner.run_task("task1", "live")
    assert result["passed"] is False and "GEMINI_API_KEY" in result["error"]


def test_key_comes_from_env_and_is_never_printed(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-secret")
    settings = config.load_settings()
    assert settings.api_key == "unit-test-secret"
    assert "unit-test-secret" not in repr(settings)


def test_failure_bad_numeric_setting(monkeypatch):
    monkeypatch.setenv("GEMINI_TIMEOUT_S", "soon")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    with pytest.raises(config.ConfigError):
        config.load_settings()
