from unittest.mock import AsyncMock

import pytest

from app.services import response_generation_service, response_service
from app.services.customer_language import customer_language
from app.services.intent import detect


@pytest.mark.parametrize(("message", "previous", "expected"), [
    ("ബാഗി ജീൻസ് ഉണ്ടോ?", "English", "Malayalam"),
    ("Baggy jeans vilkkarundo?", "English", "Manglish"),
    ("Do you have baggy jeans?", "Malayalam", "English"),
    ("Yes please", "Malayalam", "Malayalam"),
    ("M", "Manglish", "Manglish"),
])
def test_customer_language_follows_the_message_or_short_follow_up(message, previous, expected):
    assert customer_language(message, "English", previous) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(("message", "language", "prefix"), [
    ("ടി ഷർട്ട് ഉണ്ടോ?", "Malayalam", "നിങ്ങൾ ചോദിച്ചതിന്"),
    ("T-shirt undo?", "Manglish", "Ningal chodichathinu"),
    ("Do you have a T-shirt?", "English", "Yes"),
])
@pytest.mark.parametrize("llm_enabled", [False, True])
async def test_catalogue_replies_localize_with_or_without_the_llm(
    monkeypatch, message, language, prefix, llm_enabled,
):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(
        return_value={"llm_enabled": llm_enabled, "language": "English"},
    ))
    monkeypatch.setattr(response_service, "search_products", AsyncMock(return_value=[
        {"name": "Blue T-shirt", "price": 699, "stock": True, "quantity": 2},
    ]))
    llm = AsyncMock()
    monkeypatch.setattr(response_generation_service, "generate_grounded_reply", llm)
    context = {}

    reply, status = await response_service.build_response(
        "shop", detect(message), None, message, context=context,
    )

    assert status == "automated"
    assert reply.startswith(prefix)
    assert "Blue T-shirt" in reply and "₹699" in reply
    assert context["language"] == language
    llm.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(("language", "prompt", "acknowledgement", "expected"), [
    ("Malayalam", "ഫോട്ടോ കാണണോ?", "അതെ", "ഫോട്ടോ"),
    ("Manglish", "Photo kaanano?", "yes", "Ithaa"),
    ("English", "Would you like to see a photo?", "Yeah, ofcourse", "Sure"),
])
async def test_localized_photo_offer_still_sends_the_attachment(
    monkeypatch, language, prompt, acknowledgement, expected,
):
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    product = {"_id": "tee", "name": "Blue T-shirt", "image_url": "https://example.com/tee.jpg"}
    context = {"language": language, "recent_messages": [{"role": "shop", "text": prompt}]}

    reply, status = await response_service.build_response(
        "shop", detect(acknowledgement), product, acknowledgement, context=context,
    )

    assert status == "automated"
    assert expected in reply
    assert context["send_product_image"] is True
    assert context["product_id"] == "tee"
    assert context["language"] == language


@pytest.mark.asyncio
@pytest.mark.parametrize(("language", "answer", "expected", "instruction"), [
    ("Malayalam", "We have a T-shirt in stock.", None, "Malayalam script"),
    ("Manglish", "T-shirt stock-il undu.", "T-shirt stock-il undu.", "Latin letters"),
])
async def test_grounded_model_requests_and_checks_the_reply_language(
    monkeypatch, language, answer, expected, instruction,
):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    service = response_generation_service
    monkeypatch.setattr(service.settings, "llm_enabled", True)
    monkeypatch.setattr(service.settings, "llm_api_key", "test-key")
    monkeypatch.setattr(service, "db", lambda: SimpleNamespace(
        clients=SimpleNamespace(find_one=AsyncMock(return_value={"llm_enabled": True})),
        ai_evaluation_events=SimpleNamespace(insert_one=AsyncMock()),
    ))
    monkeypatch.setattr(service, "llm_limit_reached", AsyncMock(return_value=False))
    monkeypatch.setattr(service, "record_llm_usage", AsyncMock())
    response = MagicMock()
    response.json.return_value = {"choices": [{"message": {"content": answer}}]}
    session = SimpleNamespace(post=AsyncMock(return_value=response))
    client = MagicMock()
    client.__aenter__.return_value = session
    monkeypatch.setattr(service.httpx, "AsyncClient", lambda **kwargs: client)

    result = await service.generate_grounded_reply(
        "000000000000000000000001", "T-shirt undo?",
        [{"name": "T-shirt", "in_stock": True}], language=language,
    )

    assert result == expected
    payload = session.post.await_args.kwargs["json"]
    assert instruction in payload["messages"][0]["content"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("message", "model_reply", "prefix"), [
    ("Do you have baggy jeans in stock?", "Please provide the question and facts.", "Here are some matching"),
    ("ബാഗി ജീൻസ് ഉണ്ടോ?", "ഇനി മറുപടി നൽകുന്നു.", "നിങ്ങൾ ചോദിച്ചതിന്"),
    ("Do you have baggy jeans in stock?", "Black Baggy Jeans costs ₹1599.", "Here are some matching"),
    ("Do you have baggy jeans in stock?", "Indigo Baggy Jeans ₹1299; Black Baggy Jeans ₹1599.", "Here are some matching"),
    ("Do you have baggy jeans in stock?", "Indigo Baggy Jeans ₹1,599; Black Baggy Jeans ₹1,499.", "Here are some matching"),
])
async def test_catalogue_reply_keeps_correct_product_price_pairs(
    monkeypatch, message, model_reply, prefix,
):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={"llm_enabled": True}))
    monkeypatch.setattr(response_service, "search_products", AsyncMock(return_value=[
        {"name": "Indigo Baggy Jeans", "price": 1499, "stock": True, "quantity": 2},
        {"name": "Black Baggy Jeans", "price": 1599, "stock": True, "quantity": 2},
    ]))
    monkeypatch.setattr(response_generation_service, "generate_grounded_reply", AsyncMock(return_value=model_reply))

    reply, status = await response_service.build_response("shop", detect(message), None, message)

    assert status == "automated"
    assert reply.startswith(prefix)
    assert "Indigo Baggy Jeans — ₹1499" in reply
    assert "Black Baggy Jeans — ₹1599" in reply


