import asyncio
from datetime import timedelta
import hashlib
import hmac
import json
import os
from unittest.mock import AsyncMock
from uuid import uuid4

from bson import ObjectId
from cryptography.fernet import Fernet
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient, ReadTimeout
import pytest
import pytest_asyncio

from app.core.config import Settings, settings
from app.core.security import create_access_token
from app.database.mongo import db, ensure_indexes
from app.main import app
from app.services import instagram_delivery, instagram_text_batch
from app.services.conversation_service import get_or_create_conversation
from app.services.secret_service import encrypt_secret
from app.services.semantic_search_service import _passes_filters, in_stock_for_size


def test_production_rejects_weak_signing_secret_and_missing_fernet_key():
    jwt_secret = "test-value-" + uuid4().hex
    fernet_key = Fernet.generate_key().decode()
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        Settings(app_env="production", jwt_secret="default", token_encryption_key=fernet_key)
    with pytest.raises(RuntimeError, match="TOKEN_ENCRYPTION_KEY"):
        Settings(app_env="production", jwt_secret=jwt_secret, token_encryption_key="")
    from base64 import urlsafe_b64encode

    fixture = urlsafe_b64encode(b"0123456789abcdef" * 2).decode("ascii")
    with pytest.raises(RuntimeError, match="historical CI fixture"):
        Settings(app_env="production", jwt_secret=jwt_secret, token_encryption_key=fixture)
    assert Settings(app_env="production", jwt_secret=jwt_secret, token_encryption_key=fernet_key).jwt_secret == jwt_secret


def test_stock_filter_respects_variant_combination_and_budget():
    product = {"stock": False, "quantity": 0, "price": 999, "variants": [
        {"options": {"Waist": "32", "Colour": "Black"}, "quantity": 4, "price": 1199},
        {"options": {"Waist": "32", "Colour": "Blue"}, "quantity": 0, "price": 999},
    ]}
    assert in_stock_for_size(product, "32", "black")
    assert not in_stock_for_size(product, "32", "blue")
    assert _passes_filters(product, {"SIZE": "32", "COLOR": "black", "IN_STOCK": True, "MAX_PRICE": 1200})
    assert not _passes_filters(product, {"SIZE": "32", "COLOR": "black", "IN_STOCK": True, "MAX_PRICE": 1000})


@pytest_asyncio.fixture
async def mongo_app(monkeypatch):
    uri = os.getenv("MONGODB_TEST_URI")
    if not uri:
        pytest.skip("Set MONGODB_TEST_URI to run the MongoDB integration tests")
    monkeypatch.setattr(settings, "mongodb_uri", uri)
    monkeypatch.setattr(settings, "mongodb_db", f"readiness_test_{uuid4().hex}")
    monkeypatch.setattr(settings, "admin_email", "")
    monkeypatch.setattr(settings, "admin_password", "")
    monkeypatch.setattr(settings, "instagram_app_secret", "fixture-meta-secret")
    monkeypatch.setattr(settings, "instagram_recovery_enabled", False)
    monkeypatch.setattr(instagram_text_batch, "QUIET_SECONDS", 0)
    async with app.router.lifespan_context(app):
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                yield db(), client
        finally:
            await db().client.drop_database(settings.mongodb_db)


async def _tenant(database, name):
    workspace = (await database.clients.insert_one({"name": name, "active": True})).inserted_id
    user = (await database.users.insert_one({
        "email": f"{name}@example.test", "client_id": str(workspace), "active": True, "role": "owner",
    })).inserted_id
    return str(workspace), {"Authorization": f"Bearer {create_access_token(str(user), str(workspace))}"}


