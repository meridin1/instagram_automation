from datetime import datetime, timedelta, timezone
import asyncio
import logging
import time
import uuid
from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError
from app.database.mongo import db
from app.services.product_service import get_product
from app.services.ai_orchestrator import understand
from app.services.response_service import build_response
from app.services.instagram_service import InstagramService
from app.services.instagram_oauth_service import current_instagram_token
from app.services.client_meta_config_service import get_client_meta_config
from app.services.secret_service import account_access_token
from app.services.usage_service import record_message, reserve_message_rate, data_limit_reached

logger = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc)


async def get_or_create_conversation(client_id, sender_id, product_id=None, instagram_account_id=None):
    database = db()
    convo = await database.conversations.find_one({"client_id": client_id, "sender_id": sender_id})
    if convo:
        updates = {"updated_at": now()}
        context = dict(convo.get("context", {}))
        if product_id:
            context["product_id"] = product_id
        updates["context"] = context
        if instagram_account_id:
            updates["instagram_account_id"] = instagram_account_id
        await database.conversations.update_one({"_id": convo["_id"], "client_id": client_id}, {"$set": updates})
        return await database.conversations.find_one({"_id": convo["_id"], "client_id": client_id})

    doc = {
        "client_id": client_id,
        "sender_id": sender_id,
        "instagram_account_id": instagram_account_id,
        "status": "active",
        "automation_enabled": True,
        "context": {"product_id": product_id, "last_products": [], "language": None},
        "created_at": now(),
        "updated_at": now(),
    }
    result = await database.conversations.insert_one(doc)
    return await database.conversations.find_one({"_id": result.inserted_id, "client_id": client_id})


async def _resolve_source_product(client_id: str, source_id: str | None):
    if not source_id:
        return None
    mapping = await db().product_mappings.find_one({"client_id": client_id, "instagram_media_id": source_id})
    if not mapping:
        return None
    return await get_product(client_id, mapping["product_id"])


