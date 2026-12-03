import hashlib
import json
from collections import Counter

import pytest

from app.ai.errors import AIFailed
from app.evals import cases as case_files
from app.evals import faithfulness, metrics, robustness
from app.evals.__main__ import main
from app.evals.cases import case_intake, load_cases
from app.evals.runner import evaluate, rules_verdict
from tests.ai_fakes import FakeLLM, j

LABEL_SOURCE, CASES = load_cases()


# --- the labelled set -----------------------------------------------------------------------------

def test_the_labelled_set_is_well_formed():
    assert len(CASES) >= 25 and len({c.id for c in CASES}) == len(CASES)
    assert {c.truth for c in CASES} <= {"likely_rd", "borderline", "unlikely", "needs_info"}
    assert all(c.why.strip() for c in CASES)
    assert "not by a consultant" in LABEL_SOURCE


def test_the_set_covers_the_hard_cases_on_purpose():
    cats = Counter(c.category for c in CASES)
    for needed in ("clear_rd", "clear_routine", "borderline", "trap_buzzwords", "plain_words", "german", "thin", "injection"):
        assert cats[needed] >= 1, needed
    assert {c.language for c in CASES} == {"en", "de"}
    assert all(c.truth == "unlikely" for c in CASES if c.category == "trap_buzzwords")
    assert all(c.truth == "likely_rd" for c in CASES if c.category == "plain_words")


def test_every_case_can_become_a_full_intake():
    for c in CASES:
        assert case_intake(c).company_name.startswith("Eval case")


# --- the counting ----------------------------------------------------------------------------------

ROWS = [
    {"id": "a", "category": "x", "truth": "likely_rd", "rules": "likely_rd", "ai": {"m": "likely_rd"}},
    {"id": "b", "category": "x", "truth": "unlikely", "rules": "likely_rd", "ai": {"m": "unlikely"}},       # rules: false green
    {"id": "c", "category": "y", "truth": "likely_rd", "rules": "unlikely", "ai": {"m": None}},             # rules: false red, AI: no answer
    {"id": "d", "category": "y", "truth": "borderline", "rules": "borderline", "ai": {"m": "likely_rd"}},
]


def test_counts_are_right_by_hand():
    s = metrics.summarise(ROWS, lambda r: r["rules"])
    assert (s["correct"], s["accuracy"], s["false_green"], s["false_red"]) == (2, 0.5, 1, 1)
    assert s["by_category"] == {"x": {"n": 2, "correct": 1}, "y": {"n": 2, "correct": 1}}
    assert s["confusion"]["likely_rd"] == {"likely_rd": 1, "unlikely": 1}
    ai = metrics.summarise(ROWS, lambda r: r["ai"]["m"])
    assert (ai["correct"], ai["answered"], ai["false_green"], ai["false_red"]) == (2, 3, 0, 0)
    assert ai["confusion"]["likely_rd"]["no_answer"] == 1


def test_empty_set_does_not_divide_by_zero():
    assert metrics.summarise([], lambda r: r["rules"])["accuracy"] == 0.0


def test_the_more_cautious_of_two():
    assert metrics.more_cautious("likely_rd", "unlikely") == "unlikely"
    assert metrics.more_cautious("borderline", "needs_info") == "needs_info"
    assert metrics.more_cautious("likely_rd", None) == "likely_rd"
    assert metrics.more_cautious(None, None) is None


def test_three_ways_of_combining_are_compared():
    p = metrics.policy_summaries(ROWS, "m")
    assert p["rules_only"]["correct"] == 2
    assert p["ai_prevails"]["correct"] == 2      # a ok, b ok, c falls back to the rules (wrong), d wrong
    assert p["more_cautious"]["false_green"] == 0 and p["more_cautious"]["false_red"] == 1
    assert metrics.pick_policy(p) in p