@pytest.mark.asyncio
@pytest.mark.parametrize("message", [
    "I received the white polo in the wrong size, please help.",
    "Wrong size aanu kittiyath",
    "കിട്ടിയ ഷർട്ടിന്റെ സൈസ് തെറ്റാണ്",
    "I received the white polo\nin the wrong size",
])
async def test_existing_order_complaint_precedes_catalogue_and_llm(monkeypatch, message):
    from app.services import intent_router
    from app.services.handover import route

    llm = AsyncMock()
    monkeypatch.setattr(intent_router, "classify_tier2", llm)
    result = await intent_router.route_intent(message, None, {"history_mode": "full"}, True)
    assert result.intent == "complaint"
    assert route({"handover_mode": "smart"}, result, message) == "seller"
    llm.assert_not_awaited()
    availability = "Do you have the white polo in XL?"
    assert route({"handover_mode": "smart"}, detect(availability), availability) == "automatic"


@pytest.mark.asyncio
@pytest.mark.parametrize(("message", "expected_language"), [
    ("What is the offer price of the white polo?", "English"),
    ("White polo offer price ethra?", "Manglish"),
    ("വെള്ള പോളോ ഷർട്ടിന്റെ ഓഫർ വില എത്രയാണ്?", "Malayalam"),
])
async def test_offer_price_uses_catalogue(monkeypatch, message, expected_language):
    from app.services.handover import route

    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    product = {"name": "White Polo", "price": 1099, "sale_price": 899, "colors": ["White"],
               "category": "Polos", "variants": [{"options": {"Size": "XL", "Color": "White"}, "quantity": 3}]}
    monkeypatch.setattr(response_service, "search_products", AsyncMock(return_value=[product]))
    context = {}
    intent = detect(message)
    assert intent.intent == "product_price"
    assert route({"handover_mode": "smart"}, intent, message) == "automatic"
    reply, status = await response_service.build_response("shop", intent, None, message, context=context)
    assert status == "automated" and "₹899" in reply
    assert context["language"] == expected_language
    negotiation = "Can you reduce the price to ₹750?"
    assert route({"handover_mode": "smart"}, detect(negotiation), negotiation) == "seller"

    product["sale_price"] = None
    reply, status = await response_service.build_response("shop", intent, None, message, context=context)
    assert status == "automated" and "₹1099" in reply


@pytest.mark.asyncio
@pytest.mark.parametrize("image_url", ["", "https://example.test/polo.jpg"])
async def test_photo_request_depends_on_catalogue_image(monkeypatch, image_url):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    product = {"_id": "polo", "name": "White Polo", "category": "Polos", "price": 899,
               "colors": ["White"], "stock": True, "quantity": 3, "image_url": image_url}
    monkeypatch.setattr(response_service, "search_products", AsyncMock(return_value=[product]))
    enquiry = "Is the white polo available?"
    reply, status = await response_service.build_response("shop", detect(enquiry), product, enquiry)
    assert status == "automated"
    assert ("Would you like to see a photo?" in reply) == bool(image_url)

    request = "Yes, can I see a photo of the white polo?"
    context = {}
    reply, status = await response_service.build_response("shop", detect(request), product, request, context=context)
    assert status == "automated"
    assert bool(context.get("send_product_image")) == bool(image_url)
    if image_url:
        assert context["product_id"] == "polo"
    else:
        assert "no catalogue photo" in reply
