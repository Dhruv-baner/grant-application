"""The fixed German parts of a German draft: headings, labels and the cost section.
These are written here, in code, and never by the AI, so they cannot drift. They are my best German
and should be checked by a native speaker (see the README)."""
from decimal import Decimal

from ..engine.models import CalcResult
from ..engine.rules import RULES
from ..intake import Intake

HEADINGS_DE = {
    "summary": "Projektzusammenfassung",
    "uncertainty": "Technische Unsicherheit",
    "activities": "Qualifizierende F&E-Tätigkeiten",
    "costs": "Geschätzte förderfähige Kosten und voraussichtliche Forschungszulage",
}
LABELS_DE = {
    "Open technical question": "Offene technische Frage",
    "What is new": "Neuheit",
    "Project goal": "Projektziel",
    "About the company": "Über das Unternehmen",
}
ACTIVITIES_INTRO_EN = "Work planned or under way, in the client's words."
ACTIVITIES_INTRO_DE = "Geplante oder laufende Arbeiten, in den Worten des Kunden."
# Drafts saved before the template stopped claiming a link to the open question still carry the longer sentence.
ACTIVITIES_INTROS_EN = (ACTIVITIES_INTRO_EN, ACTIVITIES_INTRO_EN + " Each activity relates to the open technical question above.")
SUBTITLE_DE = "Antrag auf Bescheinigung nach dem Forschungszulagengesetz (BSFZ)"
MARK_DE = "ENTWURF, maschinell übersetzt. Vor dem Versand von einer deutschsprachigen Person prüfen."


def de_num(x: Decimal | int | float, decimals: int = 2) -> str:
    """335000 -> '335.000,00' (German separators)."""
    return f"{Decimal(x):,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def costs_text_de(calc: CalcResult, intake: Intake) -> str:
    years = ", ".join(str(y.year) for y in calc.years)
    rate = f"{(calc.rate * 100).normalize():f}"
    first = (f"Indikative Angaben für das/die Antragsjahr(e) {years}. Personalkosten werden wie angegeben übernommen, "
             f"Aufträge an Dritte werden zu {int(RULES.contractor_share * 100)} % berücksichtigt, und die Obergrenze beträgt "
             f"{de_num(RULES.annual_cap, 0)} EUR förderfähige Kosten pro Jahr.")
    cap_staff, cap_rev = RULES.sme_employees_below, de_num(RULES.sme_revenue_max, 0)
    if calc.is_sme:
        sme = (f"KMU: {intake.employees} Beschäftigte (weniger als {cap_staff}) und Umsatz {de_num(intake.annual_revenue)} EUR "
               f"(höchstens {cap_rev} EUR). Fördersatz: {rate} %.")
    else:
        why = []
        if intake.employees >= cap_staff:
            why.append(f"{intake.employees} Beschäftigte (KMU: weniger als {cap_staff})")
        if intake.annual_revenue > RULES.sme_revenue_max:
            why.append(f"Umsatz {de_num(intake.annual_revenue)} EUR (KMU: höchstens {cap_rev} EUR)")
        sme = f"Kein KMU: {' und '.join(why)}. Fördersatz: {rate} %."
    total = (f"Förderfähige Kosten gesamt: {de_num(calc.total_eligible)} EUR. "
             f"Voraussichtliche Forschungszulage: {de_num(calc.total_credit)} EUR.")
    return "\n\n".join([first, sme, total])
