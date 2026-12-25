import asyncio
from datetime import datetime, timezone
from pydantic import BaseModel
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError
from app.core.config import settings
from app.core.security import get_admin_user, hash_password
from app.database.mongo import db
from app.models.schemas import AdminClientCreate, AdminClientUpdate, ClientAccessInput
from app.services.client_access import ACCOUNT_FIELDS, access_state, plan_record, utc

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _now(): return datetime.now(timezone.utc)

def _client(doc):
    if not doc: return None
    out = dict(doc); out["id"] = str(out.pop("_id"))
    out.pop("llm_api_key_encrypted", None); out.pop("llm_api_key", None); out.pop("access_token", None)
    return out

@router.get("/me")
async def admin_me(user=Depends(get_admin_user)):
    return user

@router.get("/stats")
async def stats(user=Depends(get_admin_user)):
    database = db()
    llm_month = await database.client_usage.aggregate([{"$match":{"month":datetime.now(timezone.utc).strftime("%Y-%m")}}, {"$group":{"_id":None,"n":{"$sum":"$llm_requests"},"tokens":{"$sum":"$llm_total_tokens"},"bytes":{"$sum":{"$add":["$data_in_bytes","$data_out_bytes"]}}}}]).to_list(1)
    usage = llm_month[0] if llm_month else {}
    return {
        "clients": await database.clients.count_documents({"is_system": {"$ne": True}}),
        "active_clients": await database.clients.count_documents({"is_system": {"$ne": True}, "active": {"$ne": False}}),
        "disabled_clients": await database.clients.count_documents({"is_system": {"$ne": True}, "active": False}),
        "users": await database.users.count_documents({}),
        "pending_applications": await database.signup_applications.count_documents({"status": "pending"}),
        "products": await database.products.count_documents({}),
        "conversations": await database.conversations.count_documents({}),
        "messages": await database.messages.count_documents({}),
        "instagram_accounts": await database.instagram_accounts.count_documents({"active": True}),
        "llm_requests_this_month": usage.get("n", 0),
        "llm_tokens_this_month": usage.get("tokens", 0),
        "data_bytes_this_month": usage.get("bytes", 0),
    }

@router.get("/overview")
async def overview(user=Depends(get_admin_user)):
    """Small initial payload for the admin landing page."""
    database = db()
    scope = {"is_system": {"$ne": True}}
    pending = {"status": "pending"}
    month = _now().strftime("%Y-%m")
    clients, disabled, connected, applications, pending_count, month_usage = await asyncio.gather(
        database.clients.count_documents(scope),
        database.clients.count_documents({**scope, "active": False}),
        database.instagram_accounts.count_documents({"active": True}),
        database.signup_applications.find(pending, {"_id": 0, "brand_name": 1, "email": 1})
        .sort("created_at", 1).limit(3).to_list(3),
        database.signup_applications.count_documents(pending),
        database.client_usage.aggregate([
            {"$match": {"month": month}},
            {"$group": {"_id": None, "requests": {"$sum": "$llm_requests"},
                        "tokens": {"$sum": "$llm_total_tokens"},
                        "bytes": {"$sum": {"$add": [
                            {"$ifNull": ["$data_in_bytes", 0]}, {"$ifNull": ["$data_out_bytes", 0]},
                        ]}}}},
        ]).to_list(1),
    )
    usage = month_usage[0] if month_usage else {}
    return {
        "clients": clients, "active_clients": clients - disabled, "instagram_accounts": connected,
        "pending_applications": pending_count, "applications": applications,
        "llm_requests_this_month": usage.get("requests", 0), "llm_tokens_this_month": usage.get("tokens", 0),
        "data_bytes_this_month": usage.get("bytes", 0),
    }


@router.get("/clients")
async def list_clients(user=Depends(get_admin_user), include_usage: bool = True):
    database = db()
    clients = await database.clients.find({"is_system": {"$ne": True}}).sort("created_at", -1).to_list(None)
    return await _client_details(database, clients, include_usage=include_usage)


