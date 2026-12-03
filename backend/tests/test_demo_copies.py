"""Unsaved demo copies: a way to run the whole process live and keep nothing unless Save is pressed."""
import json
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import inspect, text

import app.db as db
from app.ai.extract import RawSuggestion, check
from app.db import get_session
from app.intake_docs import clean_pasted
from app.main import app
from app.storage import repo
from app.storage.models import (AiFeedback, AiReview, AuditEvent, DraftVersion, Enquiry, EvalRun, ResearchDecision, ResearchExample,
                                ResearchRun, ScratchEnquiry, utcnow)
from tests.ai_fakes import FakeLLM, critic_ok, judge_ok, writer_ok
from tests.research_fakes import FakeResearcher

INTAKES = Path(__file__).resolve().parents[1] / "fixtures" / "intakes"
ME, OTHER = "browser-aaaaaaaaaaaaaaaa", "browser-bbbbbbbbbbbbbbbb"


def body(name="musterfeld", **extra):
    data = json.loads((INTAKES / f"{name}.json").read_text(encoding="utf-8"))
    return {"intake": data["intake"], "confirm_low_eligibility": data["confirm_low_eligibility"], **extra}


def make(client, owner=ME, scratch=True, name="musterfeld"):
    headers = {"X-Scratch-Owner": owner} if owner else {}
    return client.post("/api/enquiries", json=body(name, scratch=scratch), headers=headers)


def queue(client, owner=None):
    headers = {"X-Scratch-Owner": owner} if owner else {}
    return {r["id"]: r for r in client.get("/api/enquiries", headers=headers).json()}


def db_session():
    gen = app.dependency_overrides[get_session]()
    return next(gen), gen


def counts(eid):
    session, gen = db_session()
    try:
        return {m.__tablename__: session.query(m).filter(m.enquiry_id == eid).count()
                for m in (DraftVersion, AuditEvent, AiReview, AiFeedback, ResearchRun, ScratchEnquiry)} | \
               {"enquiries": session.query(Enquiry).filter(Enquiry.id == eid).count()}
    finally:
        session.close(); gen.close()


# --- making one ----------------------------------------------------------------------------------------------

def test_a_demo_copy_needs_a_browser_id(client):
    for owner in (None, "short", "has spaces and is long enough!", "x" * 41):
        r = make(client, owner=owner)
        assert r.status_code == 422 and "browser id" in r.json()["detail"], owner
    assert queue(client, ME) == {}


def test_a_demo_copy_is_flagged_and_logged(client):
    r = make(client)
    assert r.status_code == 201 and r.json()["scratch"] is True
    eid = r.json()["id"]
    assert client.get(f"/api/enquiries/{eid}").json()["scratch"] is True
    assert "created_as_demo_copy" in [a["action"] for a in client.get(f"/api/enquiries/{eid}/audit").json()]


def test_an_ordinary_enquiry_is_unaffected_whatever_header_is_sent(client):
    r = make(client, scratch=False)
    assert r.status_code == 201 and r.json()["scratch"] is False
    assert make(client, owner=None, scratch=False).status_code == 201
    assert all(not q["scratch"] for q in queue(client, ME).values())


def test_the_flag_follows_the_enquiry_through_every_screen(client, ai):
    eid = make(client).json()["id"]
    ai(FakeLLM(judge=judge_ok(), critic=critic_ok(), writer=writer_ok()))
    assert client.put(f"/api/enquiries/{eid}/draft", json={"title": "Edited"}).json()["scratch"] is True
    assert client.patch(f"/api/enquiries/{eid}/status", json={"status": "reviewed"}).json()["scratch"] is True
    assert client.get(f"/api/enquiries/{eid}/versions/1").json()["scratch"] is True
    rewrite = client.post(f"/api/enquiries/{eid}/ai/rewrite", json={})
    assert rewrite.status_code == 200 and rewrite.json()["scratch"] is True


# --- who sees what ---------------------------------------------------------------------------------------------

def test_a_demo_copy_shows_only_in_its_own_browsers_queue(client):
    mine = make(client, ME).json()["id"]
    theirs = make(client, OTHER).json()["id"]
    saved = make(client, scratch=False).json()["id"]
    assert set(queue(client, ME)) == {mine, saved} and queue(client, ME)[mine]["scratch"] is True and queue(client, ME)[saved]["scratch"] is False
    assert set(queue(client, OTHER)) == {theirs, saved}
    assert set(queue(client)) == {saved}                                                  # no id at all: only what is saved


def test_saving_makes_it_everyones_and_changes_nothing_else(client):
    eid = make(client).json()["id"]
    before = client.get(f"/api/enquiries/{eid}").json()
    saved = client.post(f"/api/enquiries/{eid}/save")
    assert saved.status_code == 200 and saved.json()["scratch"] is False
    after = client.get(f"/api/enquiries/{eid}").json()
    assert {k: v for k, v in before.items() if k != "scratch"} == {k: v for k, v in after.items() if k != "scratch"}
    assert eid in queue(client, OTHER) and queue(client, OTHER)[eid]["scratch"] is False
    assert counts(eid)["scratch_enquiries"] == 0


