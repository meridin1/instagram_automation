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
    ("Can you show me blue jeans under ₹1600?", "product_search"),
    ("Show me black jeans under ₹1500.", "product_search"),
    ("Please send me a photo of the Jet Black Slim-Fit Stretch Jeans.", "media_product_identification"),
    ("The first one, Jet Black Slim-Fit Stretch Jeans. Photo snd akkuo?", "media_product_identification"),
    ("Do you have Sand Beige Carpenter Jeans in waist size 36?", "product_size"),
    ("കറുപ്പ് നിറത്തിലുള്ള ജീൻസ് കാണിക്കാമോ?", "product_search"),
])
def test_boutique_message_intent(message, expected):
    assert detect(message).intent == expected


def test_failed_live_qa_entities_are_extracted():
    assert detect("Can you show me blue jeans under ₹1600?").entities == {
        "COLOR": "blue", "CATEGORY": "jeans", "MAX_PRICE": 1600.0, "PRICE": 1600.0,
    }
    assert detect("Do you have Sand Beige Carpenter Jeans in waist size 36?").entities["SIZE"] == "36"
    malayalam = detect("കറുപ്പ് നിറത്തിലുള്ള ജീൻസ് കാണിക്കാമോ?").entities
    assert malayalam["COLOR"] == "black"
    assert malayalam["CATEGORY"] == "jeans"

