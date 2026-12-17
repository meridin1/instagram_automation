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