@pytest.mark.asyncio
async def test_empty_database_bootstrap_and_tenant_isolation(mongo_app):
    database, client = mongo_app
    assert await database.catalogue_options.count_documents({"type": "size"}) > 0
    count = await database.catalogue_options.count_documents({})
    await asyncio.gather(ensure_indexes(), ensure_indexes())
    assert await database.catalogue_options.count_documents({}) == count

    store_a, owner_a = await _tenant(database, "first")
    store_b, owner_b = await _tenant(database, "second")
    item = await database.products.insert_one({"client_id": store_b, "name": "Second shop jeans", "price": 700})
    thread = await get_or_create_conversation(store_b, "customer")
    for path in [f"/api/products/{item.inserted_id}", f"/api/conversations/{thread['_id']}/messages"]:
        assert (await client.get(path, headers=owner_a)).status_code == 404
        assert (await client.get(path, headers=owner_b)).status_code == 200
    assert (await client.get("/api/admin/clients", headers=owner_a)).status_code == 403
    assert store_a != store_b


@pytest.mark.asyncio
async def test_shared_post_variant_price_and_duplicate_webhook(mongo_app, monkeypatch):
    database, client = mongo_app
    tenant, headers = await _tenant(database, "jeans")
    await database.instagram_accounts.insert_one({
        "client_id": tenant, "instagram_user_id": "shop", "active": True, "identity_verified": True,
        "access_token_encrypted": encrypt_secret("fixture-token"),
    })
    old = await database.products.insert_one({"client_id": tenant, "name": "Old Jeans", "price": 799})
    await get_or_create_conversation(tenant, "buyer", str(old.inserted_id))
    jeans = await database.products.insert_one({
        "client_id": tenant, "active": True, "name": "New Jeans", "price": 999,
        "quantity": 0, "stock": False, "category": "Jeans", "sizes": ["32"], "colors": ["Black"],
        "variants": [{"options": {"Size": "32", "Color": "Black"}, "quantity": 4, "price": 1199}],
    })
    await database.product_mappings.insert_one({
        "client_id": tenant, "instagram_media_id": "9876", "product_id": str(jeans.inserted_id),
    })
    catalogue = await client.get("/api/products?in_stock=true", headers=headers)
    assert any(item["id"] == str(jeans.inserted_id) and item["quantity"] == 4 for item in catalogue.json())
    send = AsyncMock(side_effect=[{"message_id": "meta-1"}, {"message_id": "meta-2"}])
    monkeypatch.setattr(instagram_delivery.InstagramService, "send_text", send)

    async def post(message):
        data = json.dumps({"object": "instagram", "entry": [{"id": "shop", "messaging": [{
            "sender": {"id": "buyer"}, "recipient": {"id": "shop"}, "message": message,
        }]}]}).encode()
        signature = hmac.new(b"fixture-meta-secret", data, hashlib.sha256).hexdigest()
        response = await client.post("/webhooks/instagram", content=data,
                                     headers={"x-hub-signature-256": f"sha256={signature}"})
        assert response.status_code == 200

    await post({"mid": "share", "attachments": [{"type": "ig_post", "payload": {"ig_post_media_id": "9876"}}]})
    price = {"mid": "price", "text": "What is the price for black size 32?"}
    await asyncio.gather(post(price), post(price))
    replies = [call.args[3] for call in send.await_args_list]
    assert "New Jeans" in replies[0]
    assert "New Jeans" in replies[1] and "₹1199" in replies[1]
    assert len(replies) == 2


