import pytest
from app.services.intent import choose_ml_intent
from app.services.reliability import grounded_tokens_valid, confident_visual_target

def test_ambiguous_ml_prediction_abstains():
    assert choose_ml_intent(["product_price", "product_size"], [.53, .47])[0] == "unknown"
    assert choose_ml_intent(["product_price", "product_size"], [.91, .09])[0] == "product_price"

@pytest.mark.parametrize("scores", [[.50], [.82, .81], [float("nan")]])
def test_uncertain_image_is_not_selected(scores):
    items = [{"visual_similarity": s} for s in scores]
    assert confident_visual_target(items, .72, .035) is None

def test_visual_ranking_is_sorted_and_thresholded():
    items = [{"visual_similarity": .73}, {"visual_similarity": .91}]
    assert confident_visual_target(items, .72, .035) == items[1]

def test_grounded_response_rejects_invented_numbers_and_urls():
    facts = [{"price": 999, "url": "https://shop.example/item", "content": "Delivery in 3 days"}]
    assert grounded_tokens_valid("₹999, delivery in 3 days: https://shop.example/item", facts)
    assert not grounded_tokens_valid("₹799", facts)
    assert not grounded_tokens_valid("https://evil.example/item", facts)
    assert not grounded_tokens_valid("Delivery in 1 day", facts)


from app.services.context_manager import product_choice
from app.services.intent import detect

def test_numbered_selection_uses_current_list_only():
    assert product_choice("2nd one", ["a", "b", "c"]) == (True, "b")
    assert product_choice("option 5", ["a", "b"]) == (True, None)
    assert product_choice("size 32", ["a", "b"]) == (False, None)
    assert product_choice("2nd one", []) == (False, None)

def test_explicit_compound_intent_detects_read_only_questions():
    result = detect("Is this kurti available? What is the price? Do you deliver to Kannur?")
    intents = {result.intent, *result.secondary_intents}
    assert {"product_price", "delivery_query"} <= intents

@pytest.mark.asyncio
async def test_read_only_secondary_reply_without_transaction(monkeypatch):
    from app.services import response_service as service
    from app.services.intent import IntentResult
    calls = []
    async def fake(client_id, intent, product, text, **kwargs):
        calls.append(intent.intent)
        return intent.intent, "automated"
    monkeypatch.setattr(service, "_build_single_response", fake)
    intent = IntentResult("product_size", .99, "rules", {}, secondary_intents=["product_price", "delivery_query", "cancel_order"])
    reply, status = await service.build_response("shop", intent, {"_id": "a"}, "size, price and delivery?")
    assert calls == ["product_size", "product_price", "delivery_query"]
    assert status == "automated"
    assert reply == "product_size\nproduct_price\ndelivery_query"


@pytest.mark.parametrize("text", [
    "What colours, please?",
    "Any trousers, in stock?",
    "price,,,, please",
    "Could you send the details for your shirts, please?",
])
def test_punctuation_does_not_become_a_price(text):
    assert "PRICE" not in detect(text).entities

def test_rupee_amount_with_comma_and_decimal():
    assert detect("kurti under Rs 1,299.50").entities["MAX_PRICE"] == 1299.50
