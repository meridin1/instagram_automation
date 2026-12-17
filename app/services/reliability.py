"""Conservative deterministic guards; these do not prove semantic factuality."""
import json
import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation

_URL = re.compile(r"https?://[^\s<>]+", re.I)
_NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")

def _numbers(text):
    # Unicode digits (including Malayalam) are supported by Decimal.
    found = set()
    for value in _NUMBER.findall(unicodedata.normalize("NFKC", text)):
        try:
            found.add(Decimal(value.replace(",", "")))
        except InvalidOperation:
            continue
    return found

def grounded_tokens_valid(answer: str, facts: list[dict]) -> bool:
    source = json.dumps(facts, ensure_ascii=False)
    urls = lambda text: {u.rstrip(".,;!?)\"'") for u in _URL.findall(text)}
    return _numbers(answer) <= _numbers(source) and urls(answer) <= urls(source)

def eligible_visual_matches(items, threshold):
    matches = []
    for item in items:
        try:
            score = float(item.get("visual_similarity", 0))
        except (TypeError, ValueError):
            continue
        if math.isfinite(score) and threshold <= score <= 1:
            matches.append((score, item))
    return [item for _, item in sorted(matches, key=lambda x: x[0], reverse=True)]

def confident_visual_target(items, threshold, margin):
    # Consider the runner-up even when it is slightly below the acceptance threshold.
    # Otherwise a near-tie straddling the threshold can incorrectly select a product.
    matches = eligible_visual_matches(items, 0.0)
    if not matches or float(matches[0]["visual_similarity"]) < threshold:
        return None
    if len(matches) > 1 and float(matches[0]["visual_similarity"]) - float(matches[1]["visual_similarity"]) < margin:
        return None
    return matches[0]