def test_saving_twice_is_harmless_and_logged_once(client):
    eid = make(client).json()["id"]
    assert client.post(f"/api/enquiries/{eid}/save").status_code == 200 and client.post(f"/api/enquiries/{eid}/save").status_code == 200
    assert [a["action"] for a in client.get(f"/api/enquiries/{eid}/audit").json()].count("saved") == 1
    saved_first = make(client, scratch=False).json()["id"]
    assert client.post(f"/api/enquiries/{saved_first}/save").status_code == 200           # an enquiry that was never a copy
    assert client.post("/api/enquiries/999/save").status_code == 404


# --- discarding ------------------------------------------------------------------------------------------------

def test_discarding_removes_the_copy_and_everything_that_belongs_to_it(client, ai, research):
    eid = make(client).json()["id"]
    ai(FakeLLM(judge=judge_ok(), critic=critic_ok()))
    research(FakeResearcher())
    assert client.post(f"/api/enquiries/{eid}/ai/check").status_code == 200
    client.put(f"/api/enquiries/{eid}/draft", json={"title": "A second version"})
    client.put(f"/api/enquiries/{eid}/feedback", json={"version": 1, "target": "verdict", "ref": "final", "useful": True})
    run = client.post(f"/api/enquiries/{eid}/research", json={}).json()
    client.put(f"/api/enquiries/{eid}/research/{run['id']}/decision", json={"index": 0, "decision": "accepted"})
    before = counts(eid)
    assert all(before[t] >= 1 for t in ("enquiries", "draft_versions", "audit_events", "ai_reviews", "ai_feedback", "research_runs", "scratch_enquiries"))

    r = client.delete(f"/api/enquiries/{eid}")
    assert r.status_code == 200 and r.json()["discarded"] == eid and r.json()["removed"]["enquiries"] == 1
    assert all(v == 0 for v in counts(eid).values())
    session, gen = db_session()
    try:
        assert session.query(ResearchDecision).count() == 0
    finally:
        session.close(); gen.close()
    assert client.get(f"/api/enquiries/{eid}").status_code == 404 and eid not in queue(client, ME)


def test_discarding_leaves_everything_else_alone(client):
    mine, theirs = make(client, ME).json()["id"], make(client, OTHER).json()["id"]
    saved = make(client, scratch=False).json()["id"]
    assert client.delete(f"/api/enquiries/{mine}").status_code == 200
    assert set(queue(client, OTHER)) == {theirs, saved}
    assert all(v >= 1 for k, v in counts(saved).items() if k in ("enquiries", "draft_versions", "audit_events"))


def test_a_saved_enquiry_cannot_be_deleted(client):
    saved = make(client, scratch=False).json()["id"]
    r = client.delete(f"/api/enquiries/{saved}")
    assert r.status_code == 409 and "keeps its history" in r.json()["detail"] and counts(saved)["enquiries"] == 1
    kept = make(client).json()["id"]
    client.post(f"/api/enquiries/{kept}/save")
    assert client.delete(f"/api/enquiries/{kept}").status_code == 409                        # once saved, it is saved for good
    assert client.delete("/api/enquiries/999").status_code == 404


# --- old copies clear themselves ------------------------------------------------------------------------------

def backdate(eid, hours):
    session, gen = db_session()
    try:
        row = session.get(ScratchEnquiry, eid)
        row.created_at = utcnow() - timedelta(hours=hours)
        session.commit()
    finally:
        session.close(); gen.close()


def test_a_copy_older_than_the_limit_is_removed_when_the_queue_is_opened(client):
    old, fresh = make(client).json()["id"], make(client).json()["id"]
    saved = make(client, scratch=False).json()["id"]
    backdate(old, 7)
    q = queue(client, ME)
    assert old not in q and fresh in q and saved in q
    assert all(v == 0 for v in counts(old).values())
    assert counts(fresh)["enquiries"] == 1 and counts(saved)["enquiries"] == 1


def test_it_clears_other_peoples_old_copies_too_but_never_a_saved_enquiry(client):
    theirs, saved = make(client, OTHER).json()["id"], make(client, scratch=False).json()["id"]
    backdate(theirs, 100)
    queue(client, ME)
    assert counts(theirs)["enquiries"] == 0 and counts(saved)["enquiries"] == 1
    session, gen = db_session()
    try:
        session.get(Enquiry, saved).created_at = utcnow() - timedelta(days=400)
        session.commit()
    finally:
        session.close(); gen.close()
    queue(client, ME)
    assert counts(saved)["enquiries"] == 1


def test_the_time_limit_can_be_set_and_is_kept_sensible(client, monkeypatch):
    from app.config import get_settings
    for raw, expected in (("", 6), ("1", 1), ("24", 24), ("0", 1), ("9999", 168), ("soon", 6), ("-3", 6)):
        monkeypatch.setenv("SCRATCH_TTL_HOURS", raw)
        assert get_settings().scratch_ttl_hours == expected, raw
    monkeypatch.setenv("SCRATCH_TTL_HOURS", "1")
    eid = make(client).json()["id"]
    backdate(eid, 2)
    assert eid not in queue(client, ME)


