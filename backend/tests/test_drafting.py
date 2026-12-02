import json
from decimal import Decimal as D
from pathlib import Path

import pytest

from app.drafting.models import DraftEdit
from app.drafting.template import EditError, apply_edit, build_draft
from app.eligibility import screen
from app.engine import calculate
from app.intake import Intake

INTAKES = Path(__file__).resolve().parents[1] / "fixtures" / "intakes"


def intake(name="musterfeld", **changes) -> Intake:
    data = json.loads((INTAKES / f"{name}.json").read_text(encoding="utf-8"))["intake"]
    return Intake.model_validate({**data, **changes})


def draft_for(i: Intake):
    return build_draft(i, calculate(i.to_calc_request(), 2026), screen(i.to_eligibility_request()))


def minimal(**extra) -> Intake:
    return Intake.model_validate({"company_name": "Test GmbH", "employees": 10, "annual_revenue": "1000000",
                                  "years": [{"year": 2026, "personnel": "50000"}], **extra})


def section(draft, sid):
    return next(s for s in draft.sections if s.id == sid)


# --- the sample draft ------------------------------------------------------------------------

def test_sample_draft_has_the_engines_numbers():
    d = draft_for(intake())
    assert d.costs.total_eligible == D("335000.00") and d.costs.total_credit == D("117250.00")
    assert "EUR 335,000.00" in d.costs.text and "EUR 117,250.00" in d.costs.text
    assert "35%" in d.costs.text and "35.00%" not in d.costs.text
    assert d.costs.lines[0].contractors_eligible == D("35000.00")


def test_template_only_rearranges_the_clients_words():
    i = intake()
    d = draft_for(i)
    assert section(d, "uncertainty").text == (
        f"Open technical question: {i.uncertainty}\n\nWhat is new: {i.novelty}")
    assert i.problem in section(d, "summary").text


def test_sample_ratings_and_title():
    d = draft_for(intake())
    assert d.title == "Battery-powered early-warning sensor for pump bearing damage" and not d.title_is_placeholder
    assert [s.rating.level for s in d.sections] == ["strong", "strong", "strong"]
    assert d.costs.rating.level == "strong" and d.worst_rating() == "strong"
    assert "not whether the case is convincing" in section(d, "uncertainty").rating.reason


def test_time_share_is_shown_without_decimals():
    d = draft_for(intake())
    assert "about 60% of their time" in section(d, "summary").text
    assert any("60% time share" in n.text for n in d.notes)


def test_activities_come_from_the_approach_sentences_plus_contractor_placeholder():
    d = draft_for(intake())
    bullets = section(d, "activities").bullets
    assert bullets[0] == "Three signal-processing methods are being tested on a test rig."
    assert bullets[1] == "A university lab runs part of the signal-processing research."
    assert "[Consultant to confirm: contractor name" in bullets[-1]
    assert len(section(d, "activities").placeholders) == 1


def test_no_contractor_bullet_when_no_contractors():
    d = draft_for(intake("shop_recommendations"))
    assert not any("contractor" in b for b in section(d, "activities").bullets)


def test_multi_year_draft_lists_every_year():
    d = draft_for(intake("recycling_de"))
    assert [l.year for l in d.costs.lines] == [2025, 2026]
    assert "2025, 2026" in d.costs.text


# --- missing and routine input -----------------------------------------------------------------

def test_missing_fields_become_visible_placeholders_and_weak_ratings():
    d = draft_for(minimal())
    assert d.title_is_placeholder and "[Consultant to confirm: project title]" in d.title
    for sid in ("summary", "uncertainty", "activities"):
        assert section(d, sid).placeholders, sid
    assert section(d, "summary").rating.level == "weak"
    assert section(d, "uncertainty").rating.level == "weak"
    assert section(d, "activities").rating.level == "weak"
    assert any("placeholder(s)" in n.text for n in d.notes)


def test_routine_project_gets_a_warning_and_weak_uncertainty():
    d = draft_for(intake("website_redesign"))
    assert d.notes[0].severity == "warning" and "redesign" in d.notes[0].text
    assert section(d, "uncertainty").rating.level == "weak"
    assert d.worst_rating() == "weak"


def test_short_problem_needs_review():
    d = draft_for(intake(problem="Build a better sensor.", company_description="Makes sensors."))
    assert section(d, "summary").rating.level == "needs_review"


def test_notes_are_sorted_warnings_first():
    order = {"warning": 0, "check": 1, "info": 2}
    levels = [order[n.severity] for n in draft_for(intake("website_redesign")).notes]
    assert levels == sorted(levels)


def test_cost_anomaly_lowers_the_cost_rating():
    d = draft_for(intake(years=[{"year": 2026, "personnel": "13000000"}]))
    assert d.costs.rating.level == "needs_review" and "CAP_APPLIED" in d.costs.rating.reason


def test_language_note_is_always_present():
    assert any("filed in German" in n.text for n in draft_for(intake()).notes)


# --- consultant edits --------------------------------------------------------------------------

def test_edit_changes_text_and_marks_the_section():
    original = draft_for(minimal())
    edited = apply_edit(original, DraftEdit(sections={"summary": {"text": "Reviewed summary."}}, title="New title"))
    assert edited.source == "consultant" and edited.title == "New title" and not edited.title_is_placeholder
    s = section(edited, "summary")
    assert s.text == "Reviewed summary." and s.edited and s.placeholders == []
    assert not section(edited, "uncertainty").edited


def test_edit_never_mutates_the_original():
    original = draft_for(minimal())
    before = original.model_dump()
    apply_edit(original, DraftEdit(title="Changed"))
    assert original.model_dump() == before


def test_edit_updates_the_placeholder_note():
    original = draft_for(minimal())
    cleared = apply_edit(original, DraftEdit(
        title="Title", sections={"summary": {"text": "ok"}, "uncertainty": {"text": "ok"}, "activities": {"text": "ok", "bullets": ["Done."]}}))
    assert not any("placeholder(s)" in n.text for n in cleared.notes)


def test_edit_cannot_touch_the_numbers():
    d = draft_for(intake())
    with pytest.raises(EditError, match="cost engine"):
        apply_edit(d, DraftEdit(sections={"costs": {"text": "EUR 1"}}))
    with pytest.raises(EditError, match="notes"):
        apply_edit(d, DraftEdit(sections={"notes": {"text": "x"}}))


def test_edit_can_replace_bullets_and_drops_blank_ones():
    edited = apply_edit(draft_for(intake()), DraftEdit(sections={"activities": {"bullets": ["One.", "  ", "Two."]}}))
    assert section(edited, "activities").bullets == ["One.", "Two."]


# --- the intake model ---------------------------------------------------------------------------

@pytest.mark.parametrize("changes", [
    {"company_name": "   "}, {"employees": 0}, {"annual_revenue": "-1"}, {"years": []},
    {"time_share_percent": 150}, {"problem": "x" * 5001}, {"surprise": 1},
])
def test_bad_intake_is_rejected(changes):
    with pytest.raises(ValueError):
        minimal(**changes)


def test_intake_cleans_whitespace_and_null_bytes():
    i = minimal(company_name="  Acme GmbH\x00 ", problem="  hello  ", project_title="   ")
    assert i.company_name == "Acme GmbH" and i.problem == "hello" and i.project_title is None
