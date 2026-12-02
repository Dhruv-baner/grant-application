"""A stand-in for the AI. Replies are canned, so the guardrails can be tested without a key or a network."""
import json
import re
from pathlib import Path
from typing import Callable

INTAKES = Path(__file__).resolve().parents[1] / "fixtures" / "intakes"


class FakeLLM:
    """replies: task -> list of replies. A reply is a string, an Exception to raise, or a function of the prompt.
    The last reply repeats when the list runs out. Every call is recorded."""

    def __init__(self, **replies):
        self.replies = {k: (v if isinstance(v, list) else [v]) for k, v in replies.items()}
        self.calls: list[dict] = []
        self.used: dict[str, int] = {}

    def generate(self, *, task, model, system, user, max_tokens):
        self.calls.append({"task": task, "model": model, "system": system, "user": user, "max_tokens": max_tokens})
        queue = self.replies.get(task)
        if not queue:
            raise AssertionError(f"unexpected AI call for task '{task}'")
        n = self.used.get(task, 0)
        self.used[task] = n + 1
        reply = queue[min(n, len(queue) - 1)]
        if isinstance(reply, Exception):
            raise reply
        return reply(user, system) if callable(reply) else reply

    def calls_for(self, task):
        return [c for c in self.calls if c["task"] == task]


def intake(name="musterfeld"):
    return json.loads((INTAKES / f"{name}.json").read_text(encoding="utf-8"))["intake"]


def j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


# --- judge replies ----------------------------------------------------------------------------

def judge_ok(verdict="likely_rd", **changes):
    data = {
        "criteria": [
            {"id": "new_knowledge", "status": "covered", "reason": "Not known to be possible.",
             "quotes": [{"field": "novelty", "text": "This is not known to be possible today."}]},
            {"id": "uncertainty", "status": "covered", "reason": "Open question about the signal.",
             "quotes": [{"field": "uncertainty", "text": "Nobody knows yet whether the early signal of damage can be told apart from normal pump noise"}]},
            {"id": "systematic", "status": "covered", "reason": "Three methods on a test rig.",
             "quotes": [{"field": "approach", "text": "Three signal-processing methods are being tested on a test rig."}]},
        ],
        "routine_signals": [], "verdict": verdict,
        "headline": "Clear R&D: an open technical question tested on a rig.",
        "questions": ["What detection accuracy would count as success?", "Which existing sensors were ruled out, and why?"],
    }
    data.update(changes)
    return j(data)


def judge_routine():
    return j({
        "criteria": [
            {"id": "new_knowledge", "status": "missing", "reason": "Nothing new technically.", "quotes": []},
            {"id": "uncertainty", "status": "missing", "reason": "The client says there is no technical risk.", "quotes": []},
            {"id": "systematic", "status": "missing", "reason": "No experiments, an agency does the work.", "quotes": []},
        ],
        "routine_signals": [{"field": "problem", "text": "We want a redesign with a better mobile layout and a new logo."},
                            {"field": "approach", "text": "migrate our existing content"}],
        "verdict": "unlikely", "headline": "A website redesign is routine work.", "questions": ["Is any part of this technically uncertain?"]})


# --- critic replies ---------------------------------------------------------------------------

def critic_ok(**changes):
    data = {"overall": "Strong on the open question, thin on how success is measured.",
            "points": [
                {"section": "uncertainty", "severity": "major", "quote": "Nobody knows yet whether the early signal of damage",
                 "comment": "Say what detection rate or lead time would count as success."},
                {"section": "activities", "severity": "minor", "quote": "A university lab runs part of the signal-processing research.",
                 "comment": "Name the lab and what it does."}]}
    data.update(changes)
    return j(data)


# --- writer replies ---------------------------------------------------------------------------

def writer_ok(**changes):
    data = {
        "summary": ("Musterfeld Sensorik GmbH (85 employees, annual revenue about EUR 14,000,000). About the company: Makes vibration "
                    "sensors for industrial pumps. Based in Augsburg.\n\nProject goal: Warn of bearing damage in an industrial pump "
                    "weeks before it fails, using a vibration sensor that runs on a small battery-powered chip.\n\n"
                    "The project started in 2025. 4 people work on it, about 60% of their time."),
        "uncertainty": ("Open technical question: It is not yet known whether the early signal of bearing damage can be told apart from "
                        "normal pump noise with so little computing power on the chip.\n\n"
                        "What is new: An early-warning sensor for pump bearings that works within the limited computing power of a "
                        "small battery-powered chip. This is not known to be possible today."),
        "activities": {"intro": "Work planned or under way, in the client's words.",
                       "bullets": ["Three signal-processing methods are being tested on a test rig.",
                                   "A university lab carries out part of the signal-processing research.",
                                   "Part of the work is carried out by an external contractor. [Consultant to confirm: contractor name, what they do, and that their work is itself R&D]"]},
    }
    data.update(changes)
    return j(data)


# --- translator -------------------------------------------------------------------------------

