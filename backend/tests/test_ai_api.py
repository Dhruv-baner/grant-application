"""The AI endpoints end to end, with a fake model. Every refusal path is exercised."""
import json
import re
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfReader

from app.ai.errors import AIFailed
from tests.ai_fakes import FakeLLM, critic_ok, j, judge_ok, judge_routine, translator, writer_ok

INTAKES = Path(__file__).resolve().parents[1] / "fixtures" / "intakes"


def create(client, name="musterfeld", confirm=None, **changes):
    data = json.loads((INTAKES / f"{name}.json").read_text(encoding="utf-8"))
    r = client.post("/api/enquiries", json={"intake": {**data["intake"], **changes},
                                            "confirm_low_eligibility": data["confirm_low_eligibility"] if confirm is None else confirm})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def versions(client, eid):
    return client.get(f"/api/enquiries/{eid}/versions").json()


def audit(client, eid):
    return [a["action"] for a in client.get(f"/api/enquiries/{eid}/audit").json()]


def good(**extra):
    return FakeLLM(judge=judge_ok(), critic=critic_ok(), writer=writer_ok(), translate=translator(), **extra)


# --- AI off --------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["check", "rewrite", "translate"])
def test_everything_says_plainly_that_ai_is_off_and_saves_nothing(client, path):
    eid = create(client)
    r = client.post(f"/api/enquiries/{eid}/ai/{path}")
    assert r.status_code == 503
    d = r.json()["detail"]
    assert d["code"] == "ai_unavailable" and "ANTHROPIC_API_KEY" in d["message"]
    assert len(versions(client, eid)) == 1 and client.get(f"/api/enquiries/{eid}/ai/review").json() is None


def test_the_rest_of_the_tool_works_without_ai(client):
    eid = create(client)
    assert client.get(f"/api/enquiries/{eid}").status_code == 200
    assert client.get(f"/api/enquiries/{eid}/export", params={"format": "pdf"}).status_code == 200


# --- the check -----------------------------------------------------------------------------------

def test_check_combines_rules_and_ai_into_one_answer_and_saves_it(client, ai):
    eid = create(client)
    llm = ai(good())
    assert client.get(f"/api/enquiries/{eid}/ai/review").json() is None
    r = client.post(f"/api/enquiries/{eid}/ai/check")
    assert r.status_code == 200
    d = r.json()
    assert d["final"]["basis"] == "confirmed" and d["final"]["final"]["verdict"] == "likely_rd"
    assert d["final"]["final"]["headline"].startswith("Confirmed by rules and AI")
    assert d["rules"]["source"] == "rules" and d["ai"]["source"] == "ai"
    assert len(d["questions"]) == 2 and d["errors"] == []
    assert [p["severity"] for p in d["critic"]["points"]] == ["major", "minor"]
    assert d["models"] == {"judge": "claude-sonnet-5-5", "critic": "claude-sonnet-5-5"} and d["version"] == 1
    assert [c["task"] for c in llm.calls] == ["judge", "critic"] or {c["task"] for c in llm.calls} == {"judge", "critic"}
    assert client.get(f"/api/enquiries/{eid}/ai/review").json()["final"]["basis"] == "confirmed"
    assert "ai_check" in audit(client, eid)
    assert len(versions(client, eid)) == 1                                       # a check changes no draft


def test_a_verified_ai_disagreement_changes_the_final_answer_and_the_queue(client, ai):
    eid = create(client)
    ai(FakeLLM(judge=judge_ok("borderline"), critic=critic_ok()))
    d = client.post(f"/api/enquiries/{eid}/ai/check").json()
    assert d["final"]["basis"] == "ai_override" and d["final"]["final"]["verdict"] == "borderline"
    assert d["final"]["rules_verdict"] == "likely_rd" and d["final"]["ai_verdict"] == "borderline"
    row = client.get("/api/enquiries").json()[0]
    assert row["verdict"] == "borderline" and row["checked_by_ai"] is True


def test_the_queue_shows_the_rules_verdict_until_an_ai_check_exists(client, ai):
    create(client)
    row = client.get("/api/enquiries").json()[0]
    assert row["verdict"] == "likely_rd" and row["checked_by_ai"] is False


