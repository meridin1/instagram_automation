from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from bson import ObjectId

from app.services import conversation_service, instagram_service


GRAPH_CONFIG = {
    "graph_base_url": "https://graph.instagram.com",
    "graph_version": "v24.0",
}


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "payload", "expected"), [
    (200, {"username": "shopper.one"}, "shopper.one"),
    (200, {}, None),
    (403, {"error": {"message": "Profile unavailable"}}, None),
])
async def test_get_sender_username(monkeypatch, status, payload, expected):
    def handle(request):
        assert str(request.url) == "https://graph.instagram.com/v24.0/1234?fields=username"
        assert request.headers["Authorization"] == "Bearer test-token"
        return httpx.Response(status, json=payload)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(instagram_service.httpx, "AsyncClient", lambda **kwargs: client)
    service = instagram_service.InstagramService()
    assert await service.get_sender_username("1234", "test-token", GRAPH_CONFIG) == expected


@pytest.mark.asyncio
async def test_list_conversations_backfills_old_threads_without_changing_ids(monkeypatch):
    connected = ObjectId()
    other = ObjectId()
    docs = [
        {"_id": ObjectId(), "sender_id": "111", "instagram_account_id": str(connected)},
        {"_id": ObjectId(), "sender_id": "222", "instagram_account_id": str(connected)},
        {"_id": ObjectId(), "sender_id": "333", "instagram_account_id": str(other)},
        {"_id": ObjectId(), "sender_id": "444", "instagram_account_id": str(connected),
         "sender_username": "known", "sender_username_retry_at": conversation_service.now() + timedelta(days=1)},
        {"_id": ObjectId(), "sender_id": "555"},
    ]

    async def active_accounts(query):
        assert query["client_id"] == "workspace"
        assert query["active"] is True
        assert set(query["_id"]["$in"]) == {connected, other}
        yield {"_id": connected, "access_token": "test-token"}

    database = SimpleNamespace(conversations=MagicMock(), instagram_accounts=SimpleNamespace(find=active_accounts))
    database.conversations.find.return_value.sort.return_value.limit.return_value.to_list = AsyncMock(side_effect=[[], docs])
    database.conversations.update_one = AsyncMock(return_value=SimpleNamespace(matched_count=1))
    lookup = AsyncMock(side_effect=["shopper.one", None])
    monkeypatch.setattr(conversation_service, "db", lambda: database)
    monkeypatch.setattr(conversation_service, "get_client_meta_config", AsyncMock(return_value=GRAPH_CONFIG))
    monkeypatch.setattr(conversation_service.InstagramService, "get_sender_username", lookup)

    response = await conversation_service.list_conversations("workspace", "active")
    assert [(doc["sender_id"], doc["sender_username"]) for doc in response] == [
        ("111", "shopper.one"), ("222", None), ("333", None), ("444", "known"), ("555", None),
    ]
    scopes = [call.args[0] for call in database.conversations.find.call_args_list]
    assert scopes == [
        {"client_id": "workspace", "status": "active", "order_reviews.0": {"$exists": True}},
        {"client_id": "workspace", "status": "active", "order_reviews.0": {"$exists": False}},
    ]
    assert [call.args[:2] for call in lookup.await_args_list] == [("111", "test-token"), ("222", "test-token")]
    writes = database.conversations.update_one.await_args_list
    assert len(writes) == 3
    assert all(call.args[0]["client_id"] == "workspace" for call in writes)
    assert all("updated_at" not in call.args[1]["$set"] for call in writes)
    assert sum("sender_username" in call.args[1]["$set"] for call in writes) == 1


@pytest.mark.asyncio
async def test_username_lookup_does_not_send_tokens_to_custom_hosts(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(instagram_service.httpx, "AsyncClient", client)
    service = instagram_service.InstagramService()
    assert await service.get_sender_username(
        "1234", "test-token", {**GRAPH_CONFIG, "graph_base_url": "https://graph.instagram.com.example.com"},
    ) is None
    client.assert_not_called()
