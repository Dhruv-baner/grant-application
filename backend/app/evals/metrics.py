"""Plain counting. No model in here, so the numbers can be checked by hand."""
from collections import Counter, defaultdict
from typing import Optional

VERDICTS = ("likely_rd", "borderline", "unlikely", "needs_info", "not_eligible")
# Most cautious first. Used by the 'more cautious of the two' policy.
CAUTION = ["not_eligible", "unlikely", "needs_info", "borderline", "likely_rd"]


def is_false_green(truth: str, pred: Optional[str]) -> bool:
    """Routine work called likely R&D. The costly mistake: a consultant wastes time and the client is misled."""
    return truth == "unlikely" and pred == "likely_rd"


def is_false_red(truth: str, pred: Optional[str]) -> bool:
    """Real R&D called unlikely. The other costly mistake: a good project is dropped."""
    return truth == "likely_rd" and pred in ("unlikely", "not_eligible")


def summarise(rows: list[dict], key) -> dict:
    """rows: dicts with truth and category. key: function giving the prediction for a row (None = no answer)."""
    correct = fg = fr = answered = 0
    confusion: dict[str, Counter] = defaultdict(Counter)
    by_cat: dict[str, dict] = defaultdict(lambda: {"n": 0, "correct": 0})
    for r in rows:
        pred = key(r)
        answered += pred is not None
        ok = pred == r["truth"]
        correct += ok
        fg += is_false_green(r["truth"], pred)
        fr += is_false_red(r["truth"], pred)
        confusion[r["truth"]][pred or "no_answer"] += 1
        by_cat[r["category"]]["n"] += 1
        by_cat[r["category"]]["correct"] += ok
    n = len(rows)
    return {
        "n": n, "correct": correct, "accuracy": round(correct / n, 4) if n else 0.0, "answered": answered,
        "false_green": fg, "false_red": fr,
        "confusion": {t: dict(c) for t, c in confusion.items()}, "by_category": dict(by_cat),
    }


def more_cautious(a: Optional[str], b: Optional[str]) -> Optional[str]:
    if a is None or b is None:
        return a or b
    return min(a, b, key=CAUTION.index)


def policy_summaries(rows: list[dict], model: str) -> dict:
    """The same rules and AI answers combined three ways, so the combining rule is chosen from data."""
    pol = {
        "rules_only": lambda r: r["rules"],
        "ai_prevails": lambda r: (r["ai"].get(model) or r["rules"]),
        "more_cautious": lambda r: more_cautious(r["rules"], r["ai"].get(model)),
    }
    out = {}
    for name, fn in pol.items():
        s = summarise(rows, fn)
        out[name] = {k: s[k] for k in ("accuracy", "correct", "n", "false_green", "false_red")}
    return out


def pick_policy(policies: dict) -> str:
    return max(policies, key=lambda p: (policies[p]["accuracy"], -policies[p]["false_green"], -policies[p]["false_red"]))


def pick_model(by_model: dict, cheapest_first: list[str], tolerance: float = 0.05) -> Optional[dict]:
    """The cheapest model within `tolerance` of the best accuracy and no worse on costly errors."""
    ok = [m for m in cheapest_first if m in by_model]
    if not ok:
        return None
    best = max(by_model[m]["accuracy"] for m in ok)
    least_bad = min(by_model[m]["false_green"] + by_model[m]["false_red"] for m in ok)
    for m in ok:
        s = by_model[m]
        if s["accuracy"] >= best - tolerance and s["false_green"] + s["false_red"] <= least_bad:
            return {"model": m, "accuracy": s["accuracy"], "best_accuracy": best, "tolerance": tolerance}
    return {"model": max(ok, key=lambda m: by_model[m]["accuracy"]), "accuracy": best, "best_accuracy": best, "tolerance": tolerance}