def test_the_cheapest_good_enough_model_is_chosen_from_the_numbers():
    by = {"cheap": {"accuracy": 0.80, "false_green": 1, "false_red": 0}, "mid": {"accuracy": 0.84, "false_green": 1, "false_red": 0},
          "strong": {"accuracy": 0.86, "false_green": 1, "false_red": 0}}
    assert metrics.pick_model(by, ["cheap", "mid", "strong"])["model"] == "mid"        # cheap is 6 points behind, mid is within 5
    by["mid"]["false_green"] = 3
    assert metrics.pick_model(by, ["cheap", "mid", "strong"])["model"] == "strong"      # mid makes more costly mistakes
    assert metrics.pick_model({}, []) is None


# --- a fake AI that gets some cases wrong on purpose ----------------------------------------------

def _prefix(text, n=60):
    text = " ".join(text.split())
    return text if len(text) <= n else text[: text.rfind(" ", 0, n)]


def oracle(wrong: dict[str, str] | None = None, garbage: set[str] | None = None):
    """Answers every case from the case's own words. `wrong` maps case id to a deliberately wrong verdict."""
    by_text = {c.request.problem: c for c in CASES}

    def reply(user, system):
        import re
        problem = re.search(r'<client_text field="problem">\n(.*?)\n</client_text>', user, re.S).group(1)
        case = by_text[problem if problem != "(empty)" else ""] if (problem in by_text or problem == "(empty)") else None
        case = case or next(c for c in CASES if c.request.problem.replace("</client_text", "[/client_text") == problem)
        if garbage and case.id in garbage:
            return "I cannot say."
        verdict = (wrong or {}).get(case.id, case.truth)
        r = case.request
        q = lambda field: [{"field": field, "text": _prefix(getattr(r, field))}] if len(getattr(r, field)) >= 12 else []
        if verdict == "likely_rd":
            crit = [("new_knowledge", "covered", q("novelty") or q("problem")), ("uncertainty", "covered", q("uncertainty") or q("problem")),
                    ("systematic", "covered", q("approach") or q("problem"))]
        elif verdict == "borderline":
            crit = [("new_knowledge", "missing", []), ("uncertainty", "weak", q("uncertainty") or q("problem")), ("systematic", "weak", q("approach") or q("problem"))]
        else:
            crit = [("new_knowledge", "missing", []), ("uncertainty", "missing", []), ("systematic", "missing", [])]
        routine = q("problem") if verdict == "unlikely" else []
        return j({"criteria": [{"id": i, "status": s, "quotes": qs, "reason": "x"} for i, s, qs in crit], "routine_signals": routine,
                  "verdict": verdict, "headline": "A verdict for the evaluation.", "questions": []})
    return reply


def test_the_ai_evaluation_counts_a_perfect_run_and_a_flawed_one():
    perfect = evaluate(CASES, LABEL_SOURCE, FakeLLM(judge=oracle()), ["m1"])
    assert perfect["ai"]["models"]["m1"]["accuracy"] == 1.0 and perfect["ai"]["models"]["m1"]["discarded"] == 0
    wrong = {"rd-02": "unlikely", "rt-01": "likely_rd"}                       # one false red, one false green
    flawed = evaluate(CASES, LABEL_SOURCE, FakeLLM(judge=oracle(wrong)), ["m1"])
    m = flawed["ai"]["models"]["m1"]
    assert m["correct"] == len(CASES) - 2 and (m["false_green"], m["false_red"]) == (1, 1)
    assert Counter(r["ai"]["m1"] == r["truth"] for r in flawed["rows"])[False] == 2


def test_answers_the_guards_refuse_are_counted_as_discarded_not_as_wrong_verdicts():
    r = evaluate(CASES, LABEL_SOURCE, FakeLLM(judge=oracle(garbage={"rd-01", "rt-01", "bd-01"})), ["m1"])
    m = r["ai"]["models"]["m1"]
    assert m["discarded"] == 3 and m["answered"] == len(CASES) - 3 and len(m["errors"]) == 3
    row = next(x for x in r["rows"] if x["id"] == "rd-01")
    assert row["ai"]["m1"] is None


def test_the_combining_rules_are_compared_on_the_same_answers():
    r = evaluate(CASES, LABEL_SOURCE, FakeLLM(judge=oracle()), ["m1"])
    p = r["policies"]["m1"]
    assert p["rules_only"]["accuracy"] < p["ai_prevails"]["accuracy"] == 1.0
    assert p["more_cautious"]["accuracy"] <= p["ai_prevails"]["accuracy"]
    assert r["policy_choice"] == "ai_prevails"


