import asyncio
from datetime import datetime, timezone
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from app.database.mongo import db
from app.models.schemas import ClientCreate, BusinessSettingsUpdate, AutomationSettingsUpdate
from app.core.config import settings
from app.core.security import get_client_id
from app.services.client_meta_config_service import public_client_meta_config, save_client_meta_config
from app.services.client_access import ACCOUNT_FIELDS, access_state
from app.services.conversation_service import serialize_conversation
from app.services.handover import expire_handover

router = APIRouter(prefix="/api/clients", tags=["clients"])


@router.get("/me")
async def get_me(client_id: str = Depends(get_client_id)):
    client = await db().clients.find_one({"_id": ObjectId(client_id)})
    if not client:
        raise HTTPException(404, "Client not found")
    client["id"] = str(client.pop("_id"))
    client.pop("access_token", None)
    return client


def _inbox_queries(database, scope):
    return (
        database.conversations.find(scope, {"context.product_id": 1, "sender_id": 1,
                                            "sender_username": 1, "status": 1,
                                            "automation_enabled": 1, "handover_mode": 1, "needs_human": 1, "updated_at": 1})
        .sort("updated_at", -1).limit(5).to_list(5),
        database.conversations.count_documents(scope),
        database.conversations.count_documents({**scope, "automation_enabled": False}),
    )


@router.get("/inbox-activity")
async def inbox_activity(client_id: str = Depends(get_client_id)):
    database = db()
    scope = {"client_id": client_id}
    await expire_handover(database, scope)
    recent, conversations, human = await asyncio.gather(*_inbox_queries(database, scope))
    return {"recent": [serialize_conversation(doc) for doc in recent],
            "summary": {"conversations": conversations, "human": human}}


@router.get("/dashboard")
async def client_dashboard(client_id: str = Depends(get_client_id)):
    database = db()
    scope = {"client_id": client_id}
    await expire_handover(database, scope)
    low_stock = {**scope, "active": True, "stock": True, "quantity": {"$gt": 0, "$lte": 5}}
    client, accounts, recent, conversations, human, products, active, low, low_products = await asyncio.gather(
        database.clients.find_one({"_id": ObjectId(client_id)}, {
            "name": 1, "instagram_username": 1, "location": 1, "business_hours": 1,
            "automation_enabled": 1, "llm_enabled": 1, "automation_access": 1,
        }),
        database.instagram_accounts.find({**scope, "active": True}, ACCOUNT_FIELDS)
        .sort("updated_at", -1).to_list(None),
        *_inbox_queries(database, scope),
        database.products.count_documents(scope),
        database.products.count_documents({**scope, "active": True}),
        database.products.count_documents(low_stock),
        database.products.find(low_stock, {"name": 1, "image_url": 1, "price": 1, "sale_price": 1,
                                          "quantity": 1, "variants": {"$slice": 1}})
        .sort([("quantity", 1), ("_id", 1)]).limit(5).to_list(5),
    )
    if not client:
        raise HTTPException(404, "Client not found")
    return {
        "client": {key: client.get(key) for key in ("name", "instagram_username")},
        "business": {key: client.get(key) for key in ("location", "business_hours")},
        "automation": {
            "automation_enabled": client.get("automation_enabled", True),
            "llm_enabled": client.get("llm_enabled", False),
            "llm_available": _llm_available(),
        },
        "accounts": [{**{key: value for key, value in account.items() if key != "_id"},
                      "id": str(account["_id"])} for account in accounts],
        "recent": [serialize_conversation(doc) for doc in recent],
        "summary": {"conversations": conversations, "human": human, "products": products, "active": active, "low": low},
        "low_stock": [{**{key: value for key, value in product.items() if key not in {"_id", "variants"}},
                       "id": str(product["_id"]), "has_variants": bool(product.get("variants"))}
                      for product in low_products],
        "access": access_state(client, accounts),
    }


@router.patch("/me")
async def update_me(payload: ClientCreate, client_id: str = Depends(get_client_id)):
    data = payload.model_dump()
    data["updated_at"] = datetime.now(timezone.utc)
    await db().clients.update_one({"_id": ObjectId(client_id)}, {"$set": data})
    client = await db().clients.find_one({"_id": ObjectId(client_id)})
    client["id"] = str(client.pop("_id"))
    return client


@router.get("/meta-config")
async def get_my_meta_config(client_id: str = Depends(get_client_id)):
    return await public_client_meta_config(client_id)


@router.put("/meta-config")
async def update_my_meta_config(payload: dict, client_id: str = Depends(get_client_id)):
    values = dict(payload)
    if not str(values.get("graph_base_url", "https://graph.instagram.com")).startswith("https://"):
        raise HTTPException(422, "graph_base_url must use HTTPS")
    values["graph_version"] = str(values.get("graph_version", "v24.0")).strip()
    if not values["graph_version"].startswith("v"):
        raise HTTPException(422, "Graph API version should look like v24.0")
    return await save_client_meta_config(client_id, values)


@router.get("/business-settings")
async def get_business_settings(client_id: str = Depends(get_client_id)):
    return await db().business_settings.find_one({"client_id": client_id}, {"_id": 0}) or {}


@router.patch("/business-settings")
async def update_business_settings(payload: BusinessSettingsUpdate, client_id: str = Depends(get_client_id)):
    data = payload.model_dump()
    data["updated_at"] = datetime.now(timezone.utc)
    await db().business_settings.update_one({"client_id": client_id}, {"$set": data, "$setOnInsert": {"client_id": client_id}}, upsert=True)
    await db().clients.update_one({"_id": ObjectId(client_id)}, {"$set": {
        "business_information": data["business_information"],
        "location": data["location"],
        "delivery_information": data["delivery_info"],
        "business_hours": data["business_hours"],
        "language": data["language"],
        "tone": data["tone"],
        "updated_at": data["updated_at"],
    }})
    return {"ok": True}


def _llm_available() -> bool:
    return bool(settings.llm_enabled and settings.llm_api_key.strip())


@router.get("/automation-settings")
async def get_automation_settings(client_id: str = Depends(get_client_id)):
    saved = await db().automation_settings.find_one({"client_id": client_id}, {"_id": 0}) or {}
    return {
        "llm_history_mode": "recent",
        "low_confidence_threshold": settings.tier1_confidence_threshold,
        **saved,
        "llm_available": _llm_available(),
    }


@router.patch("/automation-settings")
async def update_automation_settings(payload: AutomationSettingsUpdate, client_id: str = Depends(get_client_id)):
    data = payload.model_dump(exclude_unset=True)
    if data.get("llm_enabled") and not _llm_available():
        raise HTTPException(409, "LLM fallback is unavailable. Ask your Meridin administrator to enable the provider.")
    if not data:
        return {"ok": True}

    data["updated_at"] = datetime.now(timezone.utc)
    await db().automation_settings.update_one(
        {"client_id": client_id}, {"$set": data, "$setOnInsert": {"client_id": client_id}}, upsert=True,
    )
    mirrored = {key: value for key, value in data.items()
                if key in {"automation_enabled", "llm_enabled", "language", "tone", "updated_at"}}
    await db().clients.update_one({"_id": ObjectId(client_id)}, {"$set": mirrored})
    return {"ok": True}
