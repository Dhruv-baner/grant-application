"""The browser asks permission (a preflight request) before every PUT, PATCH or JSON POST.
If these fail, buttons in the UI silently do nothing, so every method the UI uses is checked here."""
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/enquiries"),
    ("POST", "/api/enquiries"),
    ("POST", "/api/calculate"),
    ("POST", "/api/eligibility"),
    ("PUT", "/api/enquiries/1/draft"),
    ("PUT", "/api/enquiries/1/intake"),
    ("PATCH", "/api/enquiries/1/status"),
    ("POST", "/api/enquiries/1/ai/check"),
    ("POST", "/api/enquiries/1/ai/rewrite"),
    ("POST", "/api/enquiries/1/ai/translate"),
    ("GET", "/api/enquiries/1/ai/review"),
    ("POST", "/api/enquiries/1/research"),
    ("PUT", "/api/enquiries/1/research/1/decision"),
    ("POST", "/api/enquiries/1/research/replay"),
    ("POST", "/api/enquiries/1/research/save-example"),
    ("GET", "/api/enquiries/1/schemes"),
    ("GET", "/api/schemes"),
    ("GET", "/api/evals/report"),
    ("POST", "/api/evals/run"),
])
@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3001"])
def test_preflight_allows_what_the_ui_does(method, path, origin):
    r = client.options(path, headers={
        "Origin": origin, "Access-Control-Request-Method": method, "Access-Control-Request-Headers": "content-type"})
    assert r.status_code == 200, r.text
    assert r.headers["access-control-allow-origin"] == origin
    assert method in r.headers["access-control-allow-methods"]


def test_other_websites_are_not_allowed():
    r = client.options("/api/enquiries", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers
