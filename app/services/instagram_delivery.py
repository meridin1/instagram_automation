"""Recoverable outbound delivery for automation messages and product photos."""

from datetime import datetime, timedelta, timezone
import logging

import httpx
from bson import ObjectId
from fastapi import HTTPException
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.database.mongo import db
from app.services.client_access import automation_access_allowed
from app.services.client_meta_config_service import get_client_meta_config
from app.services.instagram_oauth_service import current_instagram_token
from app.services.instagram_service import InstagramService

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 5


def now():
    return datetime.now(timezone.utc)


def _failure_state(error: Exception) -> tuple[bool, str]:
    # A rejected or unstarted request can retry. An uncertain Send API result
    # cannot safely be sent again without a provider idempotency key.
    if isinstance(error.__cause__, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)):
        return True, "Instagram could not be reached."
    detail = error.detail if isinstance(error, HTTPException) else None
    if isinstance(detail, dict):
        provider_status = detail.get("instagram_status")
        if provider_status == 429:
            return True, "Instagram rate limited this reply."
        if isinstance(provider_status, int) and 400 <= provider_status < 500:
            return False, "Instagram rejected this reply. Check the account connection and messaging permissions."
    return False, "Instagram delivery could not be confirmed. Check the Instagram inbox before resending."


async def _cancel_claim(database, key, reason):
    await database.messages.update_one(
        {**key, "delivery_status": "sending"},
        {"$set": {"delivery_status": "cancelled", "delivery_complete": True,
                  "delivery_updated_at": now(), "delivery_error": reason}},
    )
    return "cancelled", None


