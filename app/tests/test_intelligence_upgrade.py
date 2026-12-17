from app.services.context_manager import remember_choices, resolve_choice
from app.services.intent import IntentResult
from app.services import intent_router
import pytest


def test_numbered_selection_never_guesses_first():
    state = {"product_id": "old"}
    remember_choices(state, [{"_id": "a"}, {"_id": "b"}])
    assert state["product_id"] is None
    assert resolve_choice("2nd one", state) == "b"
    assert resolve_choice("XL undo?", state) is None
    assert resolve_choice("3", state) is None


@pytest.mark.asyncio
async def test_ambiguous_ml_prediction_is_not_executed(monkeypatch):
    monkeypatch.setattr(intent_router, "classify_tier1", lambda *_: IntentResult("product_price", .80, "ml", confidence_margin=.04))
    result = await intent_router.route_intent("ambiguous text", None, {}, False)
    assert result.intent == "unknown"
    assert result.clarification_required


def test_factual_guard_rejects_invented_price_and_link():
    from app.services.response_validator import validates_generated_reply
    facts = [{"price": 799, "url": "https://shop.example/item"}]
    assert validates_generated_reply("₹799", facts)
    assert not validates_generated_reply("₹499", facts)
    assert not validates_generated_reply("https://evil.example/item", facts)


def test_read_only_compound_planner(monkeypatch):
    from app.services import action_planner
    def fake_detect(text, product):
        return IntentResult("product_price" if "price" in text else "delivery_query", .99, "rules", {})
    monkeypatch.setattr(action_planner, "detect", fake_detect)
    actions = action_planner.plan_actions("price? delivery?", IntentResult("product_price", .99, "rules", {}), None)
    assert [item.intent for _, item in actions] == ["product_price", "delivery_query"]
