import copy
import json
from pathlib import Path

import pytest

INTAKES = Path(__file__).resolve().parents[1] / "fixtures" / "intakes"


def load(name):
    return json.loads((INTAKES / f"{name}.json").read_text(encoding="utf-8"))


def create(client, name="musterfeld", confirm=None):
    data = load(name)
    body = {"intake": data["intake"], "confirm_low_eligibility": data["confirm_low_eligibility"] if confirm is None else confirm}
    return client.post("/api/enquiries", json=body)


def edit(client, eid, **body):
    return client.put(f"/api/enquiries/{eid}/draft", json=body)


# --- creating ---------------------------------------------------------------------------------

def test_create_sample_enquiry(client):
    r = create(client)
    assert r.status_code == 201
    d = r.json()
    assert d["status"] == "drafted" and d["version"] == 1 and d["source"] == "template"
    assert d["cost"]["total_credit"] == "117250.00"
    assert d["draft"]["costs"]["total_eligible"] == "335000.00"
    assert d["eligibility"]["verdict"] == "likely_rd"
    assert d["draft"]["title"].startswith("Battery-powered")


def test_unlikely_enquiry_needs_confirmation_and_nothing_is_saved_without_it(client):
    r = create(client, "website_redesign", confirm=False)
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["code"] == "confirmation_required" and detail["eligibility"]["verdict"] == "unlikely"
    assert client.get("/api/enquiries").json() == []


def test_confirmed_unlikely_enquiry_is_saved_with_a_warning_and_an_audit_entry(client):
    d = create(client, "website_redesign", confirm=True).json()
    assert d["draft"]["notes"][0]["severity"] == "warning"
    actions = [a["action"] for a in client.get(f"/api/enquiries/{d['id']}/audit").json()]
    assert "low_eligibility_confirmed" in actions


@pytest.mark.parametrize("mutate", [
    lambda i: i.update(company_name=""),
    lambda i: i.update(employees=0),
    lambda i: i.update(years=[]),
    lambda i: i["years"][0].update(personnel="-5"),
    lambda i: i["years"][0].update(personnel="abc"),
    lambda i: i.update(surprise="field"),
    lambda i: i.pop("employees"),
    lambda i: i.update(problem="x" * 5001),
])
def test_bad_input_is_rejected_and_nothing_is_saved(client, mutate):
    data = load("musterfeld")["intake"]
    mutate(data)
    assert client.post("/api/enquiries", json={"intake": data}).status_code == 422
    assert client.get("/api/enquiries").json() == []


def test_year_outside_the_window_gives_a_readable_message(client):
    data = load("musterfeld")["intake"]
    data["years"][0]["year"] = 2019
    r = client.post("/api/enquiries", json={"intake": data})
    assert r.status_code == 422 and "2022 to 2026" in r.json()["detail"]


def test_empty_and_garbage_bodies_are_rejected(client):
    assert client.post("/api/enquiries", json={}).status_code == 422
    assert client.post("/api/enquiries", content="nope", headers={"content-type": "application/json"}).status_code == 422


# --- reading ----------------------------------------------------------------------------------

def test_list_shows_the_queue_fields(client):
    create(client); create(client, "shop_recommendations")
    rows = client.get("/api/enquiries").json()
    assert len(rows) == 2
    first = next(r for r in rows if r["company_name"] == "Musterfeld Sensorik GmbH")
    assert first["status"] == "drafted" and first["verdict"] == "likely_rd"
    assert first["total_credit"] == "117250.00" and first["worst_rating"] == "strong"


def test_unknown_ids_give_404(client):
    for url in ("/api/enquiries/999", "/api/enquiries/999/versions", "/api/enquiries/999/audit"):
        assert client.get(url).status_code == 404
    eid = create(client).json()["id"]
    assert client.get(f"/api/enquiries/{eid}/versions/7").status_code == 404
    assert client.put("/api/enquiries/999/draft", json={"title": "x"}).status_code == 404
    assert client.patch("/api/enquiries/999/status", json={"status": "reviewed"}).status_code == 404


def test_non_numeric_id_is_rejected(client):
    assert client.get("/api/enquiries/abc").status_code == 422


# --- editing and versions -------------------------------------------------------------------------

def test_edit_creates_a_new_version_and_keeps_the_old_one(client):
    eid = create(client).json()["id"]
    before = client.get(f"/api/enquiries/{eid}").json()["draft"]
    r = edit(client, eid, sections={"summary": {"text": "Rewritten by the consultant."}})
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["source"] == "consultant"
    assert r.json()["draft"]["sections"][0]["text"] == "Rewritten by the consultant."
    v1 = client.get(f"/api/enquiries/{eid}/versions/1").json()
    assert v1["draft"] == before                      # version 1 is untouched
    versions = client.get(f"/api/enquiries/{eid}/versions").json()
    assert [(v["version"], v["source"]) for v in versions] == [(1, "template"), (2, "consultant")]


def test_edits_never_change_the_numbers(client):
    eid = create(client).json()["id"]
    r = edit(client, eid, sections={"costs": {"text": "EUR 1,000,000"}})
    assert r.status_code == 422 and "cost engine" in r.json()["detail"]
    assert client.get(f"/api/enquiries/{eid}").json()["draft"]["costs"]["total_credit"] == "117250.00"