def test_models_are_compared_and_the_cheapest_good_one_is_named():
    class PerModel(FakeLLM):
        def generate(self, *, task, model, system, user, max_tokens):
            self.calls.append({"model": model})
            return oracle({"rd-02": "unlikely", "rd-03": "unlikely", "bd-01": "likely_rd"} if model == "cheap" else {})(user, system)

    r = evaluate(CASES, LABEL_SOURCE, PerModel(), ["cheap", "strong"])
    assert r["ai"]["models"]["cheap"]["correct"] == len(CASES) - 3 and r["ai"]["models"]["strong"]["accuracy"] == 1.0
    assert r["ai"]["primary"] == "strong" and r["routing"]["model"] == "strong"         # cheap is too far behind


def test_each_model_is_really_used_for_its_own_run():
    llm = FakeLLM(judge=oracle())
    evaluate(CASES[:3], LABEL_SOURCE, llm, ["m-a", "m-b"])
    assert {c["model"] for c in llm.calls} == {"m-a", "m-b"}


def test_a_broken_key_stops_the_run_instead_of_scoring_everything_wrong():
    with pytest.raises(AIFailed, match="rejected"):
        evaluate(CASES, LABEL_SOURCE, FakeLLM(judge=AIFailed("The API key was rejected.")), ["m1"])


def test_without_an_ai_the_report_says_so():
    r = evaluate(CASES, LABEL_SOURCE)
    assert r["ai"] is None and r["policies"] is None and r["routing"] is None
    assert r["rules"]["n"] == len(CASES) and all(row["ai"] == {} for row in r["rows"])


def test_the_rules_baseline_is_recorded_honestly():
    r = evaluate(CASES, LABEL_SOURCE)
    assert r["rules"]["false_green"] == 0 and r["rules"]["false_red"] == 0         # on all 58 cases the rules never made a costly mistake
    for case in (c for c in CASES if c.category == "trap_buzzwords"):
        assert rules_verdict(case) != "likely_rd", case.id                          # buzzwords alone no longer earn a green light
    assert rules_verdict(next(c for c in CASES if c.id == "rd-01")) == "likely_rd"


def test_the_frozen_result_is_a_tripwire_not_a_target():
    """The rules were improved on the 88 development cases only, then run once on the 40 frozen ones: 30 right, with no costly mistake.
    If this number moves, the rules were changed after looking at the frozen cases. Say so in the README, or write a new frozen set."""
    s = evaluate(CASES, LABEL_SOURCE)["splits"]["rules"]
    assert (s["frozen"]["n"], s["frozen"]["correct"]) == (40, 30)
    assert s["frozen"]["false_green"] == s["frozen"]["false_red"] == 0
    assert (s["dev"]["n"], s["dev"]["correct"]) == (88, 62) and s["dev"]["false_green"] == s["dev"]["false_red"] == 0


FROZEN_FINGERPRINT = "1badf21bbd43fe2669bd43bf47cd0eb6a0e522fa9f35a389fa13ed6fbb6b521b"


def test_the_frozen_cases_are_exactly_the_ones_written_before_the_rules_were_improved():
    frozen = [c for c in CASES if c.split == "frozen"]
    assert len(frozen) == 40 and all(c.id.startswith("g-r") or c.id.startswith("g-bd") for c in frozen)
    raw = [c for c in json.loads(case_files.CASES_PATH.read_text(encoding="utf-8"))["cases"] if c["split"] == "frozen"]
    fingerprint = hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert fingerprint == FROZEN_FINGERPRINT, "A frozen case was edited. Frozen means frozen: write a new set instead."


def test_the_frozen_set_is_plain_three_labels_and_mostly_clear_cut():
    frozen = [c for c in CASES if c.split == "frozen"]
    assert Counter(c.truth for c in frozen) == {"likely_rd": 18, "unlikely": 18, "borderline": 4}
    assert {c.category for c in frozen} == {"rd", "routine", "borderline"} and {c.language for c in frozen} == {"en"}
    assert Counter(c.split for c in CASES) == {"dev": 88, "frozen": 40}


