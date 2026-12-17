"""Human-reviewed training candidates; no automatic ingestion of private DMs."""
import re
from app.services.intent import INTENTS


def validate_candidate(text: str, intent: str) -> tuple[str, str]:
    cleaned = " ".join(text.strip().split())
    if not 3 <= len(cleaned) <= 500 or intent not in INTENTS:
        raise ValueError("Provide a 3–500 character example and a valid intent.")
    if re.search(r"https?://|www\.|[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:\d[\s().+-]*){7,}", cleaned, flags=re.I) or cleaned.startswith(("=", "+", "-", "@")):
        raise ValueError("Remove phone numbers, emails, links, IDs and personal information.")
    return cleaned, intent
