from datetime import datetime, timezone
from bson import ObjectId
import re

from fastapi import APIRouter, Depends, HTTPException, Query, File, UploadFile
from app.database.mongo import db
from app.models.schemas import ProductCreate, ProductUpdate
from app.core.security import get_client_id
from app.services.product_service import create_product, update_product, serialize
from app.services.semantic_search_service import reindex_product

router = APIRouter(prefix="/api/products", tags=["catalogue"])


@router.post("/upload-image")
async def upload_image(file: UploadFile = File(...), client_id: str = Depends(get_client_id)):
    """Upload a product photo to this tenant's Cloudflare R2 object prefix."""
    from app.services.object_storage_service import upload_product_image
    return await upload_product_image(client_id, file)


@router.post("")
async def create(payload: ProductCreate, client_id: str = Depends(get_client_id)):
    doc = await create_product(client_id, payload.model_dump())
    product = await db().products.find_one({"_id": ObjectId(doc["id"]), "client_id": client_id})
    try:
        await reindex_product(client_id, product)
        from app.services.visual_search_service import index_product_image
        await index_product_image(client_id, product)
    except Exception:
        # Product creation must still succeed if optional CLIP/model hosting is unavailable.
        pass
    return doc


@router.get("")
async def list_products(
    q: str = Query(default="", max_length=120),
    category: str = "",
    active: bool | None = None,
    in_stock: bool | None = None,
    client_id: str = Depends(get_client_id),
    list_view: bool = False,
):
    query = {"client_id": client_id}
    if q:
        search_term = re.escape(q)
        query["$or"] = [
            {"name": {"$regex": search_term, "$options": "i"}},
            {"sku": {"$regex": search_term, "$options": "i"}},
            {"category": {"$regex": search_term, "$options": "i"}},
            {"department": {"$regex": search_term, "$options": "i"}},
            {"subcategory": {"$regex": search_term, "$options": "i"}},
            {"product_type": {"$regex": search_term, "$options": "i"}},
            {"target_gender": {"$regex": search_term, "$options": "i"}},
            {"brand": {"$regex": search_term, "$options": "i"}},
        ]
    if category:
        query["category"] = category
    if active is not None:
        query["active"] = active
    row_fields = (
        "id", "name", "sku", "department", "category", "subcategory", "product_type",
        "target_gender", "brand", "price", "sale_price", "stock", "quantity", "active",
        "image_url", "instagram_post_id", "instagram_media_id",
    )
    projection = {field: 1 for field in (*row_fields, "variants")} if list_view else None
    products = db().products
    cursor = (products.find(query, projection) if list_view else products.find(query)).sort("created_at", -1)

    def as_row(doc):
        item = serialize(doc)
        return {field: item[field] for field in row_fields if field in item} if list_view else item

    if in_stock is None:
        return [as_row(product) async for product in cursor.limit(500)]
    results = []
    async for product in cursor:
        item = as_row(product)
        available = bool(item.get("stock") and (item.get("quantity") or 0) > 0)
        if available == in_stock:
            results.append(item)
            if len(results) == 500:
                break
    return results


@router.post("/visual-reindex")
async def visual_reindex(client_id: str = Depends(get_client_id)):
    """Precompute CLIP vectors for this client's active catalogue images."""
    from app.core.config import settings
    if not settings.visual_search_enabled:
        raise HTTPException(409, "Visual search is disabled. Set VISUAL_SEARCH_ENABLED=true and install requirements-vision.txt.")
    from app.services.visual_search_service import index_product_image
    cursor = db().products.find({"client_id": client_id, "active": {"$ne": False}})
    indexed = 0
    failed = 0
    async for product in cursor:
        try:
            result = await index_product_image(client_id, product)
            if result.get("ok"):
                indexed += 1
            else:
                failed += 1
        except Exception:
            failed += 1
    return {"ok": failed == 0, "indexed": indexed, "failed": failed, "model": settings.clip_model_name}


@router.get("/{product_id}")
async def get(product_id: str, client_id: str = Depends(get_client_id)):
    try:
        oid = ObjectId(product_id)
    except Exception:
        raise HTTPException(400, "Invalid product id")
    product = await db().products.find_one({"_id": oid, "client_id": client_id})
    if not product:
        raise HTTPException(404, "Product not found")
    return serialize(product)


@router.patch("/{product_id}")
async def update(product_id: str, payload: ProductUpdate, client_id: str = Depends(get_client_id)):
    doc = await update_product(client_id, product_id, payload.model_dump(exclude_unset=True))
    product = await db().products.find_one({"_id": ObjectId(product_id), "client_id": client_id})
    await reindex_product(client_id, product)
    try:
        from app.services.visual_search_service import index_product_image
        await index_product_image(client_id, product)
    except Exception:
        pass
    return doc


@router.delete("/{product_id}")
async def deactivate(product_id: str, client_id: str = Depends(get_client_id)):
    try:
        oid = ObjectId(product_id)
    except Exception:
        raise HTTPException(400, "Invalid product id")
    result = await db().products.update_one({"_id": oid, "client_id": client_id}, {"$set": {"active": False, "updated_at": datetime.now(timezone.utc)}})
    if result.matched_count == 0:
        raise HTTPException(404, "Product not found")
    return {"ok": True, "active": False}


@router.post("/{product_id}/reindex")
async def reindex(product_id: str, client_id: str = Depends(get_client_id)):
    try:
        oid = ObjectId(product_id)
    except Exception:
        raise HTTPException(400, "Invalid product id")
    product = await db().products.find_one({"_id": oid, "client_id": client_id})
    if not product:
        raise HTTPException(404, "Product not found")
    await reindex_product(client_id, product)
    return {"ok": True}