@pytest.mark.asyncio
async def test_photo_retries_after_restart_without_resending_text(mongo_app, monkeypatch):
    database, _ = mongo_app
    tenant, _ = await _tenant(database, "retry")
    account = (await database.instagram_accounts.insert_one({
        "client_id": tenant, "instagram_user_id": "shop", "active": True,
        "access_token_encrypted": encrypt_secret("fixture-token"),
    })).inserted_id
    current = instagram_delivery.now()
    thread = await get_or_create_conversation(tenant, "buyer", instagram_account_id=str(account))
    fields = {"client_id": tenant, "conversation_id": thread["_id"], "sender_id": "meridin",
              "direction": "outbound", "delivery_status": "pending", "delivery_account_id": account,
              "delivery_recipient_id": "buyer", "delivery_next_at": current}
    photo = {**fields, "_id": ObjectId(), "text": "[instagram_attachment:image]",
             "delivery_image_url": "https://example.test/jeans.jpg"}
    reply = {**fields, "_id": ObjectId(), "text": "Here are the jeans.",
             "delivery_complete": False, "delivery_photos": [photo]}
    await database.messages.insert_one(reply)
    send_text = AsyncMock(return_value={"message_id": "text-id"})
    send_image = AsyncMock(side_effect=[
        HTTPException(502, {"instagram_status": 429}), {"message_id": "image-id"},
    ])
    monkeypatch.setattr(instagram_delivery.InstagramService, "send_text", send_text)
    monkeypatch.setattr(instagram_delivery.InstagramService, "send_image", send_image)
    await asyncio.gather(instagram_delivery.deliver_reply(reply), instagram_delivery.deliver_reply(reply))
    assert (await database.messages.find_one({"_id": photo["_id"]}))["delivery_status"] == "pending"
    await database.messages.update_many({}, {"$set": {"delivery_next_at": current - timedelta(seconds=1)}})

    await instagram_delivery.recover_deliveries()

    assert (await database.messages.find_one({"_id": reply["_id"]}))["delivery_complete"] is True
    assert (await database.messages.find_one({"_id": photo["_id"]}))["meta_message_id"] == "image-id"
    assert send_text.await_count == 1 and send_image.await_count == 2


def test_timeout_after_request_is_not_automatically_resent():
    error = HTTPException(504, "Timed out")
    error.__cause__ = ReadTimeout("response timeout")
    retry, message = instagram_delivery._failure_state(error)
    assert not retry and "before resending" in message


@pytest.mark.asyncio
async def test_acknowledged_event_is_recovered_without_the_request_task(mongo_app, monkeypatch):
    from fastapi import BackgroundTasks
    from app.api.routes import instagram

    database, _ = mongo_app
    tenant, _ = await _tenant(database, "recover")
    await database.instagram_accounts.insert_one({
        "client_id": tenant, "instagram_user_id": "shop", "active": True,
        "access_token_encrypted": encrypt_secret("fixture-token"),
    })
    send = AsyncMock(return_value={"message_id": "meta-recovered"})
    monkeypatch.setattr(instagram_delivery.InstagramService, "send_text", send)
    event = {"message_id": "lost-task", "sender_id": "buyer", "recipient_id": "shop", "text": "Hello"}
    await instagram._dispatch_events(tenant, [event], BackgroundTasks())
    send.assert_not_awaited()
    await database.webhook_events.update_one(
        {"client_id": tenant, "event_id": "lost-task"},
        {"$set": {"created_at": instagram_delivery.now() - timedelta(minutes=1)}},
    )

    await instagram.recover_instagram_events()
    await instagram.recover_instagram_events()

    assert (await database.webhook_events.find_one({"event_id": "lost-task"}))["status"] == "processed"
    send.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("api_style", ["responses", "chat_completions"])