def test_an_unverifiable_ai_answer_falls_back_to_the_rules_and_says_why(client, ai):
    eid = create(client)
    made_up = json.loads(judge_ok())
    made_up["criteria"][0]["quotes"][0]["text"] = "The team proved that nothing like this exists anywhere."
    ai(FakeLLM(judge=j(made_up), critic=critic_ok()))
    r = client.post(f"/api/enquiries/{eid}/ai/check")
    d = r.json()
    assert r.status_code == 200 and d["final"]["basis"] == "rules_only" and d["ai"] is None
    assert d["final"]["final"]["verdict"] == "likely_rd"
    assert any("R&D check" in e and "safety checks" in e for e in d["errors"])
    assert d["critic"] is not None                                              # the other half still arrived
    assert client.get("/api/enquiries").json()[0]["checked_by_ai"] is False


def test_if_only_the_reviewer_fails_the_check_still_works(client, ai):
    eid = create(client)
    ai(FakeLLM(judge=judge_ok(), critic=AIFailed("The AI took too long to answer. Try again.")))
    d = client.post(f"/api/enquiries/{eid}/ai/check").json()
    assert d["critic"] is None and d["final"]["basis"] == "confirmed"
    assert any(e.startswith("Reviewer:") and "took too long" in e for e in d["errors"])


@pytest.mark.parametrize("error,code,status", [
    (AIFailed("The API key was rejected."), "ai_failed", 502),
])
def test_if_everything_fails_nothing_is_saved_and_the_reason_is_shown(client, ai, error, code, status):
    eid = create(client)
    ai(FakeLLM(judge=error, critic=error))
    r = client.post(f"/api/enquiries/{eid}/ai/check")
    assert r.status_code == status and r.json()["detail"]["code"] == code
    assert "API key was rejected" in r.json()["detail"]["message"]
    assert client.get(f"/api/enquiries/{eid}/ai/review").json() is None and "ai_check" not in audit(client, eid)


def test_both_answers_refused_gives_a_clear_error(client, ai):
    eid = create(client)
    ai(FakeLLM(judge="nonsense", critic="nonsense"))
    r = client.post(f"/api/enquiries/{eid}/ai/check")
    assert r.status_code == 502 and r.json()["detail"]["code"] == "ai_rejected"
    assert r.json()["detail"]["reasons"]


def test_not_registered_in_germany_skips_the_ai_judge_entirely(client, ai):
    eid = create(client, confirm=True, registered_in_germany=False)
    llm = ai(FakeLLM(critic=critic_ok()))
    d = client.post(f"/api/enquiries/{eid}/ai/check").json()
    assert d["final"]["basis"] == "gate" and d["final"]["final"]["verdict"] == "not_eligible" and d["ai"] is None
    assert llm.calls_for("judge") == []


def test_the_routine_case_is_unlikely_by_both_and_asks_for_confirmation(client, ai):
    eid = create(client, "website_redesign")
    ai(FakeLLM(judge=judge_routine(), critic=j({"overall": "Routine.", "points": []})))
    d = client.post(f"/api/enquiries/{eid}/ai/check").json()
    assert d["final"]["basis"] == "confirmed" and d["final"]["final"]["requires_confirmation"] is True
    assert len(d["ai"]["routine_signals"]) == 2


def test_checking_an_older_version_and_bad_versions(client, ai):
    eid = create(client)
    client.put(f"/api/enquiries/{eid}/draft", json={"title": "Second"})
    ai(good())
    assert client.post(f"/api/enquiries/{eid}/ai/check", params={"version": 1}).json()["version"] == 1
    assert client.get(f"/api/enquiries/{eid}/ai/review", params={"version": 1}).json() is not None
    assert client.get(f"/api/enquiries/{eid}/ai/review").json() is None          # version 2 has no check yet
    assert client.post(f"/api/enquiries/{eid}/ai/check", params={"version": 9}).status_code == 404
    assert client.post("/api/enquiries/999/ai/check").status_code == 404
    assert client.post(f"/api/enquiries/{eid}/ai/check", params={"version": 0}).status_code == 422


def test_a_second_check_replaces_the_first_in_view_but_keeps_it(client, ai):
    eid = create(client)
    ai(FakeLLM(judge=[judge_ok("borderline"), judge_ok()], critic=critic_ok()))
    client.post(f"/api/enquiries/{eid}/ai/check")
    again = client.post(f"/api/enquiries/{eid}/ai/check").json()
    assert again["final"]["basis"] == "confirmed"
    assert client.get(f"/api/enquiries/{eid}/ai/review").json()["final"]["basis"] == "confirmed"
    assert audit(client, eid).count("ai_check") == 2


