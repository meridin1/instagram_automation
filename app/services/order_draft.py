"""Verified non-binding checkout drafts for merchant review."""
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from app.services.semantic_search_service import (
    product_variants, matching_variants, variant_attributes,
    variant_quantity, in_stock_for_size, effective_prices,
)


def checkout_draft(product, entities, context):
    """No stock is reserved, no payment collected and no order confirmed."""
    if not product or not product.get("_id") or product.get("active") is False:
        return None
    product_id = str(product["_id"])
    if context.get("presented_product_ids") or str(context.get("product_id")) != product_id:
        return None
    for key, field in (("CATEGORY", "category"), ("BRAND", "brand"), ("PRODUCT", "name")):
        if entities.get(key) and str(entities[key]).strip().casefold() != str(product.get(field, "")).strip().casefold():
            return None
    if entities.get("FIT"):
        return None
    preferences = context.get("product_preferences") or {}
    if preferences.get("product_id") != product_id:
        preferences = {}
    size = str(entities.get("SIZE") or preferences.get("SIZE") or "").strip()
    color = str(entities.get("COLOR") or preferences.get("COLOR") or "").strip()
    quantity = entities.get("QUANTITY", 1)
    if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= 99:
        return None
    variants = product_variants(product)
    if variants:
        candidates = matching_variants(product, size, color)
        if len(candidates) != 1:
            return None
        chosen = candidates[0]
        if variant_quantity(chosen) < quantity:
            return None
        variant_size, variant_color = variant_attributes(chosen)
        size, color = size or variant_size, color or variant_color
        options = {str(k): str(v) for k, v in chosen.get("options", {}).items()}
    else:
        sizes = [str(x) for x in product.get("sizes") or []]
        colors = [str(x) for x in product.get("colors") or []]
        if (len(sizes) > 1 and not size) or (len(colors) > 1 and not color):
            return None
        size = size or (sizes[0] if sizes else "")
        color = color or (colors[0] if colors else "")
        try:
            if int(product.get("quantity") or 0) < quantity:
                return None
        except (ValueError, TypeError, OverflowError):
            return None
        if not in_stock_for_size(product, size, color):
            return None
        options = {}
    try:
        prices = effective_prices(product, size, color, in_stock=True)
        if len(prices) != 1:
            return None
        price = Decimal(str(prices[0]))
        if not price.is_finite() or price < 0:
            return None
        price = price.quantize(Decimal("0.01"))
    except (ValueError, TypeError, OverflowError, InvalidOperation):
        return None
    return {
        "state": "pending_merchant_review", "product_id": product_id,
        "product_name": str(product.get("name") or "Selected product"),
        "size": size, "color": color, "options": options, "quantity": quantity,
        "unit_price": str(price), "subtotal": str(price * quantity),
        "currency": "INR", "quoted_at": datetime.now(timezone.utc).isoformat(),
        "stock_reserved": False, "payment_confirmed": False,
    }