def test_edit_validation(client):
    eid = create(client).json()["id"]
    assert edit(client, eid, title="").status_code == 422
    assert edit(client, eid, sections={"summary": {"text": "x" * 8001}}).status_code == 422
    assert edit(client, eid, surprise=1).status_code == 422


def test_many_edits_number_versions_in_order(client):
    eid = create(client).json()["id"]
    for n in range(3):
        edit(client, eid, title=f"Title {n}")
    assert [v["version"] for v in client.get(f"/api/enquiries/{eid}/versions").json()] == [1, 2, 3, 4]


# --- status rules -------------------------------------------------------------------------------

def status(client, eid, value):
    return client.patch(f"/api/enquiries/{eid}/status", json={"status": value})


def test_status_flow_and_forbidden_jumps(client):
    eid = create(client).json()["id"]
    assert status(client, eid, "sent").status_code == 409          # cannot skip review
    assert status(client, eid, "reviewed").json()["status"] == "reviewed"
    assert status(client, eid, "sent").json()["status"] == "sent"
    r = status(client, eid, "drafted")
    assert r.status_code == 409 and "final" in r.json()["detail"]


def test_unknown_status_value_is_rejected(client):
    eid = create(client).json()["id"]
    assert status(client, eid, "banana").status_code == 422


def test_editing_after_review_reopens_the_draft(client):
    eid = create(client).json()["id"]
    status(client, eid, "reviewed")
    r = edit(client, eid, title="Late change")
    assert r.json()["status"] == "drafted"
    actions = [a["action"] for a in client.get(f"/api/enquiries/{eid}/audit").json()]
    assert actions.count("status_changed") == 2


def test_sent_enquiries_are_locked(client):
    data = load("musterfeld")
    eid = create(client).json()["id"]
    status(client, eid, "reviewed"); status(client, eid, "sent")
    assert edit(client, eid, title="Nope").status_code == 409
    assert client.put(f"/api/enquiries/{eid}/intake", json={"intake": data["intake"]}).status_code == 409
    assert len(client.get(f"/api/enquiries/{eid}/versions").json()) == 1


# --- updating the intake ---------------------------------------------------------------------------

def test_intake_update_regenerates_the_draft_as_a_new_version(client):
    data = load("musterfeld")
    eid = create(client).json()["id"]
    changed = copy.deepcopy(data["intake"])
    changed["years"][0]["personnel"] = "300000"
    r = client.put(f"/api/enquiries/{eid}/intake", json={"intake": changed})
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["source"] == "template"
    assert r.json()["cost"]["total_eligible"] == "355000.00"        # 300,000 + 35,000 + 20,000
    old = client.get(f"/api/enquiries/{eid}/versions/1").json()
    assert old["cost"]["total_eligible"] == "335000.00"             # history keeps what was true then
    assert old["intake"]["years"][0]["personnel"] == "280000"      # intake echoes what was entered


def test_invalid_intake_update_changes_nothing(client):
    data = load("musterfeld")
    eid = create(client).json()["id"]
    bad = copy.deepcopy(data["intake"])
    bad["years"][0]["year"] = 2010
    assert client.put(f"/api/enquiries/{eid}/intake", json={"intake": bad}).status_code == 422
    assert len(client.get(f"/api/enquiries/{eid}/versions").json()) == 1


def test_intake_update_after_review_reopens(client):
    data = load("musterfeld")
    eid = create(client).json()["id"]
    status(client, eid, "reviewed")
    r = client.put(f"/api/enquiries/{eid}/intake", json={"intake": data["intake"]})
    assert r.json()["status"] == "drafted"


# --- audit trail ----------------------------------------------------------------------------------

def test_audit_trail_records_what_happened_in_order(client):
    eid = create(client).json()["id"]
    edit(client, eid, title="Edited")
    status(client, eid, "reviewed")
    trail = client.get(f"/api/enquiries/{eid}/audit").json()
    assert [a["action"] for a in trail] == ["created", "draft_generated", "draft_edited", "status_changed"]
    assert trail[3]["detail"] == {"from": "drafted", "to": "reviewed"}
    assert all(a["at"] and a["actor"] for a in trail)


# --- demo data ------------------------------------------------------------------------------------

def test_seed_loads_the_demo_enquiries_once(client):
    first = client.post("/api/demo/seed").json()
    assert len(first["created"]) == 4 and first["skipped"] == []
    second = client.post("/api/demo/seed").json()
    assert second["created"] == [] and len(second["skipped"]) == 4
    rows = client.get("/api/enquiries").json()
    assert {r["company_name"]: r["verdict"] for r in rows}["Beispiel Werbetechnik GmbH"] == "unlikely"
    recycling = next(r for r in rows if r["company_name"] == "Rheinland Recycling GmbH")
    detail = client.get(f"/api/enquiries/{recycling['id']}").json()
    assert [l["year"] for l in detail["draft"]["costs"]["lines"]] == [2025, 2026]


def test_money_is_always_a_string(client):
    d = create(client).json()
    assert isinstance(d["cost"]["total_credit"], str) and isinstance(d["draft"]["costs"]["lines"][0]["eligible"], str)