def test_the_ai_is_not_told_the_rules_verdict_or_the_money(client, ai):
    eid = create(client)
    llm = ai(good())
    client.post(f"/api/enquiries/{eid}/ai/check")
    for call in llm.calls:
        text = call["system"] + call["user"]
        for secret in ("335000", "117250", "280000", "335,000", "117,250", "likely_rd by the rules"):
            assert secret not in text


# --- the rewrite ---------------------------------------------------------------------------------

def test_rewrite_creates_a_new_ai_version_and_keeps_every_earlier_one(client, ai):
    eid = create(client)
    client.put(f"/api/enquiries/{eid}/draft", json={"sections": {"summary": {"text": "Consultant wording."}}})
    ai(good())
    r = client.post(f"/api/enquiries/{eid}/ai/rewrite")
    assert r.status_code == 200
    d = r.json()
    assert d["version"] == 3 and d["source"] == "ai" and d["draft"]["source"] == "ai"
    assert "not yet known whether" in d["draft"]["sections"][1]["text"]
    assert d["draft"]["costs"]["total_credit"] == "117250.00"
    assert [(v["version"], v["source"]) for v in versions(client, eid)] == [(1, "template"), (2, "consultant"), (3, "ai")]
    assert client.get(f"/api/enquiries/{eid}/versions/2").json()["draft"]["sections"][0]["text"] == "Consultant wording."
    assert "ai_rewrite" in audit(client, eid)


def test_rewrite_after_review_reopens_the_draft(client, ai):
    eid = create(client)
    client.patch(f"/api/enquiries/{eid}/status", json={"status": "reviewed"})
    ai(good())
    assert client.post(f"/api/enquiries/{eid}/ai/rewrite").json()["status"] == "drafted"


def test_a_refused_rewrite_saves_nothing(client, ai):
    eid = create(client)
    bad = json.loads(writer_ok())
    bad["summary"] += " Field trials covered 4,200 pumps in 2031."
    ai(FakeLLM(writer=j(bad)))
    r = client.post(f"/api/enquiries/{eid}/ai/rewrite")
    assert r.status_code == 502 and r.json()["detail"]["code"] == "ai_rejected"
    assert "numbers" in " ".join(r.json()["detail"]["reasons"])
    assert len(versions(client, eid)) == 1


def test_locked_and_german_drafts_cannot_be_rewritten(client, ai):
    eid = create(client)
    ai(good())
    client.post(f"/api/enquiries/{eid}/ai/translate")
    r = client.post(f"/api/enquiries/{eid}/ai/rewrite")
    assert r.status_code == 409 and "English" in r.json()["detail"]
    eid2 = create(client, company_name="Other GmbH")
    client.patch(f"/api/enquiries/{eid2}/status", json={"status": "reviewed"})
    client.patch(f"/api/enquiries/{eid2}/status", json={"status": "sent"})
    assert client.post(f"/api/enquiries/{eid2}/ai/rewrite").status_code == 409


# --- the German version --------------------------------------------------------------------------

def test_translate_creates_a_german_version_and_keeps_the_english_one(client, ai):
    eid = create(client)
    ai(good())
    r = client.post(f"/api/enquiries/{eid}/ai/translate")
    assert r.status_code == 200
    d = r.json()
    assert d["version"] == 2 and d["draft"]["language"] == "de" and d["source"] == "ai"
    assert d["draft"]["sections"][0]["heading"] == "Projektzusammenfassung"
    assert "Förderfähige Kosten gesamt: 335.000,00 EUR" in d["draft"]["costs"]["text"]
    assert d["draft"]["costs"]["total_credit"] == "117250.00"
    assert set(d["draft"]["back_translation"]) == {"title", "summary", "uncertainty", "activities"}
    en = client.get(f"/api/enquiries/{eid}/versions/1").json()["draft"]
    assert en["language"] == "en" and en["sections"][0]["heading"] == "Project summary"
    assert [v["note"] for v in versions(client, eid)][1] == "German translation of version 1"
    assert "ai_translate" in audit(client, eid)


