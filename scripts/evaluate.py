"""Measure the system. Writes data/eval_results.json.

    python -m scripts.evaluate                      rules + demo templates (no API key)
    python -m scripts.evaluate --provider gemini    rules + AI, real SQL generation (uses quota)
"""
import argparse
import json
import time
from datetime import date

from app import pipeline
from app.ai.demo_provider import DemoProvider
from app.ai.provider import ProviderError, get_provider
from app.config import ROOT, get_settings
from app.database.connection import get_engine
from app.database.schema import describe_schema, load_schema
from app.engine.clarification_engine import ClarificationEngine
from app.schemas import ClarificationAnswer, QueryRequest

DATASETS = {"development": "eval_dev.json", "independent": "eval_independent.json"}


def detection(provider, schema_text, delay):
    engine, report = ClarificationEngine(), {}
    for name, filename in DATASETS.items():
        counts = dict(tp=0, fp=0, tn=0, fn=0)
        mistakes, ai_errors = [], 0
        for item in json.loads((ROOT / "data" / filename).read_text(encoding="utf-8")):
            found = engine.check_rules(item["question"], [])
            if not found and provider.name != "demo":
                try:
                    found = engine.check_ai(item["question"], [], provider, schema_text)
                except ProviderError as e:
                    print("AI error:", e)
                    ai_errors += 1
                    continue  # not counted either way
                finally:
                    time.sleep(delay)
            predicted, actual = found is not None, item["ambiguous"]
            counts[("t" if predicted == actual else "f") + ("p" if predicted else "n")] += 1
            if predicted != actual:
                mistakes.append({"id": item["id"], "question": item["question"],
                                 "expected_ambiguous": actual})
        tp, fp, tn, fn = (counts[k] for k in ("tp", "fp", "tn", "fn"))
        total = tp + fp + tn + fn
        report[name] = {
            **counts, "total": total, "ai_errors": ai_errors,
            "accuracy": round((tp + tn) / total, 3) if total else None,
            "precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "recall": round(tp / (tp + fn), 3) if tp + fn else None,
            "mistakes": mistakes,
        }
    return report


def sql_success(provider, engine, max_rows, delay):
    """Share of questions that end with an executed query. NOT a measure of correctness."""
    report = {}
    for name, filename in DATASETS.items():
        items = json.loads((ROOT / "data" / filename).read_text(encoding="utf-8"))
        outcomes = {"success": 0, "rejected": 0, "ai": 0, "database": 0}
        failures = []
        clear = [i for i in items if not i["ambiguous"]]
        for item in clear:
            r = pipeline.run(QueryRequest(question=item["question"], use_clarification=False),
                             provider, engine, max_rows)
            outcomes["success" if r.status == "success" else
                     "rejected" if r.status == "rejected" else r.error_type] += 1
            if r.status != "success":
                failures.append({"id": item["id"], "question": item["question"], "error": r.error})
            if provider.name != "demo":
                time.sleep(delay)
        report[name] = {"clear_questions": len(clear), **outcomes, "failures": failures}
    return report


def interpretation_overlap(engine, max_rows):
    """How much does the answer change with the meaning? Uses the demo SQL templates."""
    scenarios = ["Show me last month's best customers.", "Find high-value customers.",
                 "Show top-selling products."]
    report = []
    for question in scenarios:
        guess = pipeline.run(QueryRequest(question=question, use_clarification=False),
                             DemoProvider(assume=True), engine, max_rows)
        guessed = [row[0] for row in guess.result.rows]
        asked = ClarificationEngine().check_rules(question, [])
        for option in asked.options:
            answer = ClarificationAnswer(ambiguity_id=asked.ambiguity_id, term=asked.term,
                                         value=option.value, label=option.label)
            meant = pipeline.run(QueryRequest(question=question, answers=[answer]),
                                 DemoProvider(), engine, max_rows)
            names = [row[0] for row in meant.result.rows]
            report.append({"question": question, "intended": option.label,
                           "guess": guess.interpreted_intent,
                           "same_names_in_top10": len(set(guessed) & set(names)),
                           "rows": len(names)})
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", default="demo", choices=["demo", "gemini", "openai"])
    parser.add_argument("--delay", type=float, default=4.0, help="seconds between AI calls")
    args = parser.parse_args()
    settings = get_settings()
    provider, engine = get_provider(args.provider, settings), get_engine()
    schema = load_schema(engine)
    report = {
        "run_date": str(date.today()), "provider": args.provider,
        "model": getattr(provider, "model", "none (scripted templates)"),
        "clarification_detection": detection(provider, describe_schema(schema, list(schema)), args.delay),
        "sql_execution": sql_success(provider, engine, settings.max_rows, args.delay),
        "interpretation_overlap": interpretation_overlap(engine, settings.max_rows),
    }
    name = "eval_results.json" if args.provider == "demo" else f"eval_results_{args.provider}.json"
    (ROOT / "data" / name).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
