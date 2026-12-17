import re

from app.database.mongo import db
from app.services.customer_language import customer_language, handoff_notice, matches_reply_language
from app.services.reply_text import reply_text
from app.services.intent import (
    IntentResult, is_broad_catalogue_query, is_catalogue_availability_query,
    is_delivery_deadline_query, is_product_photo_request, normalize,
)
from app.services.semantic_search_service import (
    _passes_filters, effective_prices, in_stock_for_size, matching_variants,
    product_variants, search_products, variant_attributes, variant_quantity,
)
from app.core.config import settings as app_settings



async def business_settings(client_id: str):
    return await db().business_settings.find_one({"client_id": client_id}) or {}


async def automation_settings(client_id: str):
    return await db().automation_settings.find_one({"client_id": client_id}) or {
        "automation_enabled": True,
        "llm_enabled": False,
        "human_handoff_on_unknown": True,
        "tone": "Friendly",
        "language": "English",
    }


def _matches_product_name(reference: str, product: dict) -> bool:
    # Compare whole words so a short reference cannot match inside a different name.
    words = " ".join(re.sub(r"[()\[\].,_-]+", " ", normalize(reference)).split())
    name = " ".join(re.sub(r"[()\[\].,_-]+", " ", normalize(str(product.get("name") or ""))).split())
    return bool(words and f" {words} " in f" {name} ")


def _money(amount: float) -> str:
    return f"₹{amount:.2f}".rstrip("0").rstrip(".")


def _display_price(product: dict, language: str, entities: dict | None = None) -> str:
    entities = entities or {}
    if product_variants(product):
        prices = effective_prices(product, entities.get("SIZE", ""), entities.get("COLOR", ""),
                                  bool(entities.get("IN_STOCK")))
        if entities.get("MIN_PRICE") is not None:
            prices = [price for price in prices if price >= float(entities["MIN_PRICE"])]
        maximum = entities.get("MAX_PRICE", entities.get("PRICE"))
        if maximum is not None:
            prices = [price for price in prices if price <= float(maximum)]
        if not prices:
            return reply_text(language, "variant_price_unknown")
        return _money(prices[0]) if len(prices) == 1 else f"{_money(prices[0])}–{_money(prices[-1])}"
    sale = product.get("sale_price")
    if sale is not None:
        return reply_text(language, "sale_price", sale=_money(sale), price=_money(product.get("price", 0)))
    return _money(product.get("price", 0))


def _product_list(results: list[dict], heading: str, language: str, entities: dict | None = None) -> str:
    entities = entities or {}
    lines = [heading]
    for index, product in enumerate(results, 1):
        line = f"{index}. {product.get('name', '')} — {_display_price(product, language, entities)}"
        if not in_stock_for_size(product, entities.get("SIZE", ""), entities.get("COLOR", "")):
            line += f" ({reply_text(language, 'out_of_stock_label')})"
        lines.append(line)
        if product.get("product_url"):
            lines.append(f"  {product['product_url']}")
    return "\n".join(lines)


async def execute_tool(client_id: str, tool: str, args: dict):
    if tool == "search_products":
        return await search_products(client_id, args.get("query", ""), args.get("entities", {}), int(args.get("limit", 3)))
    if tool == "get_product":
        from app.services.product_service import get_product
        return await get_product(client_id, args.get("product_id"))
    if tool == "check_availability":
        from app.services.product_service import get_product
        product = await get_product(client_id, args.get("product_id"))
        if not product:
            return None
        return {
            "available": in_stock_for_size(product, args.get("size", ""), args.get("color", "")),
            "sizes": product.get("sizes", []),
            "colors": product.get("colors", []),
            "quantity": product.get("quantity", 0),
        }
    if tool == "get_business_info":
        return await business_settings(client_id)
    if tool == "get_delivery_info":
        settings = await business_settings(client_id)
        return {"delivery_info": settings.get("delivery_info", "")}
    if tool == "get_customer_context":
        return args.get("context", {})
    if tool == "handoff_to_human":
        return {"handoff": True}
    return None


