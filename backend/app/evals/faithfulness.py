"""Does the template draft stay faithful to the client and to the cost engine? Checked on every case."""
from ..ai.guards import new_numbers
from ..drafting.template import build_draft
from ..eligibility import screen
from ..engine import calculate
from .cases import Case, case_intake


def check_case(case: Case) -> list[str]:
    intake = case_intake(case)
    calc = calculate(intake.to_calc_request(), 2026)
    draft = build_draft(intake, calc, screen(intake.to_eligibility_request()))
    problems = []

    allowed = [intake.company_name, intake.company_description, intake.problem, intake.uncertainty, intake.novelty, intake.approach,
               f"{intake.employees} {intake.annual_revenue:,.0f} {intake.annual_revenue} 2026"]
    text = "\n".join(s.text + "\n" + "\n".join(s.bullets) for s in draft.sections)
    invented = new_numbers(text, *allowed)
    if invented:
        problems.append(f"numbers in the draft that the client never gave: {invented}")

    if draft.costs.total_credit != calc.total_credit or draft.costs.total_eligible != calc.total_eligible:
        problems.append("the draft's totals differ from the cost engine")
    for line, row in zip(draft.costs.lines, calc.years):
        if (line.eligible, line.credit) != (row.eligible, row.credit):
            problems.append(f"year {row.year}: the draft's figures differ from the cost engine")

    uncertainty = next(s for s in draft.sections if s.id == "uncertainty").text
    expected_q = f"Open technical question: {intake.uncertainty.rstrip()}" if intake.uncertainty else "[Consultant to confirm"
    if expected_q.rstrip(".") not in uncertainty and not uncertainty.startswith("Open technical question: [Consultant to confirm"):
        problems.append("the uncertainty section does not contain the client's own words")
    for field, sid in (("uncertainty", "uncertainty"), ("novelty", "uncertainty"), ("approach", "activities")):
        if not getattr(intake, field):
            section = next(s for s in draft.sections if s.id == sid)
            if "[Consultant to confirm" not in section.text + "".join(section.bullets):
                problems.append(f"the empty field '{field}' did not become a placeholder")
    return problems


def run(cases: list[Case]) -> dict:
    failures = []
    for c in cases:
        for p in check_case(c):
            failures.append({"case": c.id, "problem": p})
    return {"checked": len(cases), "passed": len(cases) - len({f["case"] for f in failures}), "failures": failures,
            "checks": ["no numbers the client did not give", "totals and every year match the cost engine",
                       "the client's own words are kept", "empty fields become placeholders"]}
