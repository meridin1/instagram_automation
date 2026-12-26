from datetime import datetime, timezone
from typing import Annotated, Literal

from bson import ObjectId
from pymongo import ReturnDocument
from fastapi import APIRouter, Depends, HTTPException, Query
from app.core.security import get_client_id
from app.database.mongo import db
from app.models.schemas import HumanMessage
from app.services.conversation_service import list_conversations
from app.services.handover import cancel_pending_replies, ownership, seller_reply
from app.services.instagram_delivery import deliver_reply
from app.services.usage_service import record_message

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
async def conversations(
    status: str | None = Query(default=None),
    resolve_usernames: bool = True,
    client_id: str = Depends(get_client_id),
):
    return await list_conversations(client_id, status, resolve_usernames=resolve_usernames)


@router.get("/{conversation_id}/messages")
async def messages(
    conversation_id: str,
    client_id: str = Depends(get_client_id),
    limit: Annotated[int, Query(ge=1, le=500)] = 500,
    before: str | None = None,
):
    try:
        oid = ObjectId(conversation_id)
    except Exception:
        raise HTTPException(400, "Invalid conversation id")
    convo = await db().conversations.find_one({"_id": oid, "client_id": client_id})
    if not convo:
        raise HTTPException(404, "Conversation not found")
    scope = {"conversation_id": oid, "client_id": client_id}
    message_collection = db().messages
    if before is not None:
        if not ObjectId.is_valid(before):
            raise HTTPException(400, "Invalid message cursor")
        anchor_id = ObjectId(before)
        anchor = await message_collection.find_one({**scope, "_id": anchor_id}, {"created_at": 1})
        if not anchor:
            raise HTTPException(404, "Message cursor not found")
        timestamp = anchor.get("created_at")
        same_time = {"created_at": timestamp, "_id": {"$lt": anchor_id}}
        scope["$or"] = [same_time, {"created_at": {"$lt": timestamp}}, {"created_at": None}] if timestamp else [same_time]
    cursor = message_collection.find(scope).sort([("created_at", -1), ("_id", -1)]).limit(limit)
    latest = [
        {
            "id": str(m["_id"]),
            "direction": m["direction"],
            "sender_id": m.get("sender_id"),
            "text": m["text"],
            "delivery_status": m.get("delivery_status", "sent"),
            "delivery_error": m.get("delivery_error"),
            "intent": m.get("intent"),
            "intent_source": m.get("intent_source"),
            "entities": m.get("entities", {}),
            "created_at": m.get("created_at"),
        }
        async for m in cursor
    ]
    return list(reversed(latest))


@router.post("/{conversation_id}/mode")
async def set_mode(conversation_id: str, mode: Literal["ai", "smart", "human"],
                   minutes: Literal["0", "5", "15", "30"] = "15",
                   client_id: str = Depends(get_client_id)):
    if not ObjectId.is_valid(conversation_id):
        raise HTTPException(400, "Invalid conversation id")
    database = db()
    current = datetime.now(timezone.utc)
    scope = {"_id": ObjectId(conversation_id), "client_id": client_id}
    fields = ownership(mode, int(minutes), current, seller=mode == "smart")
    updated = await database.conversations.find_one_and_update(
        scope, {"$set": fields, "$inc": {"handover_version": 1}},
        projection={"handover_version": 1}, return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(404, "Conversation not found")
    await cancel_pending_replies(database, scope, updated["handover_version"], current,
                                 "Conversation mode changed.")
    return fields


@router.post("/{conversation_id}/takeover")
async def takeover(conversation_id: str, client_id: str = Depends(get_client_id)):
    return await set_mode(conversation_id, "human", "15", client_id)


@router.post("/{conversation_id}/resume")
async def resume(conversation_id: str, client_id: str = Depends(get_client_id)):
    return await set_mode(conversation_id, "ai", "15", client_id)


@router.post("/{conversation_id}/reply")
async def human_reply(conversation_id: str, payload: HumanMessage, client_id: str = Depends(get_client_id)):
    try:
        oid = ObjectId(conversation_id)
    except Exception:
        raise HTTPException(400, "Invalid conversation id")
    convo = await db().conversations.find_one({"_id": oid, "client_id": client_id})
    if not convo:
        raise HTTPException(404, "Conversation not found")
    account_query = {"client_id": client_id, "active": True}
    if convo.get("instagram_account_id"):
        account_query["_id"] = ObjectId(convo["instagram_account_id"])
    account = await db().instagram_accounts.find_one(account_query)
    if not account:
        raise HTTPException(400, "No active Instagram account")
    created_at = datetime.now(timezone.utc)
    outbound = {
        "_id": ObjectId(),
        "conversation_id": oid,
        "client_id": client_id,
        "direction": "outbound",
        "sender_id": "human",
        "text": payload.text,
        "delivery_status": "pending",
        "delivery_complete": False,
        "delivery_next_at": created_at,
        "delivery_account_id": account["_id"],
        "delivery_recipient_id": convo["sender_id"],
        "created_at": created_at,
    }
    # Pause automation as soon as the seller takes ownership of the thread.
    await seller_reply(db(), {"_id": oid, "client_id": client_id}, created_at)
    await db().messages.insert_one(outbound)
    await record_message(client_id, "outbound", payload.text)
    await deliver_reply(outbound)
    saved = await db().messages.find_one({"_id": outbound["_id"], "client_id": client_id})
    if saved["delivery_status"] == "failed":
        raise HTTPException(502, saved["delivery_error"])
    if saved["delivery_status"] != "sent":
        return {"ok": True, "status": "pending"}
    return {"ok": True, "status": "sent", "meta": {"message_id": saved["meta_message_id"]}}
