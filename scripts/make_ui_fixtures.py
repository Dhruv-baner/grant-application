"""Regenerates frontend/tests/fixtures/*.json from the real backend, so UI tests use real responses.

Run from the repo root:  .venv/bin/python scripts/make_ui_fixtures.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import storage  # noqa: E402,F401
from app.ai.client import get_llm  # noqa: E402
from app.research.agent import get_researcher  # noqa: E402
from tests.ai_fakes import EMAIL, FakeLLM, critic_ok, extract_ok, j, judge_ok, translator, writer_ok  # noqa: E402
from tests.research_fakes import FakeResearcher  # noqa: E402
from app.api.calculate import get_current_year  # noqa: E402
from app.db import Base, get_session  # noqa: E402
from app.main import app  # noqa: E402

OUT = ROOT / "frontend" / "tests" / "fixtures"
OUT.mkdir(parents=True, exist_ok=True)

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
Base.metadata.create_all(engine)


def session_override():
    with Session(engine) as s:
        yield s


app.dependency_overrides[get_session] = session_override
app.dependency_overrides[get_current_year] = lambda: 2026
client = TestClient(app)


def save(name, data):
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


client.post("/api/demo/seed")
by_name = {r["company_name"]: r["id"] for r in client.get("/api/enquiries").json()}
muster = by_name["Musterfeld Sensorik GmbH"]

# an AI check with a fake model, so the queue and the review fixtures contain a real AI result
app.dependency_overrides[get_llm] = lambda: FakeLLM(judge=judge_ok(), critic=critic_ok())
save("musterfeld_ai_review", client.post(f"/api/enquiries/{muster}/ai/check").json())
bad = json.loads(writer_ok())
bad["summary"] += " Tests covered 4,200 pumps in 2031."
app.dependency_overrides[get_llm] = lambda: FakeLLM(writer=j(bad))
save("ai_rejected_502", client.post(f"/api/enquiries/{muster}/ai/rewrite").json())
app.dependency_overrides[get_llm] = lambda: None
save("ai_unavailable_503", client.post(f"/api/enquiries/{muster}/ai/rewrite").json())
# research and schemes, with a fake search so the fixtures have the real response shapes
app.dependency_overrides[get_researcher] = lambda: FakeResearcher(searches=2)
run = client.post(f"/api/enquiries/{muster}/research", json={"website": "https://www.musterfeld.example"}).json()
client.put(f"/api/enquiries/{muster}/research/{run['id']}/decision", json={"index": 1, "decision": "accepted"})
save("research_run", client.get(f"/api/enquiries/{muster}/research").json())
save("schemes_list", client.get("/api/schemes").json())
save("schemes_match", client.get(f"/api/enquiries/{muster}/schemes").json())
save("schemes_match_nl", client.get(f"/api/enquiries/{muster}/schemes", params={"netherlands": True}).json())
app.dependency_overrides[get_researcher] = lambda: None
# the AI measured on the frozen cases: an imperfect fake judge, with one costly mistake, so the page's wrong-answer styling is exercised
from tests.test_evals import oracle  # noqa: E402
app.dependency_overrides[get_llm] = lambda: FakeLLM(judge=oracle(wrong={"g-rd-03": "borderline", "g-rd-04": "borderline", "g-rd-05": "borderline", "g-rd-10": "unlikely", "g-rt-02": "likely_rd", "g-bd-01": "likely_rd", "g-bd-02": "unlikely"}))
save("eval_ai_run", client.post("/api/evals/run-ai", json={"scope": "frozen"}).json())
save("eval_cooldown_429", client.post("/api/evals/run-ai", json={"scope": "frozen"}).json())

# a document read, and consultants' marks
app.dependency_overrides[get_llm] = lambda: FakeLLM(extract=extract_ok(extra=[("employees", 58, "We have 85 employees")]))
save("suggest_result", client.post("/api/intake/suggest", json={"text": EMAIL}).json())
for ref, useful in (("0", True), ("1", False)):
    client.put(f"/api/enquiries/{muster}/feedback", json={"version": 1, "target": "reviewer_point", "ref": ref, "useful": useful})
client.put(f"/api/enquiries/{muster}/feedback", json={"version": 1, "target": "question", "ref": "0", "useful": True})
save("feedback_summary", client.get("/api/feedback/summary").json())
save("feedback_votes", client.get(f"/api/enquiries/{muster}/feedback").json())
app.dependency_overrides[get_llm] = lambda: None
save("queue", client.get("/api/enquiries").json())
client.put(f"/api/enquiries/{muster}/draft", json={"sections": {"summary": {"text": "Edited by a consultant."}}})
save("musterfeld", client.get(f"/api/enquiries/{muster}").json())
save("musterfeld_versions", client.get(f"/api/enquiries/{muster}/versions").json())
save("musterfeld_audit", client.get(f"/api/enquiries/{muster}/audit").json())
save("website", client.get(f"/api/enquiries/{by_name['Beispiel Werbetechnik GmbH']}").json())
save("recycling", client.get(f"/api/enquiries/{by_name['Rheinland Recycling GmbH']}").json())

intake = json.loads((ROOT / "backend/fixtures/intakes/website_redesign.json").read_text())["intake"]
save("confirmation_409", client.post("/api/enquiries", json={"intake": intake}).json())
bad = json.loads((ROOT / "backend/fixtures/intakes/musterfeld.json").read_text())["intake"]
bad["years"][0]["personnel"] = "-5"
bad["employees"] = 0
save("validation_422", client.post("/api/enquiries", json={"intake": bad}).json())
# a German version, made on its own database so the other fixtures are not affected
engine2 = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
Base.metadata.create_all(engine2)


def session_override2():
    with Session(engine2) as s2:
        yield s2


app.dependency_overrides[get_session] = session_override2
app.dependency_overrides[get_llm] = lambda: FakeLLM(translate=translator())
c2 = TestClient(app)
data = json.loads((ROOT / "backend/fixtures/intakes/musterfeld.json").read_text())["intake"]
eid = c2.post("/api/enquiries", json={"intake": data}).json()["id"]
save("musterfeld_german", c2.post(f"/api/enquiries/{eid}/ai/translate").json())

print("fixtures written:", sorted(p.name for p in OUT.glob("*.json")))
