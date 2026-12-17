"""Train the Meridin Phase 2 intent classifier.

Run from the project root:
    python -m app.ml.train_intent
"""
from pathlib import Path
import csv
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.calibration import CalibratedClassifierCV
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data" / "intents.csv"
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


def main():
    texts, labels = load_data()
    if len(texts) < 50:
        raise RuntimeError("Not enough training examples. Add more examples to app/ml/data/intents.csv")

    pipeline = Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(
                lowercase=True, ngram_range=(1, 2), sublinear_tf=True, min_df=1,
            )),
            ("char", TfidfVectorizer(
                analyzer="char", lowercase=True, ngram_range=(2, 5),
                sublinear_tf=True, min_df=2,
            )),
        ])),
        ("classifier", CalibratedClassifierCV(
            estimator=LogisticRegression(
                max_iter=2000, class_weight="balanced", random_state=42,
            ),
            method="sigmoid", cv=3,
        )),
    ])

    # Synthetic templates can occur on both sides of a random holdout split.
    # Treat this score as a development signal, not independent production accuracy.
    # Evaluate separately on messages unseen during template generation.
    x_train, x_test, y_train, y_test = train_test_split(
        texts,
        labels,
        test_size=0.20,
        random_state=42,
        stratify=labels,
    )

    pipeline.fit(x_train, y_train)
    predictions = pipeline.predict(x_test)

    print(f"Examples: {len(texts)}")
    print(f"Accuracy on development holdout: {accuracy_score(y_test, predictions):.3f}")
    print(classification_report(y_test, predictions, zero_division=0))

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    pipeline.fit(texts, labels)
    joblib.dump(pipeline, MODEL_PATH)
    print(f"Saved model: {MODEL_PATH}")


if __name__ == "__main__":
    main()
