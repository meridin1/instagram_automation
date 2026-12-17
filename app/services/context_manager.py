"""Explicit product references and bounded clarification state."""
import re


def resolve_choice(text: str, context: dict) -> str | None:
    ids = context.get("choice_product_ids") or []
    match = re.fullmatch(r"\s*(?:(?:option|design|number|no\.?|item)\s*)?([1-9])(?:st|nd|rd|th)?(?:\s+(?:one|item|design|venam|mathi|please))?\s*[.!?]?\s*", text, re.I)
    if match and int(match.group(1)) <= len(ids):
        return str(ids[int(match.group(1)) - 1])
    return None


def remember_choices(context: dict, items: list[dict]) -> None:
    ids = [str(item["_id"]) for item in items if item.get("_id")]
    if len(ids) > 1:
        context["choice_product_ids"] = ids
        context["last_products"] = ids
        context["product_id"] = None
    elif len(ids) == 1:
        context.pop("choice_product_ids", None)
        context["product_id"] = ids[0]
