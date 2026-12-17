"""Evaluate BIO token accuracy and exact-span entity precision/recall/F1."""
import json
import unicodedata
from pathlib import Path
import joblib
from sklearn.metrics import classification_report, accuracy_score
from app.ml.entity_extractor import tokenize, _token_features
from app.ml.train_entities import bio_labels

BASE = Path(__file__).resolve().parent
DATA = BASE / "entity_data" / "test_entities.json"
MODELS = BASE / "entity_models"


def audit(rows):
    seen = set()
    for row in rows:
        key = " ".join(unicodedata.normalize("NFKC", row["text"]).casefold().split())
        if not key or key in seen:
            raise ValueError("Duplicate or empty entity example")
        seen.add(key)
        tokens = tokenize(row["text"])
        starts = {s for _, s, _ in tokens}
        ends = {e for _, _, e in tokens}
        last = 0
        for start, end, label in sorted(row["entities"]):
            if start not in starts or end not in ends or start >= end or start < last:
                raise ValueError(f"Misaligned entity span: {row['text']!r} {(start, end, label)}")
            last = end
    return seen


def spans(tokens, labels):
    result = set()
    active = None
    for (_, start, end), label in zip(tokens, labels):
        prefix, _, kind = label.partition("-")
        if prefix == "I" and active and active[2] == kind:
            active = (active[0], end, kind)
            continue
        if active:
            result.add(active)
        active = (start, end, kind) if prefix in {"B", "I"} else None
    if active:
        result.add(active)
    return result


def main():
    model = joblib.load(MODELS / "entity_tagger.joblib")
    vectorizer = joblib.load(MODELS / "entity_vectorizer.joblib")
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    train = json.loads((BASE / "entity_data" / "entities.json").read_text(encoding="utf-8"))
    if audit(train) & audit(rows):
        raise ValueError("Entity training/test overlap")
    y_true, y_pred = [], []
    tp = fp = fn = 0
    for row in rows:
        tokens, labels = bio_labels(row["text"], row["entities"])
        if not tokens:
            continue
        X = vectorizer.transform([_token_features(tokens, i) for i in range(len(tokens))])
        pred = model.predict(X).tolist()
        y_true.extend(labels)
        y_pred.extend(pred)
        expected = {tuple(e) for e in row["entities"]}
        actual = spans(tokens, pred)
        tp += len(expected & actual)
        fp += len(actual - expected)
        fn += len(expected - actual)
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    print(f"Entity training examples: {len(train)}; test examples: {len(rows)}")
    print(f"Token accuracy: {accuracy_score(y_true, y_pred):.4f}")
    print(f"Exact span precision: {precision:.4f}; recall: {recall:.4f}; F1: {f1:.4f}")
    print(classification_report(y_true, y_pred, zero_division=0))


if __name__ == "__main__":
    main()
