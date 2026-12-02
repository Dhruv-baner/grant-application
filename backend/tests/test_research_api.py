import json
from pathlib import Path

import pytest

from app.ai.errors import AIFailed
from app.api import research as research_api
from tests.ai_fakes import FakeLLM, critic_ok, judge_ok
from tests.research_fakes import URL_A, FakeResearcher, good_blocks, results, search, text

INTAKES = Path(__file__).resolve().parents[1] / "fixtures" / "intakes"


def create(client, name="musterfeld"):
    data = json.loads((INTAKES / f"{name}.json").read_text(encoding="utf-8"))
    r = client.post("/api/enquiries", json={"intake": data["intake"], "confirm_low_eligibility": data["confirm_low_eligibility"]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def run(client, eid, **body):
    return client.post(f"/api/enquiries/{eid}/research", json=body)


def nl_blocks():
    return [search("q"), results(URL_A), text("[NETHERLANDS] "), text("It has a subsidiary in Eindhoven.", (URL_A, "Tochtergesellschaft in Eindhoven"))]


@pytest.fixture
def examples(tmp_path, monkeypatch):
    monkeypatch.setattr(research_api, "EXAMPLES_DIR", tmp_path)
    return tmp_path


# --- running -------------------------------------------------------------------------------------------

def test_research_is_off_without_a_key_and_saves_nothing(client):
    eid = create(client)
    r = run(client, eid)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "ai_unavailable"
    assert client.get(f"/api/enquiries/{eid}/research").json() is None


def test_a_run_returns_cited_findings_flags_and_what_was_searched(client, research):
    eid = create(client)
    fake = research(FakeResearcher(searches=2))
    r = run(client, eid, website="https://www.musterfeld.example")
    assert r.status_code == 200
    d = r.json()
    assert fake.calls[0]["company"] == "Musterfeld Sensorik GmbH" and fake.calls[0]["website"] == "https://www.musterfeld.example"
    assert [(f["tag"], f["decision"]) for f in d["findings"]] == [("GERMANY", "undecided"), ("EMPLOYEES", "undecided"), ("RD", "undecided")]
    assert d["findings"][0]["sources"][0]["url"] == URL_A and d["queries"] == ["Musterfeld Sensorik GmbH Augsburg"]
    assert [f["code"] for f in d["flags"]] == ["SIZE_SME"] and "310" in d["flags"][0]["message"]
    assert d["cached"] is False and d["searches"] == 2 and d["model"] == "claude-sonnet-5-5"
    assert client.get(f"/api/enquiries/{eid}/research").json()["id"] == d["id"]
    assert "research_run" in [a["action"] for a in client.get(f"/api/enquiries/{eid}/audit").json()]


@pytest.mark.parametrize("site", ["javascript:alert(1)", "www.example.de", "https://a b.de", "https://" + "a" * 300])
def test_a_bad_website_is_refused_before_anything_is_searched(client, research, site):
    eid = create(client)
    fake = research(FakeResearcher())
    assert run(client, eid, website=site).status_code == 422 and fake.calls == []


def test_a_failed_search_saves_nothing_and_says_why(client, research):
    eid = create(client)
    research(FakeResearcher(error=AIFailed("The AI service refused the request: web search is not enabled for this organization.")))
    r = run(client, eid)
    assert r.status_code == 502 and "web search is not enabled" in r.json()["detail"]["message"]
    assert client.get(f"/api/enquiries/{eid}/research").json() is None


def test_nothing_found_is_a_normal_answer(client, research):
    eid = create(client)
    research(FakeResearcher(blocks=[search("q"), results(URL_A), text("[NONE] Nothing found.")]))
    d = run(client, eid).json()
    assert [f["tag"] for f in d["findings"]] == ["NONE"] and [f["code"] for f in d["flags"]] == ["NOTHING_FOUND"]


def test_uncited_claims_never_reach_the_consultant(client, research):
    eid = create(client)
    research(FakeResearcher(blocks=[search("q"), results(URL_A), text("[RD] It is a world leader in sensors.")]))
    d = run(client, eid).json()
    assert d["findings"] == [] and d["dropped"] == 1


def test_research_changes_no_number_and_no_draft(client, research):
    eid = create(client)
    before = client.get(f"/api/enquiries/{eid}").json()
    research(FakeResearcher())
    run(client, eid)
    after = client.get(f"/api/enquiries/{eid}").json()
    assert after["cost"] == before["cost"] and after["draft"] == before["draft"] and after["version"] == 1
    assert after["eligibility"] == before["eligibility"] and after["intake"]["employees"] == 85


def test_unknown_enquiries_give_404(client, research):
    research(FakeResearcher())
    assert run(client, 999).status_code == 404
    assert client.get("/api/enquiries/999/research").status_code == 404
    assert client.get("/api/enquiries/999/schemes").status_code == 404


# --- accepting and rejecting -------------------------------------------------------------------------

def decide(client, eid, rid, index, decision):
    return client.put(f"/api/enquiries/{eid}/research/{rid}/decision", json={"index": index, "decision": decision})


def test_rejecting_a_finding_removes_its_flag_and_undoing_it_brings_it_back(client, research):
    eid = create(client)
    research(FakeResearcher())
    rid = run(client, eid).json()["id"]
    assert [f["code"] for f in decide(client, eid, rid, 1, "rejected").json()["flags"]] == []
    d = decide(client, eid, rid, 1, "undecided").json()
    assert [f["code"] for f in d["flags"]] == ["SIZE_SME"] and d["findings"][1]["decision"] == "undecided"
    assert decide(client, eid, rid, 1, "accepted").json()["findings"][1]["decision"] == "accepted"
    assert [a["detail"]["decision"] for a in client.get(f"/api/enquiries/{eid}/audit").json() if a["action"] == "research_decision"] == ["rejected", "undecided", "accepted"]


def test_decisions_survive_a_reload(client, research):
    eid = create(client)
    research(FakeResearcher())
    rid = run(client, eid).json()["id"]
    decide(client, eid, rid, 0, "accepted")
    assert client.get(f"/api/enquiries/{eid}/research").json()["findings"][0]["decision"] == "accepted"


@pytest.mark.parametrize("body,status", [({"index": 9, "decision": "accepted"}, 422), ({"index": -1, "decision": "accepted"}, 422),
                                         ({"index": 0, "decision": "maybe"}, 422), ({"index": 0}, 422), ({"index": 0, "decision": "accepted", "x": 1}, 422)])
def test_bad_decisions_are_refused(client, research, body, status):
    eid = create(client)
    research(FakeResearcher())
    rid = run(client, eid).json()["id"]
    assert client.put(f"/api/enquiries/{eid}/research/{rid}/decision", json=body).status_code == status


def test_a_run_belongs_to_one_enquiry(client, research):
    a, b = create(client), create(client, "shop_recommendations")
    research(FakeResearcher())
    rid = run(client, a).json()["id"]
    assert decide(client, b, rid, 0, "accepted").status_code == 404
    assert decide(client, a, 999, 0, "accepted").status_code == 404


# --- the schemes ---------------------------------------------------------------------------------------

def test_the_registry_is_served_with_every_source(client):
    d = client.get("/api/schemes").json()
    assert [s["id"] for s in d["schemes"]] == ["fzulg", "wbso"]
    wbso = next(s for s in d["schemes"] if s["id"] == "wbso")
    assert all(x["checked"] == "2026-12-02" and x["url"].startswith("https://") for x in wbso["sources"])
    assert len(d["comparison"]["rows"]) == 6


def test_matching_before_any_research(client):
    eid = create(client)
    d = client.get(f"/api/enquiries/{eid}/schemes").json()
    m = {x["scheme_id"]: x for x in d["matches"]}
    assert m["fzulg"]["verdict"] == "likely_fit" and m["wbso"]["verdict"] == "needs_info"
    assert d["netherlands"] is None and d["netherlands_from"] == "unknown" and d["final_basis"] == "rules"


def test_an_accepted_dutch_finding_switches_the_dutch_scheme_on_and_says_where_that_came_from(client, research):
    eid = create(client)
    research(FakeResearcher(blocks=nl_blocks()))
    rid = run(client, eid).json()["id"]
    assert client.get(f"/api/enquiries/{eid}/schemes").json()["netherlands"] is None           # found but not accepted yet
    decide(client, eid, rid, 0, "accepted")
    d = client.get(f"/api/enquiries/{eid}/schemes").json()
    assert d["netherlands"] is True and d["netherlands_from"] == "research"
    assert {x["scheme_id"]: x["verdict"] for x in d["matches"]}["wbso"] == "possible"
    decide(client, eid, rid, 0, "rejected")
    assert client.get(f"/api/enquiries/{eid}/schemes").json()["netherlands"] is None


def test_the_consultants_answer_beats_the_research(client, research):
    eid = create(client)
    research(FakeResearcher(blocks=nl_blocks()))
    rid = run(client, eid).json()["id"]
    decide(client, eid, rid, 0, "accepted")
    d = client.get(f"/api/enquiries/{eid}/schemes", params={"netherlands": False}).json()
    assert d["netherlands"] is False and d["netherlands_from"] == "consultant"
    assert {x["scheme_id"]: x["verdict"] for x in d["matches"]}["wbso"] == "not_applicable"


def test_a_rejected_size_finding_no_longer_raises_a_question(client, research):
    eid = create(client)
    research(FakeResearcher())
    rid = run(client, eid).json()["id"]
    q = lambda: next(m for m in client.get(f"/api/enquiries/{eid}/schemes").json()["matches"] if m["scheme_id"] == "fzulg")["open_questions"]
    decide(client, eid, rid, 1, "accepted")
    assert any("310" in x for x in q())
    decide(client, eid, rid, 1, "rejected")
    assert not any("310" in x for x in q())


def test_the_final_r_and_d_answer_is_used_when_the_ai_has_checked(client, ai):
    eid = create(client)
    ai(FakeLLM(judge=judge_ok("borderline"), critic=critic_ok()))
    client.post(f"/api/enquiries/{eid}/ai/check")
    d = client.get(f"/api/enquiries/{eid}/schemes").json()
    assert d["final_basis"] == "ai" and {x["scheme_id"]: x["verdict"] for x in d["matches"]}["fzulg"] == "possible"


# --- replaying a saved run ----------------------------------------------------------------------------------

def test_a_run_can_be_saved_and_replayed_and_is_labelled_as_a_replay(client, research, examples):
    a, b = create(client), create(client, "shop_recommendations")
    research(FakeResearcher())
    run(client, a)
    assert client.get("/api/research/examples").json() == []
    assert client.post(f"/api/enquiries/{a}/research/save-example", json={"name": "demo-run"}).json() == {"saved": "demo-run"}
    assert client.get("/api/research/examples").json() == ["demo-run"]
    assert list(examples.iterdir()) == []                                  # saved in the database: no file is written

    d = client.post(f"/api/enquiries/{b}/research/replay", json={"name": "demo-run"}).json()
    assert d["cached"] is True and d["saved_as"] == "demo-run" and len(d["findings"]) == 3
    assert "research_replay" in [x["action"] for x in client.get(f"/api/enquiries/{b}/audit").json()]


def test_saving_under_the_same_name_replaces_the_example(client, research, examples):
    a = create(client)
    research(FakeResearcher())
    run(client, a)
    client.post(f"/api/enquiries/{a}/research/save-example", json={"name": "demo"})
    research(FakeResearcher(blocks=[search("q"), results(URL_A), text("[NONE] Nothing found.")]))
    run(client, a)
    assert client.post(f"/api/enquiries/{a}/research/save-example", json={"name": "demo"}).status_code == 200
    assert client.get("/api/research/examples").json() == ["demo"]
    assert [f["tag"] for f in client.post(f"/api/enquiries/{a}/research/replay", json={"name": "demo"}).json()["findings"]] == ["NONE"]


def test_an_example_shipped_with_the_code_can_be_replayed_too(client, research, examples):
    a = create(client)
    research(FakeResearcher())
    payload = run(client, a).json()
    (examples / "shipped.json").write_text(json.dumps({"company": "X GmbH", "website": None, "model": "m", "searches": 1, "queries": [],
                                                       "findings": [{k: v for k, v in f.items() if k not in ("index", "decision")} for f in payload["findings"] if f["tag"] == "GERMANY"], "dropped": 0,
                                                       "errors": [], "cached": True, "saved_as": "shipped"}))
    assert "shipped" in client.get("/api/research/examples").json()
    d = client.post(f"/api/enquiries/{a}/research/replay", json={"name": "shipped"}).json()
    assert d["cached"] is True and [f["tag"] for f in d["findings"]] == ["GERMANY"]


def test_nothing_to_save_and_a_replay_cannot_be_saved_again(client, research, examples):
    a = create(client)
    assert client.post(f"/api/enquiries/{a}/research/save-example", json={"name": "x"}).status_code == 409
    research(FakeResearcher())
    run(client, a)
    client.post(f"/api/enquiries/{a}/research/save-example", json={"name": "real-run"})
    client.post(f"/api/enquiries/{a}/research/replay", json={"name": "real-run"})
    assert client.post(f"/api/enquiries/{a}/research/save-example", json={"name": "again"}).status_code == 409


@pytest.mark.parametrize("name", ["../evil", "a/b", "A", "", "x" * 41, "-start", "dot.json", "spa ce", "..\\x"])
def test_example_names_cannot_escape_the_folder(client, research, examples, name):
    a = create(client)
    research(FakeResearcher())
    run(client, a)
    assert client.post(f"/api/enquiries/{a}/research/save-example", json={"name": name}).status_code == 422
    assert client.post(f"/api/enquiries/{a}/research/replay", json={"name": name}).status_code == 422
    assert list(examples.iterdir()) == []


def test_replaying_a_missing_example_is_a_404(client, examples):
    assert client.post(f"/api/enquiries/{create(client)}/research/replay", json={"name": "nope"}).status_code == 404


# --- the key ------------------------------------------------------------------------------------------------

def test_the_key_is_not_in_any_research_response(client, research, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-TOPSECRET-9")
    eid = create(client)
    research(FakeResearcher(error=AIFailed("The API key was rejected. Check ANTHROPIC_API_KEY in .env.")))
    texts = [run(client, eid).text, client.get(f"/api/enquiries/{eid}/research").text, client.get(f"/api/enquiries/{eid}/schemes").text, client.get("/api/schemes").text]
    assert not any("TOPSECRET" in t for t in texts)
