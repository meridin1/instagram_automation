"""Collect short bursts of Instagram text across concurrent webhook requests."""
import asyncio
from datetime import datetime, timedelta, timezone
import time

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

# Allow several short fragments typed by hand while bounding the reply delay.
QUIET_SECONDS = 5
MAX_WAIT_SECONDS = 15


def eligible(event: dict) -> bool:
    return bool(
        event.get("message_id") and event.get("text")
        and not event.get("is_echo")
        and not event.get("source_id") and not event.get("attachment_type") and not event.get("image_url")
        and not event["text"].startswith("[instagram_attachment:")
    )


async def queue_text(database, client_id: str, event: dict):
    batches = database.instagram_text_batches
    event_id = event["message_id"]
    event_key = {"client_id": client_id, "event_ids": event_id}
    scope = {
        "client_id": client_id, "sender_id": event["sender_id"],
        "recipient_id": event["recipient_id"],
    }
    current = datetime.now(timezone.utc)
    windows = {field: {"$gt": current} for field in ("quiet_until", "hard_deadline")}
    for _ in range(5):
        existing = await batches.find_one(event_key, {"_id": 1})
        if existing:
            return existing["_id"]
        # The API process may be idle when a window ends. Close an expired
        # batch before opening a slot for the new message.
        await batches.update_one(
            {**scope, "collecting": True, "$or": [
                {"quiet_until": {"$lte": current}},
                {"hard_deadline": {"$lte": current}},
            ]},
            {"$set": {"collecting": False}},
        )
        try:
            batch = await batches.find_one_and_update(
                {**scope, "collecting": True, **windows, "event_ids": {"$ne": event_id}},
                {"$setOnInsert": {
                    "created_at": current,
                    "hard_deadline": current + timedelta(seconds=MAX_WAIT_SECONDS),
                    "expires_at": current + timedelta(days=7),
                },
                 "$max": {"quiet_until": current + timedelta(seconds=QUIET_SECONDS)},
                 "$push": {"items": {
                     "id": event_id, "text": event["text"], "timestamp": event.get("timestamp"),
                 }, "event_ids": event_id}},
                upsert=True,
                projection={"_id": 1},
                return_document=ReturnDocument.AFTER,
            )
            return batch["_id"]
        except DuplicateKeyError:
            # Another request opened the same slot or queued this event.
            await asyncio.sleep(0)
    raise RuntimeError("Could not queue Instagram text")


async def seal_batch(database, batch_id):
    batches = database.instagram_text_batches
    until = time.monotonic() + MAX_WAIT_SECONDS + 2
    while time.monotonic() < until:
        current = datetime.now(timezone.utc)
        sealed = await batches.find_one_and_update(
            {"_id": batch_id, "collecting": True, "$or": [
                {"quiet_until": {"$lte": current}},
                {"hard_deadline": {"$lte": current}},
            ]},
            {"$set": {"collecting": False}},
            return_document=ReturnDocument.AFTER,
        )
        if sealed:
            return sealed
        sealed = await batches.find_one({"_id": batch_id, "collecting": False})
        if sealed:
            return sealed
        await asyncio.sleep(0.2)
    raise TimeoutError("Instagram text batch did not close in time")


def ordered_items(batch: dict) -> list[dict]:
    def timestamp(item):
        try:
            return int(item.get("timestamp") or 0)
        except (TypeError, ValueError):
            return 0
    items = batch["items"]
    return sorted(items, key=timestamp) if all(timestamp(item) for item in items) else items
