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
    elif intent.clarification_required:
        context["pending_action"] = "clarify"
    elif context.get("presented_product_ids"):
        context["pending_action"] = "select_product"
    else:
        context.pop("pending_action", None)
    return context
