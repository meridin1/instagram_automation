"""Resolve explicit numbered choices from the most recently presented catalogue list."""
import re

def product_choice(text: str, presented_ids: list[str]) -> tuple[bool, str | None]:
    match = re.fullmatch(
        r"\s*(?:(?:option|number|design|item|no\.?)[ #]*)?(\d{1,2})(?:st|nd|rd|th)?(?:\s+(?:one|design|item|option|mathi|venam))?[.!?\s]*",
        text, re.I,
    )
    if not match or not presented_ids:
        return False, None
    index = int(match[1]) - 1
    return True, str(presented_ids[index]) if 0 <= index < len(presented_ids) else None


# Only store explicit preferences. Never merge old prices or order IDs into
# a new request, and never infer a selected product from an ambiguous list.
def clear_product_state(context):
    for key in ("product_id", "last_products", "presented_product_ids",
                "last_search_query", "last_search_entities", "last_search_offset",
                "product_preferences", "pending_action"):
        context.pop(key, None)


def prepare_context(context, *, new_source=False, image=False, explicit_product=None):
    if new_source or image or explicit_product:
        clear_product_state(context)
        if explicit_product:
            context["product_id"] = str(explicit_product)
    context["state_version"] = 2
    return context


def remember_turn(context, intent, product_id, status):
    context["state_version"] = 2
    previous = context.get("product_preferences") or {}
    if not product_id or previous.get("product_id") != str(product_id):
        previous = {"product_id": str(product_id)} if product_id else {}
    if product_id:
        for key in ("SIZE", "COLOR"):
            value = intent.entities.get(key)
            if value is not None and not intent.clarification_required:
                previous[key] = value
    context["product_preferences"] = previous
    if status == "human":
        context["pending_action"] = "human_review"
    elif context.get("presented_product_ids"):
        context["pending_action"] = "select_product"
    elif intent.clarification_required:
        context["pending_action"] = "clarify"
    else:
        context.pop("pending_action", None)
    return context


def short_product_followup(text, product_id):
    """Resolve only explicit variant shorthand against an already selected item."""
    if not product_id:
        return None
    from app.services.intent import IntentResult, _extract_entities, normalize
    value = normalize(text).strip(" .!?")
    if re.fullmatch(r"(?:size\s+)?(?:[2-5]xl|xxxl|xxl|xl|xs|s|m|l)", value):
        size = value.split()[-1].upper()
        return IntentResult("product_size", .99, "rules", {"SIZE": size})
    if re.fullmatch(r"(?:size|waist)\s+(?:2[468]|3[02468]|4[02468]|50)", value):
        return IntentResult("product_size", .99, "rules", {"SIZE": value.split()[-1]})
    # A bare colour is an explicit variant request, not consent to order.
    entities = _extract_entities(value)
    color = entities.get("COLOR")
    if color and (value == color or re.fullmatch(r"(?:color|colour)\s+" + re.escape(color), value)):
        return IntentResult("product_color", .99, "rules", {"COLOR": color})
    return None
