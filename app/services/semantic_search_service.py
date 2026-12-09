from collections import Counter
import re
from app.database.mongo import db
from app.services.intent import normalize


def _text(product: dict) -> str:
    return " ".join(
        str(x) for x in [
            product.get("name", ""),
            product.get("category", ""),
            product.get("department", ""),
            product.get("subcategory", ""),
            product.get("product_type", ""),
            product.get("target_gender", ""),
            product.get("brand", ""),
            product.get("description", ""),
            " ".join(product.get("colors", []) or []),
            " ".join(product.get("sizes", []) or []),
            product.get("sku", ""),
        ] if x
    )


def _tokens(value: str) -> list[str]:
    # Keep alphanumeric tokens; useful for English and numbers like XL/1299.
    return re.findall(r"[a-z0-9]+", (value or "").lower())


async def reindex_product(client_id: str, product: dict | None):
    """Compatibility endpoint: keyword search needs no stored vector/index."""
    if not product or not product.get("_id"):
        return {"ok": False, "reason": "product_not_found"}
    # Remove obsolete vectors written by the former embedding implementation.
    await db().products.update_one(
        {"_id": product["_id"], "client_id": client_id},
        {"$unset": {"embedding": ""}},
    )
    return {"ok": True, "mode": "keyword"}


async def reindex_client(client_id: str) -> int:
    cursor = db().products.find({"client_id": client_id, "active": True})
    count = 0
    async for product in cursor:
        await reindex_product(client_id, product)
        count += 1
    return count


def _color_key(value: str) -> str:
    value = str(value).strip().casefold()
    return "gray" if value == "grey" else value


def product_variants(product: dict) -> list[dict]:
    return [
        variant for variant in (product.get("variants") or [])
        if isinstance(variant, dict) and isinstance(variant.get("options"), dict)
    ]


def variant_attributes(variant: dict) -> tuple[str, str]:
    options = {str(key).strip().casefold(): str(value).strip()
               for key, value in variant["options"].items()}
    size = options.get("size") or options.get("waist") or options.get("waist size") or ""
    color = options.get("color") or options.get("colour") or ""
    return size, color


def matching_variants(product: dict, size: str = "", color: str = "") -> list[dict]:
    variants = product_variants(product)
    sizes = {str(value).strip().casefold() for value in product.get("sizes") or []}
    colors = {_color_key(value) for value in product.get("colors") or []}
    return [
        variant for variant in variants
        for variant_size, variant_color in [variant_attributes(variant)]
        if (not size or (size.strip().casefold() == variant_size.casefold() if variant_size else size.strip().casefold() in sizes))
        and (not color or (_color_key(color) == _color_key(variant_color) if variant_color else _color_key(color) in colors))
    ]


def variant_quantity(variant: dict) -> int:
    try:
        return max(0, int(variant.get("quantity") or 0))
    except (ValueError, TypeError, OverflowError):
        return 0


def in_stock_for_size(product: dict, size: str = "", color: str = "") -> bool:
    if product.get("active") is False:
        return False
    if product_variants(product):
        return any(variant_quantity(variant) > 0 for variant in matching_variants(product, size, color))
    return (
        bool(product.get("stock")) and (product.get("quantity") or 0) > 0
        and (not size or size.casefold() in {str(value).casefold() for value in product.get("sizes") or []})
        and (not color or _color_key(color) in {_color_key(value) for value in product.get("colors") or []})
    )


def effective_prices(product: dict, size: str = "", color: str = "", in_stock: bool = False) -> list[float]:
    base = product.get("sale_price")
    if base is None:
        base = product.get("price", 0)
    if not product_variants(product):
        return [float(base or 0)]
    return sorted({
        float(variant["price"] if variant.get("price") is not None else base or 0)
        for variant in matching_variants(product, size, color)
        if not in_stock or variant_quantity(variant) > 0
    })