async def test_full_history_reaches_provider_and_resumes_purchase(mongo_app, monkeypatch, api_style):
    from app.services.conversation_service import process_inbound
    from app.services.llm_service import LLMService

    database, api = mongo_app
    tenant, headers = await _tenant(database, "full-history")
    other, other_headers = await _tenant(database, "other-history")
    monkeypatch.setattr(settings, "llm_enabled", True)
    monkeypatch.setattr(settings, "llm_api_key", "fake-provider-key")
    monkeypatch.setattr(settings, "llm_api_style", api_style)
    response = await api.patch("/api/clients/automation-settings", headers=headers, json={
        "llm_enabled": True, "llm_history_mode": "full",
    })
    assert response.status_code == 200
    assert (await api.get("/api/clients/automation-settings", headers=other_headers)).json()["llm_history_mode"] == "recent"

    product = await database.products.insert_one({
        "client_id": tenant, "active": True, "name": "Black Crewneck T-shirt", "price": 699,
    })
    thread = await get_or_create_conversation(tenant, "buyer", str(product.inserted_id))
    another_thread = await get_or_create_conversation(tenant, "another-buyer")
    start = instagram_delivery.now() - timedelta(days=365)
    oldest = "I want the Black Crewneck T-shirt. " + "Details " * 100
    history = [oldest, *[f"Earlier message {i}" for i in range(12)], "How can I order this?", "Which item?"]
    await database.messages.insert_many([
        {"client_id": tenant, "conversation_id": thread["_id"], "direction": "outbound" if index == len(history) - 1 else "inbound",
         "text": message, "created_at": start + timedelta(seconds=index)}
        for index, message in enumerate(history)
    ])
    await database.messages.insert_many([
        {"client_id": tenant, "conversation_id": another_thread["_id"], "text": "Same store, different thread"},
        {"client_id": other, "conversation_id": thread["_id"], "text": "Different store"},
        {"client_id": tenant, "conversation_id": thread["_id"], "direction": "inbound",
         "external_message_id": "current", "text": "I mean the T-shirt from earlier", "created_at": instagram_delivery.now()},
    ])
    sent_payload = []

    async def fake_provider(self, url, payload, api_key):
        raw = payload["input"] if api_style == "responses" else payload["messages"][-1]["content"]
        sent_payload.append(json.loads(raw))
        return {"intent": "order_request", "entities": {"PRODUCT": "Black Crewneck T-shirt"}, "confidence": 0.97}

    monkeypatch.setattr(LLMService, "_post_and_parse", fake_provider)
    result = await process_inbound(
        client_id=tenant, sender_id="buyer", text="I mean the T-shirt from earlier", external_message_id="current",
    )

    assert result["status"] == "automated"
    assert result["intent_source"] == "tier2_full_history"
    assert sent_payload[0]["message"] == "I mean the T-shirt from earlier"
    context = sent_payload[0]["context"]
    assert context["selected_product"] == "Black Crewneck T-shirt"
    assert [message["text"] for message in context["conversation_history"]] == history
    assert context["conversation_history"][-1]["role"] == "shop"
    state = await database.conversations.find_one({"_id": thread["_id"]})
    assert "conversation_history" not in state["context"] and "recent_messages" not in state["context"]


@pytest.mark.asyncio
@pytest.mark.parametrize("expired_field", ["quiet_until", "hard_deadline"])
async def test_batch_windows_split_late_messages_even_when_api_has_not_sealed(mongo_app, monkeypatch, expired_field):
    database, _ = mongo_app
    tenant, _ = await _tenant(database, "batch-window")
    monkeypatch.setattr(instagram_text_batch, "QUIET_SECONDS", 5)
    event = {"message_id": "first", "text": "I need", "sender_id": "buyer", "recipient_id": "shop"}
    first_batch = await instagram_text_batch.queue_text(database, tenant, event)
    second = {**event, "message_id": "second", "text": "black jeans"}
    assert await instagram_text_batch.queue_text(database, tenant, second) == first_batch
    await database.instagram_text_batches.update_one(
        {"_id": first_batch},
        {"$set": {expired_field: instagram_delivery.now() - timedelta(seconds=1)}},
    )
    third = {**event, "message_id": "third", "text": "how long does delivery take?"}
    next_batch = await instagram_text_batch.queue_text(database, tenant, third)

    assert next_batch != first_batch
    assert await instagram_text_batch.queue_text(database, tenant, event) == first_batch
    closed = await instagram_text_batch.seal_batch(database, first_batch)
    assert [item["id"] for item in closed["items"]] == ["first", "second"]
    current = await database.instagram_text_batches.find_one({"_id": next_batch})
    assert current["event_ids"] == ["third"] and current["collecting"] is True


