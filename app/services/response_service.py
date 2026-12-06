import re

from app.database.mongo import db
from app.services.customer_language import customer_language, handoff_notice
from app.services.intent import IntentResult, is_broad_catalogue_query, is_catalogue_availability_query, is_product_photo_request
from app.services.semantic_search_service import _passes_filters, in_stock_for_size, search_products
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


def _display_price(product: dict) -> str:
    sale = product.get("sale_price")
    if sale is not None:
        return f"₹{sale:.0f} (was ₹{product.get('price', 0):.0f})"
    return f"₹{product.get('price', 0):.0f}"


def _product_list(results: list[dict], heading="Here are some matching products:"):
    lines = [heading]
    for product in results:
        lines.append(f"• {product.get('name', '')} — {_display_price(product)}")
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
            "available": bool(product.get("stock")) and int(product.get("quantity", 0)) > 0,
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


async def build_response(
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
    visual_candidates = visual_candidates or []
    visual_filtered_candidates = visual_filtered_candidates or []
    context = context or {}

    def visual_target(items: list[dict]):
        if not items:
            return None
        if len(items) == 1:
            return items[0]
        # Only auto-select when the best visual match is clearly ahead. Otherwise
        # show choices rather than risk quoting another design's price.
        if float(items[0].get("visual_similarity", 0)) - float(items[1].get("visual_similarity", 0)) >= app_settings.visual_match_margin:
            return items[0]
        return None

    # If the shop just asked whether the customer wants a photo, treat a short
    # affirmative reply as consent to send the current product image. Require the
    # exact preceding photo question so unrelated "yes" replies do not trigger media.
    recent_messages = context.get("recent_messages") or []
    last_shop_message = next(
        (item for item in reversed(recent_messages) if item.get("role") == "shop"),
        {},
    )
    affirmative_photo_replies = {
        "yes", "yes please", "yeah", "yep", "sure", "okay", "ok",
        "venam", "ayakku", "ayakuo", "send cheyyu",
    }
    if (
        (original_text or "").strip().casefold().strip(" .!?") in affirmative_photo_replies
        and "would you like to see a photo" in str(last_shop_message.get("text", "")).casefold()
        and product
        and product.get("image_url")
    ):
        context["send_product_image"] = True
        context["product_id"] = str(product.get("_id", "")) or context.get("product_id")
        return f"Sure 😊 Here's the photo of {product.get('name', 'this product')}.", "automated"

    # Attachment-only messages can now be matched against indexed catalogue images.
    # If no confident visual match exists, ask for clarification rather than guessing.
    if original_text == "[instagram_attachment:image]":
        target = visual_target(visual_candidates)
        if target:
            context["product_id"] = str(target.get("_id", "")) or context.get("product_id")
            context["last_products"] = [str(target.get("_id", ""))] + [x for x in context.get("last_products", []) if x != str(target.get("_id", ""))]
            return (
                f"This looks closest to {target.get('name', 'this catalogue item')} "
                f"({_display_price(target)}). Is this the design you mean? 😊"
                + (f"\n{target['product_url']}" if target.get("product_url") else ""),
                "automated",
            )
        if visual_candidates:
            return _product_list(visual_candidates[:3], "These are the closest catalogue image matches:") + "\nWhich design do you mean? 😊", "automated"
        return "I received your photo 😊 I couldn't confidently match it to the catalogue. Could you send the product name or post link?", "automated"
    if original_text == "[instagram_attachment:audio]":
        return "I received your voice message 😊 I can’t transcribe voice notes yet. Could you type your question here?", "automated"
    if original_text == "[instagram_attachment:video]":
        return "I received your video 😊 Could you share the product name or post link so I can help with the correct details?", "automated"
    if original_text == "[instagram_attachment:other]":
        return "I received your attachment 😊 Could you type your question or share the product name?", "automated"

    settings = await business_settings(client_id)
    automation = await automation_settings(client_id)
    language = customer_language(original_text, automation.get("language", "English"))
    in_malayalam = language == "Malayalam"
    question = original_text.casefold()
    wants_outfit_advice = bool(re.search(r"\b(?:suggest|recommend)\b[^?.!]*\boutfits?\b", question))
    needs_outfit_preference = wants_outfit_advice and not any(
        intent.entities.get(key) for key in ("CATEGORY", "PRODUCT")
    )
    outfit_question = "What type of outfit would you prefer, for example a dress or a shirt and trousers?"

    async def catalogue_reply(items: list[dict]) -> str:
        heading = "നിങ്ങൾ ചോദിച്ചതിന് യോജിക്കുന്ന ചില ഉൽപ്പന്നങ്ങൾ:" if in_malayalam else "Here are some matching products:"
        fallback = outfit_question if needs_outfit_preference else _product_list(items, heading)
        if not automation.get("llm_enabled", False):
            return fallback
        facts = [
            {
                "name": item.get("name", ""),
                "listed_price": _display_price(item),
                "listed_sizes": item.get("sizes") or [],
                "listed_colours": item.get("colors") or [],
                "in_stock": bool(item.get("stock") and (item.get("quantity") or 0) > 0),
            }
            for item in items[:3]
        ]
        from app.services.response_generation_service import generate_grounded_reply
        try:
            generated = await generate_grounded_reply(
                client_id, original_text, facts,
                tone=automation.get("tone", "Friendly"), language=language,
            )
        except Exception:
            return fallback
        return generated or fallback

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
        return _product_list(visual_candidates[:3], "I found these visually similar catalogue designs:") + "\nWhich one do you mean? 😊", "automated"

    # Tier 3: ask a concise clarification instead of executing a low-confidence guess.
    if intent.clarification_required and not (has_image and visual_filtered_candidates):
        if intent.entities.get("CATEGORY"):
            return "Are you looking for available styles, a particular size, or the price of a specific item?", "automated"
        if intent.needs_context or intent.entities.get("PRODUCT"):
            return "Which item should I check? You can send its name, a photo, or the post link.", "automated"
        return "Could you explain what you’re looking for? I can help with styles, sizes, prices, or delivery.", "automated"

    # Tenant-scoped RAG: retrieve merchant FAQs/policies separately from structured catalogue facts.
    knowledge_intents = {"delivery_query", "delivery_time_query", "return_policy_query", "exchange_policy_query",
                         "payment_query", "location_query", "business_hours_query", "unknown", "product_details"}
    if original_text and intent.intent in knowledge_intents and not requested_detail:
        try:
            from app.services.knowledge_service import retrieve_knowledge
            docs = await retrieve_knowledge(client_id, original_text, limit=3)
            # Conservative relevance gate prevents unrelated FAQ text from becoming an answer.
            if docs and float(docs[0].get("retrieval_score", 0)) >= 0.34:
                automation_cfg = await automation_settings(client_id)
                facts = [{"title": d["title"], "content": d["content"], "category": d.get("category", "faq")} for d in docs[:3]]
                generated = None
                if automation_cfg.get("llm_enabled", False):
                    from app.services.response_generation_service import generate_grounded_reply
                    generated = await generate_grounded_reply(client_id, original_text, facts,
                        tone=automation_cfg.get("tone", "Friendly"), language=language)
                # If generation is disabled/unavailable, use the saved source text directly.
                answer = generated or docs[0]["content"]
                if answer and len(answer) <= 1500:
                    return answer, "automated"
        except Exception:
            # RAG is an enhancement; the existing deterministic response path remains available.
            pass

    if intent.intent == "store_intro":
        return "I’m the shop’s assistant. I can help you find products and check prices, sizes, colours, and availability. What are you looking for?", "automated"
    if intent.intent == "greeting":
        greeting = "നമസ്കാരം 😊 എന്താണ് അന്വേഷിക്കുന്നത്?" if in_malayalam else "Hi 😊 How can I help you today?"
        return greeting, "automated"
    if intent.intent == "thanks":
        thanks = "സന്തോഷം 😊 വേറെ എന്തെങ്കിലും അറിയണമെങ്കിൽ ചോദിക്കാം." if in_malayalam else "You're welcome 😊"
        return thanks, "automated"
    if intent.intent == "goodbye":
        return "Thank you for messaging us 😊 Have a lovely day!", "automated"
    if intent.intent == "human_handoff":
        return handoff_notice(language, "I’ll connect you with the shop team. They’ll reply here.")
    if intent.intent == "location_query":
        return location or "The shop location hasn’t been added yet. You can ask our team to confirm it.", "automated"
    if intent.intent == "delivery_query":
        if delivery:
            return delivery, "automated"
        missing_delivery = (
            "ആ സ്ഥലത്തേക്ക് ഡെലിവറി ഉണ്ടോ എന്ന് ഇപ്പോൾ ഉറപ്പാക്കാൻ കഴിയുന്നില്ല."
            if in_malayalam else "Please message us for delivery details."
        )
        return missing_delivery, "automated"
    if intent.intent == "delivery_time_query":
        delivery_time = settings.get("delivery_time", "") or settings.get("estimated_delivery", "")
        if delivery_time:
            estimate = (
                f"ഡെലിവറിക്ക് സാധാരണ എടുക്കുന്ന സമയം: {delivery_time}. 😊"
                if in_malayalam else f"Our listed delivery estimate is {delivery_time}. 😊"
            )
            return estimate, "automated"
        return "I don’t have a confirmed delivery estimate. You can ask our team to check it for your area.", "automated"
    if intent.intent == "business_hours_query":
        if business_hours:
            # Common shorthand entered in dashboards: 9-9 means 9 AM to 9 PM.
            if business_hours.lower().replace(" ", "") in {"9-9", "9–9", "9to9"}:
                business_hours = "9 AM to 9 PM"
            hours = (
                f"കടയുടെ പ്രവർത്തന സമയം: {business_hours}. 😊"
                if in_malayalam else f"Our working hours are {business_hours}. 😊"
            )
            return hours, "automated"
        return "Our working hours haven't been added here yet. Please message the shop directly and the team will confirm. 😊", "automated"

    if intent.intent in {"return_request", "exchange_request", "return_policy_query", "exchange_policy_query"}:
        policy_key = "return_policy" if intent.intent in {"return_request", "return_policy_query"} else "exchange_policy"
        policy = str(settings.get(policy_key, "") or "").strip()
        if policy and intent.intent in {"return_policy_query", "exchange_policy_query"}:
            return policy, "automated"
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
            options = (
                f"പണം അടയ്ക്കാനുള്ള മാർഗങ്ങൾ: {methods}"
                if in_malayalam else f"Our listed payment options are: {methods}"
            )
            return options, "automated"
        return handoff_notice(language, "I'll connect you with our team to confirm the available payment methods. 😊")
    if intent.intent == "discount_inquiry":
        return handoff_notice(language, "I'll connect you with our team to confirm any current offers or discounts. 😊")

    if not requested_detail and intent.intent in {"product_inquiry", "product_details", "media_product_identification", "product_comparison"}:
        image_request = is_product_photo_request(original_text)
        photo_target = None
        if image_request and product and product.get("image_url") and _passes_filters(product, intent.entities):
            photo_target = product
        if not photo_target and has_image and not visual_candidates:
            return "I couldn't confidently match the photo to a catalogue item. Could you share a clearer photo or the product/post link? 😊", "automated"
        if not photo_target and has_image and visual_candidates and not visual_filtered_candidates:
            return _product_list(visual_candidates[:3], "These are the closest visual matches, but they don't match every detail in your message:") + "\nWhich one should I check? 😊", "automated"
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
            reply = (
                f"{name} എന്ന ഉൽപ്പന്നത്തിന്റെ ഫോട്ടോ അയക്കാം 😊"
                if in_malayalam else f"Sure 😊 I'll send you the photo of {name} now."
            )
            return reply, "automated"
        if results:
            return _product_list(results, "Here are the closest catalogue matches:") + "\nPlease tell me which one you mean, and I'll check its details.", "automated"
        return "Could you share the product name or post link so I can find the right item? 😊", "automated"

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
                return _product_list(matches, f"Available in size {size}:"), "automated"
            return f"I couldn’t find an in-stock match in size {size}. Would you like me to check another size?", "automated"

    if intent.intent == "product_search" or catalogue_availability:
        if needs_outfit_preference and not (automation.get("llm_enabled") or has_image):
            return outfit_question, "automated"
        # Broad "what do you sell?" questions should list the shop's active catalogue,
        # not try to keyword-match generic words against the currently selected product.
        if is_broad_catalogue_query(original_text) and not has_image:
            cursor = db().products.find({"client_id": client_id, "active": {"$ne": False}}).limit(8)
            all_products = [item async for item in cursor]
            if all_products:
                context["reply_product_ids"] = [str(item.get("_id")) for item in all_products[:3] if item.get("_id")]
                heading = (
                    "ഞങ്ങളുടെ കടയിലെ ചില ഉൽപ്പന്നങ്ങൾ 😊"
                    if in_malayalam else "Here are some products available in our store 😊"
                )
                return _product_list(all_products, heading), "automated"
            return "We're updating our catalogue at the moment 😊 Please tell me what type of clothing you're looking for, and I'll check for you.", "automated"
        if has_image and not visual_candidates:
            return "I couldn't confidently match the photo to a catalogue item. Could you share a clearer photo or the product/post link? 😊", "automated"
        if has_image and visual_candidates and not visual_filtered_candidates:
            return _product_list(visual_candidates[:3], "These are the closest visual matches:") + "\nWould you like details about one of these? 😊", "automated"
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
            return await catalogue_reply(results), "automated"
        if is_more:
            context["last_search_offset"] = 0
            return "That's all the matching products I found for those filters 😊 Would you like to change the colour, size or budget?", "automated"
        # Explicitly relax only the budget constraint when no exact result exists; never silently change filters.
        max_price = search_entities.get("MAX_PRICE", search_entities.get("PRICE"))
        if max_price is not None and not has_image:
            relaxed = {k: v for k, v in search_entities.items() if k not in {"MAX_PRICE", "PRICE"}}
            alternatives = await search_products(client_id, search_query, relaxed, limit=3)
            price_ceiling = float(max_price)
            alternatives = [p for p in alternatives if float(p.get("sale_price") or p.get("price", 0) or 0) > price_ceiling]
            if alternatives:
                context["last_search_query"] = search_query
                context["last_search_entities"] = relaxed
                context["last_search_offset"] = len(alternatives)
                return (f"I couldn't find an exact match under ₹{price_ceiling:.0f}. These options are above that budget, so you can decide whether to consider them:\n" + _product_list(alternatives)), "automated"

        if catalogue_availability:
            reply = (
                "നിങ്ങൾ ചോദിച്ച ഇനം സ്റ്റോക്കിൽ കണ്ടെത്താനായില്ല. വേറൊരു നിറമോ മോഡലോ നോക്കട്ടേ?"
                if in_malayalam else "I couldn’t find any in-stock matches in the catalogue. Would you like to try another style?"
            )
            return reply, "automated"
        if needs_outfit_preference:
            return outfit_question, "automated"
        return "I couldn't find a matching item in the catalogue. Would you like to try another product, colour or size? 😊", "automated"

    if requested_detail or intent.intent in {"product_price", "product_availability", "product_size", "product_color", "product_link", "product_alternatives"}:
        # With an image, do not silently fall back to an unrelated lexical match.
        # The visual candidate set must establish the design before quoting its data.
        if has_image and not visual_candidates and intent.entities.get("COLOR"):
            requested_color = str(intent.entities.get("COLOR")).strip()
            return f"I couldn't confidently match the photo to a catalogue design, so I can't confirm whether this style comes in {requested_color}. Could you share a clearer photo or the product/post link? 😊", "automated"
        if has_image and not visual_candidates:
            return "I couldn't confidently match the photo to a catalogue design, so I don't want to guess its price or availability. Could you share a clearer photo or the product/post link? 😊", "automated"
        # For image + text, visual candidates establish the style first; explicit
        # text attributes (for example COLOR=blue) filter those candidates.
        if has_image and intent.entities.get("COLOR") and not visual_filtered_candidates and visual_candidates:
            requested_color = str(intent.entities.get("COLOR")).strip()
            return f"I couldn't find this same or a visually similar design in {requested_color} right now. Would you like to see the closest available designs? 😊", "automated"
        if has_image and not visual_filtered_candidates and visual_candidates and any(
            intent.entities.get(key) is not None for key in ("SIZE", "PRICE", "MIN_PRICE", "MAX_PRICE")
        ):
            return "I found visually similar designs, but none matched all the size/budget details you mentioned. Would you like to see the closest designs instead? 😊", "automated"

        # An explicitly named new category (e.g. "shirt undo?" after discussing jeans)
        # overrides the old conversation product. Never answer about the previous item.
        identity_filters = {key: intent.entities[key] for key in ("CATEGORY", "COLOR", "BRAND", "FIT")
                            if intent.entities.get(key)}
        target = visual_target(visual_filtered_candidates) if has_image else product
        if target and not has_image and not _passes_filters(target, identity_filters):
            target = None
        if not target and has_image and visual_filtered_candidates:
            return _product_list(visual_filtered_candidates[:3], "These are the closest matching designs:") + "\nWhich one should I check? 😊", "automated"
        if not target:
            results = await search_products(
                client_id,
                original_text,
                intent.entities,
                limit=3,
            )
            if intent.intent == "product_alternatives" and results:
                target = results[0]
            elif len(results) == 1:
                target = results[0]
            elif len(results) > 1:
                context["reply_product_ids"] = [str(item.get("_id")) for item in results[:3] if item.get("_id")]
                context["last_products"] = context["reply_product_ids"] + [x for x in context.get("last_products", []) if x not in context["reply_product_ids"]][:2]
                return _product_list(results), "automated"

        if not target:
            return "I couldn't find a matching product in the catalogue. Could you share the product name or post link? 😊", "automated"

        name = target.get("name", "This product")
        # Persist the resolved catalogue item for short follow-up messages.
        target_id = str(target.get("_id", ""))
        if target_id:
            context["product_id"] = target_id
            context["last_products"] = [target_id] + [x for x in context.get("last_products", []) if x != target_id][:4]
        if requested_detail:
            value = target.get(requested_detail)
            if value is None:
                attributes = target.get("attributes") or {}
                if isinstance(attributes, dict):
                    value = attributes.get(requested_detail)
            if isinstance(value, str) and value.strip():
                return f"Listed {requested_detail} for {name}: {value.strip()}.", "automated"
            if requested_detail == "lining" and isinstance(value, bool):
                return (f"{name} has lining." if value else f"{name} has no lining."), "automated"
            return f"The catalogue doesn’t specify the {requested_detail} for {name}. You can ask our team to confirm it.", "automated"
        if intent.intent == "product_price":
            return f"{name} is {_display_price(target)}.", "automated"
        if intent.intent in {"product_availability", "product_size"}:
            available = bool(target.get("stock")) and int(target.get("quantity", 0)) > 0
            size = intent.entities.get("SIZE")
            if size:
                listed = in_stock_for_size(target, str(size), str(intent.entities.get("COLOR") or ""))
                return (f"Yes 😊 {size.upper()} is available for {name}." if listed else f"Sorry, {size.upper()} is not listed as available for {name}.", "automated")
            if intent.intent == "product_size" and not target.get("sizes"):
                return f"The catalogue doesn't list sizes for {name}.", "automated"
            if available:
                details = []
                if target.get("sizes"):
                    details.append("sizes: " + ", ".join(str(x) for x in target.get("sizes", [])))
                if target.get("colors"):
                    details.append("colours: " + ", ".join(str(x) for x in target.get("colors", [])))
                suffix = (" Available " + "; ".join(details) + ".") if details else ""
                return (f"Yes 😊 {name} is available for {_display_price(target)}.{suffix} Would you like to see a photo?", "automated")
            return (f"Sorry, {name} is currently out of stock.", "automated")
        if intent.intent == "product_color":
            colors = target.get("colors", [])
            requested_color = str(intent.entities.get("COLOR", "")).strip()
            if has_image and requested_color:
                has_requested_color = requested_color.lower() in [str(c).lower() for c in colors]
                if has_requested_color:
                    return f"Yes 😊 A visually similar design, {name}, is listed in {requested_color}. {_display_price(target)}.", "automated"
                if colors:
                    return f"I couldn't confirm {name} in {requested_color}. Listed colours are: {', '.join(colors)}.", "automated"
                return f"I don't have colour information listed for {name}.", "automated"
            return (f"Available colours for {name}: {', '.join(colors)}." if colors else f"I don't have colour information listed for {name}."), "automated"
        if intent.intent == "product_link":
            link = target.get("product_url", "")
            return (f"Sure 😊 Here is the link for {name}: {link}" if link else f"I don't have a product link listed for {name}.", "automated")
        if intent.intent == "product_alternatives":
            results = await search_products(
                client_id,
                f"{name} {target.get('category', '')} similar alternative",
                {"CATEGORY": target["category"]} if target.get("category") else {},
                limit=3,
                exclude_product_id=target_id or None,
            )
            return (_product_list(results, "Here are some other designs:"), "automated") if results else ("I couldn't find another matching design in the catalogue.", "automated")

    if automation.get("human_handoff_on_unknown", True):
        return handoff_notice(language, "I'm not fully sure about that. I'll connect you with our team so you get the correct answer.")
    return "I'm not fully sure about that. Please send the product name or post.", "automated"