async def _client_details(database, clients: list[dict], *, include_usage: bool = True):
    if not clients:
        return []
    scope = {"client_id": {"$in": [str(client["_id"]) for client in clients]}}
    month = _now().strftime("%Y-%m")
    tasks = [
        database.users.find(scope, {"password_hash": 0}).to_list(None),
        database.instagram_accounts.find({**scope, "active": True}, ACCOUNT_FIELDS)
        .sort("updated_at", -1).to_list(None),
    ]
    if include_usage:
        tasks.extend([
            database.client_usage.find({**scope, "month": month}, {"_id": 0}).to_list(None),
            database.client_usage_totals.find(scope, {"_id": 0}).to_list(None),
        ])
    users, accounts, *usage_data = await asyncio.gather(*tasks)
    monthly, lifetime = usage_data if include_usage else ([], [])
    owners_by_client = {}
    for user_doc in users:
        user_doc["id"] = str(user_doc.pop("_id"))
        owners_by_client.setdefault(user_doc["client_id"], []).append(user_doc)
    monthly_by_client = {doc["client_id"]: doc for doc in monthly}
    lifetime_by_client = {doc["client_id"]: doc for doc in lifetime}
    accounts_by_client = {}
    for account in accounts:
        accounts_by_client.setdefault(account["client_id"], []).append(account)
    result = []
    for client in clients:
        item = _client(client)
        client_id = item["id"]
        item["users"] = owners_by_client.get(client_id, [])
        item["usage_monthly"] = monthly_by_client.get(client_id, {"month": month})
        item["usage_lifetime"] = lifetime_by_client.get(client_id, {})
        workspace_accounts = accounts_by_client.get(client_id, [])
        primary = workspace_accounts[0] if workspace_accounts else {}
        connection = primary.get("webhook_subscribed_at") or primary.get("created_at")
        item["instagram_connected"] = bool(workspace_accounts)
        item["instagram_messaging_active"] = any(account.get("webhook_subscribed") for account in workspace_accounts)
        item["connected_instagram_username"] = primary.get("username")
        item["instagram_connected_at"] = utc(connection) if connection else None
        item["access"] = access_state(client, workspace_accounts)
        result.append(item)
    return result




@router.get("/clients/{client_id}")
async def client_details(client_id: str, user=Depends(get_admin_user)):
    database = db()
    client = await database.clients.find_one(_merchant_filter(client_id))
    if not client:
        raise HTTPException(404, "Client not found")
    return (await _client_details(database, [client]))[0]


def _merchant_filter(client_id: str) -> dict:
    if not ObjectId.is_valid(client_id):
        raise HTTPException(400, "Invalid client id")
    return {"_id": ObjectId(client_id), "is_system": {"$ne": True}}


@router.put("/clients/{client_id}/access")
async def set_client_access(client_id: str, payload: ClientAccessInput, resume: bool = False, user=Depends(get_admin_user)):
    database = db()
    current = _now()
    client_filter = _merchant_filter(client_id)
    values = {"automation_access": plan_record(payload, starts_by_default=current), "updated_at": current}
    if resume:
        values["automation_enabled"] = True
    result = await database.clients.update_one(client_filter, {"$set": values})
    if not result.matched_count:
        raise HTTPException(404, "Client not found")
    if resume:
        await database.automation_settings.update_one(
            {"client_id": client_id}, {"$set": {"automation_enabled": True, "updated_at": current}}, upsert=True,
        )
    return await client_details(client_id, user)


@router.get("/applications")
async def list_signup_applications(user=Depends(get_admin_user)):
    """Return only pending applications; never expose password hashes."""
    cursor = db().signup_applications.find({"status": "pending"}).sort("created_at", 1)
    items = []
    async for doc in cursor:
        doc_id = str(doc.pop("_id"))
        doc.pop("password_hash", None)
        doc["id"] = doc_id
        items.append(doc)
    return items


