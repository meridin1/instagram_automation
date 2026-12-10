"""Conservative tier routing policy; thresholds are configurable and must be calibrated."""
from app.core.config import settings


def tier1_is_accepted(intent, confidence: float, threshold: float | None = None) -> bool:
    minimum = settings.tier1_confidence_threshold if threshold is None else threshold
    return intent != "unknown" and confidence >= minimum


def tier2_is_accepted(intent, confidence: float, clarification_required: bool = False) -> bool:
    return intent != "unknown" and confidence >= settings.tier2_confidence_threshold and not clarification_required
