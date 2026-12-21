import asyncio
from datetime import datetime, timezone
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from app.database.mongo import db
from app.models.public import public_workspace
from app.models.schemas import ClientCreate, BusinessSettingsUpdate, AutomationSettingsUpdate
from app.core.config import settings
from app.core.security import get_client_id
from app.services.client_meta_config_service import public_client_meta_config, save_client_meta_config
from app.services.semantic_search_service import product_variants, variant_quantity
from app.services.instagram_service import valid_graph_endpoint

router = APIRouter(prefix="/api/clients", tags=["clients"])


@router.get("/me")
async def get_me(client_id: str = Depends(get_client_id)):
    client = await db().clients.find_one({"_id": ObjectId(client_id)})
    if not client:
        raise HTTPException(404, "Client not found")
    return public_workspace(client)


@router.get("/overview")
async def overview(client_id: str = Depends(get_client_id)):
    database = db()
    scope = {"client_id": client_id}

    async def catalogue_counts():
        counts = {"total": 0, "active": 0, "low_stock": 0}
        fields = {"_id": 0, "active": 1, "quantity": 1, "variants.options": 1, "variants.quantity": 1}
        async for product in database.products.find(scope, fields):
            counts["total"] += 1
            if product.get("active"):
                counts["active"] += 1
                variants = product_variants(product)
                quantity = sum(map(variant_quantity, variants)) if variants else variant_quantity(product)
                counts["low_stock"] += 0 < quantity <= 5
        return counts

    summary, recent, total, human, business, automation = await asyncio.gather(
        catalogue_counts(),
        database.conversations.find(
            scope, {"sender_id": 1, "sender_username": 1, "automation_enabled": 1,
                    "updated_at": 1, "context.product_id": 1},
        ).sort("updated_at", -1).limit(5).to_list(length=5),
        database.conversations.count_documents(scope),
        database.conversations.count_documents({**scope, "automation_enabled": False}),
        get_business_settings(client_id),
        get_automation_settings(client_id),
    )
    for conversation in recent:
        conversation["id"] = str(conversation.pop("_id"))
        conversation.setdefault("automation_enabled", True)
    return {
        "products": summary, "conversations": {"total": total, "human": human, "recent": recent},
        "business": {key: business.get(key) for key in ("location", "business_hours")},
        "automation": {key: automation.get(key) for key in ("automation_enabled", "llm_enabled", "llm_available")},
    }


@router.patch("/me")
async def update_me(payload: ClientCreate, client_id: str = Depends(get_client_id)):
    data = payload.model_dump()
    data["updated_at"] = datetime.now(timezone.utc)
    await db().clients.update_one({"_id": ObjectId(client_id)}, {"$set": data})
    client = await db().clients.find_one({"_id": ObjectId(client_id)})
    if not client:
        raise HTTPException(404, "Client not found")
    return public_workspace(client)


@router.get("/meta-config")
async def get_my_meta_config(client_id: str = Depends(get_client_id)):
    return await public_client_meta_config(client_id)


@router.put("/meta-config")
async def update_my_meta_config(payload: dict, client_id: str = Depends(get_client_id)):
    values = dict(payload)
    values["graph_base_url"] = str(values.get("graph_base_url", "https://graph.instagram.com")).strip().rstrip("/")
    values["graph_version"] = str(values.get("graph_version", "v24.0")).strip()
    if not valid_graph_endpoint(values["graph_base_url"], values["graph_version"]):
        raise HTTPException(422, "Use an official Meta Graph origin and a version such as v24.0.")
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
