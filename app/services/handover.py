"""Thread ownership shared by the inbox, Instagram echoes and automated delivery."""
import re
from datetime import datetime, timedelta, timezone

from app.services.intent import is_existing_order_complaint

SAFE = {
    "product_inquiry", "product_details", "product_search", "product_availability",
    "product_comparison", "product_price", "product_size", "product_color",
    "product_link", "product_alternatives", "media_product_identification",
    "delivery_query", "delivery_time_query", "location_query", "business_hours_query",
    "return_policy_query", "exchange_policy_query",
}
SELLER = {
    "order_request", "purchase_interest", "order_status", "cancel_order",
    "complaint", "delivery_issue", "return_request", "exchange_request", "human_handoff",
}
TRANSACTION = re.compile(
    r"\b(?:orders?|ordered|refund\w*|payments?|paid|upi|transaction|cancel\w*|tracking|"
    r"confirm\w*|complaint|paisa|panam|bill|receipt)\b|"
    r"ഓർഡ|ഓര്‍ഡ|ഓഡർ|പണം|പേയ്മെ|പേയ്‌മെ|റീഫണ്ട|റിഫണ്ട|കാൻസൽ|പരാതി|"
    r"\b(?:my|ente)\s+(?:parcel|delivery|shipment)\b", re.I,
)


def mode(thread):
    return thread.get("handover_mode") or ("ai" if thread.get("automation_enabled", True) else "human")


def ownership(choice, minutes, current, *, seller=False):
    return {
        "handover_mode": choice, "handover_minutes": minutes,
        "status": "active" if choice == "ai" else "human",
        "automation_enabled": choice == "ai", "updated_at": current,
        "seller_active_at": current if seller else None,
        "resume_at": current + timedelta(minutes=minutes) if choice == "smart" and minutes else None,
        "needs_human": False,
    }


async def cancel_pending_replies(database, scope, version, current, reason):
    # Never cancel a reply queued under the new ownership version.
    await database.messages.update_many(
        {"client_id": scope["client_id"], "conversation_id": scope["_id"],
         "sender_id": "meridin", "delivery_status": "pending",
         "$or": [{"handover_version": None}, {"handover_version": {"$lt": version}}]},
        {"$set": {"delivery_status": "cancelled", "delivery_complete": True,
                  "delivery_updated_at": current, "delivery_error": reason}},
    )


async def seller_reply(database, scope, current):
    # An explicit Human Only selection survives seller activity.
    await database.conversations.update_one(scope, [
        {"$set": {
            "handover_mode": {"$cond": [{"$or": [
                {"$eq": ["$handover_mode", "human"]},
                {"$and": [{"$eq": [{"$ifNull": ["$handover_mode", None]}, None]},
                          {"$eq": ["$automation_enabled", False]}]},
            ]}, "human", "smart"]},
            "handover_minutes": {"$ifNull": ["$handover_minutes", 15]},
            "handover_version": {"$add": [{"$ifNull": ["$handover_version", 0]}, 1]},
            "seller_active_at": current, "updated_at": current, "needs_human": False,
            "status": "human", "automation_enabled": False,
        }},
        {"$set": {"resume_at": {"$cond": [
            {"$and": [{"$eq": ["$handover_mode", "smart"]}, {"$gt": ["$handover_minutes", 0]}]},
            {"$add": [current, {"$multiply": ["$handover_minutes", 60000]}]}, None,
        ]}}},
    ])
    updated = await database.conversations.find_one(
        {**scope, "seller_active_at": current}, {"handover_version": 1},
    )
    if isinstance(updated, dict) and "handover_version" in updated:
        await cancel_pending_replies(database, scope, updated["handover_version"], current, "Seller replied.")


async def expire_handover(database, scope):
    await database.conversations.update_many(
        {**scope, "handover_mode": "smart", "resume_at": {"$lte": datetime.now(timezone.utc), "$type": "date"}},
        {"$set": {"handover_mode": "ai", "status": "active", "automation_enabled": True,
                  "resume_at": None, "seller_active_at": None}},
    )


def route(thread, intent, text):
    labels = {intent.intent, *(intent.secondary_intents or [])}
    if labels & SELLER or TRANSACTION.search(text) or is_existing_order_complaint(text):
        return "seller"
    if mode(thread) == "smart" and not labels.issubset(SAFE):
        return "seller"
    return "automatic"