def test_a_refused_translation_saves_no_german_version(client, ai):
    eid = create(client)
    ai(FakeLLM(translate=translator(mutate=lambda o: {**o, "summary.p2": o["summary.p2"].replace("2025", "2024")})))
    r = client.post(f"/api/enquiries/{eid}/ai/translate")
    assert r.status_code == 502 and "numbers changed" in " ".join(r.json()["detail"]["reasons"])
    assert len(versions(client, eid)) == 1


def test_translating_twice_is_refused(client, ai):
    eid = create(client)
    ai(good())
    client.post(f"/api/enquiries/{eid}/ai/translate")
    r = client.post(f"/api/enquiries/{eid}/ai/translate")
    assert r.status_code == 409 and "already German" in r.json()["detail"]


def test_a_consultant_can_edit_the_german_text_and_numbers_still_cannot_change(client, ai):
    eid = create(client)
    ai(good())
    client.post(f"/api/enquiries/{eid}/ai/translate")
    r = client.put(f"/api/enquiries/{eid}/draft", json={"sections": {"summary": {"text": "Geprüfte Zusammenfassung."}}})
    assert r.status_code == 200 and r.json()["draft"]["language"] == "de" and r.json()["version"] == 3
    assert client.put(f"/api/enquiries/{eid}/draft", json={"sections": {"costs": {"text": "x"}}}).status_code == 422


# --- German files --------------------------------------------------------------------------------

def pdf_text(content):
    return " ".join(re.sub(r"\s+", " ", p.extract_text()) for p in PdfReader(BytesIO(content)).pages)


def docx_text(content):
    doc = Document(BytesIO(content))
    parts = [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells]
    for s in doc.sections:
        parts += [p.text for p in s.header.paragraphs] + [p.text for p in s.footer.paragraphs]
    return "\n".join(parts)


def test_german_files_use_german_labels_numbers_and_the_german_mark(client, ai):
    eid = create(client)
    ai(good())
    client.post(f"/api/enquiries/{eid}/ai/translate")
    pdf = pdf_text(client.get(f"/api/enquiries/{eid}/export", params={"format": "pdf"}).content)
    word = docx_text(client.get(f"/api/enquiries/{eid}/export", params={"format": "docx"}).content)
    for text in (pdf, word):
        for expected in ("Projektzusammenfassung", "Offene technische Frage", "Jahr", "Personal", "Aufträge", "Abschreibung", "Förderfähig", "Zulage bei 35 %",
                         "335.000,00 €", "117.250,00 €", "Summe", "Prüfstand", "ENTWURF, maschinell übersetzt"):
            assert expected in text, expected
        assert "€335,000.00" not in text and "Project summary" not in text
    assert "Seite 1" in pdf and "Anfrage" in pdf and "Version 2" in pdf


def test_the_german_mark_goes_away_only_after_review(client, ai):
    eid = create(client)
    ai(good())
    client.post(f"/api/enquiries/{eid}/ai/translate")
    client.patch(f"/api/enquiries/{eid}/status", json={"status": "reviewed"})
    assert "ENTWURF" not in docx_text(client.get(f"/api/enquiries/{eid}/export", params={"format": "docx"}).content)
    review = docx_text(client.get(f"/api/enquiries/{eid}/export", params={"format": "docx", "review_notes": True}).content)
    assert "REVIEW COPY" in review and "German version created by AI translation" in review


def test_the_english_version_still_exports_in_english(client, ai):
    eid = create(client)
    ai(good())
    client.post(f"/api/enquiries/{eid}/ai/translate")
    text = pdf_text(client.get(f"/api/enquiries/{eid}/export", params={"format": "pdf", "version": 1}).content)
    assert "Project summary" in text and "€335,000.00" in text and "DRAFT, not yet reviewed" in text


# --- the key ------------------------------------------------------------------------------------

def test_the_key_never_appears_in_any_response(client, ai, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-TOPSECRET-123")
    eid = create(client)
    ai(FakeLLM(judge=AIFailed("The API key was rejected. Check ANTHROPIC_API_KEY in .env."), critic=AIFailed("x")))
    bodies = [client.get("/health").text, client.post(f"/api/enquiries/{eid}/ai/check").text,
              client.get(f"/api/enquiries/{eid}").text, client.get("/api/enquiries").text]
    assert all("TOPSECRET" not in b for b in bodies)
    assert client.get("/health").json()["ai_enabled"] is True