async def _build_single_response(
    client_id: str,
    intent: IntentResult,
    product: dict | None,
    original_text: str = "",
    *,
    visual_candidates: list[dict] | None = None,
    visual_filtered_candidates: list[dict] | None = None,
    has_image: bool = False,
    context: dict | None = None,
):
    from app.services.reliability import eligible_visual_matches
    raw_visual_candidates = visual_candidates or []
    raw_visual_filtered_candidates = visual_filtered_candidates or []
    visual_candidates = eligible_visual_matches(raw_visual_candidates, app_settings.visual_similarity_threshold)
    visual_filtered_candidates = eligible_visual_matches(raw_visual_filtered_candidates, app_settings.visual_similarity_threshold)
    context = {} if context is None else context
    attachment = original_text.startswith("[instagram_attachment:")
    automation = {} if attachment else await automation_settings(client_id)
    language = customer_language(
        original_text, automation.get("language", "English"), context.get("language"),
    )
    context["language"] = language

    def tr(key: str, **values) -> str:
        return reply_text(language, key, **values)

    def product_list(items: list[dict], heading: str | None = None, entities: dict | None = None) -> str:
        ids = [str(item["_id"]) for item in items if item.get("_id")]
        if len(ids) == len(items) and len(ids) > 1:
            context["presented_product_ids"] = ids
            context["product_id"] = None
        else:
            context.pop("presented_product_ids", None)
        return _product_list(items, heading or tr("matching_products"), language, entities)

    def visual_target(items: list[dict]):
        from app.services.reliability import confident_visual_target
        return confident_visual_target(items, app_settings.visual_similarity_threshold, app_settings.visual_match_margin)

    # If the shop just asked whether the customer wants a photo, treat a short
    # affirmative reply as consent to send the current product image. Require the
    # exact preceding photo question so unrelated "yes" replies do not trigger media.
    recent_messages = context.get("recent_messages") or []
    last_shop_message = next(
        (item for item in reversed(recent_messages) if item.get("role") == "shop"),
        {},
    )
    affirmative_photo_replies = {
        "yes", "yes please", "yeah", "yeah of course", "yeah ofcourse", "of course", "ofcourse",
        "yep", "sure", "okay", "ok",
        "venam", "ayakku", "ayakuo", "send cheyyu", "വേണം", "അതെ", "അയക്കൂ", "അയച്ചോളൂ",
    }
    normalized_ack = " ".join(re.sub(r"[,!.?]+", " ", original_text.casefold()).split())
    if (
        normalized_ack in affirmative_photo_replies
        and any(
            reply_text(candidate, "offer_photo").casefold() in str(last_shop_message.get("text", "")).casefold()
            for candidate in ("English", "Malayalam", "Manglish")
        )
        and product
        and product.get("image_url")
    ):
        context["send_product_image"] = True
        context["product_id"] = str(product.get("_id", "")) or context.get("product_id")
        return tr("photo_sent", name=product.get("name", "this product")), "automated"

    # Attachment-only messages can now be matched against indexed catalogue images.
    # If no confident visual match exists, ask for clarification rather than guessing.
    if original_text == "[instagram_attachment:image]":
        target = visual_target(raw_visual_candidates)
        if target:
            context["product_id"] = str(target.get("_id", "")) or context.get("product_id")
            context["last_products"] = [str(target.get("_id", ""))] + [x for x in context.get("last_products", []) if x != str(target.get("_id", ""))]
            return (
                tr("closest_photo_item", name=target.get("name", "this catalogue item"), price=_display_price(target, language))
                + (f"\n{target['product_url']}" if target.get("product_url") else ""),
                "automated",
            )
        if visual_candidates:
            return product_list(visual_candidates[:3], tr("closest_photo_matches")) + "\n" + tr("choose_design"), "automated"
        return tr("photo_unmatched"), "automated"
    if original_text == "[instagram_attachment:post]" and product:
        return tr("mapped_post", name=product.get("name", "")), "automated"
    if original_text == "[instagram_attachment:audio]":
        return tr("voice"), "automated"
    if original_text == "[instagram_attachment:video]":
        return tr("video"), "automated"
    if original_text in {"[instagram_attachment:other]", "[instagram_attachment:post]"}:
        return tr("attachment"), "automated"

    settings = await business_settings(client_id)
    question = original_text.casefold()
    wants_outfit_advice = bool(re.search(r"\b(?:suggest|recommend)\b[^?.!]*\boutfits?\b", question))
    needs_outfit_preference = wants_outfit_advice and not any(
        intent.entities.get(key) for key in ("CATEGORY", "PRODUCT")
    )
    outfit_question = tr("outfit_question")

    async def grounded_reply(facts: list[dict], fallback: str) -> str:
        if not automation.get("llm_enabled", False):
            return fallback
        from app.services.response_generation_service import generate_grounded_reply
        try:
            generated = await generate_grounded_reply(
                client_id, original_text, facts,
                tone=automation.get("tone", "Friendly"), language=language,
            )
        except Exception:
            return fallback
        return generated if matches_reply_language(generated, language) else fallback

    async def shop_guidance(kind: str, value: str) -> str:
        fallback = tr(kind, value=value)
        if language == "English" or matches_reply_language(value, language):
            return fallback
        return await grounded_reply([{"content": value}], fallback)

    requested_detail = None
    if intent.intent == "product_details":
        if re.search(r"\blin(?:ing|ed)\b|ലൈനിംഗ്", question):
            requested_detail = "lining"
        elif re.search(r"\b(?:fabric|material|cotton)\b|ഫാബ്രിക്|മെറ്റീരിയൽ|തുണി|കോട്ടൺ|കോട്ടണാണോ", question):
            requested_detail = "fabric"
    location = settings.get("location", "")
    delivery = settings.get("delivery_info", "")
    business_hours = str(settings.get("business_hours", "") or "").strip()

    if has_image and visual_candidates and intent.intent == "unknown":
        return product_list(visual_candidates[:3], tr("similar_designs")) + "\n" + tr("which_one"), "automated"

    # Tier 3: ask a concise clarification instead of executing a low-confidence guess.
    if intent.clarification_required and not (has_image and visual_filtered_candidates):
        if intent.entities.get("CATEGORY"):
            return tr("clarify_category"), "automated"
        if intent.needs_context or intent.entities.get("PRODUCT"):
            return tr("clarify_item"), "automated"
        return tr("clarify_goal"), "automated"

    # Answer deadline questions with the shop's saved guidance and an explicit caveat.
    if intent.intent == "delivery_time_query" and is_delivery_deadline_query(original_text):
        estimate = settings.get("delivery_time") or settings.get("estimated_delivery")
        if estimate:
            return tr("delivery_estimate", value=estimate) + " " + tr("delivery_date_unconfirmed"), "automated"
        if delivery:
            return tr("delivery_info", value=delivery) + " " + tr("delivery_date_unconfirmed"), "automated"
        return tr("delivery_estimate_missing"), "automated"

    # Tenant-scoped RAG: retrieve merchant FAQs/policies separately from structured catalogue facts.
    knowledge_intents = {"delivery_query", "delivery_time_query", "return_policy_query", "exchange_policy_query",
                         "payment_query", "location_query", "business_hours_query", "unknown", "product_details"}
    if original_text and intent.intent in knowledge_intents and not requested_detail:
        try:
            from app.services.knowledge_service import retrieve_knowledge
            docs = await retrieve_knowledge(client_id, original_text, limit=3)
            # Conservative relevance gate prevents unrelated FAQ text from becoming an answer.
            if docs and float(docs[0].get("retrieval_score", 0)) >= 0.34:
                facts = [
                    {"title": doc["title"], "content": doc["content"], "category": doc.get("category", "faq")}
                    for doc in docs[:3]
                ]
                answer = await grounded_reply(facts, tr("saved_info", value=docs[0]["content"]))
                if answer and len(answer) <= 1500:
                    return answer, "automated"
        except Exception:
            # RAG is an enhancement; the existing deterministic response path remains available.
            pass

    if intent.intent == "store_intro":
        return tr("store_intro"), "automated"
    if intent.intent == "greeting":
        return tr("greeting"), "automated"
    if intent.intent == "thanks":
        return tr("thanks"), "automated"
    if intent.intent == "goodbye":
        return tr("goodbye"), "automated"
    if intent.intent == "human_handoff":
        return handoff_notice(language, "I’ll connect you with the shop team. They’ll reply here.")
    if intent.intent == "location_query":
        return (tr("shop_location", value=location) if location else tr("location_missing")), "automated"
    if intent.intent == "delivery_query":
        if delivery:
            return await shop_guidance("delivery_info", delivery), "automated"
        return tr("delivery_missing"), "automated"
    if intent.intent == "delivery_time_query":
        delivery_time = settings.get("delivery_time", "") or settings.get("estimated_delivery", "")
        if delivery_time:
            return tr("delivery_estimate", value=delivery_time), "automated"
        return tr("delivery_estimate_missing"), "automated"
    if intent.intent == "business_hours_query":
        if business_hours:
            # Common shorthand entered in dashboards: 9-9 means 9 AM to 9 PM.
            if business_hours.lower().replace(" ", "") in {"9-9", "9–9", "9to9"}:
                business_hours = "9 AM to 9 PM"
            return tr("hours", value=business_hours), "automated"
        return tr("hours_missing"), "automated"

    if intent.intent in {"return_request", "exchange_request", "return_policy_query", "exchange_policy_query"}:
        policy_key = "return_policy" if intent.intent in {"return_request", "return_policy_query"} else "exchange_policy"
        policy = str(settings.get(policy_key, "") or "").strip()
        if policy and intent.intent in {"return_policy_query", "exchange_policy_query"}:
            return await shop_guidance("shop_policy", policy), "automated"
        return handoff_notice(language, "I'll connect you with our team so they can help with the return/exchange request and confirm the applicable policy. 😊")
    if intent.intent in {"purchase_interest", "order_request", "cancel_order", "order_status", "complaint", "delivery_issue"}:
        if intent.intent in {"purchase_interest", "order_request"}:
            message = "Great 😊 I'll connect you with our team so they can help you complete the purchase."
        elif intent.intent == "cancel_order":
            message = "I'll connect you with our team to review your cancellation request. 😊"
        elif intent.intent == "order_status":
            message = "I'll connect you with our team to check your order status. If possible, keep your order ID ready. 😊"
        elif intent.intent == "delivery_issue":
            message = "I'm sorry about the delivery issue. I'll connect you with our team to check this. 😊"
        else:
            message = "I'm sorry about this experience. I'll connect you with our team so they can help. 😊"
        return handoff_notice(language, message)
    if intent.intent == "payment_query":
        methods = settings.get("payment_methods", "") or settings.get("payment_info", "")
        if methods:
            return tr("payment_options", value=methods), "automated"
        return tr("payment_unconfirmed"), "automated"
    if intent.intent == "discount_inquiry":
        return handoff_notice(language, "I'll connect you with our team to confirm any current offers or discounts. 😊")

    if not requested_detail and intent.intent in {"product_inquiry", "product_details", "media_product_identification", "product_comparison"}:
        image_request = is_product_photo_request(original_text)
        photo_target = None
        if image_request and product and product.get("image_url") and _passes_filters(product, intent.entities):
            photo_target = product
        if not photo_target and has_image and not visual_candidates:
            return tr("clearer_photo"), "automated"
        if not photo_target and has_image and visual_candidates and not visual_filtered_candidates:
            return product_list(visual_candidates[:3], tr("visual_details_mismatch")) + "\n" + tr("which_to_check"), "automated"
        results = []
        if not photo_target:
            results = visual_filtered_candidates if has_image else await search_products(client_id, original_text, intent.entities, limit=3)
            if image_request and len(results) == 1:
                photo_target = results[0]
        if photo_target and photo_target.get("image_url"):
            context["send_product_image"] = True
            target_id = str(photo_target.get("_id", "")) or context.get("product_id")
            if target_id:
                context["product_id"] = target_id
                context["last_products"] = [target_id] + [
                    item for item in context.get("last_products", []) if item != target_id
                ]
            name = photo_target.get("name", "this product")
            return tr("photo_sending", name=name), "automated"
        if results:
            return product_list(results, tr("closest_catalogue")) + "\n" + tr("ask_choice"), "automated"
        return tr("ask_name"), "automated"

    catalogue_availability = (
        intent.intent == "product_availability" and not has_image
        and is_catalogue_availability_query(original_text)
    )
    size = str(intent.entities.get("SIZE") or "").upper()
    if size and not has_image and intent.intent in {"product_size", "product_availability", "product_search"}:
        search_entities = dict(intent.entities)
        has_product_reference = any(search_entities.get(key) for key in ("CATEGORY", "PRODUCT", "COLOR", "FIT", "BRAND"))
        if not has_product_reference and context.get("last_intent") in {"product_search", "product_availability"}:
            search_entities = {**(context.get("last_search_entities") or {}), **search_entities}
        if any(search_entities.get(key) for key in ("CATEGORY", "COLOR", "FIT", "BRAND")) and not search_entities.get("PRODUCT"):
            matches = await search_products(client_id, original_text, {**search_entities, "IN_STOCK": True}, limit=3)
            if matches:
                context["reply_product_ids"] = [str(item["_id"]) for item in matches if item.get("_id")]
                if len(matches) == 1 and matches[0].get("_id"):
                    context["product_id"] = str(matches[0]["_id"])
                return product_list(matches, tr("size_heading", size=size)), "automated"
            return tr("size_no_match", size=size), "automated"

    if intent.intent == "product_search" or catalogue_availability:
        if needs_outfit_preference and not has_image:
            return outfit_question, "automated"
        # Broad "what do you sell?" questions should list the shop's active catalogue,
        # not try to keyword-match generic words against the currently selected product.
        if is_broad_catalogue_query(original_text) and not (has_image or wants_outfit_advice):
            cursor = db().products.find({"client_id": client_id, "active": {"$ne": False}}).limit(8)
            all_products = [item async for item in cursor]
            if all_products:
                context["reply_product_ids"] = [str(item.get("_id")) for item in all_products[:3] if item.get("_id")]
                return product_list(all_products, tr("catalogue_heading")), "automated"
            return tr("catalogue_empty"), "automated"
        if has_image and not visual_candidates:
            return tr("clearer_photo"), "automated"
        if has_image and visual_candidates and not visual_filtered_candidates:
            return product_list(visual_candidates[:3], tr("closest_visual")) + "\n" + tr("want_details"), "automated"
        is_more = any(x in (original_text or "").casefold() for x in ["show more", "more products", "more designs", "see more", "next page", "vere items", "kurach koodi", "more options"])
        if is_more and context.get("last_search_query"):
            search_query = context.get("last_search_query", original_text)
            search_entities = context.get("last_search_entities", intent.entities)
            offset = int(context.get("last_search_offset", 0))
        else:
            search_query = original_text
            search_entities = {**intent.entities, "IN_STOCK": True} if catalogue_availability else intent.entities
            offset = 0
        results = visual_filtered_candidates if has_image else await search_products(client_id, search_query, search_entities, limit=3, offset=offset)
        if results:
            context["last_search_query"] = search_query
            context["last_search_entities"] = search_entities
            context["last_search_offset"] = offset + len(results)
            result_ids = [str(item.get("_id", "")) for item in results if item.get("_id")]
            if result_ids:
                context["reply_product_ids"] = result_ids[:3]
                context["last_products"] = result_ids[:5] + [x for x in context.get("last_products", []) if x not in result_ids][:max(0, 5-len(result_ids))]
                if len(results) == 1:
                    context["product_id"] = result_ids[0]
            return product_list(results, entities=search_entities), "automated"
        if is_more:
            context["last_search_offset"] = 0
            return tr("end_of_results"), "automated"
        # Explicitly relax only the budget constraint when no exact result exists; never silently change filters.
        max_price = search_entities.get("MAX_PRICE", search_entities.get("PRICE"))
        if max_price is not None and not has_image:
            relaxed = {k: v for k, v in search_entities.items() if k not in {"MAX_PRICE", "PRICE"}}
            alternatives = await search_products(client_id, search_query, relaxed, limit=3)
            price_ceiling = float(max_price)
            size, color = relaxed.get("SIZE", ""), relaxed.get("COLOR", "")
            in_stock = bool(relaxed.get("IN_STOCK"))
            alternatives = [
                item for item in alternatives
                if min(effective_prices(item, size, color, in_stock), default=0) > price_ceiling
            ]
            if alternatives:
                context["last_search_query"] = search_query
                context["last_search_entities"] = relaxed
                context["last_search_offset"] = len(alternatives)
                return (tr("budget_alternatives", price=price_ceiling) + "\n" + product_list(alternatives, entities=relaxed)), "automated"

        if catalogue_availability:
            return tr("no_stock"), "automated"
        if needs_outfit_preference:
            return outfit_question, "automated"
        return tr("unmatched_items"), "automated"

    if requested_detail or intent.intent in {"product_price", "product_availability", "product_size", "product_color", "product_link", "product_alternatives"}:
        # With an image, do not silently fall back to an unrelated lexical match.
        # The visual candidate set must establish the design before quoting its data.
        if has_image and not visual_candidates and intent.entities.get("COLOR"):
            requested_color = str(intent.entities.get("COLOR")).strip()
            return tr("visual_color_unknown", color=requested_color), "automated"
        if has_image and not visual_candidates:
            return tr("visual_unconfirmed"), "automated"
        # For image + text, visual candidates establish the style first; explicit
        # text attributes (for example COLOR=blue) filter those candidates.
        if has_image and intent.entities.get("COLOR") and not visual_filtered_candidates and visual_candidates:
            requested_color = str(intent.entities.get("COLOR")).strip()
            return tr("visual_color_missing", color=requested_color), "automated"
        if has_image and not visual_filtered_candidates and visual_candidates and any(
            intent.entities.get(key) is not None for key in ("SIZE", "PRICE", "MIN_PRICE", "MAX_PRICE")
        ):
            return tr("visual_size_or_budget"), "automated"

        # An explicitly named new category (e.g. "shirt undo?" after discussing jeans)
        # overrides the old conversation product. Never answer about the previous item.
        identity_filters = {key: intent.entities[key] for key in ("CATEGORY", "COLOR", "BRAND", "FIT")
                            if intent.entities.get(key)}
        target = visual_target(raw_visual_filtered_candidates) if has_image else product
        historical_name = (
            str(intent.entities.get("PRODUCT", "")) if intent.source == "tier2_full_history" and not has_image else ""
        )
        if historical_name and target and not _matches_product_name(historical_name, target):
            target = None
        if target and context.get("product_id") == str(target.get("_id")):
            # For a selected item, colour is a variant request.
            identity_filters.pop("COLOR", None)
        if target and not has_image and not _passes_filters(target, identity_filters):
            target = None
        if not target and has_image and visual_filtered_candidates:
            return product_list(visual_filtered_candidates[:3], tr("closest_designs")) + "\n" + tr("which_to_check"), "automated"
        if not target:
            results = await search_products(
                client_id,
                historical_name or original_text,
                intent.entities,
                limit=3,
            )
            if historical_name:
                results = [item for item in results if _matches_product_name(historical_name, item)]
            if intent.intent == "product_alternatives" and results:
                target = results[0]
            elif len(results) == 1:
                target = results[0]
            elif len(results) > 1:
                context["reply_product_ids"] = [str(item.get("_id")) for item in results[:3] if item.get("_id")]
                context["last_products"] = context["reply_product_ids"] + [x for x in context.get("last_products", []) if x not in context["reply_product_ids"]][:2]
                return product_list(results), "automated"

        if not target:
            return tr("unmatched_name"), "automated"

        name = target.get("name", "This product")
        # Persist the resolved catalogue item for short follow-up messages.
        target_id = str(target.get("_id", ""))
        if target_id:
            context["product_id"] = target_id
            context["last_products"] = [target_id] + [x for x in context.get("last_products", []) if x != target_id][:4]
        if requested_detail:
            detail = tr(requested_detail)
            value = target.get(requested_detail)
            if value is None:
                attributes = target.get("attributes") or {}
                if isinstance(attributes, dict):
                    value = attributes.get(requested_detail)
            if isinstance(value, str) and value.strip():
                return tr("detail_known", detail=detail, name=name, value=value.strip()), "automated"
            if requested_detail == "lining" and isinstance(value, bool):
                return (tr("lining_yes", name=name) if value else tr("lining_no", name=name)), "automated"
            return tr("detail_missing", detail=detail, name=name), "automated"
        if intent.intent == "product_price":
            return tr("product_price", name=name, price=_display_price(target, language, intent.entities)), "automated"
        if intent.intent in {"product_availability", "product_size"}:
            color = str(intent.entities.get("COLOR") or "")
            available = in_stock_for_size(target, color=color)
            size = intent.entities.get("SIZE")
            if size:
                listed = in_stock_for_size(target, str(size), color)
                return (tr("size_available", size=size.upper(), name=name) if listed else tr("size_unavailable", size=size.upper(), name=name), "automated")
            if available:
                details = []
                sizes = target.get("sizes") or []
                colors = target.get("colors") or []
                if product_variants(target):
                    options = [variant_attributes(v) for v in matching_variants(target, color=color)
                               if variant_quantity(v) > 0]
                    sizes = list(dict.fromkeys(size for size, _ in options if size)) or sizes
                    colors = list(dict.fromkeys(color for _, color in options if color)) or colors
                if intent.intent == "product_size" and not sizes:
                    return tr("sizes_unknown", name=name), "automated"
                if sizes:
                    details.append(tr("sizes_label", value=", ".join(str(x) for x in sizes)))
                if colors:
                    details.append(tr("colors_label", value=", ".join(str(x) for x in colors)))
                suffix = (" " + "; ".join(details) + ".") if details else ""
                availability = tr("item_in_stock", name=name, price=_display_price(target, language, {**intent.entities, "IN_STOCK": True}))
                return f"{availability}{suffix} {tr('offer_photo')}", "automated"
            return (tr("item_out_of_stock", name=name), "automated")
        if intent.intent == "product_color":
            colors = list(target.get("colors") or [])
            variants = product_variants(target)
            if variants:
                variant_colors = [variant_attributes(v)[1] for v in variants]
                if any(variant_colors):
                    colors = list(dict.fromkeys(
                        color for color in variant_colors if color and in_stock_for_size(target, color=color)
                    ))
            requested_color = str(intent.entities.get("COLOR", "")).strip()
            if requested_color:
                has_requested_color = in_stock_for_size(target, color=requested_color)
                if has_requested_color:
                    price = _display_price(target, language, {**intent.entities, "IN_STOCK": True})
                    key = "visual_color_listed" if has_image else "item_in_stock"
                    return tr(key, name=name, color=requested_color, price=price), "automated"
                if colors:
                    return tr("visual_color_alternatives", name=name, color=requested_color, colors=', '.join(colors)), "automated"
                return tr("colors_unknown", name=name), "automated"
            return (tr("available_colors", name=name, colors=', '.join(colors)) if colors else tr("colors_unknown", name=name)), "automated"
        if intent.intent == "product_link":
            link = target.get("product_url", "")
            return (tr("product_link", name=name, link=link) if link else tr("link_missing", name=name), "automated")
        if intent.intent == "product_alternatives":
            results = await search_products(
                client_id,
                f"{name} {target.get('category', '')} similar alternative",
                {"CATEGORY": target["category"]} if target.get("category") else {},
                limit=3,
                exclude_product_id=target_id or None,
            )
            return (product_list(results, tr("other_designs")), "automated") if results else (tr("no_other_designs"), "automated")

    if automation.get("human_handoff_on_unknown", True):
        return handoff_notice(language, "I'm not fully sure about that. I'll connect you with our team so you get the correct answer.")
    return tr("unknown"), "automated"


