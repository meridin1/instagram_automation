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
async def test_approval_allows_multiple_clients_without_instagram(mongo_app):
    database, api = mongo_app
    platform, _ = await _tenant(database, "platform-admin")
    admin = await database.users.find_one({"client_id": platform})
    await database.users.update_one({"_id": admin["_id"]}, {"$set": {"role": "admin"}})
    headers = {"Authorization": f"Bearer {create_access_token(str(admin['_id']), platform, 'admin')}"}
    await database.clients.insert_one({"name": "Existing client", "instagram_username": None})

    async def submit_application(email, username):
        document = {
            "brand_name": "Sample store", "email": email, "instagram_username": username,
            "password_hash": "test-only-password-hash", "status": "pending",
        }
        return (await database.signup_applications.insert_one(document)).inserted_id

    for email, username in (("first@example.test", None), ("second@example.test", " @ ")):
        application_id = await submit_application(email, username)
        response = await api.post(f"/api/admin/applications/{application_id}/approve", headers=headers)
        assert response.status_code == 200, response.text
        merchant = await database.clients.find_one({"_id": ObjectId(response.json()["client_id"])})
        assert "instagram_username" not in merchant

    await database.clients.insert_one({"name": "Linked client", "instagram_username": "existing_store"})
    application_id = await submit_application("third@example.test", "@Existing_Store")
    conflict = await api.post(f"/api/admin/applications/{application_id}/approve", headers=headers)
    assert conflict.status_code == 409
    assert "Instagram username" in conflict.json()["detail"]
    assert (await database.signup_applications.find_one({"_id": application_id}))["status"] == "pending"

    duplicate_email = await submit_application("platform-admin@example.test", None)
    conflict = await api.post(f"/api/admin/applications/{duplicate_email}/approve", headers=headers)
    assert conflict.status_code == 409
    assert "email" in conflict.json()["detail"]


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
        "client_id": tenant, "instagram_user_id": "shop", "active": True,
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

    assert result["status"] == "human"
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


def test_access_schedule_waits_for_messaging_and_clamps_paid_month():
    from datetime import datetime, timezone
    from app.services.client_access import IST, access_state

    start = datetime(2027, 1, 31, 9, 30, tzinfo=IST)
    subscription = {"active": True, "webhook_subscribed": True,
                    "webhook_subscribed_at": datetime(2027, 1, 30, tzinfo=timezone.utc)}
    plan = {"automation_access": {"plan": "paid_month", "not_before": start}}
    assert access_state(plan, [], now=start)["status"] == "awaiting_instagram"
    assert access_state(plan, [subscription], now=start - timedelta(seconds=1))["status"] == "scheduled"
    live = access_state(plan, [subscription], now=start)
    assert live["starts_at"] == start
    assert live["ends_at"] == datetime(2027, 2, 28, 9, 30, tzinfo=IST)
    assert access_state(plan, [subscription], now=live["ends_at"])["status"] == "expired"

    later = {**subscription, "webhook_subscribed_at": start + timedelta(days=2)}
    plan["automation_access"]["plan"] = "trial"
    trial = access_state(plan, [later], now=start + timedelta(days=2))
    assert trial["starts_at"] == later["webhook_subscribed_at"]
    assert trial["ends_at"] == trial["starts_at"] + timedelta(days=7)
    assert access_state({}, [])["allows_automation"] is True


