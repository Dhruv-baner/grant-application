import json
from decimal import Decimal as D
from pathlib import Path

import pytest

from app.engine import CalcRequest, EngineInputError, calculate

NOW = 2026
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def req(employees=85, revenue="14000000", years=None, **extra):
    years = years or [{"year": 2026, "personnel": "280000", "contractors": "50000", "depreciation": "20000"}]
    return CalcRequest.model_validate(
        {"company": {"employees": employees, "annual_revenue": revenue}, "years": years, **extra})


def codes(result):
    return {f.code for f in result.flags}


# --- the golden test: the sample enquiry from the brief ---------------------------------------

def test_sample_enquiry_matches_hand_calculation():
    sample = CalcRequest.model_validate(json.loads((FIXTURES / "sample_musterfeld.json").read_text()))
    r = calculate(sample, NOW)
    assert r.is_sme is True
    assert r.rate == D("0.35")
    row = r.years[0]
    assert row.contractors_eligible == D("35000.00")      # 70% of 50,000
    assert row.eligible == D("335000.00")                  # 280,000 + 35,000 + 20,000
    assert r.total_credit == D("117250.00")                # 35% of 335,000


def test_time_share_is_not_applied_again_to_personnel():
    r = calculate(req(), NOW)
    assert r.years[0].personnel == D("280000.00")          # figure is used as given


# --- SME boundaries -----------------------------------------------------------------------------

@pytest.mark.parametrize("employees,revenue,sme", [
    (249, "10000000", True),
    (250, "10000000", False),        # fewer than 250 is required
    (85, "50000000", True),          # at most 50m
    (85, "50000000.01", False),
    (300, "60000000", False),
])
def test_sme_boundaries(employees, revenue, sme):
    r = calculate(req(employees=employees, revenue=revenue), NOW)
    assert r.is_sme is sme
    assert r.rate == (D("0.35") if sme else D("0.25"))


def test_non_sme_reason_names_what_failed():
    r = calculate(req(employees=300, revenue="60000000"), NOW)
    assert "300 employees" in r.sme_reason and "60,000,000" in r.sme_reason


# --- cap ----------------------------------------------------------------------------------------

def test_cap_limits_eligible_costs():
    r = calculate(req(years=[{"year": 2026, "personnel": "13000000"}]), NOW)
    assert r.years[0].eligible == D("12000000.00")
    assert r.years[0].cap_applied is True
    assert r.total_credit == D("4200000.00")               # 35% of 12m
    assert "CAP_APPLIED" in codes(r)


def test_cap_uses_costs_after_the_70_percent_reduction():
    # 11m + 70% of 2m = 12.4m, over the cap. At 100% it would be 13m. Both cap to 12m,
    # but 11m + 70% of 1m = 11.7m must NOT be capped.
    under = calculate(req(years=[{"year": 2026, "personnel": "11000000", "contractors": "1000000"}]), NOW)
    assert under.years[0].eligible == D("11700000.00") and under.years[0].cap_applied is False
    over = calculate(req(years=[{"year": 2026, "personnel": "11000000", "contractors": "2000000"}]), NOW)
    assert over.years[0].eligible == D("12000000.00") and over.years[0].cap_applied is True


def test_exactly_at_cap_is_not_flagged():
    r = calculate(req(years=[{"year": 2026, "personnel": "12000000"}]), NOW)
    assert r.years[0].cap_applied is False and "CAP_APPLIED" not in codes(r)


def test_standard_rate_on_capped_amount():
    r = calculate(req(employees=300, revenue="60000000", years=[{"year": 2026, "personnel": "15000000"}]), NOW)
    assert r.total_credit == D("3000000.00")               # 25% of 12m


# --- rounding and zeros -------------------------------------------------------------------------

def test_zero_contractors_and_depreciation():
    r = calculate(req(years=[{"year": 2026, "personnel": "100000"}]), NOW)
    assert r.years[0].eligible == D("100000.00")
    assert "CONTRACTOR_RD" not in codes(r) and "DEPRECIATION_EXCLUSIVE" not in codes(r)


def test_rounds_half_up_to_cents():
    # 70% of 0.15 = 0.105 -> 0.11 with half-up (banker's rounding would give 0.10)
    r = calculate(req(years=[{"year": 2026, "personnel": "0", "contractors": "0.15"}]), NOW)
    assert r.years[0].contractors_eligible == D("0.11")


def test_awkward_cents():
    r = calculate(req(years=[{"year": 2026, "personnel": "1000.10", "contractors": "33333.33"}]), NOW)
    assert r.years[0].contractors_eligible == D("23333.33")
    assert r.years[0].eligible == D("24333.43")