# --- the reset, which anyone with the link could otherwise use ----------------------------------------------

def test_the_reset_is_off_unless_switched_on(client):
    eid = make(client, scratch=False).json()["id"]
    r = client.post("/api/demo/reset", json={"confirm": True})
    assert r.status_code == 403 and "ALLOW_DEMO_RESET" in r.json()["detail"] and counts(eid)["enquiries"] == 1
    assert client.get("/health").json()["demo_reset"] is False


@pytest.mark.parametrize("raw,on", [("true", True), ("1", True), ("YES", True), ("", False), ("no", False), ("false", False), ("0", False)])
def test_only_clear_yes_values_switch_it_on(client, monkeypatch, raw, on):
    monkeypatch.setenv("ALLOW_DEMO_RESET", raw)
    assert client.get("/health").json()["demo_reset"] is on


def test_switched_on_the_reset_clears_the_queue_including_demo_copies_and_keeps_the_rest(client, monkeypatch):
    monkeypatch.setenv("ALLOW_DEMO_RESET", "true")
    saved, scratch = make(client, scratch=False).json()["id"], make(client).json()["id"]
    session, gen = db_session()
    try:
        session.add(EvalRun(scope="frozen", model="m", payload={})); session.add(ResearchExample(name="keep", payload={})); session.commit()
    finally:
        session.close(); gen.close()
    assert client.post("/api/demo/reset", json={"confirm": False}).status_code == 422
    assert client.post("/api/demo/reset", json={}).status_code == 422
    r = client.post("/api/demo/reset", json={"confirm": True})
    assert r.status_code == 200 and r.json()["deleted"] == 2
    assert counts(saved)["enquiries"] == 0 and counts(scratch)["enquiries"] == 0 and counts(scratch)["scratch_enquiries"] == 0
    session, gen = db_session()
    try:
        assert session.query(EvalRun).count() == 1 and session.query(ResearchExample).count() == 1
    finally:
        session.close(); gen.close()
    assert client.get("/api/enquiries").json() == []


# --- the new table on a database that already exists ---------------------------------------------------------

def test_a_database_made_before_this_feature_gets_the_new_table_and_loses_nothing(monkeypatch, tmp_path):
    url = f"sqlite:///{tmp_path}/old.db"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(db, "_ready", set())
    db._engine_for.cache_clear()
    db.ensure_tables()
    engine = db.get_engine()
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO enquiries (company_name, status, intake, created_at, updated_at) VALUES ('Old GmbH', 'drafted', '{}', '2026-01-01', '2026-01-01')"))
        conn.execute(text("DROP TABLE scratch_enquiries"))                                  # what a database from before this feature looks like
    assert "scratch_enquiries" not in inspect(engine).get_table_names()
    monkeypatch.setattr(db, "_ready", set())
    db.ensure_tables()
    assert "scratch_enquiries" in inspect(engine).get_table_names()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT company_name FROM enquiries")).scalars().all() == ["Old GmbH"]
    db._engine_for.cache_clear()


# --- the sample enquiry for the document reader --------------------------------------------------------------

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "samples" / "musterfeld_enquiry.txt"


def test_the_sample_enquiry_reads_cleanly_and_is_not_cut():
    sample, cut = clean_pasted(SAMPLE.read_text(encoding="utf-8"))
    assert not cut and "Musterfeld Sensorik GmbH" in sample and "EUR 280,000" in sample and len(sample) < 1200


@pytest.mark.parametrize("field,value,quote", [
    ("company_name", "Musterfeld Sensorik GmbH", "Musterfeld Sensorik GmbH, Augsburg"),
    ("employees", 85, "85 employees"),
    ("annual_revenue", 14000000, "annual revenue about EUR 14 million"),
    ("registered_in_germany", "yes", "Musterfeld Sensorik GmbH, Augsburg"),
    ("uncertainty", "Nobody knows yet whether the early signal of damage can be told apart from normal pump noise with so little computing power on the chip.",
     "Nobody knows yet whether the early signal of damage can be told apart from normal pump noise"),
    ("project_start_year", 2025, "The project started in March 2025"),
    ("time_share_percent", 60, "each about 60% of their time"),
    ("year.2026.personnel", 280000, "EUR 280,000 in personnel costs"),
    ("year.2026.contractors", 50000, "EUR 50,000 for a university lab"),
    ("year.2026.depreciation", 20000, "EUR 20,000 depreciation on the test rig"),
])
def test_what_a_sensible_reader_would_suggest_from_the_sample_passes_the_checks(field, value, quote):
    sample = SAMPLE.read_text(encoding="utf-8")
    suggestion, why = check(RawSuggestion(field=field, value=value, quote=quote), sample)
    assert suggestion is not None, why


def test_the_sample_shows_the_honest_limit_that_a_number_in_words_is_not_taken():
    sample = SAMPLE.read_text(encoding="utf-8")
    suggestion, why = check(RawSuggestion(field="team_headcount", value=4, quote="Four engineers work on it"), sample)
    assert suggestion is None and "not written in the quote" in why
