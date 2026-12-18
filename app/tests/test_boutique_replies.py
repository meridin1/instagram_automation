from unittest.mock import AsyncMock

import pytest

from app.services import response_service
from app.services.intent import detect


@pytest.mark.asyncio
@pytest.mark.parametrize(("message", "item", "settings", "expected", "status"), [
    ("Lining undo chechi?", {"name": "Baggy Jeans"}, {}, "lining catalogue-il koduthittilla", "automated"),
    ("Lining undo chechi?", {"name": "Kurti", "lining": False}, {}, "lining illa", "automated"),
    ("What fabric is this?", {"name": "Kurti", "fabric": "Cotton"}, {}, "Cotton", "automated"),
    ("ഈ ഷർട്ട് കോട്ടൺ ആണോ?", {"name": "Shirt", "fabric": "Cotton"}, {}, "Cotton", "automated"),
    ("നമസ്കാരം", None, {}, "എന്താണ് അന്വേഷിക്കുന്നത്?", "automated"),
    ("ക്യാഷ് ഓൺ ഡെലിവറി ഉണ്ടോ?", None, {"payment_methods": "UPI only"}, "പണം അടയ്ക്കാനുള്ള മാർഗങ്ങൾ: UPI only", "automated"),
    ("ഇന്ന് കട തുറക്കുമോ?", None, {"business_hours": "9-9"}, "കടയുടെ പ്രവർത്തന സമയം: 9 AM to 9 PM", "automated"),
    ("കട എവിടെയാണ്?", None, {"location": "MG Road, Kasaragod"}, "MG Road, Kasaragod", "automated"),
    ("Kanhangad delivery ethra divasam edukkum?", None, {}, "ivide urappichittilla", "automated"),
    ("Kanhangad delivery ethra divasam edukkum?", None, {"delivery_time": "2–3 working days"}, "2–3 working days", "automated"),
    ("I want to buy this", {"name": "Kurti"}, {}, "complete the purchase", "automated"),
])
async def test_boutique_replies(monkeypatch, message, item, settings, expected, status):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value=settings))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    monkeypatch.setattr("app.services.knowledge_service.retrieve_knowledge", AsyncMock(return_value=[]))
    reply, actual = await response_service.build_response("shop", detect(message), item, message)
    assert actual == status
    assert expected in reply


@pytest.mark.asyncio
async def test_alternative_design_query_excludes_current_item(monkeypatch):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    search = AsyncMock(return_value=[{"name": "Straight Jeans", "price": 1200}])
    monkeypatch.setattr(response_service, "search_products", search)
    message = "വേറെ ഡിസൈൻ ഉണ്ടോ?"
    reply, status = await response_service.build_response(
        "shop", detect(message), {"_id": "1", "name": "Baggy Jeans", "category": "jeans"}, message
    )
    assert status == "automated"
    assert "Straight Jeans" in reply
    assert "Baggy Jeans" not in reply
    assert search.await_args.kwargs["exclude_product_id"] == "1"
    assert search.await_args.args[2] == {"CATEGORY": "jeans"}


@pytest.mark.asyncio
@pytest.mark.parametrize(("message", "expected"), [
    ("Chechi, shop ownerod nerittu samsarikan pattuo?", "shop teaminu kaimari"),
    ("കടക്കാരനോട് നേരിട്ട് സംസാരിക്കാൻ പറ്റുമോ?", "കടയിലെ ടീമിന് കൈമാറി"),
    ("Can I speak to a real person?", "They’ll reply here"),
])
async def test_customer_receives_a_notice_when_the_bot_hands_off(monkeypatch, message, expected):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    reply, status = await response_service.build_response("shop", detect(message), None, message)
    assert status == "human"
    assert expected in reply


@pytest.mark.asyncio
async def test_open_ended_outfit_request_asks_for_a_preference_without_llm(monkeypatch):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    search = AsyncMock()
    monkeypatch.setattr(response_service, "search_products", search)
    message = "Could you recommend a simple outfit for an evening event?"

    reply, status = await response_service.build_response("shop", detect(message), None, message)

    assert status == "automated"
    assert "What type of outfit would you prefer" in reply
    search.assert_not_awaited()


