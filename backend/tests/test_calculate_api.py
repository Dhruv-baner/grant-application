import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.calculate import get_current_year
from app.main import app

client = TestClient(app)
SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "sample_musterfeld.json").read_text())


@pytest.fixture(autouse=True)
def fixed_year():
    app.dependency_overrides[get_current_year] = lambda: 2026
    yield
    app.dependency_overrides.clear()


def post(body):
    return client.post("/api/calculate", json=body)


def test_sample_over_the_api():
    r = post(SAMPLE)
    assert r.status_code == 200
    body = r.json()
    assert body["total_eligible"] == "335000.00"
    assert body["total_credit"] == "117250.00"
    assert body["is_sme"] is True


def test_money_is_returned_as_strings_not_floats():
    body = post(SAMPLE).json()
    assert isinstance(body["total_credit"], str)
    row = body["years"][0]
    assert all(isinstance(row[k], str) for k in ("personnel", "contractors_eligible", "eligible", "credit"))


def test_numeric_json_input_is_accepted_too():
    body = {**SAMPLE, "years": [{"year": 2026, "personnel": 280000, "contractors": 50000.5, "depreciation": 20000}]}
    assert post(body).status_code == 200


@pytest.mark.parametrize("mutation", [
    lambda b: b["years"][0].update(personnel="-1"),
    lambda b: b["years"][0].update(personnel="abc"),
    lambda b: b["years"][0].update(personnel="NaN"),
    lambda b: b["years"][0].update(personnel="Infinity"),
    lambda b: b["years"][0].update(personnel="1.234"),            # more than cents
    lambda b: b["company"].update(employees=0),
    lambda b: b["company"].update(employees="many"),
    lambda b: b["company"].update(annual_revenue="-5"),
    lambda b: b.update(years=[]),
    lambda b: b.update(time_share_percent="0"),
    lambda b: b.update(time_share_percent="101"),
    lambda b: b.update(unexpected_field=1),
    lambda b: b.pop("company"),
])
def test_bad_input_is_rejected_with_422(mutation):
    body = json.loads(json.dumps(SAMPLE))
    mutation(body)
    assert post(body).status_code == 422


def test_year_outside_window_gives_a_readable_message():
    body = json.loads(json.dumps(SAMPLE))
    body["years"][0]["year"] = 2021
    r = post(body)
    assert r.status_code == 422
    assert "2022 to 2026" in r.json()["detail"]


def test_empty_body_is_rejected():
    assert client.post("/api/calculate", json={}).status_code == 422
    assert client.post("/api/calculate", content="not json").status_code == 422