@pytest.mark.asyncio
async def test_saved_local_threshold_controls_fallback_per_store(mongo_app, monkeypatch):
    from app.services import intent_router
    from app.services.conversation_service import process_inbound
    from app.services.intent import IntentResult

    database, api = mongo_app
    monkeypatch.setattr(settings, "llm_enabled", True)
    monkeypatch.setattr(settings, "llm_api_key", "fixture-key")
    shop_a, headers_a = await _tenant(database, "lower-threshold")
    shop_b, headers_b = await _tenant(database, "higher-threshold")
    for headers, threshold in [(headers_a, 0.65), (headers_b, 0.85)]:
        response = await api.patch("/api/clients/automation-settings", headers=headers, json={
            "llm_enabled": True, "low_confidence_threshold": threshold,
        })
        assert response.status_code == 200

    monkeypatch.setattr(intent_router, "classify_tier1", lambda *_: IntentResult("thanks", 0.80, "ml", {}))
    model = AsyncMock(return_value={"intent": "thanks", "entities": {}, "confidence": 0.93})
    monkeypatch.setattr(intent_router, "classify_tier2", model)

    local = await process_inbound(client_id=shop_a, sender_id="buyer", text="Much appreciated")
    external = await process_inbound(client_id=shop_b, sender_id="buyer", text="Much appreciated")

    assert local["intent_source"] == "ml"
    assert external["intent_source"] == "tier2_llm"
    assert model.await_count == 1
    assert model.await_args.kwargs["client_id"] == shop_b


@pytest.mark.asyncio
async def test_dashboard_history_cursor_orders_equal_timestamps_and_is_tenant_scoped(mongo_app):
    from datetime import datetime, timezone

    database, http = mongo_app
    first, owner = await _tenant(database, "paging-first")
    second, _ = await _tenant(database, "paging-second")
    thread = await get_or_create_conversation(first, "paging-customer")
    other = await get_or_create_conversation(second, "paging-customer")
    timestamp = datetime.now(timezone.utc)
    batch = await database.messages.insert_many([
        {"client_id": first, "conversation_id": thread["_id"], "direction": "inbound",
         "text": str(i), "created_at": timestamp}
        for i in range(4)
    ])
    foreign = await database.messages.insert_one({
        "client_id": second, "conversation_id": other["_id"], "direction": "inbound",
        "text": "foreign", "created_at": timestamp,
    })
    path = f"/api/conversations/{thread['_id']}/messages"
    first_page = await http.get(path, headers=owner, params={"limit": 2})
    assert first_page.status_code == 200
    assert [item["text"] for item in first_page.json()] == ["2", "3"]
    older = await http.get(path, headers=owner, params={"limit": 2, "before": str(batch.inserted_ids[2])})
    assert older.status_code == 200
    assert [item["text"] for item in older.json()] == ["0", "1"]
    denied = await http.get(path, headers=owner, params={"before": str(foreign.inserted_id)})
    assert denied.status_code == 404


@pytest.mark.asyncio
async def test_catalogue_list_view_preserves_variant_stock_and_omits_editor_fields(mongo_app):
    database, http = mongo_app
    workspace, owner = await _tenant(database, "catalogue-list")
    item = await database.products.insert_one({
        "client_id": workspace, "name": "Variant shirt", "price": 699, "quantity": 0, "stock": False,
        "description": "Editor description", "variants": [{"options": {"Size": "M"}, "quantity": 3}],
    })
    response = await http.get("/api/products", headers=owner, params={"list_view": "true"})
    assert response.status_code == 200
    [row] = response.json()
    assert row["id"] == str(item.inserted_id)
    assert row["quantity"] == 3 and row["stock"] is True
    assert "description" not in row and "variants" not in row
    full = await http.get(f"/api/products/{item.inserted_id}", headers=owner)
    assert full.status_code == 200 and full.json()["description"] == "Editor description"


