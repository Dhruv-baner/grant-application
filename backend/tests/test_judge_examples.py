"""The worked examples in the judge's instructions may only come from development cases. If one came from the frozen group, the fair test would be leaking."""
from app.ai.prompts import JUDGE_EXAMPLES, JUDGE_SYSTEM, PROMPT_VERSION
from app.evals.cases import load_cases

CASES = {c.id: c for c in load_cases()[1]}


def test_every_example_is_a_development_case_copied_exactly():
    for case_id, verdict, why, fields in JUDGE_EXAMPLES:
        case = CASES[case_id]
        assert case.split == "dev", f"{case_id} is in the {case.split} group"
        assert fields == case.request.model_dump(), f"{case_id} was changed from the case"
        assert verdict == case.truth, f"{case_id} is labelled {case.truth}, the example says {verdict}"


def test_no_frozen_text_appears_anywhere_in_the_instructions():
    for case in CASES.values():
        if case.split == "frozen":
            for text in case.request.model_dump().values():
                if len(text) >= 40:             # short stock sentences such as "There is no technical risk." are in everyone's writing
                    assert text not in JUDGE_SYSTEM, f"{case.id} leaked into the instructions"


def test_the_examples_cover_each_verdict_the_judge_can_give_except_needs_info():
    assert {v for _, v, _, _ in JUDGE_EXAMPLES} == {"likely_rd", "borderline", "unlikely"}
    assert sum(v == "likely_rd" for _, v, _, _ in JUDGE_EXAMPLES) >= 2           # one in plain words, one in the usual R&D language


def test_the_instructions_say_that_plain_words_count_and_how_to_choose_borderline():
    for needle in ("Plain, everyday wording is not a weakness", "Do not be impressed by R&D vocabulary", "Decide in this order",
                   "Do not choose borderline just because you are unsure", "plain wording is enough for each"):
        assert needle in JUDGE_SYSTEM
    assert PROMPT_VERSION == "3"


def test_the_json_shape_and_the_data_rule_are_still_there():
    assert "<client_text>" in JUDGE_SYSTEM and '"verdict": "likely_rd|borderline|unlikely|needs_info"' in JUDGE_SYSTEM
    assert "Never assume a fact that is not written there" in JUDGE_SYSTEM
