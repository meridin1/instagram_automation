"""Separate authored release check. No LLM or live Instagram traffic."""
import argparse
import asyncio
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import joblib
from sklearn.metrics import accuracy_score, f1_score
from app.services.intent_router import route_intent
from app.services.customer_language import customer_language
from app.ml.reviewed_training import normalized
from app.services.intent import INTENTS

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
TARGET = .95


def load(name):
    with (DATA / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


async def evaluate(output):
    rows = load("release_holdout.csv")
    keys = [normalized(row["text"]) for row in rows]
    assert len(rows) == len(set(keys)) == 99
    assert set(row["intent"] for row in rows) == INTENTS
    for name in ("intents.csv", "test_intents.csv", "boutique_routing_eval.csv", "challenge_intents.csv"):
        assert not set(keys) & {normalized(row["text"]) for row in load(name)}, name
    model = joblib.load(BASE / "models/intent_classifier.joblib")
    texts = [row["text"] for row in rows]
    expected = [row["intent"] for row in rows]
    raw = model.predict(texts).tolist()
    local = []
    groups = defaultdict(list)
    failures = []
    for row in rows:
        result = await route_intent(row["text"], None, {}, False)
        label = result.intent
        local.append(label)
        language = customer_language(row["text"])
        groups[language].append(label == row["intent"])
        if label != row["intent"]:
            failures.append({"text": row["text"], "expected": row["intent"], "predicted": label,
                             "source": result.source, "confidence": result.confidence})
    accuracy = float(accuracy_score(expected, local))
    report = {"examples": len(rows), "raw_ml_accuracy": float(accuracy_score(expected, raw)),
              "routed_accuracy": accuracy, "routed_macro_f1": float(f1_score(expected, local, average="macro", zero_division=0)),
              "language_accuracy": {k: {"accuracy": sum(v)/len(v), "examples": len(v)} for k, v in groups.items()},
              "failure_counts": dict(Counter(row["expected"] for row in failures)),
              "failures": failures, "target": TARGET, "target_met": accuracy >= TARGET,
              "scope": "Synthetic local routing; not live DM, LLM or production certification."}
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Release check: " + json.dumps({k:v for k,v in report.items() if k != "failures"}, ensure_ascii=False))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("release-intent-report.json"))
    parser.add_argument("--enforce", action="store_true")
    args = parser.parse_args()
    report = asyncio.run(evaluate(args.output))
    if args.enforce and not report["target_met"]:
        raise SystemExit("Release accuracy target not met")