@pytest.mark.asyncio
async def test_order_review_keeps_catalogue_replies_active(mongo_app, monkeypatch):
    from app.api.routes import conversations
    from app.services.conversation_service import process_inbound

    database, api = mongo_app
    tenant, headers = await _tenant(database, "order-review")
    _, other_headers = await _tenant(database, "other-order-review")
    product = await database.products.insert_one({
        "client_id": tenant, "active": True, "name": "Plain shirt",
        "category": "shirt", "price": 600, "stock": True, "quantity": 3,
    })
    account = await database.instagram_accounts.insert_one({
        "client_id": tenant, "active": True, "instagram_user_id": "shop", "username": "shop",
    })
    thread = await get_or_create_conversation(tenant, "buyer", str(product.inserted_id), str(account.inserted_id))
    base = f"/api/conversations/{thread['_id']}"
    order = dict(client_id=tenant, sender_id="buyer", text="Order this", external_message_id="order-1")
    assert (await process_inbound(**order))["status"] == "automated"
    assert (await process_inbound(**order))["status"] == "duplicate"
    saved = await database.conversations.find_one({"_id": thread["_id"]})
    assert saved["automation_enabled"] is True
    assert len(saved["order_reviews"]) == 1
    assert saved["order_reviews"][0]["draft"]["subtotal"] == "600.00"
    assert (await api.get("/api/conversations/order-review-count", headers=headers)).json()["count"] == 1
    assert (await api.get("/api/conversations/order-review-count", headers=other_headers)).json()["count"] == 0

    async def delivered(message):
        await database.messages.update_one({"_id": message["_id"]}, {"$set": {
            "delivery_status": "sent", "meta_message_id": "staff-reply",
        }})

    monkeypatch.setattr(conversations, "deliver_reply", delivered)
    reply = await api.post(base + "/reply", headers=headers, json={
        "text": "We are checking your order.", "keep_automation": True,
    })
    assert reply.status_code == 200
    result = await process_inbound(
        client_id=tenant, sender_id="buyer", text="Do you have shirts?", external_message_id="follow-up",
    )
    assert result["status"] == "automated"
    assert "Plain shirt" in result["reply"]
    assert (await api.post(base + "/order-review/resolve?review_id=order-1", headers=other_headers)).status_code == 404
    assert (await api.post(base + "/order-review/resolve?review_id=order-1", headers=headers)).status_code == 200
    assert (await api.get("/api/conversations/order-review-count", headers=headers)).json()["count"] == 0

    assert (await api.post(base + "/takeover", headers=headers)).status_code == 200
    paused = await process_inbound(
        client_id=tenant, sender_id="buyer", text="Do you have shirts?", external_message_id="while-paused",
    )
    assert paused["status"] == "human" and paused["reply"] is None


