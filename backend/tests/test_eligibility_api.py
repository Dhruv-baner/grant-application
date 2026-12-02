import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "enquiries"


def body(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["request"]


def test_sample_over_the_api():
    r = client.post("/api/eligibility", json=body("musterfeld"))
    assert r.status_code == 200
    out = r.json()
    assert out["source"] == "rules" and out["verdict"] == "likely_rd"
    assert [c["status"] for c in out["criteria"]] == ["covered"] * 3
    assert out["criteria"][0]["evidence"][0]["sentence"]


def test_routine_case_over_the_api_requires_confirmation():
    out = client.post("/api/eligibility", json=body("website_redesign")).json()
    assert out["verdict"] == "unlikely" and out["requires_confirmation"] is True


def test_empty_object_is_accepted_and_asks_for_more():
    out = client.post("/api/eligibility", json={}).json()
    assert out["verdict"] == "needs_info" and out["gate"]["germany"] == "unknown"


@pytest.mark.parametrize("payload", [
    {"problem": "a" * 5001},
    {"problem": 123},
    {"registered_in_germany": "maybe"},
    {"unexpected": "field"},
    ["not", "an", "object"],
])
def test_bad_input_is_rejected(payload):
    assert client.post("/api/eligibility", json=payload).status_code == 422


def test_malformed_json_is_rejected():
    assert client.post("/api/eligibility", content="{oops", headers={"content-type": "application/json"}).status_code == 422