def test_the_report_can_skip_the_free_extras():
    r = evaluate(CASES[:3], LABEL_SOURCE, extras=False)
    assert "faithfulness" not in r and "robustness" not in r and r["n_cases"] == 3


# --- faithfulness and awkward input -------------------------------------------------------------------

def test_every_template_draft_is_faithful():
    f = faithfulness.run(CASES)
    assert f["passed"] == f["checked"] == len(CASES) and f["failures"] == []


def test_the_faithfulness_check_really_catches_an_invented_number(monkeypatch):
    import app.evals.faithfulness as mod
    real = mod.build_draft

    def lying(intake, calc, elig):
        d = real(intake, calc, elig)
        d.sections[0].text += " The pilot covered 4,200 pumps."
        return d
    monkeypatch.setattr(mod, "build_draft", lying)
    assert faithfulness.run(CASES[:2])["passed"] == 0


def test_the_faithfulness_check_catches_a_changed_total(monkeypatch):
    import app.evals.faithfulness as mod
    real = mod.build_draft

    def wrong_total(intake, calc, elig):
        d = real(intake, calc, elig)
        d.costs.total_credit = d.costs.total_credit + 1
        return d
    monkeypatch.setattr(mod, "build_draft", wrong_total)
    assert "differ from the cost engine" in " ".join(f["problem"] for f in faithfulness.run(CASES[:1])["failures"])


def test_awkward_input_is_all_handled():
    r = robustness.run()
    assert r["passed"] == r["checked"] == len(robustness.STRESS) and r["checked"] >= 12


def test_the_robustness_check_reports_a_crash_instead_of_crashing(monkeypatch):
    import app.evals.robustness as mod

    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(mod, "screen", boom)
    r = mod.run()
    assert r["passed"] == 0 and "RuntimeError" in r["results"][0]["detail"]


# --- the command line and the API ---------------------------------------------------------------------------

def test_the_command_line_refuses_the_ai_without_a_key(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["evals", "--ai"])
    assert main() == 2 and "AI is disabled" in capsys.readouterr().out


def test_the_command_line_runs_without_a_key_and_can_save(monkeypatch, tmp_path, capsys):
    out = tmp_path / "report.json"
    monkeypatch.setattr(case_files, "REPORT_PATH", out)
    monkeypatch.setattr("app.evals.__main__.REPORT_PATH", out)
    monkeypatch.setattr("sys.argv", ["evals", "--write"])
    assert main() == 0
    text = capsys.readouterr().out
    assert f"Draft faithfulness: {len(CASES)}/{len(CASES)}" in text and "Wrong answers by the rules" in text and "frozen" in text
    assert json.loads(out.read_text())["rules"]["n"] == len(CASES)


def test_the_api_returns_null_until_a_report_exists_and_then_the_report(client, monkeypatch, tmp_path):
    monkeypatch.setattr(case_files, "REPORT_PATH", tmp_path / "none.json")
    assert client.get("/api/evals/report").json() is None
    path = tmp_path / "report.json"
    path.write_text(json.dumps({"n_cases": 3}))
    monkeypatch.setattr(case_files, "REPORT_PATH", path)
    assert client.get("/api/evals/report").json() == {"n_cases": 3}


def test_the_api_can_rerun_the_rules_without_saving_anything(client, monkeypatch, tmp_path):
    path = tmp_path / "report.json"
    monkeypatch.setattr(case_files, "REPORT_PATH", path)
    r = client.post("/api/evals/run")
    assert r.status_code == 200 and r.json()["ai"] is None and r.json()["rules"]["n"] == len(CASES)
    assert not path.exists()


def test_the_run_endpoint_is_free_and_never_calls_the_ai(client, ai):
    llm = ai(FakeLLM())                    # any call would raise: no task has a reply
    assert client.post("/api/evals/run").status_code == 200 and llm.calls == []


# --- the button: measuring the AI from the page ---------------------------------------------------------------

