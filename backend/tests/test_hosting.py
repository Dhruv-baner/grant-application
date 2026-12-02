"""Everything that only matters once the app is hosted: the database address, the settings, the browser rules and the daily AI cap."""
import json
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool, StaticPool

import app.db as db
from app.ai import budget
from app.ai.errors import AIFailed
from app.config import get_settings
from app.main import cors_settings
from tests.ai_fakes import FakeLLM, critic_ok, judge_ok, translator, writer_ok
from tests.research_fakes import FakeResearcher

INTAKES = Path(__file__).resolve().parents[1] / "fixtures" / "intakes"


# --- the database address ---------------------------------------------------------------------------------

@pytest.mark.parametrize("given,expected", [
    ("postgres://u:p@host/db?sslmode=require", "postgresql+psycopg://u:p@host/db?sslmode=require"),
    ("postgresql://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
    ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
    ("sqlite:///./data/app.db", "sqlite:///./data/app.db"),
])
def test_database_addresses_are_normalised_for_the_driver(given, expected):
    assert db.normalize_url(given) == expected


def test_a_hosted_database_gets_serverless_safe_settings(monkeypatch):
    seen = {}
    monkeypatch.setattr(db, "create_engine", lambda url, **kw: seen.update(url=url, **kw) or "engine")
    db.build_engine("postgres://u:p@ep-x-pooler.neon.tech/db?sslmode=require")
    assert seen["url"].startswith("postgresql+psycopg://")
    assert seen["poolclass"] is NullPool                                   # the host's pooler does the pooling
    assert seen["connect_args"] == {"prepare_threshold": None}             # a transaction pooler cannot do prepared statements


def test_a_local_database_keeps_its_own_settings(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(db, "create_engine", lambda url, **kw: seen.update(url=url, **kw) or "engine")
    db.build_engine(f"sqlite:///{tmp_path}/x.db")
    assert seen["connect_args"] == {"check_same_thread": False} and "poolclass" not in seen


def test_tables_are_created_on_first_use_and_only_once(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/first.db")
    monkeypatch.setattr(db, "_ready", set())
    calls = []
    real = db.Base.metadata.create_all
    monkeypatch.setattr(db.Base.metadata, "create_all", lambda engine, **kw: (calls.append(1), real(engine, **kw))[1])
    db.ensure_tables(); db.ensure_tables(); db.ensure_tables()
    assert len(calls) == 1
    names = set(inspect(db.get_engine()).get_table_names())
    assert {"enquiries", "draft_versions", "audit_events", "ai_reviews", "ai_usage", "research_runs", "research_decisions", "research_examples"} <= names


def test_two_servers_starting_at_once_do_not_break_each_other(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/race.db")
    monkeypatch.setattr(db, "_ready", set())
    monkeypatch.setattr(db.time, "sleep", lambda s: None)
    real, attempts = db.Base.metadata.create_all, []

    def flaky(engine, **kw):
        attempts.append(1)
        if len(attempts) < 3:
            raise OperationalError("CREATE TABLE", {}, Exception("relation already exists"))
        return real(engine, **kw)
    monkeypatch.setattr(db.Base.metadata, "create_all", flaky)
    db.ensure_tables()
    assert len(attempts) == 3


def test_a_database_that_never_works_gives_up_with_the_real_error(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/dead.db")
    monkeypatch.setattr(db, "_ready", set())
    monkeypatch.setattr(db.time, "sleep", lambda s: None)
    monkeypatch.setattr(db.Base.metadata, "create_all", lambda engine, **kw: (_ for _ in ()).throw(OperationalError("x", {}, Exception("no route to host"))))
    with pytest.raises(OperationalError, match="no route to host"):
        db.ensure_tables()


# --- settings -------------------------------------------------------------------------------------------------

def test_the_environment_defaults_to_a_laptop(monkeypatch):
    s = get_settings()
    assert s.app_env == "local" and s.hosted is False and s.ai_daily_call_limit == 150 and s.frontend_origins == ("http://localhost:3000",)


@pytest.mark.parametrize("raw,expected", [("production", True), ("Production ", True), ("demo", True), ("local", False), ("", False)])
def test_anything_but_local_counts_as_hosted(monkeypatch, raw, expected):
    monkeypatch.setenv("APP_ENV", raw)
    assert get_settings().hosted is expected


@pytest.mark.parametrize("raw,expected", [("40", 40), ("0", 0), ("abc", 150), ("-5", 150), ("", 150), ("999999999", 150), (" 12 ", 12)])
def test_the_daily_limit_reads_safely(monkeypatch, raw, expected):
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", raw)
    assert get_settings().ai_daily_call_limit == expected


@pytest.mark.parametrize("raw,expected", [
    ("https://demo.vercel.app", ("https://demo.vercel.app",)),
    ("https://demo.vercel.app/", ("https://demo.vercel.app",)),
    (" https://a.app/ , https://b.app ,, ", ("https://a.app", "https://b.app")),
    ("", ("http://localhost:3000",)),
])
def test_allowed_addresses_survive_a_pasted_trailing_slash_and_spaces(monkeypatch, raw, expected):
    monkeypatch.setenv("FRONTEND_ORIGIN", raw)
    assert get_settings().frontend_origins == expected


# --- which websites may call the API ---------------------------------------------------------------------------

def preflight(settings_env: dict, origin: str, monkeypatch) -> int | None:
    for k, v in settings_env.items():
        monkeypatch.setenv(k, v)
    mini = FastAPI()
    mini.add_middleware(CORSMiddleware, **cors_settings(get_settings()))
    mini.get("/x")(lambda: {"ok": 1})
    r = TestClient(mini).options("/x", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
    return r.headers.get("access-control-allow-origin")


def test_hosted_only_the_listed_site_may_call_the_api(monkeypatch):
    env = {"APP_ENV": "production", "FRONTEND_ORIGIN": "https://demo.vercel.app/"}
    assert preflight(env, "https://demo.vercel.app", monkeypatch) == "https://demo.vercel.app"
    assert preflight(env, "http://localhost:3000", monkeypatch) is None            # a laptop address is no longer trusted
    assert preflight(env, "http://127.0.0.1:3000", monkeypatch) is None
    assert preflight(env, "https://evil.example", monkeypatch) is None


def test_on_a_laptop_any_local_port_still_works(monkeypatch):
    assert preflight({}, "http://localhost:3001", monkeypatch) == "http://localhost:3001"
    assert preflight({}, "https://evil.example", monkeypatch) is None


# --- the daily cap on AI calls -------------------------------------------------------------------------------------

@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db.Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def test_the_cap_counts_and_refuses_before_a_call_is_made(session, monkeypatch):
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "5")
    assert budget.used(session) == 0
    budget.check(session, 2); budget.record(session, 2)
    budget.check(session, 3); budget.record(session, 3)
    assert budget.used(session) == 5
    with pytest.raises(budget.AIBudgetExceeded, match="daily AI limit of 5 calls") as err:
        budget.check(session, 1)
    assert err.value.code == "ai_limit" and "resets at midnight UTC" in err.value.message


def test_a_request_that_would_pass_the_limit_is_refused_whole(session, monkeypatch):
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "5")
    budget.record(session, 4)
    with pytest.raises(budget.AIBudgetExceeded):
        budget.check(session, 2)
    budget.check(session, 1)


def test_a_limit_of_zero_means_no_limit(session, monkeypatch):
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "0")
    budget.record(session, 10_000)
    budget.check(session, 10_000)


def test_the_count_starts_again_each_day(session, monkeypatch):
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "3")
    budget.record(session, 3)
    with pytest.raises(budget.AIBudgetExceeded):
        budget.check(session, 1)
    monkeypatch.setattr(budget, "today", lambda: date.today() + timedelta(days=1))
    assert budget.used(session) == 0
    budget.check(session, 3)


def test_recording_nothing_or_less_changes_nothing(session):
    budget.record(session, 0); budget.record(session, -4)
    assert budget.used(session) == 0


def test_the_counter_is_safe_across_threads():
    class Inner:
        def generate(self, **kw):
            return "x"
    counting = budget.CountingLLM(Inner())
    threads = [threading.Thread(target=lambda: [counting.generate() for _ in range(200)]) for _ in range(8)]
    [t.start() for t in threads]; [t.join() for t in threads]
    assert counting.calls == 1600


# --- the cap in the API --------------------------------------------------------------------------------------------

def create(client):
    data = json.loads((INTAKES / "musterfeld.json").read_text(encoding="utf-8"))
    r = client.post("/api/enquiries", json={"intake": data["intake"], "confirm_low_eligibility": False})
    assert r.status_code == 201
    return r.json()["id"]


def usage(client):
    return client.get("/api/ai/usage").json()


def test_usage_is_reported(client, monkeypatch):
    assert usage(client) == {"used": 0, "limit": 150, "unlimited": False}
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "0")
    assert usage(client)["unlimited"] is True


def test_every_ai_action_is_counted_including_retries(client, ai):
    eid = create(client)
    llm = ai(FakeLLM(judge=judge_ok(), critic=critic_ok(), writer=[writer_ok().replace("2025", "2031"), writer_ok()], translate=translator()))
    client.post(f"/api/enquiries/{eid}/ai/check")
    assert usage(client)["used"] == 2
    client.post(f"/api/enquiries/{eid}/ai/rewrite")                       # first answer is refused, so a retry: two calls
    assert usage(client)["used"] == 4 and len(llm.calls_for("writer")) == 2
    client.post(f"/api/enquiries/{eid}/ai/translate")                     # forward and back
    assert usage(client)["used"] == 6


def test_a_failed_call_still_counts_because_it_still_costs(client, ai):
    eid = create(client)
    ai(FakeLLM(judge=AIFailed("The AI took too long to answer."), critic=AIFailed("The AI took too long to answer.")))
    assert client.post(f"/api/enquiries/{eid}/ai/check").status_code == 502
    assert usage(client)["used"] == 2


def test_once_the_day_is_used_up_nothing_more_is_called_or_saved(client, ai, monkeypatch):
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "3")
    eid = create(client)
    llm = ai(FakeLLM(judge=judge_ok(), critic=critic_ok(), writer=writer_ok(), translate=translator()))
    assert client.post(f"/api/enquiries/{eid}/ai/check").status_code == 200           # 2 of 3
    again = client.post(f"/api/enquiries/{eid}/ai/check")                             # would need 2 more
    assert again.status_code == 429 and again.json()["detail"]["code"] == "ai_limit"
    assert "daily AI limit of 3 calls" in again.json()["detail"]["message"]
    assert len(llm.calls) == 2                                                        # refused before any call was made
    assert client.post(f"/api/enquiries/{eid}/ai/rewrite").status_code == 200         # 3 of 3
    blocked = client.post(f"/api/enquiries/{eid}/ai/translate")
    assert blocked.status_code == 429 and len(llm.calls) == 3
    assert len(client.get(f"/api/enquiries/{eid}/versions").json()) == 2             # the refused translation saved nothing


