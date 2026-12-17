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