def run_ai(client, **body):
    return client.post("/api/evals/run-ai", json=body)


def test_nothing_has_been_run_at_first(client):
    assert client.get("/api/evals/ai-report").json() is None


def test_the_button_needs_a_key(client):
    r = run_ai(client)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "ai_unavailable"
    assert client.get("/api/evals/ai-report").json() is None


def test_by_default_it_measures_only_the_frozen_cases_with_one_call_each(client, ai):
    llm = ai(FakeLLM(judge=oracle()))
    r = run_ai(client)
    assert r.status_code == 200
    run = r.json()
    rows = run["report"]["rows"]
    assert run["scope"] == "frozen" and len(rows) == 40 and {x["split"] for x in rows} == {"frozen"}
    assert len(llm.calls) == 40 and client.get("/api/ai/usage").json()["used"] == 40
    model = run["model"]
    assert run["report"]["ai"]["models"][model]["accuracy"] == 1.0 and run["report"]["splits"]["ai"]["frozen"]["n"] == 40
    assert "faithfulness" not in run["report"]


def test_the_run_is_saved_and_shown_again(client, ai):
    ai(FakeLLM(judge=oracle()))
    first = run_ai(client).json()
    again = client.get("/api/evals/ai-report").json()
    assert again["created_at"] == first["created_at"] and again["report"]["n_cases"] == 40 and again["scope"] == "frozen"


def test_all_cases_can_be_measured_too(client, ai):
    llm = ai(FakeLLM(judge=oracle()))
    run = run_ai(client, scope="all").json()
    assert run["scope"] == "all" and len(run["report"]["rows"]) == len(CASES) == len(llm.calls)


def test_the_development_scope_measures_the_88_cases_that_have_been_seen_and_no_frozen_one(client, ai):
    llm = ai(FakeLLM(judge=oracle()))
    run = run_ai(client, scope="development").json()
    rows = run["report"]["rows"]
    assert run["scope"] == "development" and len(rows) == len(llm.calls) == 88
    assert {r["split"] for r in rows} == {"dev"} and not any(r["split"] == "frozen" for r in rows)
    assert run["report"]["splits"]["ai"]["frozen"]["n"] == 0 and run["report"]["splits"]["ai"]["dev"]["n"] == 88


def test_each_scope_has_its_own_cooldown(client, ai):
    llm = ai(FakeLLM(judge=oracle()))
    assert run_ai(client, scope="development").status_code == 200
    assert run_ai(client, scope="frozen").status_code == 200                  # a different scope is not held up by the first
    assert run_ai(client, scope="development").status_code == 429 and len(llm.calls) == 128


def test_the_latest_run_that_covers_each_group_can_be_asked_for(client, ai, monkeypatch):
    import app.api.evals as mod
    monkeypatch.setattr(mod, "COOLDOWN_SECONDS", 0)
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "0")             # this test is about which run covers which group, not about the daily limit
    ai(FakeLLM(judge=oracle()))
    assert client.get("/api/evals/ai-report", params={"covers": "frozen"}).json() is None
    run_ai(client, scope="frozen"); run_ai(client, scope="development")
    assert client.get("/api/evals/ai-report").json()["scope"] == "development"                   # the newest of all
    assert client.get("/api/evals/ai-report", params={"covers": "frozen"}).json()["scope"] == "frozen"
    assert client.get("/api/evals/ai-report", params={"covers": "development"}).json()["scope"] == "development"
    run_ai(client, scope="all")
    assert client.get("/api/evals/ai-report", params={"covers": "frozen"}).json()["scope"] == "all"      # "all" covers both
    assert client.get("/api/evals/ai-report", params={"covers": "banana"}).status_code == 422