async def _process_inbound_unlocked(
    client_id: str,
    sender_id: str,
    text: str,
    instagram_account_id: str | None = None,
    product_id: str | None = None,
    source_type: str = "dm",
    source_id: str | None = None,
    send_to_instagram: bool = False,
    external_message_id: str | None = None,
    image_url: str | None = None,
    fragments: list[dict] | None = None,
):
    database = db()
    client_doc = await database.clients.find_one({"_id": ObjectId(client_id)})
    if not client_doc or client_doc.get("active") is False:
        return {"status": "client_disabled", "reply": None}

    if external_message_id:
        existing = await database.messages.find_one({
            "client_id": client_id,
            "external_message_id": external_message_id,
        })
        if existing:
            previous_reply = await database.messages.find_one({
                "client_id": client_id,
                "conversation_id": existing.get("conversation_id"),
                "reply_to_external_message_id": external_message_id,
            })
            if previous_reply:
                # Retry only an explicitly failed send. A pending send may have
                # reached Meta before a network timeout, so retrying it blindly
                # could send the customer a duplicate message.
                if previous_reply.get("delivery_status") == "failed" and send_to_instagram:
                    retry_convo = await database.conversations.find_one({
                        "_id": existing.get("conversation_id"), "client_id": client_id,
                    })
                    retry_account_query = {"client_id": client_id, "active": True}
                    if retry_convo and retry_convo.get("instagram_account_id"):
                        try:
                            retry_account_query["_id"] = ObjectId(retry_convo["instagram_account_id"])
                        except Exception:
                            retry_account_query["_id"] = None
                    retry_account = await database.instagram_accounts.find_one(retry_account_query)
                    if not retry_account or not retry_convo:
                        raise RuntimeError("Cannot retry failed Instagram reply: active account or conversation is unavailable")
                    if retry_account and retry_convo:
                        reply_filter = {"_id": previous_reply["_id"], "client_id": client_id}
                        await database.messages.update_one(
                            reply_filter,
                            {"$set": {"delivery_status": "pending", "delivery_updated_at": now()}},
                        )
                        try:
                            retry_result = await InstagramService().send_text(
                                retry_account["instagram_user_id"],
                                await current_instagram_token(retry_account),
                                retry_convo["sender_id"],
                                previous_reply["text"],
                                await get_client_meta_config(client_id),
                            )
                        except Exception as exc:
                            await database.messages.update_one(
                                reply_filter,
                                {"$set": {"delivery_status": "failed", "delivery_error": str(exc)[:500],
                                          "delivery_updated_at": now()}},
                            )
                            raise
                        await database.messages.update_one(
                            {"_id": previous_reply["_id"], "client_id": client_id},
                            {"$set": {
                                "delivery_status": "sent",
                                "meta_message_id": retry_result.get("message_id") if isinstance(retry_result, dict) else None,
                                "delivery_error": None,
                                "delivery_updated_at": now(),
                            }},
                        )
                        return {"status": "duplicate_retried", "reply": previous_reply["text"]}
                return {"status": "duplicate", "reply": None}
            # An inbound event may have been stored before processing crashed.
            # Continue processing it; the unique external-message index protects
            # the original inbound record from being inserted twice.


    rate = int(client_doc.get("rate_limit_per_minute", 60) or 60)
    if not await reserve_message_rate(client_id, rate):
        return {"status": "rate_limited", "reply": None}
    if await data_limit_reached(client_id, client_doc):
        return {"status": "data_limit_reached", "reply": None}

    for fragment in fragments or [{"text": text}]:
        await record_message(client_id, "inbound", fragment["text"])
    source_product = await _resolve_source_product(client_id, source_id)
    convo = await get_or_create_conversation(client_id, sender_id, product_id or (str(source_product["_id"]) if source_product else None), instagram_account_id=instagram_account_id)

    async def save_inbound(document: dict):
        if not fragments:
            await database.messages.insert_one(document)
            return
        for position, fragment in enumerate(fragments):
            fragment_doc = {
                **document, "text": fragment["text"],
                "external_message_id": fragment["id"],
                "created_at": document["created_at"] + timedelta(microseconds=position),
            }
            await database.messages.update_one(
                {"client_id": client_id, "external_message_id": fragment["id"]},
                {"$setOnInsert": fragment_doc},
                upsert=True,
            )

    if not convo.get("automation_enabled", True) or not client_doc.get("automation_enabled", True):
        await database.conversations.update_one({"_id": convo["_id"], "client_id": client_id}, {"$set": {"status": "human", "automation_enabled": False, "updated_at": now()}})
        await save_inbound({
            "conversation_id": convo["_id"], "client_id": client_id, "direction": "inbound",
            "sender_id": sender_id, "text": text, "source_type": source_type, "source_id": source_id,
            "external_message_id": external_message_id, "intent": "human_handoff", "intent_source": "rules", "created_at": now(),
        })
        return {"status": "human", "reply": None, "intent": "human_handoff", "conversation_id": str(convo["_id"])}

    context = dict(convo.get("context", {}))
    # These are one-message delivery instructions. Clear any stale values before
    # understanding this inbound message so an earlier photo/catalogue request
    # cannot cause an image to be resent after a greeting or unrelated question.
    context.pop("send_product_image", None)
    context.pop("reply_product_ids", None)
    # Add a short, tenant/conversation-scoped window so follow-ups like "what about blue?"
    # can be interpreted without sending an unbounded conversation transcript.
    history_cursor = database.messages.find(
        {"client_id": client_id, "conversation_id": convo["_id"]},
        {"direction": 1, "text": 1, "intent": 1, "created_at": 1},
    ).sort("created_at", -1).limit(8)
    history = [m async for m in history_cursor]
    history.reverse()
    context["recent_messages"] = [
        {"role": "customer" if m.get("direction") == "inbound" else "shop", "text": str(m.get("text", ""))[:500], "intent": m.get("intent")}
        for m in history
    ]
    # Reuse the last product selected in this conversation so short follow-ups
    # like "Price?", "image ayakuo", and "ithinte size?" do not require the
    # customer to repeat the product name in every message.
    last_products = context.get("last_products") or []
    context_product_id = (
        product_id
        or context.get("product_id")
        or (str(source_product["_id"]) if source_product else None)
        or (str(last_products[0]) if last_products else None)
    )
    product = await get_product(client_id, context_product_id)

    automation = await database.automation_settings.find_one({"client_id": client_id}) or {}

    # Text understanding and image embedding run concurrently. The visual path is
    # CLIP similarity retrieval only; it does not ask an LLM to describe the image.
    visual_vector_task = None
    if image_url:
        from app.services.visual_search_service import image_url_embedding
        visual_vector_task = image_url_embedding(image_url, meta_only=True)

    inference_started = time.monotonic()
    if visual_vector_task is not None:
        intent, visual_vector = await asyncio.gather(
            understand(text, product, context, bool(automation.get("llm_enabled", False)), client_id=client_id),
            visual_vector_task,
        )
    else:
        intent = await understand(text, product, context, bool(automation.get("llm_enabled", False)), client_id=client_id)
        visual_vector = None
    inference_latency_ms = int((time.monotonic() - inference_started) * 1000)

    visual_candidates = []
    visual_filtered_candidates = []
    if visual_vector:
        from app.services.visual_search_service import search_by_embedding
        from app.services.semantic_search_service import _passes_filters
        # First retrieve visually similar designs, then apply text attributes such as
        # colour/size/budget. This supports "ithinte blue color undo?" correctly.
        visual_candidates = await search_by_embedding(client_id, visual_vector, {}, limit=8)
        visual_filtered_candidates = [
            item for item in visual_candidates if _passes_filters(item, intent.entities)
        ]

    inbound_doc = {
        "conversation_id": convo["_id"],
        "client_id": client_id,
        "direction": "inbound",
        "sender_id": sender_id,
        "text": text,
        "source_type": source_type,
        "source_id": source_id,
        "external_message_id": external_message_id,
        "intent": intent.intent,
        "intent_confidence": intent.confidence,
        "intent_source": intent.source,
        "entities": intent.entities,
        "has_image": bool(image_url),
        "visual_match_count": len(visual_filtered_candidates),
        "secondary_intents": intent.secondary_intents,
        "needs_context": intent.needs_context,
        "clarification_required": intent.clarification_required,
        "created_at": now(),
    }
    try:
        await save_inbound(inbound_doc)
    except Exception:
        if not fragments and external_message_id and await database.messages.find_one({
            "client_id": client_id, "external_message_id": external_message_id,
        }):
            # Existing inbound record from a prior failed attempt; continue.
            pass
        else:
            raise

    response_started = time.monotonic()
    reply, status = await build_response(
        client_id, intent, product, text,
        visual_candidates=visual_candidates,
        visual_filtered_candidates=visual_filtered_candidates,
        has_image=bool(image_url),
        context=context,
    )
    # build_response may resolve a product through catalogue search. Reload it
    # from the conversation context so a requested photo can be sent after text.
    context_product_id = context.get("product_id") or context_product_id
    if context_product_id and (not product or str(product.get("_id")) != str(context_product_id)):
        product = await get_product(client_id, context_product_id)
    response_latency_ms = int((time.monotonic() - response_started) * 1000)
    logger.info(
        "Instagram reply prepared: client_id=%s conversation_id=%s event_id=%s "
        "intent=%s source=%s outcome=%s inference_ms=%s response_ms=%s",
        client_id, convo["_id"], external_message_id, intent.intent, intent.source,
        status, inference_latency_ms, response_latency_ms,
    )
    try:
        await database.ai_evaluation_events.insert_one({
            "client_id": client_id, "conversation_id": convo["_id"], "event": "message_processed",
            "intent": intent.intent, "intent_source": intent.source, "intent_confidence": float(intent.confidence),
            "has_image": bool(image_url), "outcome": status,
            "catalogue_match_count": len(visual_filtered_candidates),
            "inference_latency_ms": inference_latency_ms, "response_latency_ms": response_latency_ms,
            "reply_length": len(reply or ""), "customer_text": str(text or "")[:500], "reply_text": str(reply or "")[:1000], "created_at": now(),
        })
    except Exception:
        # Telemetry must never prevent a valid customer reply from being sent.
        pass

    context["product_id"] = context_product_id
    context["last_intent"] = intent.intent
    context["last_entities"] = intent.entities
    context["last_customer_message"] = text[:500]
    context["language"] = "Manglish" if intent.source in {"llm", "tier2_llm"} and intent.entities.get("language") == "Manglish" else context.get("language")
    if product:
        context["last_products"] = [str(product["_id"])] + [x for x in context.get("last_products", []) if x != str(product["_id"])][:4]

    outbound_result = await database.messages.insert_one({
        "conversation_id": convo["_id"],
        "client_id": client_id,
        "direction": "outbound",
        "sender_id": "meridin",
        "text": reply,
        "reply_to_external_message_id": external_message_id,
        "delivery_status": "pending" if send_to_instagram else "sent",
        "created_at": now(),
    })
    outbound_message_id = outbound_result.inserted_id
    await record_message(client_id, "outbound", reply)

    await database.conversations.update_one(
        {"_id": convo["_id"], "client_id": client_id},
        {"$set": {
            "updated_at": now(),
            "status": "human" if status == "human" else "active",
            "automation_enabled": status != "human",
            "context": context,
        }},
    )

    result = {
        "status": status,
        "reply": reply,
        "intent": intent.intent,
        "intent_confidence": intent.confidence,
        "intent_source": intent.source,
        "entities": intent.entities,
        "has_image": bool(image_url),
        "visual_matches": [
            {"product_id": str(item.get("_id")), "similarity": item.get("visual_similarity")}
            for item in visual_filtered_candidates[:5]
        ],
        "secondary_intents": intent.secondary_intents,
        "needs_context": intent.needs_context,
        "clarification_required": intent.clarification_required,
        "conversation_id": str(convo["_id"]),
    }

    # Send the acknowledgement even when this reply triggers human handover.
    # The conversation remains marked as human, but the customer still receives the message.
    if send_to_instagram:
        account_query = {"client_id": client_id, "active": True}
        if instagram_account_id:
            try:
                account_query["_id"] = ObjectId(instagram_account_id)
            except Exception:
                account_query["_id"] = None
        account = await database.instagram_accounts.find_one(account_query)
        if not account:
            await database.messages.update_one(
                {"_id": outbound_message_id, "client_id": client_id},
                {"$set": {"delivery_status": "failed", "delivery_error": "No active Instagram account"}},
            )
            raise RuntimeError("No active Instagram account is connected for this client")
        instagram_service = InstagramService()
        meta_config = await get_client_meta_config(client_id)
        try:
            meta = await instagram_service.send_text(
                account["instagram_user_id"],
                await current_instagram_token(account),
                sender_id,
                reply,
                meta_config,
            )
        except Exception as exc:
            await database.messages.update_one(
                {"_id": outbound_message_id, "client_id": client_id},
                {"$set": {"delivery_status": "failed", "delivery_error": str(exc)[:500], "delivery_updated_at": now()}},
            )
            raise
        await database.messages.update_one(
            {"_id": outbound_message_id, "client_id": client_id},
            {"$set": {
                "delivery_status": "sent",
                "meta_message_id": meta.get("message_id") if isinstance(meta, dict) else None,
                "delivery_error": None,
                "delivery_updated_at": now(),
            }},
        )
        logger.info(
            "Instagram reply sent: client_id=%s conversation_id=%s event_id=%s outcome=%s",
            client_id, convo["_id"], external_message_id, status,
        )
        result["meta"] = meta
        if status == "human":
            return result

        # Send the matched product photo after its text reply. Prefer a text-matched
        # product; for image-only DMs, send a photo only for a confident visual match.
        # For catalogue browsing, send up to three product photos after the text list.
        # For a single product question/image request, send only the resolved product photo.
        outgoing_products = []
        # A single-product photo is sent only when response_service explicitly
        # marked this turn as a photo request/confirmation. Catalogue search
        # results may independently provide reply_product_ids for previews.
        should_send_product_image = bool(context.pop("send_product_image", False))
        reply_product_ids = context.pop("reply_product_ids", [])
        if reply_product_ids:
            for reply_product_id in reply_product_ids[:3]:
                candidate = await get_product(client_id, reply_product_id)
                if candidate and candidate.get("image_url"):
                    outgoing_products.append(candidate)
        elif should_send_product_image and product and product.get("image_url"):
            outgoing_products = [product]
        if not outgoing_products and image_url and visual_candidates:
            from app.core.config import settings
            top = visual_candidates[0]
            second_score = float(visual_candidates[1].get("visual_similarity", 0)) if len(visual_candidates) > 1 else 0.0
            top_score = float(top.get("visual_similarity", 0))
            if top_score >= settings.visual_similarity_threshold and (len(visual_candidates) == 1 or top_score - second_score >= settings.visual_match_margin) and top.get("image_url"):
                outgoing_products = [top]
        if outgoing_products:
            image_results = []
            for outgoing_product in outgoing_products[:3]:
                image_message = await database.messages.insert_one({
                    "conversation_id": convo["_id"],
                    "client_id": client_id,
                    "direction": "outbound",
                    "sender_id": "meridin",
                    "text": "[instagram_attachment:image]",
                    "delivery_status": "pending",
                    "created_at": now(),
                })
                image_filter = {"_id": image_message.inserted_id, "client_id": client_id}
                try:
                    image_result = await instagram_service.send_image(
                        account["instagram_user_id"],
                        await current_instagram_token(account),
                        sender_id,
                        outgoing_product["image_url"],
                        meta_config,
                    )
                except Exception as exc:
                    await database.messages.update_one(
                        image_filter,
                        {"$set": {"delivery_status": "failed", "delivery_error": str(exc)[:500],
                                  "delivery_updated_at": now()}},
                    )
                    logger.exception("Could not send product image: client_id=%s", client_id)
                    image_results.append({"product_id": str(outgoing_product.get("_id")), "error": "image_send_failed"})
                    continue
                await database.messages.update_one(
                    image_filter,
                    {"$set": {"delivery_status": "sent",
                              "meta_message_id": image_result.get("message_id") if isinstance(image_result, dict) else None,
                              "delivery_updated_at": now()}},
                )
                image_results.append({"product_id": str(outgoing_product.get("_id")), "result": image_result})
            result["meta_images"] = image_results
            result["product_image_sent"] = any("error" not in item for item in image_results)

    return result


