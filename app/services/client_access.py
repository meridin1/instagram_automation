"""Calendar-based access for automatic Instagram replies."""

from calendar import monthrange
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


from app.models.schemas import ClientAccessInput

IST = ZoneInfo("Asia/Kolkata")
ACCOUNT_FIELDS = {
    "_id": 1, "client_id": 1, "username": 1, "instagram_user_id": 1,
    "active": 1, "webhook_subscribed": 1, "webhook_subscribed_at": 1,
    "created_at": 1, "updated_at": 1,
}


def utc(value: datetime) -> datetime:
    # MongoDB stores UTC and Motor can return naive UTC datetimes.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def plan_record(plan: ClientAccessInput, *, starts_by_default: datetime | None = None) -> dict:
    return {
        "plan": plan.plan,
        "not_before": utc(plan.starts_at) if plan.starts_at else starts_by_default,
    }


def first_connection(accounts: list[dict]) -> datetime | None:
    dates = []
    for account in accounts:
        if account.get("active") is not True:
            continue
        connected_at = account.get("webhook_subscribed_at")
        if not connected_at and account.get("webhook_subscribed"):
            connected_at = account.get("created_at") or account.get("updated_at")
        if connected_at:
            dates.append(utc(connected_at))
    return min(dates, default=None)


def expiry_date(start: datetime, plan: str) -> datetime:
    if plan == "trial":
        return start + timedelta(days=7)
    local = start.astimezone(IST)
    year = local.year + int(local.month == 12)
    month = local.month % 12 + 1
    return utc(local.replace(year=year, month=month, day=min(local.day, monthrange(year, month)[1])))


def access_state(client: dict, accounts: list[dict], *, now: datetime | None = None) -> dict:
    plan = client.get("automation_access")
    if not plan:
        return {"plan": None, "status": "unmanaged", "allows_automation": True}
    current = utc(now or datetime.now(timezone.utc))
    connected_at = first_connection(accounts)
    not_before = plan.get("not_before")
    start = max(connected_at, utc(not_before)) if connected_at and not_before else connected_at
    ends = expiry_date(start, plan["plan"]) if start else None
    if start is None:
        status = "awaiting_instagram"
    elif current < start:
        status = "scheduled"
    elif current >= ends:
        status = "expired"
    else:
        status = "active"
    return {
        "plan": plan["plan"], "status": status, "allows_automation": status == "active",
        "connected_at": connected_at, "requested_start": utc(not_before) if not_before else None,
        "starts_at": start, "ends_at": ends,
    }


async def automation_access_allowed(database, client: dict) -> bool:
    if not client.get("automation_access"):
        return True
    accounts = await database.instagram_accounts.find(
        {"client_id": str(client["_id"]), "active": True}, ACCOUNT_FIELDS,
    ).to_list(None)
    return access_state(client, accounts)["allows_automation"]