def test_every_measurement_is_listed_so_the_number_of_attempts_is_visible(client, ai, monkeypatch):
    import app.api.evals as mod
    monkeypatch.setattr(mod, "COOLDOWN_SECONDS", 0)
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "0")
    ai(FakeLLM(judge=oracle(wrong={"g-rd-03": "borderline"})))
    assert client.get("/api/evals/runs").json() == []
    run_ai(client, scope="development"); run_ai(client, scope="frozen"); run_ai(client, scope="frozen")
    runs = client.get("/api/evals/runs").json()
    assert [r["scope"] for r in runs] == ["frozen", "frozen", "development"]                      # newest first
    assert all(r["prompt_version"] == "3" and r["model"] for r in runs)
    f = runs[0]["groups"]["frozen"]
    assert (f["n"], f["right"], f["costly"]) == (40, 39, 0) and "dev" not in runs[0]["groups"]
    assert set(runs[2]["groups"]) == {"dev"}


def test_a_second_press_shows_the_saved_run_and_spends_nothing(client, ai):
    llm = ai(FakeLLM(judge=oracle()))
    run_ai(client)
    again = run_ai(client)
    assert again.status_code == 429 and again.json()["detail"]["code"] == "eval_cooldown"
    assert "less than a minute ago" in again.json()["detail"]["message"] and "again in about 5 minutes" in again.json()["detail"]["message"] and len(llm.calls) == 40
    assert client.get("/api/ai/usage").json()["used"] == 40


def test_after_the_cooldown_it_can_run_again(client, ai, monkeypatch):
    import app.api.evals as mod
    monkeypatch.setattr(mod, "COOLDOWN_SECONDS", 0)
    llm = ai(FakeLLM(judge=oracle()))
    assert run_ai(client).status_code == 200 and run_ai(client).status_code == 200 and len(llm.calls) == 80


def test_it_refuses_before_any_call_if_the_days_allowance_would_run_out(client, ai, monkeypatch):
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "20")
    llm = ai(FakeLLM(judge=oracle()))
    r = run_ai(client)
    assert r.status_code == 429 and r.json()["detail"]["code"] == "ai_limit" and llm.calls == []
    assert client.get("/api/evals/ai-report").json() is None


def test_a_broken_key_stops_the_run_and_saves_nothing(client, ai):
    from app.ai.errors import AIFailed
    ai(FakeLLM(judge=AIFailed("The AI key was refused.")))
    r = run_ai(client)
    assert r.status_code == 502 and client.get("/api/evals/ai-report").json() is None


def test_answers_the_safety_checks_refuse_are_counted_as_discarded(client, ai):
    ai(FakeLLM(judge=oracle(garbage={"g-rd-01", "g-rd-02", "g-rd-03"})))
    run = run_ai(client).json()
    m = run["report"]["ai"]["models"][run["model"]]
    assert m["discarded"] == 3 and m["answered"] == 37


@pytest.mark.parametrize("body", [{"scope": "everything"}, {"scope": "dev"}, {"scope": "frozen", "extra": 1}, {"scope": 5}])
def test_the_button_checks_what_it_is_asked(client, ai, body):
    ai(FakeLLM(judge=oracle()))
    assert client.post("/api/evals/run-ai", json=body).status_code == 422


def test_running_the_ai_does_not_change_the_saved_rules_report(client, ai, monkeypatch, tmp_path):
    monkeypatch.setattr(case_files, "REPORT_PATH", tmp_path / "report.json")
    ai(FakeLLM(judge=oracle()))
    run_ai(client)
    assert client.get("/api/evals/report").json() is None


def test_the_scope_is_stored_as_a_short_code_that_fits_the_column_and_shown_in_full(client, ai):
    """Postgres enforces the 10 characters of the column and SQLite does not, so this is checked by hand. 'development' is 11."""
    from app.db import get_session
    from app.main import app
    from app.storage.models import EvalRun
    ai(FakeLLM(judge=oracle()))
    shown = run_ai(client, scope="development").json()
    assert shown["scope"] == "development"
    gen = app.dependency_overrides[get_session]()
    session = next(gen)
    try:
        stored = [r.scope for r in session.query(EvalRun)]
    finally:
        session.close()                                  # an open session would block the next test's cleanup on Postgres
        gen.close()
    assert stored == ["dev"] and all(len(x) <= 10 for x in stored)
    assert client.get("/api/evals/runs").json()[0]["scope"] == "development"
    assert client.get("/api/evals/ai-report", params={"covers": "development"}).json()["scope"] == "development"
