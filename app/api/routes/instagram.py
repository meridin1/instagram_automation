import hashlib
import json
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core.config import settings
from app.core.security import get_client_id
from app.database.mongo import db
from app.models.schemas import InstagramAccountCreate, ProductMappingCreate
from app.services.instagram_service import InstagramService
from app.services.secret_service import encrypt_secret
from app.services.instagram_oauth_service import (
    build_authorization_url,
    current_instagram_token,
    dashboard_origin,
    exchange_authorization_code,
    oauth_is_configured,
)
from app.services.client_meta_config_service import get_client_meta_config
from app.services.conversation_service import process_inbound
from app.services.instagram_text_batch import eligible, ordered_items, queue_text, seal_batch

router = APIRouter(tags=["instagram"])
logger = logging.getLogger(__name__)
MAX_WEBHOOK_BYTES = 1024 * 1024


async def _read_webhook_body(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_WEBHOOK_BYTES:
            raise HTTPException(413, "Instagram webhook payload is too large.")
        body.extend(chunk)
    return bytes(body)


def _object(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _items(value: Any) -> list:
    return value if isinstance(value, list) else []


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


async def _record_instagram_echo(database, client_id: str, conversation_id, event: dict) -> str:
    """Record a native Instagram reply, ignoring echoes of replies stored by Meridin."""
    message_id = event["message_id"]
    text = event["text"]
    scope = {"client_id": client_id, "conversation_id": conversation_id, "direction": "outbound"}
    recent = _utc_now() - timedelta(minutes=1)
    outgoing = await database.messages.find_one(
        {
            **scope,
            "$or": [
                {"meta_message_id": message_id},
                {
                    "delivery_status": {"$in": ["pending", "sending"]},
                    "text": text,
                    "$or": [{"created_at": {"$gte": recent}}, {"delivery_updated_at": {"$gte": recent}}],
                },
            ],
        },
        sort=[("meta_message_id", -1)],
    )
    if outgoing and outgoing.get("meta_message_id") == message_id:
        return "known_outbound_echo"
    if outgoing:
        # Meta can deliver the echo before the Send API call returns its message ID.
        # The existing webhook retry path will check the persisted ID on redelivery.
        raise RuntimeError("Waiting for the Instagram outbound message ID")

    await database.messages.update_one(
        {"client_id": client_id, "external_message_id": message_id},
        {"$setOnInsert": {
            **scope,
            "sender_id": "human",
            "text": text,
            "external_message_id": message_id,
            "delivery_status": "sent",
            "created_at": _utc_now(),
        }},
        upsert=True,
    )
    await database.conversations.update_one(
        {"_id": conversation_id, "client_id": client_id},
        {"$set": {"status": "human", "automation_enabled": False, "updated_at": _utc_now()}},
    )
    return "manual_outbound_echo"


def _extract_message_events(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Extract supported Instagram messaging events from Meta's webhook payload.

    Supports text messages and attachment-only messages, so a customer
    can send a product photo or voice message without typing a greeting.
    """
    events: list[dict[str, Any]] = []

    for entry in _items(payload.get("entry")):
        if not isinstance(entry, dict):
            continue

        for messaging in _items(entry.get("messaging")):
            if not isinstance(messaging, dict):
                continue

            message = _object(messaging.get("message"))
            # Meta's webhook payloads may identify business-authored messages
            # using is_echo or is_self depending on the integration surface.
            is_echo = bool(message.get("is_echo") or message.get("is_self"))
            sender_id = _object(messaging.get("sender")).get("id")
            recipient_id = _object(messaging.get("recipient")).get("id")

            if not sender_id or not recipient_id:
                logger.warning(
                    "Instagram messaging event missing sender/recipient IDs"
                )
                continue

            text = message.get("text")
            text = text if isinstance(text, str) else None
            attachments = _items(message.get("attachments"))
            image_url = None
            source_ids = set()
            reply_to = _object(message.get("reply_to"))
            story_id = _object(reply_to.get("story")).get("id")
            if story_id:
                source_ids.add(str(story_id))
            attachment_type = None
            for attachment in attachments:
                if not isinstance(attachment, dict):
                    continue
                kind = str(attachment.get("type", "attachment")).lower()
                attachment_payload = _object(attachment.get("payload"))
                media_id = attachment_payload.get("ig_post_media_id")
                if kind == "ig_reel":
                    media_id = media_id or attachment_payload.get("video_id")
                if media_id:
                    source_ids.add(str(media_id))
                if kind == "image" and not image_url:
                    attachment_type = "image"
                    url = attachment_payload.get("url")
                    image_url = url if isinstance(url, str) else None
                elif attachment_type is None:
                    attachment_type = kind

            # Represent media as an internal marker. The conversation service
            # can decide how to process the marker.
            if not text and attachments:
                attachment_types = {
                    str(item.get("type", "attachment")).lower()
                    for item in attachments
                    if isinstance(item, dict)
                }

                if source_ids:
                    text = "[instagram_attachment:post]"
                elif "image" in attachment_types:
                    text = "[instagram_attachment:image]"
                elif "audio" in attachment_types:
                    text = "[instagram_attachment:audio]"
                elif "video" in attachment_types:
                    text = "[instagram_attachment:video]"
                else:
                    text = "[instagram_attachment:other]"

            # Ignore events that do not contain a supported message.
            if not text:
                logger.info(
                    "Instagram event skipped: no supported text or attachment"
                )
                continue

            events.append(
                {
                    "sender_id": str(sender_id),
                    "recipient_id": str(recipient_id),
                    "is_echo": is_echo,
                    "text": text,
                    "message_id": message.get("mid") if isinstance(message.get("mid"), str) else None,
                    "timestamp": messaging.get("timestamp"),
                    "image_url": image_url,
                    "attachment_type": attachment_type,
                    "has_image": bool(image_url),
                    "source_id": next(iter(source_ids)) if len(source_ids) == 1 else None,
                    "source_type": "instagram_media" if source_ids else "dm",
                }
            )

    return events


@router.post("/api/instagram/accounts")
async def create_account(
    payload: InstagramAccountCreate,
    client_id: str = Depends(get_client_id),
):
    """Save a customer's Instagram account and encrypt its access token."""
    instagram_user_id = payload.instagram_user_id.strip()
    username = payload.username.strip().lstrip("@")
    token = (payload.access_token or "").strip()
    if not re.fullmatch(r"[0-9]{1,32}", instagram_user_id):
        raise HTTPException(422, "Instagram account ID must be numeric.")

    existing = await db().instagram_accounts.find_one(
        {
            "client_id": client_id,
            "instagram_user_id": instagram_user_id,
        }
    )

    owner = await db().instagram_accounts.find_one(
        {"instagram_user_id": instagram_user_id}
    )

    if owner and owner.get("client_id") != client_id:
        raise HTTPException(
            status_code=409,
            detail=(
                "This Instagram account is already connected "
                "to another Meridin workspace."
            ),
        )

    if not token and not existing:
        raise HTTPException(
            status_code=422,
            detail="Instagram access token is required for the first connection.",
        )

    if token:
        config = await get_client_meta_config(client_id)
        username = await InstagramService().verify_manual_account(instagram_user_id, token, config)

    values: dict[str, Any] = {
        "client_id": client_id,
        "instagram_user_id": instagram_user_id,
        "username": username,
        "active": True,
        "updated_at": _utc_now(),
    }

    if token:
        values["access_token_encrypted"] = encrypt_secret(token)
        values["identity_verified"] = True

    if payload.token_expires_at:
        values["token_expires_at"] = payload.token_expires_at

    try:
        await db().instagram_accounts.update_one(
            {"client_id": client_id, "instagram_user_id": instagram_user_id},
            {"$set": values, "$setOnInsert": {"created_at": _utc_now()}},
            upsert=True,
        )
    except DuplicateKeyError as exc:
        raise HTTPException(409, "This Instagram account is already connected.") from exc

    logger.info(
        "Instagram account saved: client_id=%s account_id=%s",
        client_id,
        instagram_user_id,
    )

    return {
        "ok": True,
        "username": username,
        "instagram_user_id": instagram_user_id,
        "token_saved": True,
    }


@router.post("/api/instagram/accounts/{account_id}/subscribe")
async def subscribe_account(
    account_id: str,
    client_id: str = Depends(get_client_id),
):
    """Subscribe the connected Instagram account to messaging webhooks."""
    try:
        account_oid = ObjectId(account_id)
    except Exception as exc:
        raise HTTPException(400, "Invalid Instagram account record ID") from exc

    account = await db().instagram_accounts.find_one(
        {
            "_id": account_oid,
            "client_id": client_id,
            "active": True,
        }
    )

    if not account:
        raise HTTPException(404, "Active Instagram account not found")

    config = await get_client_meta_config(client_id)
    access_token = await current_instagram_token(account)

    logger.info(
        "Starting Instagram webhook subscription: client_id=%s account_id=%s",
        client_id,
        account.get("instagram_user_id"),
    )

    result = await InstagramService().subscribe_messages(
        account["instagram_user_id"],
        access_token,
        config,
    )

    await db().instagram_accounts.update_one(
        {"_id": account_oid, "client_id": client_id},
        {
            "$set": {
                "webhook_subscribed": True,
                "webhook_subscribed_at": _utc_now(),
            }
        },
    )

    logger.info(
        "Instagram subscription request completed: client_id=%s account_id=%s",
        client_id,
        account.get("instagram_user_id"),
    )

    return {"ok": True, "result": result}


@router.get("/api/instagram/accounts/{account_id}/subscription")
async def inspect_account_subscription(
    account_id: str,
    client_id: str = Depends(get_client_id),
):
    """
    Diagnostic endpoint to inspect the connected account's subscribed apps.

    Requires an authenticated client and never returns the access token.
    """
    try:
        account_oid = ObjectId(account_id)
    except Exception as exc:
        raise HTTPException(400, "Invalid Instagram account record ID") from exc

    account = await db().instagram_accounts.find_one(
        {
            "_id": account_oid,
            "client_id": client_id,
            "active": True,
        }
    )

    if not account:
        raise HTTPException(404, "Active Instagram account not found")

    config = await get_client_meta_config(client_id)

    result = await InstagramService().get_subscribed_apps(
        await current_instagram_token(account),
        config,
    )

    return {"ok": True, "subscription": result}


@router.get("/api/instagram/accounts")
async def accounts(client_id: str = Depends(get_client_id)):
    """List the current client's Instagram accounts without encrypted tokens."""
    cursor = db().instagram_accounts.find(
        {"client_id": client_id},
        {"access_token": 0, "access_token_encrypted": 0},
    ).sort("updated_at", -1)

    results = []

    async for account in cursor:
        item = {key: value for key, value in account.items() if key != "_id"}
        item["id"] = str(account["_id"])
        results.append(item)

    return results


@router.post("/api/instagram/mappings")
async def create_mapping(
    payload: ProductMappingCreate,
    client_id: str = Depends(get_client_id),
):
    """Map an Instagram post/media ID to a product belonging to this client."""
    try:
        product_oid = ObjectId(payload.product_id)
    except Exception as exc:
        raise HTTPException(400, "Invalid product ID") from exc

    product = await db().products.find_one(
        {"_id": product_oid, "client_id": client_id}
    )

    if not product:
        raise HTTPException(404, "Product not found")

    result = await db().product_mappings.update_one(
        {
            "client_id": client_id,
            "instagram_media_id": payload.instagram_media_id,
        },
        {
            "$set": {
                "client_id": client_id,
                "instagram_media_id": payload.instagram_media_id,
                "instagram_post_id": payload.instagram_post_id,
                "product_id": payload.product_id,
                "updated_at": _utc_now(),
            },
            "$setOnInsert": {"created_at": _utc_now()},
        },
        upsert=True,
    )

    await db().products.update_one(
        {"_id": product_oid, "client_id": client_id},
        {
            "$set": {
                "instagram_post_id": payload.instagram_post_id,
                "instagram_media_id": payload.instagram_media_id,
                "updated_at": _utc_now(),
            }
        },
    )

    return {
        "ok": True,
        "mapping_id": str(result.upserted_id or payload.instagram_media_id),
    }


@router.get("/webhooks/instagram/{client_id}")
async def verify_webhook(client_id: str, request: Request):
    """Handle Meta's webhook verification challenge."""
    logger.info(
        "Instagram webhook verification request received: client_id=%s",
        client_id,
    )

    mode = request.query_params.get("hub.mode")
    verify_token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode != "subscribe" or not re.fullmatch(r"[0-9]{1,32}", challenge or ""):
        logger.warning(
            "Instagram webhook verification rejected: invalid mode/challenge"
        )
        raise HTTPException(400, "Invalid webhook verification request")

    config = await get_client_meta_config(client_id)
    expected_token = config.get("verify_token")

    if not expected_token or not hmac_compare_tokens(
        verify_token, expected_token
    ):
        logger.warning(
            "Instagram webhook verification rejected: token mismatch "
            "client_id=%s",
            client_id,
        )
        raise HTTPException(403, "Webhook verification token mismatch")

    logger.info(
        "Instagram webhook verification successful: client_id=%s",
        client_id,
    )

    return int(challenge)


def hmac_compare_tokens(received: str | None, expected: str) -> bool:
    """Constant-time comparison for webhook verification tokens."""
    import hmac

    if received is None:
        return False

    return hmac.compare_digest(received.encode(), expected.encode())


@router.post("/webhooks/instagram/{client_id}")
async def receive_webhook(client_id: str, request: Request, background_tasks: BackgroundTasks = None):
    """
    Receive Meta Instagram webhook events.

    The first log line is deliberately before signature validation so Render
    shows that the request reached this route even when validation fails.
    """
    logger.info(
        "INSTAGRAM WEBHOOK RECEIVED: client_id=%s",
        client_id,
    )

    raw_body = await _read_webhook_body(request)
    signature = request.headers.get("X-Hub-Signature-256")

    logger.info(
        "Instagram webhook request details: client_id=%s body_bytes=%s "
        "signature_present=%s",
        client_id,
        len(raw_body),
        bool(signature),
    )

    try:
        config = await get_client_meta_config(client_id)
    except Exception:
        logger.exception(
            "Could not load Instagram webhook configuration: client_id=%s",
            client_id,
        )
        raise HTTPException(500, "Could not load webhook configuration")

    service = InstagramService()

    # Verify against the app secrets configured for this integration.
    # Never log the secret, signature value, or full inbound message payload.
    valid_signature = (
        service.verify_signature(
            raw_body,
            signature,
            config.get("app_secret"),
        )
        or service.verify_signature(
            raw_body,
            signature,
            config.get("instagram_app_secret"),
        )
    )

    if not valid_signature:
        logger.warning(
            "Instagram webhook signature rejected: client_id=%s "
            "app_secret_configured=%s",
            client_id,
            bool(
                config.get("app_secret")
                or config.get("instagram_app_secret")
            ),
        )
        raise HTTPException(403, "Invalid Instagram webhook signature")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        logger.warning(
            "Instagram webhook rejected: invalid JSON client_id=%s",
            client_id,
        )
        raise HTTPException(400, "Invalid webhook JSON")

    if not isinstance(payload, dict):
        raise HTTPException(400, "Webhook payload must be a JSON object")

    logger.info(
        "Instagram webhook payload received: client_id=%s object=%s "
        "entry_count=%s",
        client_id,
        payload.get("object"),
        len(_items(payload.get("entry"))),
    )

    events = _extract_message_events(payload)

    logger.info(
        "Instagram webhook message extraction completed: client_id=%s "
        "message_count=%s",
        client_id,
        len(events),
    )

    return await _dispatch_events(client_id, events, background_tasks)


async def _persist_events(client_id, events):
    for event in events:
        if not event.get("message_id"):
            continue
        key = {"client_id": client_id, "event_id": event["message_id"]}
        try:
            await db().webhook_events.update_one(
                key,
                {"$setOnInsert": {**key, "event": event, "status": "received",
                                  "attempts": 0, "created_at": _utc_now()}},
                upsert=True,
            )
        except DuplicateKeyError:
            if not await db().webhook_events.find_one(key, {"_id": 1}):
                raise


async def _dispatch_events(client_id, events, background_tasks):
    await _persist_events(client_id, events)
    if background_tasks is None:
        return await _process_webhook_events(client_id, events)

    # Queue fragments before acknowledging, so consecutive calls share a batch.
    for event in events:
        if not eligible(event):
            continue
        done = await db().webhook_events.find_one(
            {"client_id": client_id, "event_id": event["message_id"],
             "status": {"$in": ["processed", "ignored", "dead_letter"]}}, {"_id": 1},
        )
        if not done:
            await queue_text(db(), client_id, event)
    background_tasks.add_task(_process_webhook_events, client_id, events)
    return {"ok": True, "received": len(events), "processed": 0, "errors": 0, "skipped": 0}


async def recover_instagram_events():
    current = _utc_now()
    # Recover queued fragments from the previous release, which could acknowledge
    # a text batch before writing the individual events.
    pending = db().instagram_text_batches.find({
        "result_status": {"$exists": False}, "recovery_registered": {"$ne": True},
        "hard_deadline": {"$lt": current - timedelta(minutes=3)},
    }).limit(20)
    async for batch in pending:
        events = [
            {"message_id": item["id"], "text": item["text"], "timestamp": item.get("timestamp"),
             "sender_id": batch["sender_id"], "recipient_id": batch["recipient_id"]}
            for item in batch["items"]
        ]
        await _persist_events(batch["client_id"], events)
        await db().instagram_text_batches.update_one(
            {"_id": batch["_id"]}, {"$set": {"recovery_registered": True}},
        )

    pending = db().webhook_events.find({"$or": [
        {"status": "received", "created_at": {"$lt": current - timedelta(seconds=20)}},
        {"status": "failed", "$or": [
            {"retry_at": {"$lte": current}}, {"retry_at": {"$exists": False}},
        ]},
        {"status": "processing", "started_at": {"$lt": current - timedelta(minutes=3)}},
    ]}).sort("created_at", 1).limit(20)
    async for saved in pending:
        try:
            await _process_webhook_events(saved["client_id"], [saved["event"]])
        except Exception:
            logger.exception("Could not recover Instagram event %s", saved["_id"])


async def _process_webhook_events(client_id: str, events: list[dict]) -> dict:
    processed = 0
    skipped = 0
    errors = 0

    # Enqueue all text in this payload before waiting for the first quiet window.
    batch_ids = {}
    for event in events:
        if not eligible(event):
            continue
        event_id = event["message_id"]
        already_done = await db().webhook_events.find_one(
            {"client_id": client_id, "event_id": event_id, "status": {"$in": ["processed", "ignored", "dead_letter"]}},
            {"_id": 1},
        )
        if not already_done:
            batch_ids[event_id] = await queue_text(db(), client_id, event)

    for event in events:
        message_id = event.get("message_id")
        if not message_id:
            skipped += 1
            continue

        event_filter = {"client_id": client_id, "event_id": message_id}
        current = _utc_now()
        stored_event = await db().webhook_events.find_one_and_update(
            {**event_filter, "$or": [
                {"status": "received"},
                {"status": "failed", "$or": [
                    {"retry_at": {"$lte": current}}, {"retry_at": {"$exists": False}},
                ]},
                {"status": "processing", "$or": [
                    {"started_at": {"$lt": current - timedelta(minutes=3)}},
                    {"started_at": {"$exists": False}},
                ]},
            ]},
            {"$set": {"status": "processing", "started_at": current}, "$inc": {"attempts": 1}},
            return_document=ReturnDocument.AFTER,
        )
        if not stored_event:
            skipped += 1
            continue

        try:
            if event.get("is_echo"):
                # Echoes reverse the normal sender/recipient direction.
                account = await db().instagram_accounts.find_one({
                    "instagram_user_id": event["sender_id"],
                    "client_id": client_id,
                    "active": True,
                })
                if not account:
                    skipped += 1
                    await db().webhook_events.update_one(
                        event_filter,
                        {"$set": {"status": "ignored", "processed_at": _utc_now()}},
                    )
                    continue

                convo = await db().conversations.find_one({
                    "client_id": client_id,
                    "sender_id": event["recipient_id"],
                })
                echo_status = await _record_instagram_echo(db(), client_id, convo["_id"], event) if convo else "conversation_missing"
                await db().webhook_events.update_one(
                    event_filter,
                    {"$set": {"status": "processed", "processed_at": _utc_now(), "result_status": echo_status}},
                )
                processed += 1
                continue

            # For a normal customer message, the connected business account is
            # the recipient of the webhook event.
            account = await db().instagram_accounts.find_one({
                "instagram_user_id": event["recipient_id"],
                "client_id": client_id,
                "active": True,
            })
            if not account:
                if message_id in batch_ids:
                    await db().instagram_text_batches.update_one(
                        {"_id": batch_ids[message_id]}, {"$set": {"result_status": "ignored"}},
                    )
                skipped += 1
                await db().webhook_events.update_one(
                    event_filter,
                    {"$set": {"status": "ignored", "processed_at": _utc_now()}},
                )
                continue

            batch_id = batch_ids.get(message_id)
            fragments = None
            if batch_id is not None:
                batch = await seal_batch(db(), batch_id)
                fragments = ordered_items(batch)
                logger.info(
                    "Instagram text batch closed: client_id=%s batch_id=%s messages=%s",
                    client_id, batch_id, len(fragments),
                )
            result = await process_inbound(
                client_id=client_id,
                instagram_account_id=str(account["_id"]),
                sender_id=event["sender_id"],
                text=" ".join(item["text"] for item in fragments) if fragments else event["text"],
                send_to_instagram=True,
                external_message_id=fragments[0]["id"] if fragments else message_id,
                batch_id=batch_id,
                fragments=fragments,
                image_url=event.get("image_url"),
                source_id=event.get("source_id"),
                source_type=event.get("source_type") or "dm",
            )
            await db().webhook_events.update_one(
                event_filter,
                {"$set": {"status": "processed", "processed_at": _utc_now(),
                          "result_status": result.get("status") if isinstance(result, dict) else "ok"}},
            )
            processed += 1

        except Exception as exc:
            errors += 1
            attempts = stored_event["attempts"]
            await db().webhook_events.update_one(
                event_filter,
                {"$set": {"status": "dead_letter" if attempts >= 5 else "failed",
                          "last_error": type(exc).__name__, "failed_at": _utc_now(),
                          "retry_at": _utc_now() + timedelta(seconds=10 * 2 ** min(attempts, 5))}},
            )
            logger.exception(
                "Instagram webhook event processing failed: client_id=%s message_id=%s",
                client_id,
                message_id,
            )

    logger.info(
        "Instagram webhook finished: client_id=%s extracted=%s "
        "processed=%s skipped=%s errors=%s",
        client_id,
        len(events),
        processed,
        skipped,
        errors,
    )

    # The recovery worker also retries failures after the receipt is acknowledged.
    if errors:
        raise HTTPException(503, f"{errors} Instagram webhook event(s) could not be processed")
    return {
        "ok": True,
        "received": len(events),
        "processed": processed,
        "skipped": skipped,
        "errors": errors,
    }






@router.post("/api/instagram/oauth/start")
async def start_instagram_oauth(client_id: str = Depends(get_client_id)):
    """Create a one-use OAuth state and return Meta's hosted Instagram login URL."""
    if not oauth_is_configured():
        raise HTTPException(503, "Instagram Business Login is not configured on this server.")
    state = secrets.token_urlsafe(32)
    now = _utc_now()
    try:
        authorization_url = build_authorization_url(state)
    except (RuntimeError, ValueError) as exc:
        logger.exception("Instagram Business Login configuration is invalid")
        raise HTTPException(503, "Instagram Business Login configuration is invalid.") from exc
    await db().instagram_oauth_states.insert_one({
        "state_hash": hashlib.sha256(state.encode("utf-8")).hexdigest(),
        "client_id": client_id,
        "created_at": now,
        "expires_at": now + timedelta(minutes=10),
    })
    return {"authorization_url": authorization_url}


def _instagram_oauth_popup(status: str) -> HTMLResponse:
    """Close the login popup and notify only the configured dashboard origin."""
    try:
        origin = dashboard_origin()
    except RuntimeError:
        logger.exception("Instagram OAuth dashboard origin is invalid")
        return HTMLResponse(
            "<!doctype html><title>Instagram connection</title><p>Connection finished. You may close this tab.</p>",
            headers={"Cache-Control": "no-store"},
        )
    payload = json.dumps(
        {"type": "meridin-instagram-oauth", "status": status},
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    document = (
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        "<meta name=\"referrer\" content=\"no-referrer\">"
        "<title>Instagram connection</title></head><body>"
        "<p>Instagram connection finished. You may close this window.</p>"
        "<script>if(window.opener){window.opener.postMessage("
        + payload
        + ","
        + json.dumps(origin)
        + ");window.close();}</script></body></html>"
    )
    return HTMLResponse(document, headers={"Cache-Control": "no-store"})


@router.get("/api/instagram/oauth/callback")
async def instagram_oauth_callback(request: Request):
    """Validate state, exchange the code server-side, and store the account token."""
    state = request.query_params.get("state", "")
    code = request.query_params.get("code", "")
    oauth_error = request.query_params.get("error")
    if not state:
        return _instagram_oauth_popup("invalid_state")

    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
    oauth_state = await db().instagram_oauth_states.find_one_and_delete({
        "state_hash": state_hash,
        "expires_at": {"$gt": _utc_now()},
    })
    if not oauth_state:
        return _instagram_oauth_popup("invalid_state")
    if oauth_error or not code:
        return _instagram_oauth_popup("cancelled")

    client_id = str(oauth_state["client_id"])
    try:
        connected = await exchange_authorization_code(code)
        user_id = connected["instagram_user_id"]
        username = connected["username"]
        existing_owner = await db().instagram_accounts.find_one({
            "instagram_user_id": user_id,
            "active": True,
        })
        if existing_owner and existing_owner.get("client_id") != client_id:
            return _instagram_oauth_popup("already_connected")

        now = _utc_now()
        account_filter = {"client_id": client_id, "instagram_user_id": user_id}
        await db().instagram_accounts.update_one(
            account_filter,
            {
                "$set": {
                    "client_id": client_id,
                    "instagram_user_id": user_id,
                    "username": username,
                    "account_type": connected.get("account_type"),
                    "connection_method": "instagram_business_login",
                    "identity_verified": True,
                    "access_token_encrypted": encrypt_secret(connected["access_token"]),
                    "token_expires_at": connected["token_expires_at"],
                    "active": True,
                    "updated_at": now,
                    "webhook_subscribed": False,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )
        account = await db().instagram_accounts.find_one(account_filter)
        try:
            subscription = await InstagramService().subscribe_messages(
                user_id,
                connected["access_token"],
                await get_client_meta_config(client_id),
            )
            await db().instagram_accounts.update_one(
                {"_id": account["_id"], "client_id": client_id},
                {"$set": {
                    "webhook_subscribed": True,
                    "webhook_subscribed_at": _utc_now(),
                    "webhook_subscription_error": None,
                }},
            )
            logger.info(
                "Instagram Business Login connected and subscribed: client_id=%s account_id=%s",
                client_id,
                user_id,
            )
            return _instagram_oauth_popup("connected")
        except Exception:
            # Keep the encrypted account connection. The dashboard exposes the
            # existing Enable Messaging action so the owner can retry subscription.
            logger.exception(
                "Instagram account connected but messaging subscription failed: client_id=%s account_id=%s",
                client_id,
                user_id,
            )
            await db().instagram_accounts.update_one(
                {"_id": account["_id"], "client_id": client_id},
                {"$set": {
                    "webhook_subscribed": False,
                    "webhook_subscription_error": "Please retry Enable messaging from the dashboard.",
                }},
            )
            return _instagram_oauth_popup("subscription_pending")
    except Exception:
        logger.exception("Instagram Business Login callback failed: client_id=%s", client_id)
        return _instagram_oauth_popup("failed")


@router.get("/webhooks/instagram")
async def verify_shared_instagram_webhook(request: Request):
    """Verify the single shared callback used by Instagram Business Login."""
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    expected = settings.instagram_webhook_verify_token.strip()
    if not expected:
        raise HTTPException(503, "Instagram webhook verification is not configured.")
    if mode != "subscribe" or not re.fullmatch(r"[0-9]{1,32}", challenge or "") or not hmac_compare_tokens(token, expected):
        raise HTTPException(403, "Instagram webhook verification failed.")
    return int(challenge)


@router.post("/webhooks/instagram")
async def receive_shared_instagram_webhook(request: Request, background_tasks: BackgroundTasks = None):
    """Verify the platform app signature and route events to the owning workspace."""
    logger.info("INSTAGRAM SHARED WEBHOOK RECEIVED")
    raw_body = await _read_webhook_body(request)
    signature = request.headers.get("X-Hub-Signature-256")
    if not settings.instagram_app_secret.strip():
        raise HTTPException(503, "Instagram webhook app secret is not configured.")
    if not InstagramService.verify_signature(
        raw_body,
        signature,
        settings.instagram_app_secret,
    ):
        logger.warning("Instagram shared webhook signature rejected")
        raise HTTPException(403, "Invalid Instagram webhook signature")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "Invalid Instagram webhook JSON.") from exc
    if not isinstance(payload, dict) or payload.get("object") != "instagram":
        raise HTTPException(400, "Unsupported Instagram webhook payload.")

    groups: dict[str, list[dict]] = {}
    unmapped = 0
    for entry in _items(payload.get("entry")):
        if not isinstance(entry, dict):
            unmapped += 1
            continue
        instagram_user_id = str(entry.get("id") or "").strip()
        if not instagram_user_id:
            unmapped += 1
            continue
        account = await db().instagram_accounts.find_one({
            "instagram_user_id": instagram_user_id,
            "active": True,
            "$or": [{"identity_verified": True}, {"connection_method": "instagram_business_login"}],
        })
        if not account:
            unmapped += 1
            continue
        groups.setdefault(str(account["client_id"]), []).append(entry)

    totals = {"received": 0, "processed": 0, "skipped": unmapped, "errors": 0}
    for client_id, entries in groups.items():
        events = _extract_message_events({"object": "instagram", "entry": entries})
        result = await _dispatch_events(client_id, events, background_tasks)
        for key in totals:
            totals[key] += int(result.get(key, 0))
    return {"ok": True, **totals}