@pytest.mark.asyncio
async def test_plan_approval_pauses_inbound_automation_and_queued_delivery_then_renews(mongo_app, monkeypatch):
    from app.services.conversation_service import process_inbound

    database, api = mongo_app
    platform, _ = await _tenant(database, "platform")
    owner = await database.users.find_one({"client_id": platform})
    await database.users.update_one({"_id": owner["_id"]}, {"$set": {"role": "admin"}})
    admin_headers = {"Authorization": f"Bearer {create_access_token(str(owner['_id']), platform, 'admin')}"}

    application_id = (await database.signup_applications.insert_one({
        "email": "merchant@example.test", "brand_name": "Merchant", "status": "pending",
        "password_hash": "fixture", "automation_enabled": True,
    })).inserted_id
    approved = await api.post(f"/api/admin/applications/{application_id}/approve", headers=admin_headers, json={"plan": "trial"})
    assert approved.status_code == 200
    tenant = approved.json()["client_id"]
    merchant = await database.users.find_one({"client_id": tenant})
    headers = {"Authorization": f"Bearer {create_access_token(str(merchant['_id']), tenant)}"}
    plan_url = f"/api/admin/clients/{tenant}/access"
    assert (await api.put(plan_url, headers=headers, json={"plan": "paid_month"})).status_code == 403

    dashboard = await api.get("/api/clients/dashboard", headers=headers)
    assert dashboard.json()["access"]["status"] == "awaiting_instagram"
    edited = await api.patch(f"/api/admin/clients/{tenant}", headers=admin_headers, json={
        "location": "Kochi", "delivery_information": "Ships within two days",
    })
    assert edited.status_code == 200
    business = (await api.get("/api/clients/business-settings", headers=headers)).json()
    assert business["location"] == "Kochi"
    assert business["delivery_info"] == "Ships within two days"
    now = instagram_delivery.now()
    account = (await database.instagram_accounts.insert_one({
        "client_id": tenant, "instagram_user_id": "access-test-shop", "username": "access_shop",
        "active": True, "webhook_subscribed": True, "webhook_subscribed_at": now - timedelta(days=8),
        "access_token_encrypted": encrypt_secret("fixture-token"),
    })).inserted_id

    status = (await api.get(f"/api/admin/clients/{tenant}", headers=admin_headers)).json()
    assert status["instagram_connected"] and status["instagram_messaging_active"]
    assert status["access"]["status"] == "expired"
    monkeypatch.setattr(instagram_delivery.InstagramService, "subscribe_messages", AsyncMock(return_value={"success": True}))
    reconnected = await api.post(f"/api/instagram/accounts/{account}/subscribe", headers=headers)
    assert reconnected.status_code == 200
    assert (await api.get("/api/clients/dashboard", headers=headers)).json()["access"]["status"] == "expired"

    send = AsyncMock(return_value={"message_id": "fixture-manual-reply"})
    monkeypatch.setattr(instagram_delivery.InstagramService, "send_text", send)

    paused = await process_inbound(client_id=tenant, sender_id="buyer", text="Do you have a shirt?",
                                   instagram_account_id=str(account), send_to_instagram=True,
                                   external_message_id="access-expired-message")
    assert paused["status"] == "access_paused"
    assert await database.messages.count_documents({"client_id": tenant, "direction": "inbound"}) == 1
    thread = await database.conversations.find_one({"client_id": tenant})
    assert thread["automation_enabled"] is True

    queued = {"_id": ObjectId(), "client_id": tenant, "conversation_id": thread["_id"],
              "sender_id": "meridin", "text": "Old reply", "delivery_status": "pending",
              "delivery_next_at": now, "delivery_recipient_id": "buyer", "delivery_account_id": account}
    await database.messages.insert_one(queued)
    await instagram_delivery.deliver_reply(queued)
    assert (await database.messages.find_one({"_id": queued["_id"]}))["delivery_status"] == "failed"
    send.assert_not_awaited()

    reply = await api.post(f"/api/conversations/{thread['_id']}/reply", headers=headers, json={"text": "Staff reply"})
    assert reply.status_code == 200
    send.assert_awaited_once()

    renewed = await api.put(plan_url + "?resume=true", headers=admin_headers, json={"plan": "paid_month"})
    assert renewed.status_code == 200
    assert renewed.json()["access"]["status"] == "active"
    assert renewed.json()["access"]["plan"] == "paid_month"
    assert (await database.conversations.find_one({"_id": thread["_id"]}))["automation_enabled"] is False
    assert (await api.post(f"/api/conversations/{thread['_id']}/resume", headers=headers)).status_code == 200
    resumed = await process_inbound(client_id=tenant, sender_id="buyer", text="Hi",
                                    instagram_account_id=str(account), send_to_instagram=True,
                                    external_message_id="access-renewed-message")
    assert resumed["reply"]
    assert send.await_count == 2


@pytest.mark.asyncio
async def test_dashboard_session_survives_access_expiry_and_revokes_on_logout(mongo_app):
    from datetime import datetime, timezone
    from app.core.security import hash_password

    database, http = mongo_app
    tenant, _ = await _tenant(database, "dashboard-session")
    await database.users.update_one({"client_id": tenant}, {
        "$set": {"password_hash": hash_password("fixture-dashboard-password")},
    })
    base = "/api/auth/session/client"
    browser = {"X-Meridin-Session": "1", "Sec-Fetch-Site": "same-origin"}
    credentials = {"username": "dashboard-session@example.test", "password": "fixture-dashboard-password"}
    login = await http.post(base + "/login", headers=browser, data=credentials)
    assert login.status_code == 200
    cookie = login.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "max-age=2592000" in cookie
    assert "path=/api/auth/session/client" in cookie
    cookie_value = http.cookies["meridin_client_session"]
    assert await database.dashboard_sessions.find_one({"_id": cookie_value}) is None

    refreshed = await http.post(base + "/refresh", headers=browser)
    assert refreshed.status_code == 200
    token = refreshed.json()["access_token"]
    identity = await http.get("/api/auth/me", headers={"Authorization": "Bearer " + token})
    assert identity.status_code == 200
    assert identity.json()["client_id"] == tenant
    assert (await http.post("/api/auth/session/admin/refresh", headers=browser)).status_code == 401
    assert (await http.post(base + "/refresh", headers={"X-Meridin-Session": "1", "Sec-Fetch-Site": "cross-site"})).status_code == 403

    await database.dashboard_sessions.update_one({}, {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)}})
    assert (await http.post(base + "/refresh", headers=browser)).status_code == 401
    assert (await http.post(base + "/login", headers=browser, data=credentials)).status_code == 200
    logged_out = await http.post(base + "/logout", headers=browser)
    assert logged_out.status_code == 204
    assert (await http.post(base + "/refresh", headers=browser)).status_code == 401


