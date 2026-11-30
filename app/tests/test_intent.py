from app.services.intent import detect


def test_manglish_price():
    result = detect("ee dress inte price ethra?")
    assert result.intent == "product_price"


def test_manglish_availability_entities():
    result = detect("black colour undo XL?")
    assert result.intent == "product_availability"
    assert result.entities["COLOR"] == "black"
    assert result.entities["SIZE"] == "XL"


def test_handoff():
    assert detect("I want to talk to a human").intent == "human_handoff"


def test_search():
    assert detect("show me something under 1500").intent == "product_search"
    assert detect("show me something under 1500").entities["PRICE"] == 1500.0


def test_manglish_product_image_requests_are_not_stock_queries():
    assert detect("Jeans nte image undo").intent == "media_product_identification"
    assert detect("Image ayakuo").intent == "media_product_identification"
    assert detect("Image ayakk").intent == "media_product_identification"


def test_short_price_followup_is_classified_as_product_price():
    assert detect("Price?").intent == "product_price"
    assert detect("Jeans nte price ethraya").intent == "product_price"


def test_manglish_category_availability_queries():
    jeans = detect("Ningal jeans vilkkunnundo?")
    assert jeans.intent == "product_availability"
    assert jeans.entities.get("CATEGORY") == "jeans"
    shirt = detect("Shirt vilkkunnundo?")
    assert shirt.intent == "product_availability"
    assert shirt.entities.get("CATEGORY") == "shirt"


def test_generic_catalogue_browse_in_manglish():
    result = detect("Ningal enthokke products anu sell cheyyunnath")
    assert result.intent == "product_search"


def test_manglish_picture_request_variants():
    assert detect("Pic ayakuo").intent == "media_product_identification"


def test_purchase_interest_in_manglish():
    assert detect("Ee jeans vangan thalparyam und").intent == "purchase_interest"

def test_manglish_typo_sell_question_is_product_availability_not_greeting():
    result = detect("Ningal jeans vilkkalindo?")
    assert result.intent == "product_availability"
    assert result.entities.get("CATEGORY") == "jeans"


def test_manglish_sell_variants_are_product_availability():
    for message in ("Ningal jeans vilkkunnundo?", "Jeans vilkumo?", "Shirt sell cheyyunundo?"):
        assert detect(message).intent == "product_availability"


def test_english_product_plural_and_spelling():
    assert detect("Do you have any cotton kurtis in stock?").entities["CATEGORY"] == "kurti"
    message = detect("Is this kurty availble?")
    assert message.intent == "product_availability"
    assert message.entities["CATEGORY"] == "kurti"


def test_malayalam_stock_and_price():
    result = detect("കോട്ടൺ കുർത്തി ഉണ്ടോ? വില എത്രയാണ്?")
    assert result.intent == "product_availability"
    assert result.entities["CATEGORY"] == "kurti"
    assert "product_price" in result.secondary_intents
    assert detect("കുർത്തിയുടെ വില എത്രയാണ്?").intent == "product_price"


def test_manglish_numeric_waist_size():
    result = detect("Black jeans size 32 undo?")
    assert result.intent == "product_availability"
    assert result.entities["COLOR"] == "black"
    assert result.entities["SIZE"] == "32"
    assert "SIZE" not in detect("Is that jeans ₹999?").entities
    assert "SIZE" not in detect("size 329 in stock?").entities


def test_handoff_requires_a_request_to_speak_with_a_person():
    assert detect("Is your best seller in stock?").intent == "product_availability"
    assert detect("Do you have a two-person dress set?").intent != "human_handoff"
    assert detect("Can I speak to the shop owner?").intent == "human_handoff"
    assert detect("സ്റ്റാഫിനോട് സംസാരിക്കാമോ?").intent == "human_handoff"


def test_conversation_history_wording():
    assert detect("Do you provide jeans").intent == "product_availability"
    assert detect("Photo snd akkuo").intent == "media_product_identification"
    assert detect("Jeans nte photo snd akkuo").intent == "media_product_identification"
    assert detect("Color vere undo").intent == "product_color"
    assert detect("Ith order cheyyanam").intent == "order_request"
