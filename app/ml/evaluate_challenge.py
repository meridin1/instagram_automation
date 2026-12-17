"""Evaluate separately authored synthetic challenge data, never training it.
Raw ML accuracy and local hybrid rule/ML accuracy are distinct from live DM quality.
"""
import csv
from pathlib import Path
import joblib
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, classification_report, log_loss
from app.services.intent import detect, choose_ml_intent
from app.core.config import settings

BASE = Path(__file__).resolve().parent

def main():
    with (BASE / "data/challenge_intents.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    texts = [r["text"] for r in rows]
    labels = [r["intent"] for r in rows]
    model = joblib.load(BASE / "models/intent_classifier.joblib")
    probs = model.predict_proba(texts)
    pred = model.classes_[probs.argmax(axis=1)]
    confidence = probs.max(axis=1)
    correct = np.asarray(pred == np.asarray(labels), dtype=float)
    ece = 0.
    for lower in np.linspace(0, .9, 10):
        mask = (confidence >= lower) & (confidence < lower + .1 if lower < .89 else confidence <= 1.)
        if mask.any():
            ece += float(mask.mean() * abs(correct[mask].mean() - confidence[mask].mean()))
    guarded = [choose_ml_intent(model.classes_, p) for p in probs]
    accepted = np.array([intent != "unknown" and c >= settings.tier1_confidence_threshold for intent, c in guarded])
    local = [detect(text) for text in texts]
    hybrid = [r.intent for r in local]
    hybrid_routed = [r.intent if r.intent != "unknown" and r.confidence >= settings.tier1_confidence_threshold and not (r.source == "ml" and r.intent == "greeting") else "unknown" for r in local]
    missing = sorted(set(labels) - set(model.classes_))
    print(f"Synthetic challenge examples: {len(texts)}")
    print(f"Raw ML accuracy: {accuracy_score(labels, pred):.4f}")
    print(f"Raw ML macro F1: {f1_score(labels, pred, average='macro', zero_division=0):.4f}")
    print(f"Raw ML calibration ECE: {ece:.4f}")
    print(f"ML accepted coverage: {accepted.mean():.4f}")
    if accepted.any():
        print(f"ML accepted accuracy: {correct[accepted].mean():.4f}")
    print(f"Hybrid local accuracy: {accuracy_score(labels, hybrid):.4f}")
    print(f"Hybrid local routed accuracy (no LLM): {accuracy_score(labels, hybrid_routed):.4f}")
    print(f"Labels absent from training: {missing}")
    print(classification_report(labels, hybrid_routed, zero_division=0))

if __name__ == "__main__":
    main()