def test_everything_else_keeps_working_when_the_limit_is_reached(client, ai, monkeypatch):
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "1")
    eid = create(client)
    ai(FakeLLM(judge=judge_ok(), critic=critic_ok()))
    assert client.post(f"/api/enquiries/{eid}/ai/check").status_code == 429
    assert client.get(f"/api/enquiries/{eid}").status_code == 200
    assert client.get(f"/api/enquiries/{eid}/export", params={"format": "pdf"}).status_code == 200
    assert client.put(f"/api/enquiries/{eid}/draft", json={"title": "Still editable"}).status_code == 200
    assert client.get(f"/api/enquiries/{eid}/schemes").status_code == 200


def test_research_is_capped_too_and_counts_as_three(client, research, monkeypatch):
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "5")
    eid = create(client)
    fake = research(FakeResearcher())
    assert client.post(f"/api/enquiries/{eid}/research", json={}).status_code == 200
    assert usage(client)["used"] == 3
    r = client.post(f"/api/enquiries/{eid}/research", json={})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "ai_limit" and len(fake.calls) == 1


def test_a_failed_research_run_is_counted(client, research):
    eid = create(client)
    research(FakeResearcher(error=AIFailed("The AI took too long to answer.")))
    assert client.post(f"/api/enquiries/{eid}/research", json={}).status_code == 502
    assert usage(client)["used"] == 3


def test_replaying_a_saved_example_costs_nothing(client, research):
    eid = create(client)
    research(FakeResearcher())
    client.post(f"/api/enquiries/{eid}/research", json={})
    client.post(f"/api/enquiries/{eid}/research/save-example", json={"name": "demo"})
    before = usage(client)["used"]
    client.post(f"/api/enquiries/{eid}/research/replay", json={"name": "demo"})
    assert usage(client)["used"] == before


def test_the_free_actions_are_never_counted(client):
    eid = create(client)
    client.post("/api/evals/run"); client.get(f"/api/enquiries/{eid}/schemes"); client.post("/api/calculate", json={
        "company": {"employees": 5, "annual_revenue": "1000"}, "years": [{"year": 2026, "personnel": "1000"}]})
    assert usage(client)["used"] == 0
