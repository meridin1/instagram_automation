"""Conservative read-only compound request planner."""
import re
from app.services.intent import detect, IntentResult

READ_ONLY = {"product_price", "product_size", "product_color", "product_availability", "product_link", "product_details", "delivery_query", "delivery_time_query", "location_query", "business_hours_query", "payment_query", "return_policy_query", "exchange_policy_query"}
PRODUCT = {item for item in READ_ONLY if item.startswith("product_")}


def plan_actions(text: str, primary: IntentResult, product: dict | None):
    if primary.clarification_required or primary.source == "context" or text.startswith("[instagram_attachment:"):
        return [(text, primary)]
    clauses = [part.strip() for part in re.split(r"[?;!\n]+|\s+(?:and also|also|and|pinne|പിന്നെ)\s+", text, flags=re.I) if part.strip()]
    if not 2 <= len(clauses) <= 4:
        return [(text, primary)]
    planned = []
    for clause in clauses:
        result = detect(clause, product)
        if result.intent in {"greeting", "thanks"}:
            continue
        if result.source != "rules" or result.intent not in READ_ONLY:
            return [(text, primary)]
        planned.append((clause, result))
    if len({item.intent for _, item in planned}) < 2:
        return [(text, primary)]
    identities = {str(item.entities.get("PRODUCT") or item.entities.get("CATEGORY")).casefold() for _, item in planned if item.intent in PRODUCT and (item.entities.get("PRODUCT") or item.entities.get("CATEGORY"))}
    if len(identities) > 1:
        return [(text, IntentResult("unknown", 0.0, "context", {}, clarification_required=True))]
    return planned
