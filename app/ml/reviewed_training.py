"""Validate workspace-reviewed examples before offline candidate retraining."""
import csv
import json
import re
import unicodedata
from pathlib import Path


def normalized(text):
    value = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(" " if unicodedata.category(c)[0] in "PS" else c for c in value).split())


def merge_reviewed_examples(texts, labels, payload, evaluation_texts):
    if payload.get("format") != "meridin-reviewed-training-v1":
        raise ValueError("Unsupported reviewed-training format")
    approved = payload.get("examples")
    if not isinstance(approved, list):
        raise ValueError("Expected an examples array")
    known = set(labels)
    evaluation = {normalized(t) for t in evaluation_texts}
    seen = {normalized(t): label for t, label in zip(texts, labels)}
    result_texts, result_labels = list(texts), list(labels)
    for row in approved:
        if not isinstance(row, dict) or not isinstance(row.get("text"), str):
            raise ValueError("Invalid reviewed training row")
        text, label = row["text"].strip(), row.get("intent")
        if not 2 <= len(text) <= 500 or label not in known:
            raise ValueError("Invalid reviewed text or label")
        if re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+|https?://|(?<!\d)\+?\d(?:[ -]?\d){9,}(?!\d)", text, re.I):
            raise ValueError("Private-looking content found in reviewed example")
        key = normalized(text)
        if not key or key in evaluation:
            raise ValueError("Reviewed example is empty or overlaps evaluation data")
        if key in seen:
            if seen[key] != label:
                raise ValueError("Conflicting training labels")
            continue
        seen[key] = label
        result_texts.append(text)
        result_labels.append(label)
    return result_texts, result_labels


def read_reviewed(path, texts, labels, data_dir):
    evaluation = []
    for name in ("test_intents.csv", "boutique_routing_eval.csv", "challenge_intents.csv", "release_holdout.csv"):
        with (data_dir / name).open(encoding="utf-8", newline="") as handle:
            evaluation.extend(row["text"] for row in csv.DictReader(handle))
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return merge_reviewed_examples(texts, labels, payload, evaluation)