@pytest.mark.asyncio
async def test_dashboard_overview_is_small_and_tenant_scoped(mongo_app, monkeypatch):
    database, api = mongo_app
    tenant, headers = await _tenant(database, "overview")
    other, _ = await _tenant(database, "other-overview")
    await database.products.insert_many([
        {"client_id": tenant, "active": True, "quantity": 100,
         "variants": [{"options": {"Size": "M"}, "quantity": 3}], "description": "Private catalogue detail"},
        {"client_id": tenant, "active": False, "quantity": 1},
        {"client_id": other, "active": True, "quantity": 1},
    ])
    stamp = instagram_delivery.now()
    await database.conversations.insert_many([
        {"client_id": tenant, "sender_id": str(i), "updated_at": stamp + timedelta(seconds=i),
         "automation_enabled": i != 5, "context": {"product_id": "p", "last_customer_message": "Private text"}}
        for i in range(6)
    ] + [{"client_id": other, "sender_id": "another-store", "updated_at": stamp}])
    lookup = AsyncMock(side_effect=AssertionError("Overview must not contact Instagram"))
    monkeypatch.setattr("app.services.instagram_service.InstagramService.get_sender_username", lookup)
    response = await api.get("/api/clients/overview", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["products"] == {"total": 2, "active": 1, "low_stock": 1}
    assert data["conversations"]["total"] == 6
    assert data["conversations"]["human"] == 1
    recent = data["conversations"]["recent"]
    assert [row["sender_id"] for row in recent] == ["5", "4", "3", "2", "1"]
    assert recent[0]["context"] == {"product_id": "p"}
    lookup.assert_not_awaited()

@pytest.mark.asyncio
async def test_workspace_pause_does_not_change_conversation_takeover(mongo_app):
    from app.services.conversation_service import process_inbound

    database, _ = mongo_app
    tenant, _ = await _tenant(database, "workspace-pause")
    thread = await get_or_create_conversation(tenant, "buyer")
    client_filter = {"_id": ObjectId(tenant)}
    await database.clients.update_one(client_filter, {"$set": {"automation_enabled": False}})
    paused = await process_inbound(client_id=tenant, sender_id="buyer", text="Hello", external_message_id="paused")
    assert paused["reply"] is None
    saved = await database.conversations.find_one({"_id": thread["_id"]})
    assert saved["automation_enabled"] is True
    assert saved["status"] == "active"

    await database.clients.update_one(client_filter, {"$set": {"automation_enabled": True}})
    resumed = await process_inbound(client_id=tenant, sender_id="buyer", text="Hello", external_message_id="resumed")
    assert resumed["status"] == "automated"
    assert resumed["reply"]


@pytest.mark.asyncio
async def test_disabled_current_account_flag_overrides_legacy_enabled_flag(mongo_app):
    database, api = mongo_app
    tenant, headers = await _tenant(database, "disabled-account")
    await database.users.update_one({"client_id": tenant}, {"$set": {"active": False, "is_active": True}})
    assert (await api.get("/api/clients/me", headers=headers)).status_code == 401


@pytest.mark.asyncio
async def test_login_throttle_is_shared_and_has_an_expiry(mongo_app, monkeypatch):
    from datetime import datetime, timezone
    from app.core import security

    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return stamp

    stamp = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    monkeypatch.setattr(security, "datetime", FixedClock)
    database, api = mongo_app
    for _ in range(10):
        response = await api.post("/api/auth/login", data={"username": "Test@Example.test", "password": "invalid"})
        assert response.status_code == 401
    limited = await api.post("/api/auth/login", data={"username": "test@example.test", "password": "invalid"})
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) == 60
    assert await database.auth_rate_windows.count_documents({"expires_at": {"$type": "date"}}) >= 1


@pytest.mark.asyncio
async def test_untrusted_graph_url_rejected_and_auth_response_is_not_cached(mongo_app):
    database, api = mongo_app
    tenant, headers = await _tenant(database, "meta-allowlist")
    response = await api.put("/api/clients/meta-config", headers=headers, json={
        "app_id": "123", "graph_base_url": "https://example.com", "graph_version": "v24.0",
    })
    assert response.status_code == 422
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert await database.client_meta_configs.find_one({"_id": tenant}) is None


@pytest.mark.asyncio
async def test_workspace_and_validation_responses_do_not_echo_secrets(mongo_app):
    database, api = mongo_app
    tenant, headers = await _tenant(database, "redacted")
    sentinel = "credential-must-never-be-echoed"
    await database.clients.update_one({"_id": ObjectId(tenant)}, {"$set": {
        "llm_api_key": sentinel, "access_token_encrypted": sentinel,
    }})
    await database.users.update_one({"client_id": tenant}, {"$set": {"temporary_token": sentinel}})
    for path in ("/api/clients/me", "/api/auth/me"):
        response = await api.get(path, headers=headers)
        assert response.status_code == 200
        assert sentinel not in response.text

    response = await api.post("/api/auth/register", json={
        "brand_name": "test", "email": "invalid-input", "password": sentinel * 8,
    })
    assert response.status_code == 422
    assert sentinel not in response.text
    assert all("input" not in issue for issue in response.json()["detail"])