@router.post("/applications/{application_id}/approve")
async def approve_signup_application(
    application_id: str, payload: ClientAccessInput | None = None, user=Depends(get_admin_user),
):
    database = db()
    try:
        oid = ObjectId(application_id)
    except Exception as exc:
        raise HTTPException(400, "Invalid application id") from exc

    now = _now()
    app_doc = await database.signup_applications.find_one_and_update(
        {"_id": oid, "status": "pending"},
        {"$set": {"status": "approving", "reviewed_at": now, "reviewed_by": user.get("email", "admin"), "updated_at": now}},
        return_document=True,
    )
    if not app_doc:
        raise HTTPException(404, "Pending application not found; it may already have been reviewed")

    email = app_doc["email"].strip().lower()
    username = (app_doc.get("instagram_username") or "").strip().lstrip("@").lower() or None
    client_id = None
    try:
        if await database.users.find_one({"email": email}):
            raise HTTPException(409, "An account with this email already exists")
        if username and await database.clients.find_one({"instagram_username": username}):
            raise HTTPException(409, "Instagram username is already registered")

        client_doc = {
            "name": app_doc["brand_name"],
            # The sparse unique index skips missing fields, but indexes nulls.
            **({"instagram_username": username} if username else {}),
            "business_information": app_doc.get("business_information", ""),
            "location": app_doc.get("location", ""),
            "delivery_information": app_doc.get("delivery_information", ""),
            "business_hours": app_doc.get("business_hours", ""),
            "language": app_doc.get("language", "English"),
            "tone": app_doc.get("tone", "Friendly"),
            "automation_enabled": app_doc.get("automation_enabled", True),
            "llm_enabled": app_doc.get("llm_enabled", False),
            "rate_limit_per_minute": 60,
            "monthly_llm_limit": 1000,
            "monthly_llm_token_limit": 1000000,
            "monthly_data_limit_mb": 1024,
            "active": True,
            "created_at": now,
            "updated_at": now,
        }
        if not username:
            client_doc.pop("instagram_username", None)
        client_doc["automation_access"] = plan_record(payload or ClientAccessInput(plan="trial"))
        client_result = await database.clients.insert_one(client_doc)
        client_id = str(client_result.inserted_id)
        await database.users.insert_one({
            "client_id": client_id,
            "email": email,
            "password_hash": app_doc["password_hash"],
            "role": "owner",
            "active": True,
            "created_at": now,
            "updated_at": now,
        })
        await database.business_settings.update_one(
            {"client_id": client_id},
            {"$set": {
                "client_id": client_id,
                "business_information": app_doc.get("business_information", ""),
                "location": app_doc.get("location", ""),
                "delivery_info": app_doc.get("delivery_information", ""),
                "business_hours": app_doc.get("business_hours", ""),
                "contact": "",
                "language": app_doc.get("language", "English"),
                "tone": app_doc.get("tone", "Friendly"),
                "updated_at": now,
            }, "$setOnInsert": {"created_at": now}}, upsert=True,
        )
        await database.automation_settings.update_one(
            {"client_id": client_id},
            {"$set": {
                "client_id": client_id,
                "automation_enabled": app_doc.get("automation_enabled", True),
                "llm_enabled": app_doc.get("llm_enabled", False),
                "language": app_doc.get("language", "English"),
                "tone": app_doc.get("tone", "Friendly"),
                "human_handoff_on_unknown": True,
                "low_confidence_threshold": settings.tier1_confidence_threshold,
                "updated_at": now,
            }, "$setOnInsert": {"created_at": now}}, upsert=True,
        )
        await database.signup_applications.update_one(
            {"_id": oid, "status": "approving"},
            {"$set": {"status": "approved", "client_id": client_id, "updated_at": _now()}, "$unset": {"password_hash": ""}},
        )
        return {"ok": True, "message": "Application approved and client workspace created.", "client_id": client_id, "email": email}
    except Exception as exc:
        # Best-effort rollback keeps a failed approval retryable and avoids partial accounts.
        if client_id:
            await database.users.delete_many({"client_id": client_id, "email": email})
            await database.clients.delete_one({"_id": ObjectId(client_id)})
            for collection in ("business_settings", "automation_settings"):
                await database[collection].delete_one({"client_id": client_id})
        await database.signup_applications.update_one(
            {"_id": oid, "status": "approving"},
            {"$set": {"status": "pending", "updated_at": _now()}, "$unset": {"reviewed_at": "", "reviewed_by": ""}},
        )
        if isinstance(exc, HTTPException):
            raise exc
        if isinstance(exc, DuplicateKeyError):
            raise HTTPException(409, "Email or Instagram username is already registered") from exc
        raise


