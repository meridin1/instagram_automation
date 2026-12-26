from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from app.core.config import settings

_client: AsyncIOMotorClient | None = None
_database: AsyncIOMotorDatabase | None = None


async def connect_db():
    global _client, _database
    _client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
    await _client.admin.command("ping")
    _database = _client[settings.mongodb_db]


async def close_db():
    global _client, _database
    if _client:
        _client.close()
    _client = None
    _database = None


def db() -> AsyncIOMotorDatabase:
    if _database is None:
        raise RuntimeError("Database is not connected")
    return _database


async def prepare_database_schema():
    """Run repeatable schema preparation once per schema version and database."""
    database = db()
    # Bump this identifier when startup migrations or indexes change.
    migration = {"_id": "dashboard-sessions-v2"}
    if await database.schema_migrations.find_one(migration, {"_id": 1}):
        return
    await ensure_indexes()
    await database.schema_migrations.update_one(
        migration, {"$setOnInsert": {"completed_at": datetime.now(timezone.utc)}}, upsert=True,
    )


async def ensure_indexes():
    database = db()
    # This is a shared-platform-key architecture: remove legacy per-client LLM keys.
    await database.clients.update_many({}, {"$unset": {"llm_api_key_encrypted": "", "llm_api_key": ""}})
    await database.clients.create_index("instagram_username", unique=True, sparse=True)
    await database.users.create_index("email", unique=True)
    await database.dashboard_sessions.create_index("expires_at", expireAfterSeconds=0)
    await database.signup_applications.create_index("email", unique=True, name="signup_application_email_unique")
    await database.signup_applications.create_index([("status", 1), ("created_at", -1)])
    # MongoDB partial indexes do not support $ne. Remove legacy empty-string values first,
    # then enforce uniqueness only when sku is actually a string.
    await database.products.update_many({"sku": ""}, {"$unset": {"sku": ""}})
    await database.messages.update_many({"external_message_id": ""}, {"$unset": {"external_message_id": ""}})
    await database.products.create_index([("client_id", 1), ("sku", 1)], unique=True, partialFilterExpression={"sku": {"$type": "string"}}, name="client_sku_unique")
    await database.products.create_index([("client_id", 1), ("active", 1)])
    await database.products.create_index([("client_id", 1), ("category", 1)])
    await database.products.create_index([("client_id", 1), ("name", 1)])
    await database.catalogue_options.create_index([("type", 1), ("value_key", 1)], unique=True, partialFilterExpression={"active": True}, name="catalogue_option_type_value_unique")
    # Seed useful clothing-store choices once per option type; admins can add more at any time.
    defaults = {
        "department": ["Women", "Men", "Kids", "Unisex"],
        "category": ["Clothing", "Ethnic Wear", "Western Wear", "Tops", "Bottoms", "Dresses", "Accessories"],
        "subcategory": ["Shirts", "T-shirts", "Kurtis", "Jeans", "Trousers", "Maxi Dresses", "Co-ord Sets", "Palazzos"],
        "product_type": ["Shirt", "T-shirt", "Kurti", "Jeans", "Trousers", "Dress", "Maxi Dress", "Co-ord Set", "Top", "Skirt", "Leggings"],
        "target_gender": ["Women", "Men", "Girls", "Boys", "Unisex"],
        "color": ["Black", "White", "Blue", "Navy Blue", "Red", "Green", "Pink", "Yellow", "Beige", "Brown", "Grey", "Purple", "Maroon", "Orange"],
        "size": ["XS", "S", "M", "L", "XL", "XXL", "28", "30", "32", "34", "36", "38", "40", "42"],
    }
    for kind, values in defaults.items():
        now = datetime.now(timezone.utc)
        await database.catalogue_seed.update_one(
            {"_id": kind},
            {"$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        seed = await database.catalogue_seed.find_one({"_id": kind})
        if seed.get("completed_at"):
            continue
        # Existing collections can have customized options. Preserve them on upgrade.
        if not await database.catalogue_options.count_documents({"type": kind, "seeded_default": {"$ne": True}}):
            for value in values:
                await database.catalogue_options.update_one(
                    {"type": kind, "value_key": value.casefold(), "active": True},
                    {"$setOnInsert": {"value": value, "parent": None, "seeded_default": True,
                                      "created_at": now, "updated_at": now}},
                    upsert=True,
                )
        await database.catalogue_seed.update_one({"_id": kind}, {"$set": {"completed_at": now}})
    # Encrypt any legacy Instagram tokens that were stored in plaintext by older builds.
    from app.services.secret_service import encrypt_secret
    legacy_tokens = database.instagram_accounts.find({"access_token": {"$type": "string", "$ne": ""}, "access_token_encrypted": {"$exists": False}})
    async for account in legacy_tokens:
        await database.instagram_accounts.update_one({"_id": account["_id"]}, {"$set": {"access_token_encrypted": encrypt_secret(account["access_token"])}, "$unset": {"access_token": ""}})
    await database.instagram_accounts.create_index("instagram_user_id", unique=True, name="instagram_account_global_unique")
    await database.conversations.create_index([("client_id", 1), ("sender_id", 1)], unique=True)
    await database.conversations.create_index([("client_id", 1), ("updated_at", -1)])
    await database.conversations.create_index([("client_id", 1), ("automation_enabled", 1)])
    await database.conversations.create_index([("handover_mode", 1), ("resume_at", 1)])
    await database.instagram_accounts.create_index([("client_id", 1), ("active", 1), ("updated_at", -1)])
    await database.client_usage.create_index("month")
    await database.conversation_locks.create_index("lease_until", expireAfterSeconds=300)
    await database.messages.create_index([("client_id", 1), ("conversation_id", 1), ("created_at", -1), ("_id", -1)])
    await database.messages.create_index([("client_id", 1), ("external_message_id", 1)], unique=True, partialFilterExpression={"external_message_id": {"$type": "string"}}, name="client_external_message_unique")
    await database.webhook_events.create_index([("client_id", 1), ("event_id", 1)], unique=True, name="client_webhook_event_unique")
    await database.webhook_events.create_index([("status", 1), ("created_at", 1)])
    await database.webhook_events.create_index([("status", 1), ("retry_at", 1)])
    await database.webhook_events.create_index([("status", 1), ("started_at", 1)])
    await database.messages.create_index(
        [("delivery_complete", 1), ("delivery_next_at", 1)],
        partialFilterExpression={"delivery_complete": False},
    )
    await database.instagram_text_batches.create_index(
        [("client_id", 1), ("sender_id", 1), ("recipient_id", 1)],
        unique=True, partialFilterExpression={"collecting": True}, name="one_collecting_text_batch",
    )
    await database.instagram_text_batches.create_index(
        [("client_id", 1), ("event_ids", 1)], unique=True, name="text_event_single_batch",
    )
    await database.instagram_text_batches.create_index("expires_at", expireAfterSeconds=0)
    await database.product_mappings.create_index([("client_id", 1), ("instagram_media_id", 1)], unique=True)
    await database.business_settings.create_index("client_id", unique=True)
    await database.automation_settings.create_index("client_id", unique=True)
    await database.client_usage.create_index([("client_id", 1), ("month", 1)], unique=True)
    await database.client_usage_totals.create_index("client_id", unique=True)
    await database.client_rate_windows.create_index([("client_id", 1), ("window", 1)], unique=True)
    await database.client_rate_windows.create_index("created_at", expireAfterSeconds=7200)
    await database.llm_usage_events.create_index([("client_id", 1), ("created_at", -1)])
    await database.knowledge_documents.create_index([("client_id", 1), ("active", 1), ("updated_at", -1)])
    await database.ai_evaluation_events.create_index([("client_id", 1), ("created_at", -1)])

    await database.instagram_oauth_states.create_index(
        "state_hash", unique=True, name="instagram_oauth_state_unique"
    )
    await database.instagram_oauth_states.create_index(
        "expires_at", expireAfterSeconds=0, name="instagram_oauth_state_ttl"
    )

