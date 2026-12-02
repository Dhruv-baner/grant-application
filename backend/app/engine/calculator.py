"""The cost engine: pure functions, no AI, no database, no clock.

Rounding: each money line is rounded to cents (half up). Eligible costs are the sum of the
rounded lines, the credit is rate x eligible rounded to cents, and totals are sums of the yearly
rows, so every number on screen adds up.
"""
from decimal import ROUND_HALF_UP, Decimal

from .models import CalcRequest, CalcResult, CompanyInput, Flag, YearResult
from .rules import RULES, Rules

CENT = Decimal("0.01")


class EngineInputError(ValueError):
    """Input that cannot be calculated at all. The message is safe to show to the user."""


def q(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def eur(value: Decimal) -> str:
    return f"EUR {value:,.2f}"


def classify_sme(company: CompanyInput, rules: Rules = RULES) -> tuple[bool, str]:
    few_staff = company.employees < rules.sme_employees_below
    low_revenue = company.annual_revenue <= rules.sme_revenue_max
    if few_staff and low_revenue:
        return True, (
            f"SME: {company.employees} employees (fewer than {rules.sme_employees_below}) and "
            f"revenue {eur(company.annual_revenue)} (at most {eur(rules.sme_revenue_max)})."
        )
    reasons = []
    if not few_staff:
        reasons.append(f"{company.employees} employees (SME needs fewer than {rules.sme_employees_below})")
    if not low_revenue:
        reasons.append(f"revenue {eur(company.annual_revenue)} (SME needs at most {eur(rules.sme_revenue_max)})")
    return False, "Not an SME: " + " and ".join(reasons) + "."


def _validate_years(req: CalcRequest, current_year: int, rules: Rules) -> None:
    earliest = current_year - rules.max_retro_years
    years = [y.year for y in req.years]
    if len(set(years)) != len(years):
        raise EngineInputError("Each claim year can only appear once.")
    for y in years:
        if y > current_year:
            raise EngineInputError(f"Claim year {y} is in the future. The latest allowed year is {current_year}.")
        if y < earliest:
            raise EngineInputError(
                f"Claim year {y} is too far back. You can claim {earliest} to {current_year} "
                f"(the current year plus {rules.max_retro_years} earlier years)."
            )
    if req.project_start_year and req.project_start_year > current_year:
        raise EngineInputError(f"Project start year {req.project_start_year} is in the future.")


def _near(value: Decimal, threshold: Decimal, pct: Decimal) -> bool:
    return abs(value - threshold) <= threshold * pct


def _flags(req: CalcRequest, is_sme: bool, rows: list[YearResult], current_year: int, rules: Rules) -> list[Flag]:
    flags: list[Flag] = []
    c = req.company

    for r in rows:
        if r.cap_applied:
            flags.append(Flag(
                code="CAP_APPLIED", severity="check", year=r.year,
                message=f"{r.year}: eligible costs of {eur(r.eligible_before_cap)} were limited to the "
                        f"{eur(rules.annual_cap)} yearly cap."))

    if _near(Decimal(c.employees), Decimal(rules.sme_employees_below), rules.near_threshold_pct) or _near(
            c.annual_revenue, rules.sme_revenue_max, rules.near_threshold_pct):
        flags.append(Flag(
            code="SME_NEAR_THRESHOLD", severity="check",
            message="The company is within 10% of an SME limit. Confirm the exact employee count and "
                    "revenue, because crossing a limit changes the rate from 35% to 25%."))
    if is_sme:
        flags.append(Flag(
            code="SME_FULL_TEST", severity="info",
            message="SME status here uses headcount and revenue only. The full test also looks at the "
                    "balance sheet and at linked companies."))

    retro = sorted(r.year for r in rows if r.year < current_year)
    if retro:
        flags.append(Flag(
            code="RETRO_YEARS", severity="check",
            message=f"Earlier years claimed ({', '.join(map(str, retro))}). The real law used other "
                    f"figures in earlier years. This tool applies the {rules.version} rules to every year."))

    if req.project_start_year:
        early = sorted(r.year for r in rows if r.year < req.project_start_year)
        for y in early:
            flags.append(Flag(
                code="YEAR_BEFORE_START", severity="check", year=y,
                message=f"{y} is before the stated project start ({req.project_start_year}). Check the "
                        f"costs belong to this project."))
        if req.project_start_year >= rules.overhead_uplift_from_year:
            flags.append(Flag(
                code="OVERHEAD_UPLIFT", severity="check",
                message=f"Projects started in {rules.overhead_uplift_from_year} or later get an extra 20% "
                        f"for overheads. This tool does not include it, so the credit may be understated."))

    if req.time_share_percent is not None and req.time_share_percent < 100:
        flags.append(Flag(
            code="PERSONNEL_TIME_SHARE", severity="check",
            message=f"Personnel costs must already reflect the {req.time_share_percent}% time share. "
                    f"If the figure is full salaries, the eligible costs are overstated."))
        if req.team_headcount:
            fte = Decimal(req.team_headcount) * req.time_share_percent / 100
            for r in rows:
                if r.personnel == 0:
                    continue
                per_fte = r.personnel / fte
                if per_fte < rules.fte_cost_low or per_fte > rules.fte_cost_high:
                    flags.append(Flag(
                        code="FTE_COST_ODD", severity="check", year=r.year,
                        message=f"{r.year}: {eur(r.personnel)} over {fte:.2f} full-time equivalents is "
                                f"{eur(q(per_fte))} each, which is outside the usual range of "
                                f"{eur(rules.fte_cost_low)} to {eur(rules.fte_cost_high)}. "
                                f"Check the figure and the time share."))

    if any(r.contractors > 0 for r in rows):
        flags.append(Flag(
            code="CONTRACTOR_RD", severity="check",
            message="Only 70% of contractor costs count, and the contractor's work must itself be R&D. "
                    "Confirm what the contractor does."))
    if any(r.depreciation > 0 for r in rows):
        flags.append(Flag(
            code="DEPRECIATION_EXCLUSIVE", severity="check",
            message="Depreciation counts only for equipment used solely for this project. "
                    "Confirm the equipment is not shared with other work."))
    return flags


def calculate(req: CalcRequest, current_year: int, rules: Rules = RULES) -> CalcResult:
    _validate_years(req, current_year, rules)
    is_sme, reason = classify_sme(req.company, rules)
    rate = rules.rate_sme if is_sme else rules.rate_standard

    rows: list[YearResult] = []
    for y in sorted(req.years, key=lambda item: item.year):
        contractors_eligible = q(y.contractors * rules.contractor_share)
        before_cap = y.personnel + contractors_eligible + y.depreciation
        eligible = min(before_cap, rules.annual_cap)
        rows.append(YearResult(
            year=y.year,
            personnel=q(y.personnel),
            contractors=q(y.contractors),
            contractors_eligible=contractors_eligible,
            depreciation=q(y.depreciation),
            eligible_before_cap=q(before_cap),
            eligible=q(eligible),
            cap_applied=before_cap > rules.annual_cap,
            credit=q(q(eligible) * rate),
        ))

    return CalcResult(
        rules_version=rules.version,
        is_sme=is_sme,
        sme_reason=reason,
        rate=rate,
        years=rows,
        total_eligible=sum((r.eligible for r in rows), Decimal("0.00")),
        total_credit=sum((r.credit for r in rows), Decimal("0.00")),
        flags=_flags(req, is_sme, rows, current_year, rules),
    )
