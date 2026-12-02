from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_ok_without_ai_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["ai_enabled"] is False
    assert body["database"] == "ok"


def test_health_reports_ai_on_when_key_set(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    assert client.get("/health").json()["ai_enabled"] is True


def test_blank_key_counts_as_off(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "   ")
    assert client.get("/health").json()["ai_enabled"] is False


def test_health_never_leaks_the_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-secret-value")
    assert "sk-test-secret-value" not in client.get("/health").text