def test_rows_add_up_exactly():
    r = calculate(req(years=[
        {"year": 2025, "personnel": "123456.78", "contractors": "11111.11", "depreciation": "999.99"},
        {"year": 2026, "personnel": "98765.43", "contractors": "22222.22"},
    ]), NOW)
    for row in r.years:
        assert row.eligible == row.personnel + row.contractors_eligible + row.depreciation
    assert r.total_eligible == sum(x.eligible for x in r.years)
    assert r.total_credit == sum(x.credit for x in r.years)


# --- multi-year ---------------------------------------------------------------------------------

def test_cap_is_per_year_not_per_claim():
    r = calculate(req(years=[
        {"year": 2025, "personnel": "13000000"},
        {"year": 2026, "personnel": "1000000"},
    ]), NOW)
    assert [x.cap_applied for x in r.years] == [True, False]
    assert r.total_eligible == D("13000000.00")            # 12m + 1m, not capped at 12m overall


def test_years_are_returned_in_order():
    r = calculate(req(years=[{"year": 2026, "personnel": "1"}, {"year": 2024, "personnel": "1"}]), NOW)
    assert [x.year for x in r.years] == [2024, 2026]


# --- claim window: current year plus 4 earlier ---------------------------------------------------

def test_window_accepts_2022_to_2026():
    for y in (2022, 2026):
        calculate(req(years=[{"year": y, "personnel": "1000"}]), NOW)


@pytest.mark.parametrize("year", [2021, 2027])
def test_window_rejects_outside_years(year):
    with pytest.raises(EngineInputError):
        calculate(req(years=[{"year": year, "personnel": "1000"}]), NOW)


def test_duplicate_years_rejected():
    with pytest.raises(EngineInputError, match="once"):
        calculate(req(years=[{"year": 2026, "personnel": "1"}, {"year": 2026, "personnel": "2"}]), NOW)


def test_window_moves_with_the_current_year():
    calculate(req(years=[{"year": 2027, "personnel": "1000"}]), 2027)
    with pytest.raises(EngineInputError):
        calculate(req(years=[{"year": 2022, "personnel": "1000"}]), 2027)


# --- flags --------------------------------------------------------------------------------------

def test_sample_flags_are_the_expected_set():
    sample = CalcRequest.model_validate(json.loads((FIXTURES / "sample_musterfeld.json").read_text()))
    assert codes(calculate(sample, NOW)) == {
        "SME_FULL_TEST", "PERSONNEL_TIME_SHARE", "CONTRACTOR_RD", "DEPRECIATION_EXCLUSIVE"}


def test_retro_flag_only_for_earlier_years():
    assert "RETRO_YEARS" not in codes(calculate(req(), NOW))
    r = calculate(req(years=[{"year": 2024, "personnel": "1000"}, {"year": 2026, "personnel": "1000"}]), NOW)
    flag = next(f for f in r.flags if f.code == "RETRO_YEARS")
    assert "claimed (2024)" in flag.message      # lists 2024 only, not the current year


def test_sme_near_threshold_flag():
    assert "SME_NEAR_THRESHOLD" in codes(calculate(req(employees=240), NOW))
    assert "SME_NEAR_THRESHOLD" in codes(calculate(req(revenue="52000000"), NOW))
    assert "SME_NEAR_THRESHOLD" not in codes(calculate(req(employees=85, revenue="14000000"), NOW))


def test_year_before_project_start_flag():
    r = calculate(req(years=[{"year": 2024, "personnel": "1000"}], project_start_year=2025), NOW)
    assert "YEAR_BEFORE_START" in codes(r)


def test_overhead_uplift_flag_for_2026_starts_only():
    assert "OVERHEAD_UPLIFT" in codes(calculate(req(project_start_year=2026), NOW))
    assert "OVERHEAD_UPLIFT" not in codes(calculate(req(project_start_year=2025), NOW))


def test_fte_cost_flag_catches_implausible_personnel_cost():
    odd = calculate(req(years=[{"year": 2026, "personnel": "5000"}], team_headcount=4, time_share_percent="60"), NOW)
    assert "FTE_COST_ODD" in codes(odd)
    fine = calculate(req(team_headcount=4, time_share_percent="60"), NOW)    # 280k / 2.4 FTE
    assert "FTE_COST_ODD" not in codes(fine)


def test_future_project_start_rejected():
    with pytest.raises(EngineInputError, match="future"):
        calculate(req(project_start_year=2027), NOW)


def test_engine_is_deterministic():
    assert calculate(req(), NOW) == calculate(req(), NOW)