@router.post("/applications/{application_id}/reject")
async def reject_signup_application(application_id: str, user=Depends(get_admin_user)):
    try:
        oid = ObjectId(application_id)
    except Exception as exc:
        raise HTTPException(400, "Invalid application id") from exc
    result = await db().signup_applications.delete_one({"_id": oid, "status": "pending"})
    if not result.deleted_count:
        raise HTTPException(404, "Pending application not found; it may already have been reviewed")
    return {"ok": True, "message": "Application rejected and removed.", "application_id": application_id}

@router.get("/usage")
async def usage_report(user=Depends(get_admin_user)):
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    clients = await list_clients(user)
    rows = []
    for c in clients:
        monthly = c.get("usage_monthly", {})
        lifetime = c.get("usage_lifetime", {})
        rows.append({
            "client_id": c["id"], "brand_name": c.get("name", ""),
            "email": (c.get("users") or [{}])[0].get("email", ""),
            "month": month,
            "monthly_llm_requests": int(monthly.get("llm_requests", 0)),
            "monthly_llm_tokens": int(monthly.get("llm_total_tokens", 0)),
            "monthly_data_bytes": int(monthly.get("data_in_bytes", 0)) + int(monthly.get("data_out_bytes", 0)),
            "monthly_messages": int(monthly.get("messages_in", 0)) + int(monthly.get("messages_out", 0)),
            "total_llm_requests": int(lifetime.get("llm_requests", 0)),
            "total_llm_tokens": int(lifetime.get("llm_total_tokens", 0)),
            "total_data_bytes": int(lifetime.get("data_in_bytes", 0)) + int(lifetime.get("data_out_bytes", 0)),
            "total_messages": int(lifetime.get("messages_in", 0)) + int(lifetime.get("messages_out", 0)),
            "rate_limit_per_minute": int(c.get("rate_limit_per_minute", 60)),
            "monthly_llm_limit": int(c.get("monthly_llm_limit", 1000)),
            "monthly_llm_token_limit": int(c.get("monthly_llm_token_limit", 1000000)),
            "monthly_data_limit_mb": int(c.get("monthly_data_limit_mb", 1024)),
            "llm_enabled": bool(c.get("llm_enabled", False)),
            "active": c.get("active", True) is not False,
        })
    return {"month": month, "clients": rows}

@router.post("/clients", status_code=201)
async def create_client(payload: AdminClientCreate, user=Depends(get_admin_user)):
    database=db(); now=_now(); email=payload.email.strip().lower(); username=(payload.instagram_username or "").strip().lstrip("@").lower() or None
    if await database.users.find_one({"email":email}): raise HTTPException(409,"Email already registered")
    if username and await database.clients.find_one({"instagram_username":username}): raise HTTPException(409,"Instagram username already registered")
    client={"name":payload.brand_name.strip(),"instagram_username":username,"business_information":payload.business_information,"location":payload.location,"delivery_information":payload.delivery_information,"business_hours":payload.business_hours,"language":payload.language,"tone":payload.tone,"automation_enabled":payload.automation_enabled,"llm_enabled":payload.llm_enabled,"rate_limit_per_minute":payload.rate_limit_per_minute,"monthly_llm_limit":payload.monthly_llm_limit,"monthly_llm_token_limit":payload.monthly_llm_token_limit,"monthly_data_limit_mb":payload.monthly_data_limit_mb,"active":True,"created_at":now,"updated_at":now}
    if not username:
        client.pop("instagram_username", None)
    if payload.access:
        client["automation_access"] = plan_record(payload.access)
    try:
        cr=await database.clients.insert_one(client); cid=str(cr.inserted_id)
        await database.users.insert_one({"client_id":cid,"email":email,"password_hash":hash_password(payload.password),"role":"owner","active":True,"created_at":now,"updated_at":now})
        await database.business_settings.update_one({"client_id":cid},{"$set":{"client_id":cid,"business_information":payload.business_information,"location":payload.location,"delivery_info":payload.delivery_information,"business_hours":payload.business_hours,"contact":"","language":payload.language,"tone":payload.tone,"updated_at":now},"$setOnInsert":{"created_at":now}},upsert=True)
        await database.automation_settings.update_one({"client_id":cid},{"$set":{"client_id":cid,"automation_enabled":payload.automation_enabled,"llm_enabled":payload.llm_enabled,"language":payload.language,"tone":payload.tone,"human_handoff_on_unknown":True,"low_confidence_threshold":settings.tier1_confidence_threshold,"updated_at":now},"$setOnInsert":{"created_at":now}},upsert=True)
    except DuplicateKeyError as exc: raise HTTPException(409,"Email or Instagram username already registered") from exc
    return {"ok":True,"client_id":cid,"email":email}