@pytest.mark.asyncio
async def test_new_colour_replaces_stale_conversation_product(monkeypatch):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    target = {"name": "Black jeans", "colors": ["Black"], "sizes": ["32"], "stock": True, "quantity": 1}
    monkeypatch.setattr(response_service, "search_products", AsyncMock(return_value=[target]))
    text = "Do you have black jeans in waist size 32?"
    reply, status = await response_service.build_response(
        "shop", detect(text), {"name": "Blue jeans", "colors": ["Blue"]}, text,
    )
    assert status == "automated"
    assert "Available in size 32" in reply
    assert "Black jeans" in reply


@pytest.mark.asyncio
@pytest.mark.parametrize("message", ["Do you have baggy jeans", "Ningal baggy jeans vilkkarundo", "ബാഗി ജീൻസ് ഉണ്ടോ?"])
async def test_baggy_jeans_availability_lists_only_in_stock_baggy_styles(monkeypatch, message):
    from app.services.intent_router import route_intent
    from app.services.semantic_search_service import _passes_filters

    previous = {"name": "Wide-leg blue jeans", "stock": True, "quantity": 2, "price": 1499}
    matching = {"name": "Washed grey baggy jeans", "stock": True, "quantity": 1, "price": 1299}
    sold_out = {"name": "Black baggy jeans", "stock": True, "quantity": 0, "price": 1099}

    async def search(client_id, query, entities, **kwargs):
        return [item for item in (previous, matching, sold_out) if _passes_filters(item, entities)]

    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "search_products", search)
    intent = await route_intent(message, previous, {}, False)
    reply, status = await response_service.build_response("shop", intent, previous, message)

    assert status == "automated"
    assert matching["name"] in reply
    assert previous["name"] not in reply
    assert sold_out["name"] not in reply


@pytest.mark.asyncio
@pytest.mark.parametrize("message", ["T-shirt", "T shirt", "T‑shirt", "ടി-ഷർട്ട്", "ടി ഷർട്ട് ഉണ്ടോ?", "ടീഷർട്ട് വേണം"])
async def test_tshirt_spellings_search_the_same_catalogue_category(monkeypatch, message):
    from app.services.intent_router import route_intent

    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    search = AsyncMock(return_value=[{"name": "Classic T-shirt", "price": 799}])
    monkeypatch.setattr(response_service, "search_products", search)
    intent = await route_intent(message, None, {}, False)
    reply, status = await response_service.build_response("shop", intent, None, message)

    assert status == "automated"
    assert search.await_args.args[2]["CATEGORY"] == "tshirt"
    assert "Classic T-shirt — ₹799" in reply


@pytest.mark.asyncio
async def test_size_followup_uses_previous_search_and_filters_sold_out_variants(monkeypatch):
    from app.services.semantic_search_service import _passes_filters

    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    products = [
        {"name": "Black Everyday T-shirt", "colors": ["Black"], "stock": True, "quantity": 2,
         "sizes": ["M"], "variants": [
             {"options": {"Size": "M", "Colour": "Black"}, "quantity": 0},
             {"options": {"Size": "M", "Colour": "White"}, "quantity": 2},
         ]},
        {"name": "Black Classic T-shirt", "colors": ["Black"], "stock": True, "quantity": 2,
         "sizes": ["M"], "price": 899},
    ]

    async def search(client_id, query, entities, **kwargs):
        return [item for item in products if _passes_filters(item, entities)]

    monkeypatch.setattr(response_service, "search_products", search)
    context = {"last_intent": "product_search", "last_search_entities": {"CATEGORY": "tshirt", "COLOR": "black"}}
    message = "M undo?"
    reply, status = await response_service.build_response("shop", detect(message), None, message, context=context)

    assert status == "automated"
    assert "M size-il available" in reply
    assert "Black Classic T-shirt — ₹899" in reply
    assert "Everyday" not in reply


