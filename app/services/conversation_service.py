from datetime import datetime, timedelta, timezone
import asyncio
from app.services.customer_language import handoff_notice
from app.services.handover import cancel_pending_replies, expire_handover, mode, ownership, route
import logging
import time
import uuid
from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError
from app.core.config import settings
from app.database.mongo import db
from app.services.client_access import automation_access_allowed
from app.services.product_service import get_product
from app.services.ai_orchestrator import understand
from app.services.response_service import build_response
from app.services.instagram_service import InstagramService
from app.services.client_meta_config_service import get_client_meta_config
from app.services.secret_service import account_access_token
from app.services.instagram_delivery import deliver_reply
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
    product = await get_product(client_id, mapping["product_id"])
    return product if product and product.get("active") is not False else None


async def _conversation_history(database, client_id: str, conversation_id, current_ids: list[str], *, full: bool):
    query = {"client_id": client_id, "conversation_id": conversation_id}
    query["$or"] = [{"direction": "inbound"}, {"delivery_status": {"$nin": ["pending", "failed", "sending", "cancelled"]}}]
    if current_ids:
        # A retried inbound message may already be persisted. Send the current
        # input once, through the model's message field.
        query["external_message_id"] = {"$nin": current_ids}
    cursor = database.messages.find(
        query, {"direction": 1, "text": 1, "intent": 1, "created_at": 1},
    )
    order = 1 if full else -1
    cursor = cursor.sort([("created_at", order), ("_id", order)])
    if not full:
        cursor = cursor.limit(8)
    history = []
    async for item in cursor:
        message = str(item.get("text") or "")
        history.append({
            "role": "customer" if item.get("direction") == "inbound" else "shop",
            "text": message if full else message[:500],
            "intent": item.get("intent"),
        })
    if not full:
        history.reverse()
    return history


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

    scope = {"_id": convo["_id"], "client_id": client_id}
    if convo.get("resume_at") and convo["resume_at"].replace(tzinfo=timezone.utc) <= now():
        await expire_handover(database, scope)
        convo = await database.conversations.find_one(scope)
    version = convo.get("handover_version")
    guard = {**scope, "handover_version": version}
    smart = mode(convo) == "smart"
    manual = mode(convo) == "human"
    paused = not client_doc.get("automation_enabled", True)
    access_paused = not (manual or paused) and not await automation_access_allowed(database, client_doc)
    if manual or paused or access_paused:
        # A workspace-level pause must not put every thread into human takeover.
        # Renewal or re-enabling the workspace should preserve each thread's setting.
        await database.conversations.update_one(
            {"_id": convo["_id"], "client_id": client_id},
            {"$set": {"updated_at": now(), "needs_human": True}},
        )
        intent = "access_paused" if access_paused else "human_handoff"
        await save_inbound({
            "conversation_id": convo["_id"], "client_id": client_id, "direction": "inbound",
            "sender_id": sender_id, "text": text, "source_type": source_type, "source_id": source_id,
            "external_message_id": external_message_id, "intent": intent, "intent_source": "rules", "created_at": now(),
        })
        return {"status": "access_paused" if access_paused else "human", "reply": None,
                "intent": intent, "conversation_id": str(convo["_id"])}

    context = dict(convo.get("context", {}))
    # These are one-message delivery instructions. Clear any stale values before
    # understanding this inbound message so an earlier photo/catalogue request
    # cannot cause an image to be resent after a greeting or unrelated question.
    context.pop("send_product_image", None)
    context.pop("reply_product_ids", None)
    # A newly shared post without a mapping must not inherit a different product.
    if source_type == "instagram_media" and source_product is None:
        context.pop("product_id", None)
        context.pop("last_products", None)
        context.pop("last_search_query", None)
        context.pop("last_search_entities", None)
        context.pop("last_search_offset", None)

    # Reuse the last product selected in this conversation so short follow-ups
    # like "Price?", "image ayakuo", and "ithinte size?" do not require the
    # customer to repeat the product name in every message.
    last_products = context.get("last_products") or []
    context_product_id = (
        product_id
        or (str(source_product["_id"]) if source_product else None)
        or context.get("product_id")
        or (str(last_products[0]) if last_products else None)
    )
    product = await get_product(client_id, context_product_id)

    automation = await database.automation_settings.find_one({"client_id": client_id}) or {}
    llm_enabled = bool(automation.get("llm_enabled"))
    full_history = (
        llm_enabled and bool(client_doc.get("llm_enabled"))
        and settings.llm_enabled and bool(settings.llm_api_key.strip())
        and automation.get("llm_history_mode") == "full"
        and not text.startswith("[instagram_attachment:")
    )
    current_ids = [fragment["id"] for fragment in fragments] if fragments else []
    if external_message_id and not fragments:
        current_ids = [external_message_id]
    history = await _conversation_history(database, client_id, convo["_id"], current_ids, full=full_history)
    context["recent_messages"] = [
        {**item, "text": item["text"][:500]} for item in history[-8:]
    ]
    model_context = context
    if full_history:
        model_context = {
            "history_mode": "full",
            "conversation_history": history,
            "selected_product": product.get("name") if product and product.get("active") is not False else None,
        }

    # Text understanding and image embedding run concurrently. The visual path is
    # CLIP similarity retrieval only; it does not ask an LLM to describe the image.
    visual_vector_task = None
    if image_url and source_product is None:
        from app.services.visual_search_service import image_url_embedding
        visual_vector_task = image_url_embedding(image_url, meta_only=True)

    inference_started = time.monotonic()
    interpretation = understand(
        text, product, model_context, llm_enabled, client_id=client_id,
        local_confidence_threshold=automation.get("low_confidence_threshold"),
    )
    if visual_vector_task is not None:
        intent, visual_vector = await asyncio.gather(interpretation, visual_vector_task)
    else:
        intent = await interpretation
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

    async def require_seller():
        current = now()
        result = await database.conversations.update_one(
            guard, {"$set": {"needs_human": True, "updated_at": current}, "$inc": {"handover_version": 1}},
        )
        if result.matched_count:
            await cancel_pending_replies(database, scope, (version or 0) + 1, current,
                                         "Customer message needs a seller reply.")

    seller_needed = route(convo, intent, text) == "seller"
    if smart and seller_needed:
        await require_seller()
        return {"status": "human", "reply": None, "conversation_id": str(convo["_id"]), "intent": intent.intent}

    response_started = time.monotonic()
    reply, status = await build_response(
        client_id, intent, product, text,
        visual_candidates=visual_candidates,
        visual_filtered_candidates=visual_filtered_candidates,
        has_image=bool(image_url and source_product is None),
        context=context,
    )
    if seller_needed and status != "human":
        reply, status = handoff_notice(context.get("language"), "Our team will check this and get back to you.")
    if smart and status == "human":
        await require_seller()
        return {"status": "human", "reply": None, "conversation_id": str(convo["_id"]), "intent": intent.intent}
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

    context.pop("recent_messages", None)
    context["product_id"] = context_product_id
    context["last_intent"] = intent.intent
    context["last_entities"] = intent.entities
    context["last_customer_message"] = text[:500]
    if product:
        context["last_products"] = [str(product["_id"])] + [x for x in context.get("last_products", []) if x != str(product["_id"])][:4]

    created_at = now()
    outbound = {
        "_id": ObjectId(),
        "conversation_id": convo["_id"],
        "client_id": client_id,
        "direction": "outbound",
        "sender_id": "meridin",
        "text": reply,
        "reply_to_external_message_id": external_message_id,
        "delivery_status": "pending" if send_to_instagram else "sent",
        "created_at": created_at,
    }
    if send_to_instagram:
        account_id = instagram_account_id or convo.get("instagram_account_id")
        if not account_id:
            account = await database.instagram_accounts.find_one({"client_id": client_id, "active": True})
            account_id = str(account["_id"]) if account else None
        due = created_at
        if smart and convo.get("seller_active_at"):
            due += timedelta(minutes=2)
        delivery = {
            "handover_version": version,
            "smart_reply": smart,
            "client_id": client_id,
            "conversation_id": convo["_id"],
            "direction": "outbound",
            "sender_id": "meridin",
            "delivery_status": "pending",
            "delivery_account_id": ObjectId(account_id) if account_id else None,
            "delivery_recipient_id": sender_id,
            "delivery_next_at": due,
        }
        photo_ids = context.pop("reply_product_ids", [])
        send_photo = context.pop("send_product_image", False)
        if send_photo and product and not photo_ids:
            photo_ids = [str(product["_id"])]
        if not photo_ids and image_url and not source_product and visual_filtered_candidates:
            candidates = visual_filtered_candidates
            top = candidates[0]
            score = float(top.get("visual_similarity", 0))
            runner_up = float(candidates[1].get("visual_similarity", 0)) if len(candidates) > 1 else 0
            if score >= settings.visual_similarity_threshold and (
                len(candidates) == 1 or score - runner_up >= settings.visual_match_margin
            ):
                photo_ids = [str(top["_id"])]
        photos = []
        for photo_id in (photo_ids[:3] if status != "human" else []):
            candidate = product if product and str(product["_id"]) == photo_id else await get_product(client_id, photo_id)
            if candidate and candidate.get("active") is not False and candidate.get("image_url"):
                photos.append({
                    **delivery, "_id": ObjectId(), "text": "[instagram_attachment:image]",
                    "delivery_image_url": candidate["image_url"],
                    "created_at": created_at + timedelta(microseconds=len(photos) + 1),
                })
        outbound.update(delivery, delivery_complete=False, delivery_photos=photos,
                        delivery_on_handoff=status == "human")

    changes = {"updated_at": now(), "context": context}
    if status == "human":
        changes.update(ownership("smart", convo.get("handover_minutes", 15), now()))
        changes["needs_human"] = True
    updated = await database.conversations.update_one(guard, {"$set": changes})
    if not updated.matched_count:
        return {"status": "human", "reply": None, "conversation_id": str(convo["_id"])}
    await database.messages.insert_one(outbound)
    await record_message(client_id, "outbound", reply)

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

    if send_to_instagram:
        if due > created_at:
            result.update(status="scheduled", reply=None, scheduled_id=str(outbound["_id"]))
        else:
            await deliver_reply(outbound)
    return result


async def list_conversations(client_id: str, status: str | None = None, *, resolve_usernames: bool = True):
    database = db()
    query = {"client_id": client_id}
    if status:
        query["status"] = status
    await expire_handover(database, {"client_id": client_id})
    docs = await database.conversations.find(query).sort("updated_at", -1).limit(100).to_list(length=100)
    if resolve_usernames:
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
        "handover_mode": mode(doc),
        "handover_minutes": doc.get("handover_minutes", 15),
        "needs_human": doc.get("needs_human", False),
        "resume_at": doc.get("resume_at"),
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
                    "lease_until": current + timedelta(seconds=180),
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
