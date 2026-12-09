from datetime import datetime, timezone
from bson import ObjectId
from fastapi import HTTPException
from app.database.mongo import db
from app.services.semantic_search_service import product_variants, variant_quantity


def now():
    return datetime.now(timezone.utc)


def serialize(doc: dict | None):
    if not doc:
        return None
    out = dict(doc)
    variants = product_variants(doc)
    if variants:
        out["quantity"] = sum(variant_quantity(variant) for variant in variants)
        out["stock"] = out["quantity"] > 0
    # Internal CLIP vectors are large and must never be sent to the dashboard/API.
    for private_field in ("visual_embedding", "embedding"):
        out.pop(private_field, None)
    if "_id" in out:
        out["id"] = str(out.pop("_id"))
    return out


async def get_product(client_id: str, product_id: str | None):
    if not product_id:
        return None
    try:
        oid = ObjectId(product_id)
    except Exception:
        return None
    return await db().products.find_one({"_id": oid, "client_id": client_id})


async def create_product(client_id: str, data: dict):
    if data.get("sale_price") is not None and data["sale_price"] > data["price"]:
        raise HTTPException(400, "sale_price cannot be greater than price")
    data = dict(data)
    if isinstance(data.get("sku"), str):
        data["sku"] = data["sku"].strip() or None
    data["client_id"] = client_id
    data["created_at"] = now()
    data["updated_at"] = now()
    result = await db().products.insert_one(data)
    return serialize(await db().products.find_one({"_id": result.inserted_id, "client_id": client_id}))


async def update_product(client_id: str, product_id: str, data: dict):
    try:
        oid = ObjectId(product_id)
    except Exception:
        raise HTTPException(400, "Invalid product id")
    clean = {k: v for k, v in data.items() if v is not None}
    current = await db().products.find_one({"_id": oid, "client_id": client_id})
    if not current:
        raise HTTPException(404, "Product not found")
    price = clean.get("price", current["price"])
    sale_price = clean.get("sale_price", current.get("sale_price"))
    if sale_price is not None and sale_price > price:
        raise HTTPException(400, "sale_price cannot be greater than price")
    clean["updated_at"] = now()
    await db().products.update_one({"_id": oid, "client_id": client_id}, {"$set": clean})
    return serialize(await db().products.find_one({"_id": oid, "client_id": client_id}))


async def product_summary(product: dict) -> dict:
    return {
        "id": str(product["_id"]),
        "name": product.get("name", ""),
        "price": product.get("price", 0),
        "sale_price": product.get("sale_price"),
        "category": product.get("category", ""),
        "department": product.get("department", ""),
        "subcategory": product.get("subcategory", ""),
        "product_type": product.get("product_type", ""),
        "target_gender": product.get("target_gender", ""),
        "brand": product.get("brand", ""),
        "description": product.get("description", ""),
        "sizes": product.get("sizes", []),
        "colors": product.get("colors", []),
        "category_path": product.get("category_path", []),
        "variant_options": product.get("variant_options", []),
        "variants": product.get("variants", []),
        "attributes": product.get("attributes", {}),
        "product_type_extra": product.get("product_type_extra", ""),
        "stock": bool(product.get("stock", False)),
        "quantity": int(product.get("quantity", 0)),
        "product_url": product.get("product_url", ""),
        "image_url": product.get("image_url", ""),
        "active": bool(product.get("active", True)),
    }
