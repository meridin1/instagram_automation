import pytest

from app.services.intent import detect


@pytest.mark.parametrize(("message", "expected"), [
    ("Does this kurti have lining?", "product_details"),
    ("Lining undo chechi?", "product_details"),
    ("ഇതിന്റെ മെറ്റീരിയൽ ഏതാണ്?", "product_details"),
    ("ലൈനിംഗ് ഉണ്ടോ?", "product_details"),
    ("Ethra divasam edukkum Kanhangad ethാൻ?", "delivery_time_query"),
    ("കാഞ്ഞങ്ങാട്ടേക്ക് എത്താൻ എത്ര ദിവസം വേണം?", "delivery_time_query"),
    ("How long does shipping take?", "delivery_time_query"),
    ("Kumbla vare ship to home undo?", "delivery_query"),
    ("ഉപ്പളയിലേക്ക് ഡെലിവറി ഉണ്ടോ?", "delivery_query"),
    ("കട എവിടെയാണ്?", "location_query"),
    ("Shop evideya?", "location_query"),
    ("കട എപ്പോഴാണ് തുറക്കുന്നത്?", "business_hours_query"),
    ("Shop eppo thurakkum?", "business_hours_query"),
    ("വേറെ ഡിസൈൻ ഉണ്ടോ?", "product_alternatives"),
    ("Vere model undo?", "product_alternatives"),
    ("ഈ സാരിയുടെ ഫോട്ടോ അയക്കാമോ?", "media_product_identification"),
    ("ലിങ്ക് അയക്കാമോ?", "product_link"),
    ("What sizes are available?", "product_size"),
    ("Ethokke size available aanu?", "product_size"),
    ("ഏതൊക്കെ സൈസ് ഉണ്ട്?", "product_size"),
    ("സൈസ് ഏതൊക്കെ ഉണ്ട്?", "product_size"),
    ("ഏതൊക്കെ നിറം ഉണ്ട്?", "product_color"),
    ("കളർ ഏതൊക്കെ ഉണ്ട്?", "product_color"),
    ("What colours do you have?", "product_color"),
    ("Black jeans size 32 undo?", "product_availability"),
    ("Is the cotton saree in stock?", "product_availability"),
    ("ഈ സാരിയുടെ വില എത്രയാണ്?", "product_price"),
    ("Price ethraya?", "product_price"),
    ("Show me something under ₹1500", "product_search"),
    ("Could I speak to a real person?", "human_handoff"),
    ("Ith order cheyyanam", "order_request"),
    ("I want to buy this", "order_request"),
    ("Do you accept cash on delivery?", "payment_query"),
    ("What is your exchange policy?", "exchange_policy_query"),
    ("Thanks chechi", "thanks"),
    ("Hello!", "greeting"),
    ("What sizes are available for the baggy jeans?", "product_size"),
    ("ഈ ബാഗി ജീൻസിന്റെ വില എത്രയാണ്?", "product_price"),
    ("Kanhangad delivery ethra divasam edukkum?", "delivery_time_query"),
])
def test_boutique_message_intent(message, expected):
    assert detect(message).intent == expected


def _boutique_regression_cases():
    import csv
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "ml" / "data" / "boutique_routing_eval.csv"
    with path.open(encoding="utf-8", newline="") as sample:
        return [(row["text"], row["intent"]) for row in csv.DictReader(sample)]


@pytest.mark.parametrize(("message", "expected"), _boutique_regression_cases())
def test_malayalam_and_manglish_regressions(message, expected):
    assert detect(message).intent == expected
