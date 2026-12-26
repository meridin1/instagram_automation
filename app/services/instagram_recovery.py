"""Run Instagram recovery on an always-on process, including for Vercel deployments."""

import asyncio
import logging
from datetime import datetime, timezone

from app.api.routes.instagram import recover_instagram_events
from app.database.mongo import close_db, connect_db, db, ensure_indexes
from app.services.instagram_delivery import recover_deliveries

logger = logging.getLogger(__name__)


async def run_recovery():
    while True:
        try:
            from app.services.handover import expire_handover
            await expire_handover(db(), {})
            await recover_deliveries()
            await recover_instagram_events()
            await db().service_health.update_one(
                {"_id": "instagram_recovery"},
                {"$set": {"last_run_at": datetime.now(timezone.utc)}},
                upsert=True,
            )
        except Exception:
            logger.exception("Instagram recovery pass failed")
        await asyncio.sleep(10)


async def main():
    try:
        await connect_db()
        await ensure_indexes()
        await run_recovery()
    finally:
        await close_db()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