async def list_conversations(client_id: str, status: str | None = None):
    database = db()
    query = {"client_id": client_id}
    if status:
        query["status"] = status
    docs = await database.conversations.find(query).sort("updated_at", -1).limit(100).to_list(length=100)
    try:
        async with asyncio.timeout(3):
            await _resolve_sender_usernames(database, client_id, docs)
    except (TimeoutError, PyMongoError, RuntimeError, ValueError):
        logger.warning("Instagram usernames could not be refreshed for workspace %s", client_id)
    return [serialize_conversation(doc) for doc in docs]


async def _resolve_sender_usernames(database, client_id: str, docs: list[dict]):
    checked_at = now()
    candidates = []
    for doc in docs:
        account_id = doc.get("instagram_account_id")
        sender_id = str(doc["sender_id"])
        retry_at = doc.get("sender_username_retry_at")
        if not ObjectId.is_valid(account_id) or not (sender_id.isascii() and sender_id.isdigit()):
            continue
        if retry_at and retry_at.replace(tzinfo=retry_at.tzinfo or timezone.utc) > checked_at:
            continue
        candidates.append((doc, ObjectId(account_id)))
    if not candidates:
        return

    accounts = {
        account["_id"]: account
        async for account in database.instagram_accounts.find({
            "_id": {"$in": list({account_id for _, account_id in candidates})},
            "client_id": client_id,
            "active": True,
        })
    }
    eligible = [(doc, accounts[account_id]) for doc, account_id in candidates if account_id in accounts][:6]
    if not eligible:
        return

    config = await get_client_meta_config(client_id)
    service = InstagramService()

    async def resolve(doc, account):
        selector = {
            "_id": doc["_id"],
            "client_id": client_id,
            "instagram_account_id": doc["instagram_account_id"],
            "sender_id": doc["sender_id"],
        }
        # Reserve a lookup window atomically across concurrent dashboard refreshes.
        retry_after = checked_at + timedelta(hours=1)
        claimed = await database.conversations.update_one(
            {**selector, "$or": [
                {"sender_username_retry_at": None},
                {"sender_username_retry_at": {"$lte": checked_at}},
            ]},
            {"$set": {"sender_username_retry_at": retry_after}},
        )
        if not claimed.matched_count:
            return
        try:
            token = account_access_token(account)
        except RuntimeError:
            return
        username = await service.get_sender_username(str(doc["sender_id"]), token, config)
        if username:
            await database.conversations.update_one(
                selector,
                {"$set": {
                    "sender_username": username,
                    "sender_username_retry_at": checked_at + timedelta(days=7),
                }},
            )
            doc["sender_username"] = username

    results = await asyncio.gather(
        *(resolve(doc, account) for doc, account in eligible),
        return_exceptions=True,
    )
    if any(isinstance(result, Exception) for result in results):
        logger.warning("Some Instagram usernames could not be refreshed for workspace %s", client_id)