@pytest.mark.asyncio
async def test_dashboard_database_failure_returns_retryable_status(monkeypatch):
    from pymongo.errors import ServerSelectionTimeoutError
    from app.core import security

    collection = type("UnavailableCollection", (), {})()
    collection.find_one = AsyncMock(side_effect=ServerSelectionTimeoutError("database unavailable"))
    database = type("UnavailableDatabase", (), {"users": collection, "clients": collection})()
    monkeypatch.setattr(security, "db", lambda: database)
    with pytest.raises(HTTPException) as failure:
        await security.load_current_user(str(ObjectId()), str(ObjectId()))
    assert failure.value.status_code == 503


@pytest.mark.asyncio
async def test_smart_handover_delivery_and_modes(mongo_app, monkeypatch):
    from app.services import conversation_service as service
    from app.services.intent import IntentResult
    from app.services.handover import seller_reply

    database, api = mongo_app
    tenant, headers = await _tenant(database, "smart")
    account = (await database.instagram_accounts.insert_one({
        "client_id": tenant, "instagram_user_id": "shop", "active": True,
        "access_token_encrypted": encrypt_secret("fixture-token"),
    })).inserted_id
    thread = await get_or_create_conversation(tenant, "buyer", instagram_account_id=str(account))
    scope = {"_id": thread["_id"], "client_id": tenant}
    url = f"/api/conversations/{thread['_id']}/mode"
    send = AsyncMock(return_value={"message_id": "sent-id"})
    monkeypatch.setattr(instagram_delivery.InstagramService, "send_text", send)
    model = AsyncMock(return_value=IntentResult("product_price", 0.99, "tier2"))
    monkeypatch.setattr(service, "understand", model)
    monkeypatch.setattr(service, "build_response", AsyncMock(return_value=("₹799", "auto")))

    async def inbound(text):
        return await service.process_inbound(client_id=tenant, sender_id="buyer", text=text,
                                             external_message_id=uuid4().hex, send_to_instagram=True)

    assert (await inbound("Confirm my order"))["status"] == "human"
    assert (await database.conversations.find_one(scope))["handover_mode"] == "smart"
    assert (await inbound("Black shirt price?"))["reply"] == "₹799"
    assert (await inbound("പണം അയച്ചു"))["reply"] is None
    assert (await database.conversations.find_one(scope))["needs_human"]
    activity = (await api.get("/api/clients/inbox-activity", headers=headers)).json()
    assert activity["recent"][0]["needs_human"] and activity["summary"]["human"] == 1
    assert (await api.post(url + "?mode=smart&minutes=5", headers=headers)).status_code == 200
    send.reset_mock()
    for interrupted in ("seller", "payment", None):
        queued = await inbound("Vere shirt price?")
        assert queued["status"] == "scheduled"
        send.assert_not_awaited()
        if interrupted == "payment":
            assert (await inbound("Payment അയച്ചിട്ടുണ്ട്"))["reply"] is None
        elif interrupted:
            await seller_reply(database, scope, instagram_delivery.now())
        if interrupted:
            history = (await api.get(f"/api/conversations/{thread['_id']}/messages", headers=headers)).json()
            message = next(row for row in history if row["id"] == queued["scheduled_id"])
            assert message["delivery_status"] == "cancelled"
            assert message["delivery_error"] == (
                "Seller replied." if interrupted == "seller" else "Customer message needs a seller reply."
            )
        await database.messages.update_one({"_id": ObjectId(queued["scheduled_id"])},
            {"$set": {"delivery_next_at": instagram_delivery.now() - timedelta(seconds=1)}})
        await instagram_delivery.recover_deliveries()
        assert send.await_count == int(not interrupted)
    # A seller can answer while a worker loads the account token. A claimed
    # reply must recheck ownership before making the provider call.
    async def token_after_seller_reply(account):
        await seller_reply(database, scope, instagram_delivery.now())
        return "fixture-token"

    send.reset_mock()
    queued = await inbound("Black shirt price?")
    queued_id = ObjectId(queued["scheduled_id"])
    await database.messages.update_one({"_id": queued_id}, {
        "$set": {"delivery_next_at": instagram_delivery.now() - timedelta(seconds=1)},
    })
    monkeypatch.setattr(instagram_delivery, "current_instagram_token", token_after_seller_reply)
    await instagram_delivery.recover_deliveries()
    assert (await database.messages.find_one({"_id": queued_id}))["delivery_status"] == "cancelled"
    send.assert_not_awaited()
    await database.conversations.update_one(scope, {"$set": {"resume_at": instagram_delivery.now() - timedelta(seconds=1)}})
    assert (await api.get("/api/conversations?resolve_usernames=false", headers=headers)).json()[0]["handover_mode"] == "ai"
    assert (await api.post(url + "?mode=human", headers=headers)).status_code == 200
    await seller_reply(database, scope, instagram_delivery.now())
    model.reset_mock()
    assert (await inbound("Price?"))["reply"] is None
    model.assert_not_awaited()
