from unittest.mock import AsyncMock

import pytest

from app.services import response_service
from app.services.intent import detect


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("message", "clarification"),
    [
        ("Do you have any cotton kurtis in stock?", "product name"),
        ("Black jeans size 32 undo?", "32 size-il"),
        ("What material is this?", "product name"),
        ("Show me blue shirts", "another product"),
    ],
)
async def test_unmatched_catalogue_question_leaves_automation_active(monkeypatch, message, clarification):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(
        response_service, "automation_settings", AsyncMock(return_value={"human_handoff_on_unknown": True})
    )
    monkeypatch.setattr(response_service, "search_products", AsyncMock(return_value=[]))

    reply, status = await response_service.build_response("test-client", detect(message), None, message)

    assert status == "automated"
    assert clarification in reply


@pytest.mark.asyncio
async def test_explicit_human_request_still_transfers(monkeypatch):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    message = "Can I speak to a real person?"

    reply, status = await response_service.build_response("test-client", detect(message), None, message)

    assert status == "human"
    assert "connect" in reply


@pytest.mark.asyncio
async def test_manglish_photo_followup_uses_current_catalogue_item(monkeypatch):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    message = "Photo snd akkuo"
    product = {"_id": "jeans-1", "name": "Baggy Jeans", "image_url": "https://example.com/jeans.jpg"}
    context = {"product_id": "jeans-1"}

    reply, status = await response_service.build_response(
        "test-client", detect(message), product, message, context=context
    )

    assert status == "automated"
    assert "Baggy Jeans" in reply
    assert context["send_product_image"] is True


@pytest.mark.asyncio
async def test_malayalam_photo_request_switches_to_the_named_category(monkeypatch):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    previous = {"_id": "shirt-1", "name": "Black Shirt", "image_url": "https://example.com/shirt.jpg"}
    jeans = {"_id": "jeans-1", "name": "Baggy Jeans", "image_url": "https://example.com/jeans.jpg"}
    search = AsyncMock(return_value=[jeans])
    monkeypatch.setattr(response_service, "search_products", search)
    message = "ജീൻസിന്റെ ഫോട്ടോ ഒന്ന് അയക്കാമോ?"
    context = {"product_id": "shirt-1"}

    reply, status = await response_service.build_response(
        "test-client", detect(message), previous, message, context=context,
    )

    assert status == "automated"
    assert "Baggy Jeans" in reply
    assert context["product_id"] == "jeans-1"
    assert context["send_product_image"] is True
    assert search.await_args.args[2]["CATEGORY"] == "jeans"


@pytest.mark.asyncio
async def test_named_photo_request_uses_single_catalogue_match(monkeypatch):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    product = {"_id": "tee-white", "name": "White Classic T-shirt", "image_url": "https://example.com/tee.jpg"}
    monkeypatch.setattr(response_service, "search_products", AsyncMock(return_value=[product]))
    message = "Can you send me the photo of the White Classic T-shirt?"
    context = {"last_products": []}

    reply, status = await response_service.build_response(
        "test-client", detect(message), None, message, context=context,
    )

    assert status == "automated"
    assert "White Classic T-shirt" in reply
    assert context["product_id"] == "tee-white"
    assert context["send_product_image"] is True