async def _deliver(message: dict) -> tuple[str, datetime | None]:
    database = db()
    key = {"_id": message["_id"], "client_id": message["client_id"]}
    claim = await database.messages.find_one_and_update(
        {**key, "delivery_status": "pending", "delivery_next_at": {"$lte": now()}},
        {"$set": {"delivery_status": "sending", "delivery_updated_at": now()},
         "$inc": {"delivery_attempts": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if not claim:
        latest = await database.messages.find_one(key, {"delivery_status": 1, "delivery_next_at": 1}) or {}
        return latest.get("delivery_status", "failed"), latest.get("delivery_next_at")

    retryable = False
    try:
        client = await database.clients.find_one({"_id": ObjectId(claim["client_id"])})
        conversation = await database.conversations.find_one({
            "_id": claim["conversation_id"], "client_id": claim["client_id"],
        })
        automatic = claim["sender_id"] == "meridin"
        if automatic and conversation and conversation.get("handover_version") != claim.get("handover_version"):
            return await _cancel_claim(database, key, "Conversation ownership changed.")
        auto_paused = automatic and (
            not client or client.get("automation_enabled") is False
            or (conversation and conversation.get("automation_enabled") is False
                and not (claim.get("smart_reply") and conversation.get("handover_mode") == "smart")
                and not claim.get("delivery_on_handoff"))
        )
        access_paused = (
            claim["sender_id"] == "meridin" and client and not auto_paused
            and not await automation_access_allowed(database, client)
        )
        if not client or client.get("active") is False or not conversation or auto_paused or access_paused:
            await database.messages.update_one(
                {**key, "delivery_status": "sending"},
                {"$set": {"delivery_status": "failed", "delivery_updated_at": now(),
                          "delivery_error": ("Delivery canceled because automation access is paused." if access_paused
                                             else "Delivery canceled because the workspace or thread is paused.")}},
            )
            return "failed", None
        account = await database.instagram_accounts.find_one({
            "_id": claim["delivery_account_id"], "client_id": claim["client_id"], "active": True,
        })
        if not account:
            raise ValueError("No active Instagram account for this delivery")
        config = await get_client_meta_config(claim["client_id"])
        token = await current_instagram_token(account)
        if automatic:
            latest = await database.conversations.find_one(
                {"_id": claim["conversation_id"], "client_id": claim["client_id"]},
                {"handover_version": 1},
            )
            if not latest or latest.get("handover_version") != claim.get("handover_version"):
                return await _cancel_claim(database, key, "Conversation ownership changed.")
    except Exception:
        retryable, error_message = True, "Instagram account connection could not be loaded."
    else:
        service = InstagramService()
        try:
            args = (account["instagram_user_id"], token, claim["delivery_recipient_id"])
            if claim.get("delivery_image_url"):
                result = await service.send_image(*args, claim["delivery_image_url"], config)
            else:
                result = await service.send_text(*args, claim["text"], config)
            meta_id = result.get("message_id")
            if not meta_id:
                raise ValueError("Missing Instagram message ID")
        except Exception as error:
            retryable, error_message = _failure_state(error)
        else:
            await database.messages.update_one(
                {**key, "delivery_status": "sending"},
                {"$set": {"delivery_status": "sent", "meta_message_id": meta_id,
                          "delivery_error": None, "delivery_updated_at": now()}},
            )
            return "sent", None

    attempt = claim["delivery_attempts"]
    status = "pending" if retryable and attempt < MAX_ATTEMPTS else "failed"
    next_at = now() + timedelta(seconds=10 * 2 ** attempt)
    await database.messages.update_one(
        {**key, "delivery_status": "sending"},
        {"$set": {"delivery_status": status, "delivery_error": error_message,
                  "delivery_updated_at": now(), "delivery_next_at": next_at}},
    )
    logger.warning("Instagram delivery %s: client_id=%s message_id=%s attempt=%s",
                   status, claim["client_id"], claim["_id"], attempt)
    return status, next_at


async def deliver_reply(reply: dict) -> None:
    """Create photo records idempotently, then deliver text and photos in order."""
    database = db()
    key = {"_id": reply["_id"], "client_id": reply["client_id"]}
    status, _ = await _deliver(reply)
    photos = reply.get("delivery_photos", [])
    if status in {"failed", "cancelled"} and photos:
        # A concurrent delivery pass may already have created the photo rows.
        await database.messages.update_many(
            {"_id": {"$in": [photo["_id"] for photo in photos]}, "client_id": reply["client_id"],
             "delivery_status": "pending"},
            {"$set": {"delivery_status": status, "delivery_complete": True, "delivery_updated_at": now(),
                      "delivery_error": "Photo skipped because its text reply was not delivered."}},
        )
    if status in {"pending", "sending"}:
        return
    if status == "sent":
        for photo in photos:
            photo_key = {"_id": photo["_id"], "client_id": reply["client_id"]}
            try:
                await database.messages.update_one(photo_key, {"$setOnInsert": photo}, upsert=True)
            except DuplicateKeyError:
                if not await database.messages.find_one(photo_key, {"_id": 1}):
                    raise
            photo_status, next_at = await _deliver(photo)
            if photo_status in {"pending", "sending"}:
                # Postpone larger batches when a photo needs to retry.
                await database.messages.update_one(
                    key, {"$set": {"delivery_next_at": max(now() + timedelta(seconds=5), next_at.replace(tzinfo=timezone.utc) if next_at else now())}},
                )
                return
    await database.messages.update_one(key, {"$set": {"delivery_complete": True}})


async def recover_deliveries() -> None:
    database = db()
    current = now()
    await database.messages.update_many(
        {"delivery_status": "sending", "delivery_updated_at": {"$lt": current - timedelta(minutes=2)}},
        {"$set": {"delivery_status": "failed", "delivery_updated_at": current,
                  "delivery_error": "Delivery was interrupted. Check the Instagram inbox before resending."}},
    )
    pending = database.messages.find({
        "delivery_complete": False,
        "delivery_status": {"$in": ["pending", "sent", "failed"]},
        "delivery_next_at": {"$lte": current},
    }).sort("delivery_next_at", 1).limit(20)
    async for reply in pending:
        try:
            await deliver_reply(reply)
        except Exception:
            logger.exception("Could not recover Instagram reply %s", reply["_id"])
