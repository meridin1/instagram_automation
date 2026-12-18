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


def test_training_corrections_require_approved_anonymized_text():
    from app.api.routes.ai_analytics import TrainingCorrectionInput
    from pydantic import ValidationError
    valid = TrainingCorrectionInput(corrected_intent="product_price", anonymized_text="Price ethraya", approved=True)
    assert valid.corrected_intent == "product_price"
    for invalid in [
        {"corrected_intent": "invented_label", "anonymized_text": "Price please", "approved": True},
        {"corrected_intent": "product_price", "anonymized_text": "Call me at 9876543210", "approved": True},
        {"corrected_intent": "product_price", "anonymized_text": "Price please", "approved": False},
    ]:
        with pytest.raises(ValidationError):
            TrainingCorrectionInput(**invalid)

@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["order_status", "cancel_order", "return_request", "exchange_request"])
async def test_unimplemented_transactions_are_handed_to_staff(monkeypatch, kind):
    from unittest.mock import AsyncMock
    from app.services import response_service as service
    from app.services.intent import IntentResult
    monkeypatch.setattr(service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(service, "automation_settings", AsyncMock(return_value={}))
    _, status = await service.build_response("shop", IntentResult(kind, .99, "rules", {}), None, "request")
    assert status == "human"


def test_visual_match_near_threshold_runner_up_is_ambiguous():
    candidates = [{"visual_similarity": .725}, {"visual_similarity": .719}]
    assert confident_visual_target(candidates, .72, .035) is None


@pytest.mark.asyncio
async def test_photo_near_threshold_does_not_quote_single_product():
    from app.services.response_service import build_response
    from app.services.intent import IntentResult
    from app.core.config import settings
    threshold = settings.visual_similarity_threshold
    epsilon = min(settings.visual_match_margin / 4, threshold / 2, (1 - threshold) / 2)
    candidates = [
        {"_id": "a", "name": "First design", "price": 900, "visual_similarity": threshold + epsilon},
        {"_id": "b", "name": "Second design", "price": 1200, "visual_similarity": threshold - epsilon},
    ]
    context = {}
    reply, status = await build_response(
        "shop", IntentResult("unknown", 1.0, "rules", {}),
        None, "[instagram_attachment:image]", visual_candidates=candidates,
        has_image=True, context=context,
    )
    assert status == "automated"
    assert not context.get("product_id")
    assert "Which design" in reply


def test_new_media_clears_previous_product_state():
    from app.services.context_manager import prepare_context
    context = {"product_id": "old", "last_products": ["old"], "presented_product_ids": ["a", "b"],
               "product_preferences": {"product_id": "old", "SIZE": "XL"}, "language": "Manglish"}
    prepare_context(context, image=True)
    assert context == {"language": "Manglish", "state_version": 2}
    prepare_context(context, explicit_product="new")
    assert context["product_id"] == "new"


def test_turn_state_preferences_are_scoped_to_selected_product():
    from app.services.context_manager import remember_turn
    from app.services.intent import IntentResult
    context = {}
    remember_turn(context, IntentResult("product_size", .99, "rules", {"SIZE": "XL"}), "a", "automated")
    assert context["product_preferences"] == {"product_id": "a", "SIZE": "XL"}
    remember_turn(context, IntentResult("product_color", .99, "rules", {"COLOR": "black"}), "a", "automated")
    assert context["product_preferences"]["SIZE"] == "XL"
    remember_turn(context, IntentResult("product_price", .99, "rules", {}), "b", "automated")
    assert context["product_preferences"] == {"product_id": "b"}
    remember_turn(context, IntentResult("unknown", .1, "ml", {}, clarification_required=True), "b", "automated")
    assert context["pending_action"] == "clarify"
    remember_turn(context, IntentResult("order_request", .99, "rules", {}), "b", "human")
    assert context["pending_action"] == "human_review"


def test_malayalam_entity_tokenizer_preserves_offsets():
    from app.ml.entity_extractor import tokenize
    text = "നീല കുർത്തി XL"
    tokens = tokenize(text)
    assert [t[0] for t in tokens] == ["നീല", "കുർത്തി", "XL"]
    assert all(text[start:end] == token for token, start, end in tokens)


def test_product_preferences_are_reused_only_on_same_item():
    from app.services.context_manager import apply_product_preferences
    from app.services.intent import IntentResult
    context = {"product_id": "a", "product_preferences": {"product_id": "a", "SIZE": "XL", "COLOR": "black"}}
    assert apply_product_preferences(IntentResult("product_price", .99, "rules", {}), context, "a").entities == {"SIZE": "XL", "COLOR": "black"}
    assert apply_product_preferences(IntentResult("product_price", .99, "rules", {"CATEGORY": "jeans"}), context, "a").entities == {"CATEGORY": "jeans"}
    assert not apply_product_preferences(IntentResult("product_price", .99, "rules", {}), context, "b").entities
    assert not apply_product_preferences(IntentResult("product_size", .99, "rules", {}), context, "a").entities
    assert apply_product_preferences(IntentResult("product_size", .99, "rules", {"SIZE": "M"}), context, "a").entities == {"SIZE": "M", "COLOR": "black"}


def test_stale_product_context_expires():
    from app.services.context_manager import prepare_context, PRODUCT_STATE_TTL_SECONDS
    context = {"language": "Malayalam", "product_id": "old", "presented_product_ids": ["old"], "product_state_updated_at": 10}
    prepare_context(context, now_ts=10 + PRODUCT_STATE_TTL_SECONDS + 1)
    assert context == {"language": "Malayalam", "state_version": 2}


@pytest.mark.asyncio
async def test_short_variant_followup_routes_without_llm():
    from app.services.intent_router import route_intent
    result = await route_intent("XL", {"_id": "selected"}, {}, True, "unused")
    assert result.intent == "product_size"
    assert result.entities == {"SIZE": "XL"}


@pytest.mark.asyncio
async def test_policy_reply_does_not_invent_refund_conditions(monkeypatch):
    from unittest.mock import AsyncMock
    from app.services import response_service as service
    from app.services.intent import IntentResult
    monkeypatch.setattr(service, "business_settings", AsyncMock(return_value={"return_policy": "No cash refunds; exchange only."}))
    monkeypatch.setattr(service, "automation_settings", AsyncMock(return_value={"llm_enabled": True}))
    monkeypatch.setattr("app.services.knowledge_service.retrieve_knowledge", AsyncMock(return_value=[]))
    llm = AsyncMock(return_value="Cash refunds are available.")
    monkeypatch.setattr("app.services.response_generation_service.generate_grounded_reply", llm)
    reply, status = await service.build_response("shop", IntentResult("return_policy_query", .99, "rules", {}), None, "return policy entha")
    assert status == "automated"
    assert "No cash refunds; exchange only." in reply
    llm.assert_not_awaited()


def test_checkout_draft_uses_verified_variant_and_never_reserves():
    from app.services.order_draft import checkout_draft
    product = {"_id": "p", "name": "Kurti", "category": "kurti", "active": True,
               "price": 999, "variants": [
                   {"options": {"size": "XL", "color": "black"}, "quantity": 2, "price": 899},
                   {"options": {"size": "M", "color": "blue"}, "quantity": 3, "price": 799},
               ]}
    context = {"product_id": "p", "product_preferences": {"product_id": "p", "SIZE": "XL", "COLOR": "black"}}
    result = checkout_draft(product, {"QUANTITY": 2}, context)
    assert result["subtotal"] == "1798.00"
    assert result["state"] == "pending_merchant_review"
    assert result["stock_reserved"] is False and result["payment_confirmed"] is False
    assert checkout_draft(product, {"QUANTITY": 3}, context) is None
    assert checkout_draft(product, {"CATEGORY": "shirt"}, context) is None
    assert checkout_draft(product, {}, {"product_id": "p"}) is None
    assert checkout_draft(product, {}, {"product_id": "other"}) is None


@pytest.mark.asyncio
async def test_purchase_creates_a_draft_without_pausing_automation(monkeypatch):
    from unittest.mock import AsyncMock
    from app.services import response_service as service
    from app.services.intent import IntentResult
    monkeypatch.setattr(service, "business_settings", AsyncMock(return_value={}))
    monkeypatch.setattr(service, "automation_settings", AsyncMock(return_value={}))
    product = {"_id": "p", "name": "Plain shirt", "price": 600, "stock": True, "quantity": 3}
    context = {"product_id": "p"}
    _, status = await service.build_response("shop", IntentResult("order_request", .99, "rules", {}), product, "order this", context=context)
    assert status == "automated"
    assert context["new_order_review"]["draft"]["subtotal"] == "600.00"
    assert context["new_order_review"]["draft"]["payment_confirmed"] is False


def test_approved_training_queue_deduplicates_and_rejects_conflicts():
    from app.api.routes.ai_analytics import approved_training_rows
    rows = [
        {"_id": "1", "training_text": "Price please?", "corrected_intent": "product_price"},
        {"_id": "2", "training_text": "PRICE PLEASE", "corrected_intent": "product_price"},
        {"_id": "3", "training_text": "Which one", "corrected_intent": "product_inquiry"},
        {"_id": "4", "training_text": "Which one?", "corrected_intent": "product_color"},
        {"_id": "5", "training_text": "Call 9876543210", "corrected_intent": "human_handoff"},
    ]
    assert approved_training_rows(rows) == [{"id": "1", "text": "Price please?", "intent": "product_price"}]


@pytest.mark.parametrize(("text", "label"), [
    ("Greetings to you!", "greeting"),
    ("Hey chechi, jeans undo?", "product_availability"),
    ("Can we discuss your summer collection?", "product_inquiry"),
    ("How long is the return period for this blouse?", "return_policy_query"),
    ("I'm considering buying this outfit, not sure yet", "purchase_interest"),
    ("Could I browse your linen collection?", "product_search"),
    ("Is the new shirt sold out already?", "product_availability"),
    ("Which product was shown in your clip?", "media_product_identification"),
])
def test_specific_question_cues_do_not_get_swallowed_by_generic_rules(text, label):
    from app.services.intent import detect
    assert detect(text).intent == label


def test_reviewed_training_rejects_conflicts_and_evaluation_leakage():
    from app.ml.reviewed_training import merge_reviewed_examples
    base = {"format": "meridin-reviewed-training-v1"}
    texts, labels = ["price please", "hello"], ["product_price", "greeting"]
    good = {**base, "examples": [{"text": "Price please!", "intent": "product_price"}, {"text": "rate on this one", "intent": "product_price"}]}
    out, out_labels = merge_reviewed_examples(texts, labels, good, ["unseen test"])
    assert len(out) == len(out_labels) == 3
    for text, label in [("unseen test!", "greeting"), ("PRICE PLEASE", "greeting"), ("call 9876543210", "greeting")]:
        with pytest.raises(ValueError):
            merge_reviewed_examples(texts, labels, {**base, "examples": [{"text": text, "intent": label}]}, ["unseen test"])