GERMAN = {
    "title": "Batteriebetriebener Frühwarnsensor für Lagerschäden an Pumpen",
    "summary.p0": "⟦CO⟧ (85 Beschäftigte, Jahresumsatz etwa EUR 14,000,000). Über das Unternehmen: Stellt Vibrationssensoren für Industriepumpen her. Sitz in Augsburg.",
    "summary.p1": "Eine Lagerschädigung in einer Industriepumpe Wochen vor dem Ausfall melden, mithilfe eines Vibrationssensors, der auf einem kleinen batteriebetriebenen Chip läuft.",
    "summary.p2": "Das Projekt begann im Jahr 2025. 4 Personen arbeiten daran, etwa 60% ihrer Zeit.",
    "uncertainty.p0": "Niemand weiß bisher, ob sich das frühe Signal eines Schadens bei so geringer Rechenleistung auf dem Chip vom normalen Pumpengeräusch unterscheiden lässt.",
    "uncertainty.p1": "Ein Frühwarnsensor für Pumpenlager, der mit der begrenzten Rechenleistung eines kleinen batteriebetriebenen Chips auskommt. Dass dies möglich ist, ist heute nicht bekannt.",
    "activities.b0": "Drei Signalverarbeitungsverfahren werden auf einem Prüfstand getestet.",
    "activities.b1": "Ein Universitätslabor führt einen Teil der Forschung zur Signalverarbeitung durch.",
    "activities.b2": "Ein Teil der Arbeit wird von einem externen Auftragnehmer ausgeführt. ⟦PH_a⟧",
}
ENGLISH_BACK = {
    "title": "Battery-powered early warning sensor for bearing damage in pumps",
    "summary.p0": "⟦CO⟧ (85 employees, annual revenue about EUR 14,000,000). About the company: Makes vibration sensors for industrial pumps. Based in Augsburg.",
    "summary.p1": "Report a bearing fault in an industrial pump weeks before the failure, using a vibration sensor that runs on a small battery-powered chip.",
    "summary.p2": "The project began in the year 2025. 4 people work on it, about 60% of their time.",
    "uncertainty.p0": "Nobody knows so far whether the early signal of damage can be told apart from the normal pump noise with so little computing power on the chip.",
    "uncertainty.p1": "An early warning sensor for pump bearings that manages with the limited computing power of a small battery-powered chip. That this is possible is not known today.",
    "activities.b0": "Three signal processing methods are being tested on a test rig.",
    "activities.b1": "A university laboratory carries out part of the research on signal processing.",
    "activities.b2": "Part of the work is carried out by an external contractor. ⟦PH_a⟧",
}
ITEM = re.compile(r'<item id="([^"]+)">\s*<client_text field="text">\n(.*?)\n</client_text>\s*</item>', re.S)


def items_in(prompt: str) -> dict[str, str]:
    return {i: t for i, t in ITEM.findall(prompt)}


def translator(table=None, back_table=None, mutate: Callable[[dict], dict] | None = None):
    """A fake that translates the Musterfeld sample using hand-written German, or the back-translation table."""
    table, back_table = table or GERMAN, back_table or ENGLISH_BACK

    def reply(user, system):
        got = items_in(user)
        back = system.startswith("You translate German")
        source = back_table if back else table
        out = {k: source[k] for k in got}
        if mutate:
            out = mutate(out)
        key = "en" if back else "de"
        return j({"items": [{"id": k, key: v} for k, v in out.items()]})
    return reply


# --- the document reader ------------------------------------------------------------------------------

EMAIL = """From: Anna Muster <anna@musterfeld.example>
Subject: Funding for our sensor project

Hello, we are Musterfeld Sensorik GmbH in Augsburg. We make vibration sensors for industrial pumps. We have 85 employees and revenue of about EUR 14 million.
We want a sensor that warns of bearing damage in a pump weeks before it fails.
Nobody knows yet whether the early signal can be told apart from normal pump noise with so little computing power on the chip.
Four engineers work on it, about 60% of their time. The project started in 2025.
For 2026 we expect personnel costs of EUR 280,000, EUR 50,000 for a university lab, and EUR 20,000 depreciation on the test rig.
"""


def extract_ok(extra=None, drop=()):
    items = [
        ("company_name", "Musterfeld Sensorik GmbH", "we are Musterfeld Sensorik GmbH in Augsburg"),
        ("employees", 85, "We have 85 employees"),
        ("annual_revenue", 14000000, "revenue of about EUR 14 million"),
        ("registered_in_germany", "yes", "Musterfeld Sensorik GmbH in Augsburg"),
        ("problem", "We want a sensor that warns of bearing damage in a pump weeks before it fails.",
         "We want a sensor that warns of bearing damage in a pump weeks before it fails."),
        ("uncertainty", "Nobody knows yet whether the early signal can be told apart from normal pump noise with so little computing power on the chip.",
         "Nobody knows yet whether the early signal can be told apart from normal pump noise"),
        ("project_start_year", 2025, "The project started in 2025"),
        ("time_share_percent", 60, "about 60% of their time"),
        ("year.2026.personnel", 280000, "personnel costs of EUR 280,000"),
        ("year.2026.contractors", 50000, "EUR 50,000 for a university lab"),
        ("year.2026.depreciation", 20000, "EUR 20,000 depreciation on the test rig"),
    ]
    items = [i for i in items if i[0] not in drop] + list(extra or [])
    return j({"suggestions": [{"field": f, "value": v, "quote": q} for f, v, q in items]})
