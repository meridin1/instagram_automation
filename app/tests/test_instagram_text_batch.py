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
