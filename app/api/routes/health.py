from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Response
from app.core.security import get_admin_user
from app.database.mongo import db

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    await db().command("ping")
    return {"status": "ok", "service": "meridin-instagram"}


@router.get("/health/delivery", dependencies=[Depends(get_admin_user)])
async def delivery_health(response: Response):
    database = db()
    heartbeat = await database.service_health.find_one({"_id": "instagram_recovery"})
    last_run = heartbeat.get("last_run_at") if heartbeat else None
    healthy = bool(last_run and datetime.now(timezone.utc) - last_run.replace(tzinfo=timezone.utc) < timedelta(minutes=3))
    if not healthy:
        response.status_code = 503
    return {"status": "ok" if healthy else "stale", "last_recovery_at": last_run}
