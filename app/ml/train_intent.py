"""Train the Meridin Phase 2 intent classifier.

Run from the project root:
    python -m app.ml.train_intent
"""
from pathlib import Path
import csv
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.metrics import classification_report, accuracy_score

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data" / "intents.csv"
EVAL_PATH = BASE_DIR / "data" / "intent_eval.csv"
MODEL_DIR = BASE_DIR / "models"
MODEL_PATH = MODEL_DIR / "intent_classifier.joblib"


def load_data():
    texts, labels = [], []
    with DATA_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            text = row["text"].strip()
            label = row["intent"].strip()
            if text and label:
                texts.append(text)
                labels.append(label)
    return texts, labels


def load_eval_data():
    texts, labels = [], []
    with EVAL_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            text = row["text"].strip()
            label = row["intent"].strip()
            if text and label:
                texts.append(text)
                labels.append(label)
    return texts, labels


def main():
    texts, labels = load_data()
    if len(texts) < 50:
        raise RuntimeError("Not enough training examples. Add more examples to app/ml/data/intents.csv")
    eval_texts, eval_labels = load_eval_data()
    if not eval_texts:
        raise RuntimeError("No fixed evaluation examples found in app/ml/data/intent_eval.csv")

    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(
            lowercase=True,
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=1,
        )),
        ("classifier", LogisticRegression(
            max_iter=2000,
            class_weight="balanced",
            random_state=42,
        )),
    ])

    # Keep evaluation examples in a separate file so adding training cases cannot
    # leak those same examples into the score or reshuffle the holdout each run.
    pipeline.fit(texts, labels)
    predictions = pipeline.predict(eval_texts)

    print(f"Training examples: {len(texts)}")
    print(f"Fixed evaluation examples: {len(eval_texts)}")
    print(f"Accuracy on fixed evaluation set: {accuracy_score(eval_labels, predictions):.3f}")
    print(classification_report(eval_labels, predictions, zero_division=0))

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, MODEL_PATH, compress=3)
    print(f"Saved model: {MODEL_PATH}")


if __name__ == "__main__":
    main()