async def build_response(client_id, intent, product, original_text="", *, visual_candidates=None,
                         visual_filtered_candidates=None, has_image=False, context=None):
    """Answer explicit read-only secondary questions when a product is resolved.
    Never execute secondary purchases, cancellations, or other side effects.
    """
    from dataclasses import replace
    context = {} if context is None else context
    reply, status = await _build_single_response(
        client_id, intent, product, original_text,
        visual_candidates=visual_candidates, visual_filtered_candidates=visual_filtered_candidates,
        has_image=has_image, context=context,
    )
    if status != "automated" or intent.clarification_required or has_image or original_text.startswith("[instagram_attachment:"):
        return reply, status
    read_only = {"product_price", "product_availability", "product_size", "product_color", "product_link",
                 "delivery_query", "delivery_time_query", "payment_query"}
    if intent.intent not in read_only:
        return reply, status
    # The primary response may have resolved a new catalogue item. Never use the
    # previous product if the current result is a list or an unrelated selection.
    target_id = context.get("product_id")
    if context.get("presented_product_ids") and not target_id:
        return reply, status
    if target_id and (not product or str(product.get("_id", "")) != str(target_id)):
        from app.services.product_service import get_product
        product = await get_product(client_id, target_id)
    answers = [reply] if reply else []
    for secondary in list(dict.fromkeys(intent.secondary_intents))[:3]:
        if secondary == intent.intent or secondary not in read_only:
            continue
        if secondary.startswith("product_") and not product:
            continue
        # Availability without a size already supplies a verified price.
        if secondary == "product_price" and intent.intent == "product_availability" and not intent.entities.get("SIZE"):
            continue
        secondary_reply, secondary_status = await _build_single_response(
            client_id, replace(intent, intent=secondary, secondary_intents=[]),
            product, original_text, context=dict(context),
        )
        if secondary_status == "human":
            return "\n".join(answers + ([secondary_reply] if secondary_reply else [])), "human"
        if secondary_reply and secondary_reply not in answers:
            answers.append(secondary_reply)
    return "\n".join(answers), status
