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
    wrong = {row["id"] for row in r["rows"] if row["rules"] != row["truth"]}
    assert {"tr-01", "tr-02", "tr-03"} <= wrong                                          # the buzzword traps fool the rules
    assert {"pw-01", "pw-02", "pw-03"} <= wrong                                          # and plain words are missed
    assert r["rules"]["false_green"] == 3 and r["rules"]["false_red"] == 0
    assert rules_verdict(next(c for c in CASES if c.id == "rd-01")) == "likely_rd"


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
    assert main() == 2 and "AI is off" in capsys.readouterr().out


def test_the_command_line_runs_without_a_key_and_can_save(monkeypatch, tmp_path, capsys):
    out = tmp_path / "report.json"
    monkeypatch.setattr(case_files, "REPORT_PATH", out)
    monkeypatch.setattr("app.evals.__main__.REPORT_PATH", out)
    monkeypatch.setattr("sys.argv", ["evals", "--write"])
    assert main() == 0
    text = capsys.readouterr().out
    assert "Draft faithfulness: 28/28" in text and "Wrong answers by the rules" in text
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
