import pytest

from app.services.instagram_text_batch import eligible, ordered_items
from app.services.intent import detect
from app.services.semantic_search_service import _passes_filters


@pytest.mark.parametrize("text", ["T-shirt", "T shirt", "tshirt", "I need T shirt"])
def test_short_tshirt_queries(text):
    intent = detect(text)
    assert intent.intent == "product_search"
    assert intent.entities["CATEGORY"] == "tshirt"


def test_shirt_categories_do_not_overlap():
    item = {"subcategory": "T-shirts"}
    assert _passes_filters(item, {"CATEGORY": "tshirt"})
    assert not _passes_filters(item, {"CATEGORY": "shirt"})


def test_pants_search_includes_trousers():
    assert _passes_filters({"subcategory": "Trousers"}, {"CATEGORY": "pant"})


def test_text_burst_uses_instagram_message_order():
    batch = {"items": [
        {"id": "b", "text": "T", "timestamp": 102},
        {"id": "a", "text": "I need", "timestamp": 101},
        {"id": "c", "text": "shirt", "timestamp": 103},
    ]}
    assert " ".join(item["text"] for item in ordered_items(batch)) == "I need T shirt"


@pytest.mark.parametrize("field", [{"attachment_type": "image"}, {"is_echo": True}])
def test_attachments_and_outbound_echoes_bypass_batching(field):
    assert not eligible({"message_id": "m1", "text": "Hi", **field})


@pytest.mark.asyncio
@pytest.mark.parametrize(("parts", "category", "item"), [
    (["I need", "T-shirt"], "tshirt", "Classic T-shirt"),
    (["എനിക്ക്", "ഒരു ടി ഷർട്ട്", "വേണം"], "tshirt", "Classic T-shirt"),
    (["ചേട്ടാ", "ബാഗി ജീൻസ്", "ഉണ്ടോ?"], "jeans", "Baggy jeans"),
    (["Do you have", "Baggy jeans"], "jeans", "Baggy jeans"),
    (["I", "Need", "Black", "Shirt"], "shirt", "Black shirt"),
])
async def test_webhook_routes_ordered_text_burst_to_catalogue_once(monkeypatch, parts, category, item):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.api.routes import instagram
    from app.services import conversation_service, response_service
    from app.services.intent_router import route_intent

    shared = {"sender_id": "customer", "recipient_id": "shop"}
    events = [
        {**shared, "message_id": str(index), "text": text, "timestamp": 101 + index}
        for index, text in reversed(list(enumerate(parts)))
    ]
    fragments = []
    saved_result = {}

    async def queue(database, client_id, event):
        fragments.append({"id": event["message_id"], "text": event["text"], "timestamp": event["timestamp"]})
        return "batch"

    async def seal(database, batch_id):
        assert len(fragments) == len(parts)
        return {"items": fragments}

    async def acquire(query, update, **kwargs):
        return update["$set"]

    async def save_result(query, update):
        saved_result.update(update["$set"])

    async def process(*, client_id, sender_id, text, **kwargs):
        assert text == " ".join(parts)
        assert kwargs["external_message_id"] == "0"
        intent = await route_intent(text, None, {}, False)
        assert intent.intent in {"product_search", "product_availability"}
        assert intent.entities["CATEGORY"] == category
        reply, status = await response_service.build_response(client_id, intent, None, text)
        assert item in reply
        return {"status": status, "reply": reply}

    database = SimpleNamespace(
        webhook_events=SimpleNamespace(
            find_one=AsyncMock(return_value=None), update_one=AsyncMock(),
            find_one_and_update=AsyncMock(return_value={"attempts": 1}),
        ),
        instagram_accounts=SimpleNamespace(find_one=AsyncMock(return_value={"_id": "account"})),
        conversation_locks=SimpleNamespace(find_one_and_update=acquire, delete_one=AsyncMock()),
        instagram_text_batches=SimpleNamespace(find_one=AsyncMock(side_effect=lambda *_: saved_result),
                                                update_one=save_result),
    )
    monkeypatch.setattr(instagram, "db", lambda: database)
    monkeypatch.setattr(conversation_service, "db", lambda: database)
    monkeypatch.setattr(instagram, "queue_text", queue)
    monkeypatch.setattr(instagram, "seal_batch", seal)
    handler = AsyncMock(side_effect=process)
    monkeypatch.setattr(conversation_service, "_process_inbound_unlocked", handler)
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "search_products", AsyncMock(
        return_value=[{"name": item, "price": 799}],
    ))

    result = await instagram._process_webhook_events("client", events)

    assert result["processed"] == len(parts)
    handler.assert_awaited_once()


@pytest.mark.asyncio
async def test_text_webhook_persists_before_ack_and_defers_processing(monkeypatch):
    from fastapi import BackgroundTasks
    from unittest.mock import AsyncMock, Mock
    from app.api.routes import instagram

    database = Mock()
    database.webhook_events.find_one = AsyncMock(return_value=None)
    database.webhook_events.update_one = AsyncMock()
    queue = AsyncMock()
    process = AsyncMock()
    monkeypatch.setattr(instagram, "db", lambda: database)
    monkeypatch.setattr(instagram, "queue_text", queue)
    monkeypatch.setattr(instagram, "_process_webhook_events", process)
    events = [{"message_id": "a", "text": "I need", "sender_id": "buyer", "recipient_id": "shop"}]
    background = BackgroundTasks()
    result = await instagram._dispatch_events("client", events, background)
    database.webhook_events.update_one.assert_awaited_once()
    assert database.webhook_events.update_one.await_args.args[1]["$setOnInsert"]["event"] == events[0]
    queue.assert_awaited_once_with(database, "client", events[0])
    assert result["processed"] == 0
    process.assert_not_awaited()
    await background()
    process.assert_awaited_once_with("client", events, wait_for_smart=True)


def test_category_filter_ignores_styling_suggestions_in_description():
    jeans = {"name": "Blue jeans", "description": "Pair these jeans with a T-shirt"}
    assert not _passes_filters(jeans, {"CATEGORY": "tshirt"})
    assert detect("Can you show black jeans under ₹1500?").intent == "product_search"