def _passes_filters(product: dict, entities: dict) -> bool:
    color = _color_key(entities.get("COLOR", ""))
    size = str(entities.get("SIZE", "")).strip().upper()
    category = str(entities.get("CATEGORY", "")).strip().lower()
    brand = str(entities.get("BRAND", "")).strip().lower()
    max_price = entities.get("MAX_PRICE", entities.get("PRICE"))
    min_price = entities.get("MIN_PRICE")
    if entities.get("IN_STOCK") and not in_stock_for_size(product, size, color):
        return False
    fit = str(entities.get("FIT", "")).strip().lower()
    if fit:
        attributes = product.get("attributes") or {}
        attribute_fit = attributes.get("fit", "") if isinstance(attributes, dict) else ""
        fit_text = " ".join(str(value or "") for value in (
            product.get("name"), product.get("subcategory"), product.get("fit"), attribute_fit,
        )).lower()
        if not re.search(rf"\b{re.escape(fit)}\b", fit_text):
            return False
    if product_variants(product):
        if not matching_variants(product, size, color):
            return False
    else:
        if color and color not in {_color_key(value) for value in product.get("colors") or []}:
            return False
        if size and size not in [str(x).upper() for x in (product.get("sizes", []) or [])]:
            return False
    if category:
        category_text = " ".join(str(product.get(key, "") or "") for key in ("category", "subcategory", "product_type", "department", "name")).lower()
        category = normalize(category)
        category_text = normalize(category_text)
        if category in {"pant", "pants", "trouser", "trousers"}:
            if not re.search(r"\b(?:pants?|trousers?)\b", category_text):
                return False
        elif category in {"shirt", "tshirt"}:
            if not re.search(rf"\b{category}s?\b", category_text):
                return False
        elif category not in category_text:
            return False
    if brand and brand not in str(product.get("brand", "")).lower():
        return False
    if max_price is not None or min_price is not None:
        try:
            prices = effective_prices(product, size, color, bool(entities.get("IN_STOCK")))
            if not any(
                (max_price is None or price <= float(max_price))
                and (min_price is None or price >= float(min_price))
                for price in prices
            ):
                return False
        except (TypeError, ValueError):
            return False
    if product.get("active") is False:
        return False
    return True


async def search_products(
    client_id: str,
    query: str,
    entities: dict | None = None,
    limit: int = 5,
    exclude_product_id: str | None = None,
    offset: int = 0,
):
    """Tenant-scoped catalogue search using weighted lexical matching."""
    entities = entities or {}
    docs = []
    cursor = db().products.find({"client_id": client_id, "active": True})
    async for product in cursor:
        if exclude_product_id and str(product.get("_id")) == str(exclude_product_id):
            continue
        if _passes_filters(product, entities):
            docs.append(product)

    if not docs:
        return []

    query_tokens = _tokens(query)
    if not query_tokens:
        return docs[max(0, int(offset)):max(0, int(offset)) + max(1, min(int(limit), 50))]
    q_counter = Counter(query_tokens)
    scored = []
    query_lower = (query or "").strip().lower()
    for product in docs:
        product_text = _text(product).lower()
        p_counter = Counter(_tokens(product_text))
        overlap = sum(min(count, p_counter[token]) for token, count in q_counter.items())
        # Product name matches are more valuable than descriptions/categories.
        name_tokens = set(_tokens(str(product.get("name", ""))))
        name_overlap = sum(1 for token in q_counter if token in name_tokens)
        phrase_bonus = 4 if query_lower and query_lower in product_text else 0
        score = overlap + (name_overlap * 2) + phrase_bonus
        # A query consisting only of filters can legitimately match any filtered product.
        scored.append((score, product))

    scored.sort(key=lambda item: item[0], reverse=True)
    max_results = max(1, min(int(limit), 50))
    matched = [product for score, product in scored if score > 0]
    # If entities filter the catalogue and all products have score zero, return filtered matches.
    if not matched and entities:
        matched = [product for _, product in scored]
    return matched[max(0, int(offset)):max(0, int(offset)) + max_results]