@router.patch("/clients/{client_id}")
async def update_client(client_id:str,payload:AdminClientUpdate,user=Depends(get_admin_user)):
    selector = _merchant_filter(client_id)
    current = await db().clients.find_one(selector)
    if not current: raise HTTPException(404,"Client not found")
    data=payload.model_dump(exclude_unset=True)
    if "brand_name" in data:
        data["name"] = data.pop("brand_name")
    unset = {}
    if "instagram_username" in data:
        username = (data["instagram_username"] or "").strip().lstrip("@").lower()
        if username:
            data["instagram_username"] = username
        else:
            data.pop("instagram_username")
            unset["instagram_username"] = ""
    if "email" in data:
        email=data.pop("email").strip().lower()
        await db().users.update_one({"client_id":client_id,"role":"owner"},{"$set":{"email":email,"updated_at":_now()}})
    if "password" in data:
        pw=data.pop("password")
        if pw: await db().users.update_one({"client_id":client_id,"role":"owner"},{"$set":{"password_hash":hash_password(pw),"updated_at":_now()}})
    data["updated_at"]=_now()
    update = {"$set": data}
    if unset:
        update["$unset"] = unset
    await db().clients.update_one(selector, update)
    sync_fields = {k: data[k] for k in ("automation_enabled", "llm_enabled", "language", "tone") if k in data}
    if sync_fields:
        sync_fields["updated_at"] = _now()
        await db().automation_settings.update_one({"client_id": client_id}, {"$set": sync_fields}, upsert=True)
    business_fields = {
        ("delivery_info" if key == "delivery_information" else key): data[key]
        for key in ("business_information", "location", "delivery_information", "business_hours", "language", "tone")
        if key in data
    }
    if business_fields:
        business_fields["updated_at"] = data["updated_at"]
        await db().business_settings.update_one({"client_id": client_id}, {"$set": business_fields}, upsert=True)
    return _client(await db().clients.find_one(selector))

@router.post("/clients/{client_id}/disable")
async def disable_client(client_id:str,user=Depends(get_admin_user)):
    return await _set_client_active(client_id,False)

@router.post("/clients/{client_id}/enable")
async def enable_client(client_id:str,user=Depends(get_admin_user)):
    return await _set_client_active(client_id,True)

async def _set_client_active(client_id, active):
    r=await db().clients.update_one(_merchant_filter(client_id),{"$set":{"active":active,"updated_at":_now()}})
    if not r.matched_count: raise HTTPException(404,"Client not found")
    await db().users.update_many({"client_id":client_id},{"$set":{"active":active,"updated_at":_now()}})
    return {"ok":True,"active":active,"client_id":client_id}

@router.delete("/clients/{client_id}")
async def delete_client(client_id:str,user=Depends(get_admin_user)):
    selector = _merchant_filter(client_id)
    client = await db().clients.find_one(selector)
    if not client: raise HTTPException(404,"Client not found")
    for collection in ["users","products","conversations","messages","instagram_accounts","product_mappings","business_settings","automation_settings","client_usage","client_usage_totals","client_rate_windows","llm_usage_events"]:
        await db()[collection].delete_many({"client_id":client_id})
    await db().clients.delete_one(selector)
    return {"ok":True,"deleted_client_id":client_id}
