"""python -m app.evals [--ai] [--models a,b] [--write]

Without --ai it needs no key and costs nothing. With --ai it calls the AI judge once per case per model."""
import argparse
import json
import sys

from ..ai.client import get_llm
from ..ai.errors import AIError
from ..config import get_settings
from .cases import REPORT_PATH
from .runner import run_default


def show(report: dict) -> None:
    n = report["n_cases"]
    print(f"\nLabelled set: {n} cases. {report['label_source']}\n")
    r = report["rules"]
    print(f"{'method':<28}{'accuracy':>9}{'false green':>13}{'false red':>11}")
    print(f"{'rules':<28}{r['accuracy']:>9.0%}{r['false_green']:>13}{r['false_red']:>11}")
    if report.get("ai"):
        for model, s in report["ai"]["models"].items():
            print(f"{'AI ' + model:<28}{s['accuracy']:>9.0%}{s['false_green']:>13}{s['false_red']:>11}   ({s['discarded']} discarded)")
        print("\nCombining rules and AI (primary model):")
        for name, s in report["policies"][report["ai"]["primary"]].items():
            print(f"  {name:<16}{s['accuracy']:>6.0%}   false green {s['false_green']}, false red {s['false_red']}")
        if report.get("routing"):
            print(f"\nCheapest model that is good enough: {report['routing']['model']} (best accuracy {report['routing']['best_accuracy']:.0%})")
    def line(name, s):
        b = s["buckets"]
        print(f"  {name:<22} right {b['right']:>2}, said needs-info {b['needs_info']:>2}, wrong degree {b['off']:>2}, costly {b['costly_green'] + b['costly_red']:>2}"
              f"   (right on {s['committed_correct']} of the {s['committed']} it committed to)")
    print("\nWhere every answer landed:")
    line("rules", r)
    if report.get("final"):
        line("rules and AI together", report["final"])
    print("\nBy group of cases (only the last is a fair test: written before the judge's instructions were improved, and never used to tune anything):")
    for sp, label in (("dev", "development"), ("frozen", "frozen")):
        g = report["splits"]["rules"].get(sp)
        if g and g["n"]:
            b = g["buckets"]
            print(f"  {label:<20}{g['n']:>3} cases: right {g['correct']:>2}, said needs-info {b['needs_info']:>2}, wrong degree {b['off']:>2}, costly {b['costly_green'] + b['costly_red']:>2}")
    f, b = report["faithfulness"], report["robustness"]
    print(f"\nDraft faithfulness: {f['passed']}/{f['checked']} cases pass. Awkward input: {b['passed']}/{b['checked']} handled.")
    for x in f["failures"] + [r for r in b["results"] if not r["ok"]]:
        print("  problem:", x)
    print("\nWrong answers by the rules:")
    for row in report["rows"]:
        if row["rules"] != row["truth"]:
            print(f"  {row['id']:<8}{row['category']:<16}truth {row['truth']:<11} rules {row['rules']}")


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m app.evals")
    ap.add_argument("--ai", action="store_true", help="also run the AI judge (needs ANTHROPIC_API_KEY, costs money)")
    ap.add_argument("--models", default="", help="comma list, cheapest first, e.g. claude-haiku-5-5,claude-sonnet-5-5")
    ap.add_argument("--write", action="store_true", help="save the report so the Evals page shows it")
    args = ap.parse_args()

    llm, models = None, []
    if args.ai:
        llm = get_llm()
        if llm is None:
            print("AI is disabled. Set ANTHROPIC_API_KEY in .env first.")
            return 2
        models = [m.strip() for m in args.models.split(",") if m.strip()] or [get_settings().model_for("judge")]
    try:
        report = run_default(llm, models, progress=lambda m: print(m, file=sys.stderr))
    except AIError as err:
        print(f"Stopped: {err.message}")
        return 1
    show(report)
    if args.write:
        REPORT_PATH.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"\nSaved to {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