@pytest.mark.asyncio
@pytest.mark.parametrize(("message", "expected", "excluded"), [
    ("ഗ്രേ ബാഗി ജീൻസ് ഇപ്പോൾ സ്റ്റോക്കിൽ ഉണ്ടോ?", "സ്റ്റോക്കിൽ കണ്ടെത്താനായില്ല", "Indigo Baggy Jeans"),
    ("കറുത്ത ഷർട്ട് M സൈസിൽ ഉണ്ടോ?", "Black Oxford Shirt", "Indigo Baggy Jeans"),
    ("ബ്ലാക്ക് ബാഗി ജീൻസ് waist size 32 ഉണ്ടോ?", "Black Baggy Jeans", "Indigo Baggy Jeans"),
    ("വെള്ള ടി-ഷർട്ട് കിട്ടുമോ?", "White Classic T-shirt", "Indigo Baggy Jeans"),
])
async def test_live_malayalam_stock_replies_use_the_requested_item(monkeypatch, message, expected, excluded):
    from app.services.intent_router import route_intent
    from app.services.semantic_search_service import _passes_filters

    previous = {"name": "Indigo Baggy Jeans", "colors": ["Blue"], "sizes": ["32"], "stock": True, "quantity": 2}
    products = [
        previous,
        {"name": "Grey Baggy Jeans", "colors": ["Grey"], "sizes": ["32"], "stock": True, "quantity": 0},
        {"name": "Black Baggy Jeans", "colors": ["Black"], "sizes": ["32"], "stock": True, "quantity": 2},
        {"name": "Black Oxford Shirt", "colors": ["Black"], "sizes": ["M"], "stock": True, "quantity": 2},
        {"name": "White Classic T-shirt", "colors": ["White"], "sizes": ["M"], "stock": True, "quantity": 2},
    ]

    async def search(client_id, query, entities, **kwargs):
        return [product for product in products if _passes_filters(product, entities)]

    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "search_products", search)
    intent = await route_intent(message, previous, {}, False)
    reply, status = await response_service.build_response("shop", intent, previous, message)

    assert status == "automated"
    assert expected in reply
    assert excluded not in reply


@pytest.mark.asyncio
async def test_outfit_request_with_catalogue_word_asks_about_style(monkeypatch):
    from unittest.mock import Mock

    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={"llm_enabled": True}))
    monkeypatch.setattr(response_service, "search_products", AsyncMock(return_value=[]))
    database = Mock()
    monkeypatch.setattr(response_service, "db", database)
    message = "Can you suggest a casual outfit from your catalogue?"

    reply, status = await response_service.build_response("shop", detect(message), None, message)

    assert status == "automated"
    assert "What type of outfit would you prefer" in reply
    database.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(("payment_question", "expected"), [
    ("Do you offer cash on delivery?", "I don’t have confirmed payment options"),
    ("COD undo?", "Payment options ippol confirm cheythittilla"),
    ("ക്യാഷ് ഓൺ ഡെലിവറി ഉണ്ടോ?", "പണം അടയ്ക്കാനുള്ള മാർഗങ്ങൾ ഇപ്പോൾ സ്ഥിരീകരിച്ചിട്ടില്ല"),
])
async def test_unconfirmed_payment_keeps_automation_available(monkeypatch, payment_question, expected):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={}))
    monkeypatch.setattr("app.services.knowledge_service.retrieve_knowledge", AsyncMock(return_value=[]))

    reply, status = await response_service.build_response("shop", detect(payment_question), None, payment_question)
    assert expected in reply
    assert status == "automated"

    buy = "How do I order the black one in L?"
    context = {}
    _, status = await response_service.build_response("shop", detect(buy), None, buy, context=context)
    assert status == "automated"
    assert context["new_order_review"] == {"draft": None}


@pytest.mark.asyncio
@pytest.mark.parametrize(("settings", "expected"), [
    ({"delivery_time": "2–3 working days"}, "2–3 working days"),
    ({"delivery_info": "We deliver across Kerala."}, "We deliver across Kerala."),
    ({}, "I don’t have a confirmed delivery estimate."),
])
async def test_deadline_reply_uses_saved_guidance_without_promising_a_date(monkeypatch, settings, expected):
    monkeypatch.setattr(response_service, "business_settings", AsyncMock(return_value=settings))
    monkeypatch.setattr(response_service, "automation_settings", AsyncMock(return_value={"llm_enabled": True}))
    knowledge = AsyncMock()
    monkeypatch.setattr("app.services.knowledge_service.retrieve_knowledge", knowledge)
    question = "Would it reach Kochi by Friday?"
    reply, status = await response_service.build_response("shop", detect(question), None, question)
    assert status == "automated"
    assert expected in reply
    if settings:
        assert "confirm delivery by your requested date" in reply
    knowledge.assert_not_awaited()
