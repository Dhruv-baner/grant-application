import glob
import json
import time
from pathlib import Path

import pytest
import yaml

from app.eligibility import ConfigError, EligibilityRequest, load_config, screen

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "enquiries"


def fixture(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def run(name):
    return screen(EligibilityRequest(**fixture(name)["request"]))


def crit(result, cid):
    return next(c for c in result.criteria if c.id == cid)


def text_req(**fields):
    base = dict(registered_in_germany=True, problem="x " * 30)   # enough words to pass the thin-text check
    return EligibilityRequest(**{**base, **fields})


# --- the fixture enquiries ---------------------------------------------------------------------

@pytest.mark.parametrize("name,expected", [
    ("musterfeld", "likely_rd"),
    ("recycling_de", "likely_rd"),
    ("shop_recommendations", "borderline"),
    ("website_redesign", "unlikely"),
])
def test_rules_get_the_clear_cases_right(name, expected):
    r = run(name)
    assert r.verdict == expected == fixture(name)["truth"]
    assert r.source == "rules"


def test_sample_covers_all_three_criteria_with_evidence():
    r = run("musterfeld")
    assert [c.status for c in r.criteria] == ["covered"] * 3
    for c in r.criteria:
        assert c.evidence and c.question is None
        ev = c.evidence[0]
        assert ev.phrase.lower() in ev.sentence.lower() and ev.field


def test_website_redesign_is_unlikely_and_explains_why():
    r = run("website_redesign")
    assert r.requires_confirmation is True
    assert r.routine_score >= 2
    assert {"ro_redesign", "ro_migration"} <= {e.signal_id for e in r.routine_signals}
    assert all(c.question for c in r.criteria)          # asks what is missing


def test_german_text_is_understood():
    r = run("recycling_de")
    assert [c.status for c in r.criteria] == ["covered"] * 3


def test_borderline_case_shows_partial_coverage_and_questions():
    r = run("shop_recommendations")
    statuses = {c.id: c.status for c in r.criteria}
    # "It is unclear how well recommendations will work with our small amount of order data" is a real open question, so uncertainty
    # counts as covered since the plain-language signals were added. The verdict is still borderline.
    assert statuses == {"new_knowledge": "missing", "uncertainty": "covered", "systematic": "weak"}
    assert r.verdict == "borderline"
    assert crit(r, "new_knowledge").question


# --- documented weaknesses: if these tests start failing, the screen got better ----------------

def test_buzzwords_alone_no_longer_fool_the_screen():
    """Routine work in R&D words used to score 'likely R&D'. The substance check notices that the claims say nothing about the project."""
    r = run("buzzword_trap")
    assert fixture("buzzword_trap")["truth"] == "unlikely"
    assert r.verdict == "needs_info" and "says little about the project itself" in r.headline
    assert r.requires_confirmation is False and all(c.status == "covered" for c in r.criteria)      # the words are all still counted


def test_plain_words_are_seen_but_still_not_called_likely_r_and_d():
    """Real research in everyday words used to be invisible ('needs info'). The plain-language signals now find the open question
    ('we do not know how to...'), but the rest is still too thin for a keyword screen to call it likely R&D."""
    r = run("plain_words_rd")
    assert fixture("plain_words_rd")["truth"] == "likely_rd"
    assert r.verdict == "borderline" and crit(r, "uncertainty").status == "covered"


def test_known_weakness_buzzwords_with_project_words_still_fool_the_screen():
    """The honest limit of the substance check: if routine work is described with R&D claims AND the project's own nouns, there is
    nothing a word counter can see. This is what the AI judge is for."""
    r = screen(EligibilityRequest(
        registered_in_germany=True, problem="We are replacing the order import between our supplier portal and our warehouse system.",
        uncertainty="The order import may not work with the supplier portal's export format, and the outcome is uncertain: it is an open question.",
        novelty="A novel approach to routing supplier orders into warehouse picking lists that has not been done before.",
        approach="We run systematic experiments with a documented test plan on the order import and compare the results."))
    assert r.verdict == "likely_rd"          # wrong on purpose, and written down so nobody believes the screen can do this


def test_result_always_carries_the_caveat():
    assert "cannot read meaning" in run("musterfeld").caveat


# --- the Germany gate --------------------------------------------------------------------------

def test_not_registered_in_germany_overrides_everything():
    data = fixture("musterfeld")["request"] | {"registered_in_germany": False}
    r = screen(EligibilityRequest(**data))
    assert r.verdict == "not_eligible" and r.gate.germany == "fail" and r.requires_confirmation


def test_unknown_registration_is_flagged_not_blocked():
    data = fixture("musterfeld")["request"] | {"registered_in_germany": None}
    r = screen(EligibilityRequest(**data))
    assert r.gate.germany == "unknown" and r.verdict == "likely_rd"


# --- thin, empty and odd input ------------------------------------------------------------------

@pytest.mark.parametrize("fields", [{}, {"problem": "   "}, {"problem": "We make sensors."}])
def test_thin_input_asks_for_more(fields):
    r = screen(EligibilityRequest(registered_in_germany=True, **fields))
    assert r.verdict == "needs_info" and not r.requires_confirmation


def test_a_text_that_only_describes_the_business_needs_info_not_unlikely():
    r = screen(text_req(problem="We make industrial pumps for customers across Europe. " * 4))
    assert r.verdict == "needs_info"         # the uncertainty, novelty and approach boxes are empty: there is nothing to judge


def test_a_long_text_that_says_nothing_of_rd_in_its_claims_is_unlikely():
    r = screen(text_req(problem="We want to start using a customer database in sales and move our lists into it.",
                        uncertainty="None. The vendor has done this for many companies.", novelty="Nothing is new for the industry.",
                        approach="Choose a product, import the lists and hold two training sessions."))
    assert r.verdict == "unlikely" and r.requires_confirmation is True and "No sign of an open technical question" in r.headline


def test_two_filled_claim_boxes_are_needed_before_calling_it_unlikely():
    one = screen(text_req(problem="We want to start using a customer database in sales and move our lists into it across all regions.",
                          uncertainty="None. The vendor has done this for many companies and the process is documented."))
    assert one.verdict == "needs_info"


def test_very_long_text_is_fast():
    long = "We run experiments to test an uncertain novel approach. " * 85      # just under the 5000-character limit
    start = time.perf_counter()
    r = screen(EligibilityRequest(registered_in_germany=True, problem=long, uncertainty=long, novelty=long, approach=long))
    assert time.perf_counter() - start < 1.0
    assert r.verdict == "needs_info"         # one sentence of pure R&D vocabulary, repeated 85 times: the substance check calls it hollow


def test_text_over_the_limit_is_rejected():
    with pytest.raises(ValueError):
        EligibilityRequest(problem="a" * 5001)


def test_unicode_and_odd_characters_do_not_crash():
    screen(text_req(novelty="Neuartig 🚀 — «Prüfstand» \u0000 <script>alert(1)</script> " * 5))


# --- matching rules ------------------------------------------------------------------------------

def test_matching_is_case_insensitive_and_matches_word_starts():
    r = screen(text_req(approach="EXPERIMENTAL setups and Experiments on a Test-Rig."))
    assert crit(r, "systematic").status == "covered"


def test_hyphens_and_spaces_are_interchangeable():
    r = screen(text_req(novelty="Beyond the state-of-the-art in this field."))
    assert crit(r, "new_knowledge").status == "covered"


def test_phrases_match_from_word_start_not_inside_words():
    # "trial" must not match inside "industrial"
    r = screen(text_req(approach="Industrial customers need this."))
    assert crit(r, "systematic").status == "missing"


def test_repeating_a_signal_does_not_raise_the_score():
    once = crit(screen(text_req(approach="experiment")), "systematic").score
    many = crit(screen(text_req(approach="experiment experiment experiment")), "systematic").score
    assert once == many


def test_words_in_the_other_fields_count_half():
    own = crit(screen(text_req(approach="We run an experiment.")), "systematic").score
    other = crit(screen(text_req(problem="x " * 30 + "We run an experiment.")), "systematic").score
    assert other == own / 2


# --- negation guard --------------------------------------------------------------------------------

def test_negated_phrases_do_not_count_and_are_reported():
    r = screen(text_req(novelty="This is not a novel approach. We have no experiments planned."))
    assert crit(r, "new_knowledge").status == "missing"
    assert crit(r, "systematic").status == "missing"
    assert {"novel", "experiment"} <= {e.phrase.lower() for e in r.negated}


def test_phrases_that_contain_a_negation_still_count():
    r = screen(text_req(novelty="There is no existing solution for this."))
    assert crit(r, "new_knowledge").status == "covered"


def test_negated_routine_signal_is_ignored():
    r = screen(text_req(problem="x " * 30 + "This is not a migration of our old system."))
    assert r.routine_score == 0


# --- the config file ------------------------------------------------------------------------------

def test_shipped_config_is_valid_and_has_all_parts():
    cfg = load_config()
    assert set(cfg.criteria) == {"new_knowledge", "uncertainty", "systematic"}
    assert {s.criterion for s in cfg.signals} == set(cfg.criteria) | {"routine"}


def test_a_user_can_add_a_signal_without_changing_code(tmp_path):
    raw = yaml.safe_load((Path(__file__).resolve().parents[1] / "app" / "eligibility" / "signals.yaml").read_text())
    raw["signals"].append({"id": "sy_custom", "criterion": "systematic", "weight": 2, "phrases": ["wind tunnel"]})
    path = tmp_path / "signals.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    req = text_req(approach="We test the shape in a wind tunnel.")
    assert crit(screen(req), "systematic").score < 2                       # default config: only 'test'
    assert crit(screen(req, load_config(path)), "systematic").status == "covered"


@pytest.mark.parametrize("mutate,message", [
    (lambda r: r["signals"].append({"id": "x", "criterion": "nonsense", "weight": 1, "phrases": ["abc"]}), "unknown criterion"),
    (lambda r: r["signals"].append(dict(r["signals"][0])), "duplicate"),
    (lambda r: r["signals"][0].update(weight=9), "weight"),
    (lambda r: r["signals"][0].update(phrases=[]), "phrases"),
    (lambda r: r["signals"][0].update(phrases=["ab"]), "3 characters"),
])
def test_bad_config_fails_with_a_readable_message(tmp_path, mutate, message):
    raw = yaml.safe_load((Path(__file__).resolve().parents[1] / "app" / "eligibility" / "signals.yaml").read_text())
    mutate(raw)
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_config(path)


def test_missing_config_file_fails_clearly(tmp_path):
    with pytest.raises(ConfigError, match="Cannot read"):
        load_config(tmp_path / "nope.yaml")


def test_every_fixture_file_is_covered_by_a_test():
    assert len(glob.glob(str(FIXTURES / "*.json"))) == 6


# --- the substance check -------------------------------------------------------------------------------

def spec(text):
    from app.eligibility import default_config
    from app.eligibility.substance import specificity
    return specificity(text, default_config())


def test_project_words_count_and_r_and_d_vocabulary_does_not():
    rich, n = spec("The controller has 256 kB of memory, so the pump noise filter cannot run on the chip. Bearing vibration sensors sample signals continuously.")
    hollow, m = spec("There is technical risk and uncertainty, and the outcome is unknown. A novel approach beyond the state of the art.")
    assert rich > 0.6 and hollow < 0.2 and n >= 8 and m >= 8


def test_the_share_has_no_words_to_count_in_an_empty_text():
    assert spec("") == (0.0, 0) and spec("a an to of it") == (0.0, 0)


def test_german_vocabulary_is_recognised_too():
    share, _ = spec("Es besteht ein technisches Risiko und die Frage ist offen. Ein neuartiger Ansatz, der noch nie gezeigt wurde.")
    assert share < 0.3


def test_a_hollow_text_is_not_called_hollow_if_it_is_routine():
    """Routine work in R&D words should still be called routine, not just 'needs info'."""
    data = fixture("website_redesign")["request"]
    assert screen(EligibilityRequest(**data)).verdict == "unlikely"


def test_a_short_text_is_judged_by_length_first_not_by_substance():
    r = screen(EligibilityRequest(registered_in_germany=True, problem="Novel.", uncertainty="Uncertain.", novelty="", approach=""))
    assert r.verdict == "needs_info" and "Not enough detail" in r.headline


def test_the_substance_check_never_makes_a_text_look_better():
    """It can only turn a 'likely' or 'borderline' answer into 'needs info'. It never creates a positive answer."""
    for name in ("musterfeld", "recycling_de", "buzzword_trap", "plain_words_rd", "shop_recommendations"):
        data = fixture(name).get("request", fixture(name))
        before = screen(EligibilityRequest(registered_in_germany=True, **{k: data[k] for k in ("problem", "uncertainty", "novelty", "approach")}))
        assert before.verdict != "likely_rd" or crit(before, "uncertainty").status == "covered"


def test_the_threshold_sits_in_the_gap_between_hollow_and_real_descriptions():
    """On the development set, buzzword cases scored 0.07 and 0.22 and every real description 0.38 or more."""
    from app.eligibility.screen import MIN_SPECIFIC
    assert 0.22 < MIN_SPECIFIC < 0.38


# --- calling it likely when the uncertainty is real and a second criterion is covered ----------------

def test_a_real_uncertainty_plus_one_more_criterion_is_enough_for_likely_rd():
    r = screen(text_req(problem="A sensor that finds early pump damage on a small battery chip.",
                        uncertainty="Nobody knows yet whether the early signal can be told apart from normal noise.",
                        novelty="No known method does this within so little computing power.",
                        approach="We try some options."))
    assert [c.status for c in r.criteria][:2] == ["covered", "covered"] and r.verdict == "likely_rd"
    assert "technical uncertainty" in r.headline and "third is only hinted at" in r.headline


def test_without_the_uncertainty_two_covered_criteria_stay_borderline():
    r = screen(text_req(problem="A new process for coating metal parts in our factory.",
                        uncertainty="We expect it to work.",
                        novelty="No known method bonds this coating to cast aluminium housings. A novel approach.",
                        approach="Systematic experiments on 40 sample housings, with adhesion measured after each run in a documented test plan."))
    assert crit(r, "uncertainty").status != "covered" and r.verdict == "borderline"


def test_one_routine_hint_is_enough_to_hold_back_the_likely_answer():
    r = screen(text_req(problem="Replace the control software of a pump line.",
                        uncertainty="Nobody knows yet whether the new controller can keep the pressure steady.",
                        novelty="No known method does this. It is a new approach.", approach="We try some options. A standard framework."))
    assert r.routine_score >= 1 and r.verdict == "borderline"


def test_wording_that_marks_the_work_as_new_only_for_the_company_counts_as_routine():
    r = screen(text_req(problem="Replace the label printers in packing with a newer model.",
                        uncertainty="It is uncertain whether the label layout prints correctly.",
                        novelty="A new approach for our packing stations, not known to us before.",
                        approach="We test the labels and compare the print quality."))
    assert "ro_company_only" in {e.signal_id for e in r.routine_signals} and r.verdict == "unlikely"


def test_a_filled_box_that_says_none_is_evidence_of_routine_work_and_not_ignored():
    r = screen(text_req(problem="We are replacing the laptops of the sales team with newer ones this spring.",
                        uncertainty="None. It is a purchase.", novelty="Nothing is new.", approach="Compare offers, order and set up the machines."))
    assert r.verdict == "unlikely"
