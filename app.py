"""Ground a business question in a definition, a typed plan and source rows."""
from dataclasses import asdict
import json
from pathlib import Path

from planner import Clarify, plan, retrieve
from runtime import ROOT, run
from warehouse import execute, read_orders, FORMULAS

EXAMPLES = [
    "Net sales by region in February",
    "Refund rate by month",
    "Average order value by channel in March",
    "Unique buyers in North",
    "Refund rate in West in January",
    "How much revenue did we make?"
]


def configure(p):
    p.add_argument("--orders", type=Path, default=ROOT / "data/orders.csv")
    p.add_argument("--planner", help="Optional local model for unresolved metric selection")


class Analyst:
    def __init__(self, path=ROOT / "data/orders.csv", planner=None):
        catalog = json.loads((ROOT / "data/catalog.json").read_text())
        self.cards = {item["id"]: item for item in catalog}
        if self.cards.keys() != FORMULAS.keys():
            raise ValueError("Catalog drift")
        self.rows = read_orders(path)
        self.planner = planner

    def ask(self, question):
        hits = retrieve(question, self.cards.values())
        trace = {"retrieved": hits}
        try:
            intent, route = plan(question, self.cards, hits, self.planner)
        except Clarify as error:
            return {"status": "clarify", "answer": str(error), "evidence": [], "trace": trace}
        card = self.cards[intent.metric]
        calculation = execute(self.rows, intent, card["unit"])
        trace.update(plan=asdict(intent), route=route, **calculation)
        evidence = [{"id": "D1", "title": card["label"], "text": card["definition"]}]
        if not calculation["rows"]:
            return {"status": "abstained", "answer": "No completed orders match these filters.",
                    "evidence": evidence, "trace": trace}
        parts = []
        for i, row in enumerate(calculation["rows"], 1):
            key = f"Q{i}"
            sentence = f'{row["bucket"]} · {card["label"]} = {row["value"]}'
            evidence.append({"id": key, "title": row["bucket"], "text": sentence,
                             "location": "Orders " + ", ".join(row["orders"])})
            parts.append(f"{sentence} [{key}]")
        return {"status": "answered", "answer": "\n".join(parts) + "\n" + card["definition"] + " [D1]",
                "evidence": evidence, "trace": trace}


def engine(args):
    return Analyst(args.orders, args.planner).ask


def evaluate():
    cases = json.loads((ROOT / "cases.json").read_text())
    analyst = Analyst()
    errors, verified = [], 0
    for question, expected in cases:
        result = analyst.ask(question)
        trace = result["trace"]
        verified += bool(trace.get("verified"))
        actual = result["status"]
        if actual == "answered":
            actual = {row["bucket"]: row["value"] for row in trace["rows"]}
        if actual != expected:
            errors.append(dict(question=question, expected=expected, actual=actual))
    return {"cases": len(cases), "correct": len(cases) - len(errors),
            "verified_executions": verified, "errors": errors}


if __name__ == "__main__":
    run("MetricLens", 8313, EXAMPLES, engine, configure, evaluate)