def serialize_conversation(doc):
    return {
        "id": str(doc["_id"]),
        "sender_id": doc["sender_id"],
        "sender_username": doc.get("sender_username"),
        "status": doc.get("status", "active"),
        "automation_enabled": doc.get("automation_enabled", True),
        "context": doc.get("context", {}),
        "created_at": doc.get("created_at"),
        "updated_at": doc.get("updated_at"),
    }


# A MongoDB-backed lease serializes a customer's messages across application
# workers/instances. The lease expires automatically if a worker crashes.
async def process_inbound(*, client_id: str, sender_id: str, batch_id=None, **kwargs):
    database = db()
    lock_key = f"{client_id}:{sender_id}"
    owner = uuid.uuid4().hex
    acquired = False
    deadline = time.monotonic() + 35

    while not acquired:
        current = now()
        try:
            lock_doc = await database.conversation_locks.find_one_and_update(
                {
                    "_id": lock_key,
                    "$or": [
                        {"lease_until": {"$lte": current}},
                        {"lease_until": {"$exists": False}},
                    ],
                },
                {"$set": {
                    "owner": owner,
                    "lease_until": current + __import__("datetime").timedelta(seconds=120),
                    "updated_at": current,
                }},
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
            acquired = bool(lock_doc and lock_doc.get("owner") == owner)
        except DuplicateKeyError:
            acquired = False

        if not acquired:
            if time.monotonic() >= deadline:
                raise TimeoutError("Timed out waiting for conversation processing lock")
            await asyncio.sleep(0.1)

    try:
        if batch_id is not None:
            done = await database.instagram_text_batches.find_one(
                {"_id": batch_id, "client_id": client_id, "result_status": {"$exists": True}},
                {"result_status": 1},
            )
            if done:
                return {"status": done["result_status"], "reply": None}
        result = await _process_inbound_unlocked(
            client_id=client_id, sender_id=sender_id, **kwargs
        )
        if batch_id is not None:
            await database.instagram_text_batches.update_one(
                {"_id": batch_id, "client_id": client_id},
                {"$set": {"result_status": result["status"]}},
            )
        return result
    finally:
        await database.conversation_locks.delete_one({"_id": lock_key, "owner": owner})
