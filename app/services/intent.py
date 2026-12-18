from dataclasses import dataclass, field
import re
from pathlib import Path
import joblib
from functools import lru_cache
import numpy as np

BASE = Path(__file__).resolve().parents[1] / "ml"
MODEL_PATH = BASE / "ml" / "models" / "intent_model.joblib"
VECTORIZER_PATH = BASE / "ml" / "ml" / "models" / "tfidf_vectorizer.joblib"

# Support both legacy model locations and the locations produced by the training script.
MODEL_CANDIDATES = [
    BASE / "models" / "intent_model.joblib",
    BASE / "models" / "intent_classifier.joblib",
    BASE / "ml" / "models" / "intent_model.joblib",
    BASE / "models" / "intent_model.pkl",
]
VECTORIZER_CANDIDATES = [
    BASE / "models" / "tfidf_vectorizer.joblib",
    BASE / "ml" / "models" / "tfidf_vectorizer.joblib",
    BASE / "models" / "tfidf_vectorizer.pkl",
]


@dataclass
class IntentResult:
    intent: str
    confidence: float
    source: str
    entities: dict = field(default_factory=dict)
    max_price: float | None = None
    secondary_intents: list[str] = field(default_factory=list)
    needs_context: bool = False
    clarification_required: bool = False


# Shared taxonomy used by Tier 1, Tier 2, analytics, and response routing.
INTENTS = {
    "greeting", "thanks", "goodbye", "store_intro", "product_search", "product_availability",
    "product_inquiry", "product_price", "product_details", "product_alternatives",
    "product_size", "product_color", "product_link", "location_query", "delivery_query",
    "delivery_time_query", "business_hours_query", "order_status", "order_request",
    "cancel_order", "return_request", "exchange_request", "complaint", "human_handoff",
    "discount_inquiry", "payment_query", "delivery_issue", "return_policy_query", "purchase_interest",
    "exchange_policy_query", "product_comparison", "media_product_identification", "unknown",
}

# Backward-compatible names used by earlier training runs / integrations.
INTENT_ALIASES = {
    "size_availability": "product_size",
    "color_availability": "product_color",
    "order_link_request": "product_link",
    "human_handover_request": "human_handoff",
    "order_placement": "order_request",
    "product_inquiry_query": "product_inquiry",
}


def canonical_intent(label: str) -> str:
    label = str(label or "unknown").strip().lower()
    label = INTENT_ALIASES.get(label, label)
    return label if label in INTENTS else "unknown"


def normalize(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"(?<!\w)ട[ിീ][\s\-‐‑–—]*ഷർട്ട(?:്(?:കൾ)?|ിന്(?:റെ)?)(?=$|[\s,.!?])", "tshirt", text)
    return re.sub(r"\bt[\s\-‐‑–—]+shirts?\b", lambda match: "tshirt" + ("s" if match[0].endswith("s") else ""), text)


def _find_model(paths):
    for p in paths:
        if p.exists():
            return p
    return None


@lru_cache(maxsize=8)
def _load_model_file(path: str, modified_ns: int):
    return joblib.load(path)


def _load_cached(path):
    return _load_model_file(str(path), path.stat().st_mtime_ns)


def choose_ml_intent(classes, probabilities, min_margin: float = 0.10):
    """Abstain when the runner-up is too close; routing applies a second confidence gate."""
    scores = np.asarray(probabilities, dtype=float)
    if not len(scores) or not np.all(np.isfinite(scores)):
        return "unknown", 0.0
    order = np.argsort(scores)
    top = int(order[-1])
    confidence = float(scores[top])
    if len(order) > 1 and confidence - float(scores[order[-2]]) < min_margin:
        return "unknown", confidence
    return canonical_intent(str(classes[top])), confidence


def _ml_predict(text: str):
    model_path = _find_model(MODEL_CANDIDATES)
    vec_path = _find_model(VECTORIZER_CANDIDATES)
    if not model_path:
        return None
    try:
        model = _load_cached(model_path)
        # The original Phase 2 trainer saves a single sklearn Pipeline.
        if hasattr(model, "predict_proba") and hasattr(model, "classes_") and hasattr(model, "steps"):
            probabilities = model.predict_proba([text])[0]
            return choose_ml_intent(model.classes_, probabilities)
        if not vec_path:
            return None
        vectorizer = _load_cached(vec_path)
        X = vectorizer.transform([text])
        probabilities = model.predict_proba(X)[0]
        return choose_ml_intent(model.classes_, probabilities)
    except Exception:
        return None


_CATEGORY = re.compile(
    r"\b(?:kurtis?|kurties|kurty|dress(?:es)?|sarees?|saris?|tops?|shirts?|"
    r"t-?shirts?|jeans|pants?|trousers?|leggings|palazzo|dupatta|abaya|gown|"
    r"skirt|shorts|hoodie|sweatshirt|set|co[- ]ord)\b|കുർത്തീസ്|കുർത്തി|ജീൻസ(?:ിന്റെ|്)|ഷർട്ട(?:ിന്റെ|്)|സാരി"
)
_CATEGORY_ALIASES = {
    "kurtis": "kurti", "kurties": "kurti", "kurty": "kurti",
    "dresses": "dress", "sarees": "saree", "saris": "sari", "tops": "top",
    "shirts": "shirt", "tshirts": "tshirt", "t-shirts": "tshirt",
    "pants": "pant", "trousers": "trouser",
    "കുർത്തി": "kurti", "കുർത്തീസ്": "kurti", "സാരി": "saree",
    "ജീൻസ്": "jeans", "ജീൻസിന്റെ": "jeans",
    "ഷർട്ട്": "shirt", "ഷർട്ടിന്റെ": "shirt",
}
_ENGLISH_COLORS = (
    "black", "white", "red", "blue", "green", "pink", "yellow", "brown", "beige",
    "maroon", "purple", "grey", "gray", "orange", "navy", "cream", "lavender", "peach",
)
_MALAYALAM_COLORS = {
    "കറുത്ത": "black", "കറുപ്പ്": "black", "ബ്ലാക്ക്": "black",
    "വെള്ള": "white", "വെളുത്ത": "white", "വൈറ്റ്": "white",
    "ഗ്രേ": "gray", "ചാരനിറം": "gray",
    "നീല": "blue", "നീലനിറം": "blue", "ബ്ലൂ": "blue",
}
_CATALOGUE_MODIFIER = "|".join((*_ENGLISH_COLORS, *_MALAYALAM_COLORS, "baggy", "ബാഗി"))
_CATALOGUE_ITEM = rf"(?:(?:{_CATALOGUE_MODIFIER})\s+){{0,3}}(?:{_CATEGORY.pattern})"
_CATALOGUE_AVAILABILITY = re.compile(
    rf"(?:do you (?:have|sell|carry|stock)\s+(?:any\s+)?{_CATALOGUE_ITEM}(?:\s+in stock)?)"
    rf"|(?:(?:(?:ningal|നിങ്ങളുടെ കടയിൽ|നിങ്ങളുടെ ഷോപ്പിൽ|ചേട്ടാ|ചേച്ചി)[, ]+)?"
    rf"{_CATALOGUE_ITEM}\s+(?:ഇപ്പോൾ\s+)?(?:സ്റ്റോക്കിൽ\s*)?"
    r"(?:vilk\w*|undo|undoo|ഉണ്ടോ|ലഭ്യമാണോ|കിട്ടുമോ|സ്റ്റോക്കിലുണ്ടോ|സ്റ്റോക്കിലാണോ))"
)
_MALAYALAM_BUDGET = re.compile(r"(?:₹\s*)?(\d+(?:,\d{3})*(?:\.\d+)?)(?:\s*രൂപ(?:യ്ക്ക്|യിൽ)?)?(?:[-–]ൽ)?\s+താഴെ")
_MALAYALAM_CATALOGUE = re.compile(r"(?:എന്തൊക്കെ|ഏതൊക്കെ)\s+(?:ഡ്രസ്സുകൾ|ഡ്രസ്സുകളുണ്ട്|വസ്ത്രങ്ങൾ|വസ്ത്രങ്ങളുണ്ട്|തുണികൾ|പ്രോഡക്റ്റുകൾ|ഉൽപ്പന്നങ്ങൾ)")


def is_broad_catalogue_query(text: str) -> bool:
    t = normalize(text)
    return bool(_MALAYALAM_CATALOGUE.search(t)) or any(phrase in t for phrase in (
        "what products", "what all products", "what do you sell", "what do you have",
        "ningal enthokke products", "enthokke products anu", "show all products", "catalogue", "catalog",
    ))


def is_catalogue_availability_query(text: str) -> bool:
    return bool(_CATALOGUE_AVAILABILITY.fullmatch(normalize(text).strip(" .!?")))


_AVAILABILITY = re.compile(
    r"\b(?:available|availble|avaliable|stock|undo|undoo|kittumo|vilkkunnundo|sell cheyyarundo)\b"
    r"|\b(?:indoo?|stokk)\b|ഉണ്ടോ|ലഭ്യമാണോ|കിട്ടുമോ|സ്റ്റോക്കിലാണോ"
)
_PRICE_QUERY = re.compile(r"\b(?:price|prce|how much|rate|vila|e(?:th|t)ra(?:ya|yanu|aanu)?|cost)\b|₹|\brs\.|വില|റേറ്റ്|എത്ര")
# Apostrophes inside contractions and possessives are not size separators.
_SIZE = re.compile(r"(?<!\w['’])\b(5xl|4xl|3xl|2xl|xxxl|xxl|xl|xs|s|m|l)\b")
_EXPLICIT_SIZE = re.compile(r"\b(?:size|waist)\s*[:=-]?\s*(\d{2})(?!\w|[.,]\d)")
_HUMAN_REQUEST = re.compile(
    r"\b(?:talk|speak|chat|connect|put me in touch)\b[^.!?]{0,32}"
    r"\b(?:human|agent|seller|person|someone|staff|team|shop owner)\b"
    r"|\b(?:connect me|chechiye connect|chettane connect)\b"
    r"|\b(?:owner|staff|seller|chechi|chettan)(?:in|y)?(?:odu?|ott|ode)\b"
    r"[^.!?]{0,32}\b(?:samsari\w*|sam[s]?aar\w*|minda\w*|talk|speak|chat)\b"
    r"|(?:ഒരാളോട്|സ്റ്റാഫിനോട്|കടയുടമയോട്|കടക്കാരനോട്|ചേച്ചിയോട്|ചേട്ടനോട്)"
    r"[^.!?]{0,24}(?:സംസാരിക്ക|മിണ്ടാൻ)"
)


def _extract_entities(text: str, product: dict | None = None) -> dict:
    lower = normalize(text)
    entities = {}
    color = next((value for value in _ENGLISH_COLORS if re.search(rf"\b{value}\b", lower)), None)
    if not color:
        color = next((
            value for form, value in _MALAYALAM_COLORS.items()
            if re.search(rf"(?<![\w\u0d00-\u0d7f]){form}(?![\w\u0d00-\u0d7f])", lower)
        ), None)
    if color:
        entities["COLOR"] = color
    category_match = _CATEGORY.search(lower)
    if category_match:
        category = category_match.group(0)
        entities["CATEGORY"] = _CATEGORY_ALIASES.get(category, category)
        if entities["CATEGORY"] == "jeans" and re.search(r"\bbaggy\b|(?<!\w)ബാഗി(?!\w)", lower):
            entities["FIT"] = "baggy"

    size_match = _EXPLICIT_SIZE.search(lower) or _SIZE.search(lower)
    if size_match:
        entities["SIZE"] = size_match.group(1).upper()

    price_patterns = [
        ("MAX_PRICE", r"(?:under|below|less than|upto|up to|max(?:imum)?|within)\s*(?:₹|\brs\.?|\binr\b)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)"),
        ("MIN_PRICE", r"(?:above|over|more than|at least)\s*(?:₹|\brs\.?|\binr\b)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)"),
        ("PRICE", r"(?:₹|\brs\.?|\binr\b)\s*(\d+(?:,\d{3})*(?:\.\d+)?)"),
    ]
    for key, pattern in price_patterns:
        match = re.search(pattern, lower)
        if match:
            entities[key] = float(match.group(1).replace(",", ""))
            if key == "MAX_PRICE":
                entities["PRICE"] = entities[key]
            break
    malayalam_budget = _MALAYALAM_BUDGET.search(lower)
    if malayalam_budget:
        entities["MAX_PRICE"] = entities["PRICE"] = float(malayalam_budget.group(1).replace(",", ""))
    if "PRICE" not in entities and "MAX_PRICE" not in entities:
        # Avoid interpreting arbitrary numbers as prices unless price language is present.
        match = re.search(r"(?:price|cost|rate|ethra)\D{0,12}(\d{2,}(?:,\d{3})*(?:\.\d+)?)", lower)
        if match:
            entities["PRICE"] = float(match.group(1).replace(",", ""))

    pattern_match = re.search(r"\b(ombre(?:[- ]printed)?|printed|floral|striped|plain|embroidered|checked|checkered|solid|embroidered|geometric|polka[- ]dot)\b", lower)
    if pattern_match:
        entities["PATTERN"] = pattern_match.group(1).replace("-", " ")

    quantity_match = re.search(r"\b(?:qty|quantity|take|need|want)\s*(?:of\s*)?(\d{1,2})\b", lower)
    if quantity_match:
        entities["QUANTITY"] = int(quantity_match.group(1))
    order_match = re.search(r"\b(?:order\s*(?:id|number|no\.?|#)\s*[:#-]?\s*)([a-z0-9-]{4,})\b|\border\s*#\s*([a-z0-9-]{4,})\b", lower)
    if order_match:
        entities["ORDER_ID"] = next((g for g in order_match.groups() if g), "")

    # Reuse the Phase 3 BIO entity model for PRODUCT/CATEGORY/BRAND extraction.
    # Rule-derived commerce values above remain authoritative.
    try:
        from app.ml.entity_extractor import extract_entities
        extracted = extract_entities(text, product)
        for entity in extracted.get("entities", []):
            key = str(entity.get("type", "")).upper()
            value = str(entity.get("value", "")).strip()
            if not value or key in entities or key not in {"PRODUCT", "CATEGORY", "BRAND", "OCCASION"}:
                continue
            if is_catalogue_availability_query(text) and key in {"PRODUCT", "BRAND"}:
                continue
            if entity.get("source") == "ml":
                # Learned spans alone cannot override a known product or invent
                # a catalogue filter from words such as "fabric" or "outfit".
                if float(entity.get("confidence", 0)) < 0.85:
                    continue
                if key == "CATEGORY":
                    if not _CATEGORY.fullmatch(normalize(value)):
                        continue
                    value = _CATEGORY_ALIASES.get(normalize(value), normalize(value))
                elif key in {"PRODUCT", "BRAND"}:
                    cue = r"\b(?:model|named|called|brand|label)\b|ബ്രാൻഡ്|മോഡൽ"
                    if not re.search(cue, lower):
                        continue
                else:
                    continue
            entities[key] = value
    except Exception:
        # Entity model is an enhancement; regex extraction remains available if absent.
        pass
    return entities


def is_product_photo_request(text: str) -> bool:
    text = normalize(text)
    # Product-image requests are common in Instagram DMs and Manglish. Check these
    # before generic availability words such as "undo" ("image undo" means
    # "is the image available?", not a stock check).
    image_request_phrases = [
        "image ayaku", "image ayakuo", "image ayakkuo", "image ayakk", "image ayach", "image undo",
        "photo ayaku", "photo ayakuo", "photo ayakkuo", "photo ayakk", "photo ayach", "photo undo",
        "pic ayaku", "pic ayakuo", "pic ayakk", "pic ayakkumo", "pic ayach", "picture ayaku", "picture ayakuo", "picture ayakk",
        "send image", "send photo", "send me the image", "send me photo",
        "can i see the image", "show product image", "product image", "ഫോട്ടോ അയക്കാമോ", "ഫോട്ടോ കാണിക്കാമോ", "പടം അയക്കാമോ",
        "jeans nte image", "jeans inte image", "image of the jeans",
        "dress nte image", "kurti nte image", "ithinte image", "ithinte photo",
    ]
    return any(phrase in text for phrase in image_request_phrases) or bool(
        re.search(
            r"\b(?:photo|pic|image)\s+(?:send|snd|ay(?:ch|ach|kk|ak)\w*)\b"
            r"|\b(?:send|show)(?:\s+me)?(?:\s+(?:a|the))?\s+(?:photo|picture|image|pic)\b"
            r"|(?:ചിത്രം|ഫോട്ടോ|പടം)\s+(?:ഒന്ന്\s+)?അയ(?:ക്ക|ച്ചു)", text
        )
    )


_ARRIVAL = re.compile(
    r"\b(?:reach|arriv(?:e|al)|deliver(?:ed|y)?|kitt(?:umo|uo)|e(?:th|t){1,2}um(?:o)?|ethikkumo)\b"
    r"|എത്തുമോ|എത്തിക്കുമോ|കിട്ടുമോ|ഡെലിവറി"
)
_DEADLINE = re.compile(
    r"\b(?:(?:by|before|on)\s+(?:next\s+)?(?:mon|tues|wednes|thurs|fri|satur|sun)day"
    r"|(?:by|before)\s+(?:today|tomorrow|this weekend|next week|\d{1,2}(?:st|nd|rd|th)?\b)"
    r"|(?:mon|tues|wednes|thurs|fri|satur|sun)day(?:[- ]?(?:nu|kk|kku))?\s+(?:munpe?|munpu|ullil))\b"
    r"|(?:ഇന്ന്|നാളെ|[\u0d00-\u0d7f]+ാഴ്ച)\s*(?:യ്ക്ക്|യ്ക്കുള്ളിൽ|യ്ക്കകം|ക്കകം|ക്കുള്ളിൽ|മുമ്പ്|മുൻപ്)?"
)


def is_delivery_deadline_query(text: str) -> bool:
    text = normalize(text)
    return bool(_ARRIVAL.search(text) and _DEADLINE.search(text))



# More specific commerce language must precede broad terms such as "undo",
# "stock", "price" and "delivery". Keep transactional requests conservative.
def _specific_intent(t: str) -> str:
    patterns = (
        ("delivery_issue", r"(?:shipment|parcel|courier|tracking|delivery)[^.!?]{0,70}(?:overdue|stuck|lost|nothing (?:came|arrived)|never (?:came|arrived))|എത്തിച്ചെന്ന്[^.!?]{0,40}കിട്ടിയില്ല"),
        ("cancel_order", r"\b(?:cancel|stop|void)\b[^.!?]{0,35}\b(?:order|booking|purchase)\b|(?:order|booking)[^.!?]{0,20}(?:niruth\w*|radd\w*)|(?:ഓർഡർ|ബുക്കിംഗ്)[^.!?]{0,45}റദ്ദാക്ക"),
        ("order_status", r"\b(?:progress|status|dispatch|shipped|warehouse)\b[^.!?]{0,30}\b(?:order|reference|booking)\b|\b(?:order|reference|booking)\b[^.!?]{0,45}\b(?:progress|dispatch(?:ed)?|shipped|warehouse)\b"),
        ("business_hours_query", r"\b(?:shop|store|outlet|branch)\b[^.!?]{0,50}\b(?:open|close|shut)\b|\b(?:open|close)\b[^.!?]{0,25}\b(?:shop|store|outlet|branch)\b|(?:കട|ഷോപ്പ്)[^.!?]{0,30}(?:തുറക്കും|അടയ്ക്കും)"),
        ("human_handoff", r"\b(?:staff|employee|human agent|real person)\b[^.!?]{0,35}\b(?:take over|assist|talk|chat|speak)\b|\b(?:talk|discuss|speak|chat)\b[^.!?]{0,55}\b(?:employee|staff member|real person)\b"),
        ("complaint", r"\b(?:defect|fault|stitching|seam|zipper|zip)\b[^.!?]{0,45}\b(?:broken|apart|poor|mosham|faulty|defect)\b|\b(?:defect|fault)\b[^.!?]{0,55}\b(?:received|delivered|sent|bought)\b"),
        ("exchange_policy_query", r"(?:conditions|rules|policy|terms)[^.!?]{0,60}\b(?:swap|exchange)\b|(?:swap|exchange)[^.!?]{0,50}\b(?:conditions|rules|policy|terms)\b|മാറ്റാനുള്ള\s+വ്യവസ്ഥ"),
        ("return_policy_query", r"(?:conditions|rules|policy|terms)[^.!?]{0,60}\b(?:return|send back)\b|(?:return|send back)[^.!?]{0,50}\b(?:conditions|rules|policy|terms)\b|തിരിച്ചു നൽകാനുള്ള\s+വ്യവസ്ഥ"),
        ("return_request", r"\b(?:start|request|initiate)\s+(?:a\s+)?return\b|\b(?:want|need|please)\b[^.!?]{0,25}\bsend back\b|(?:കിട്ടിയ|വാങ്ങിയ)[^.!?]{0,60}തിരിച്ചു നൽകണം"),
        ("exchange_request", r"\b(?:please|want to|need to)\s+(?:swap|exchange)\b|\b(?:vangiya|kittiya)\b[^.!?]{0,60}\bmaatti\s+thar\w*"),
        ("delivery_time_query", r"\b(?:estimated|expected)\s+(?:arrival|delivery)\b|\b(?:arrival|delivery|shipping)\s+(?:duration|lead time|estimate)\b|\b(?:when|how soon)\b[^.!?]{0,45}\b(?:arrive|reach|delivered)\b|\bethunna\s+(?:divasam|samayam)\b|എത്തുന്ന\s+(?:സമയം|ദിവസം)"),
        ("discount_inquiry", r"\b(?:promo(?:tional)?\s+code|coupon|price reduction|markdown)\b|\b(?:amount|rate|vila|price)\s+(?:kurachu|kurach|kurakkan)\b|\b(?:take|knock)\b[^.!?]{0,20}\boff\b[^.!?]{0,20}\bprice\b|വില\s+കുറയ്ക്ക"),
        ("media_product_identification", r"\b(?:reel|story|video|post)\b[^.!?]{0,45}\b(?:identify|which listing|which item|which product)\b|\b(?:identify|which listing|which item|which product)\b[^.!?]{0,55}\b(?:reel|story|video|post)\b"),
        ("product_link", r"\b(?:checkout page|purchase page|product page|buying link|buying page)\b|\bwhere\s+can\s+i\s+click\b[^.!?]{0,45}\b(?:shop|buy|order)\b|വാങ്ങുന്ന\s+പേജിന്റെ"),
        ("product_comparison", r"തമ്മിൽ\s+വ്യത്യാസ|\b(?:difference|compare)\b[^.!?]{0,40}\b(?:versions|models|designs)\b"),
        ("product_alternatives", r"\b(?:different|another|similar)\s+(?:style|pattern|version|take|model)\b|സാമ്യമുള്ള\s+(?:മറ്റേതെങ്കിലും|മറ്റൊരു)|\bpole\s+ulla\s+matto\w*"),
        ("product_details", r"\b(?:made from|made of|cloth|textile|fabric composition|material composition|wash care|care instructions)\b|\bthuni\b|തുണി[^.!?]{0,35}ആണോ"),
        ("product_size", r"\b(?:measurement|fitting|waist)\b[^.!?]{0,25}\b(?:stock|available|undo|\d{2})\b|\b(?:runs? in|comes? in)\s+(?:\d{2}|[xsml]+)\b|\b\d{2}\s+(?:measurement|fitting|waist)\b|\d{2}\s+അളവിൽ"),
        ("product_color", r"\b(?:shade|hue)\b[^.!?]{0,35}\b(?:choose|available|stock|undo|kitt\w*)\b|\b(?:choose|available|stock)\b[^.!?]{0,35}\b(?:shade|hue)\b|നിറത്തിൽ\s+തിരഞ്ഞെടുക്ക"),
        ("product_price", r"\b(?:quote|tell)\b[^.!?]{0,20}\b(?:amount|cost)\b|\b(?:enthu|entha|ethra)\s+amount\b|എത്ര\s+പണം"),
        ("product_availability", r"\b(?:any|some)\b[^.!?]{0,45}\bleft\s+(?:for sale|in stock)\b|(?:ഇനി|ഇപ്പോൾ)\s+വാങ്ങാൻ\s+ലഭിക്ക"),
    )
    for label, pattern in patterns:
        if re.search(pattern, t):
            return label
    return "unknown"

def _rule_intent(text: str) -> str:
    t = normalize(text)
    short_query = t.strip(" .!?")
    if re.fullmatch(r"(?:tell me about yourself|who are you|what can you do|tell me about (?:your|the) (?:shop|store))", short_query):
        return "store_intro"
    if _CATEGORY.fullmatch(short_query) or re.fullmatch(r"baggy\s+jeans", short_query):
        return "product_search"
    if _HUMAN_REQUEST.search(t) or re.fullmatch(r"(?:human|agent|seller|person|real person)[.!?\s]*", t):
        return "human_handoff"
    if is_product_photo_request(t):
        return "media_product_identification"
    specific = _specific_intent(t)
    if specific != "unknown":
        return specific
    # Intent-specific phrases should not be swallowed by generic words such as
    # "want", "undo", "price" or "size". Keep the rules bounded and require
    # the actual action or question cue rather than a product name alone.
    if re.fullmatch(r"(?:(?:a (?:very )?)?good (?:morning|afternoon|evening)(?: to you)?|(?:morning|evening) to you|greetings(?: to (?:you|everyone|the team))?|salaam(?: aleikum)?|(?:hi+|hai+|hello+|helo|hey+|heya|hlo)(?: (?:there|everyone|folks|team|dear|chechi+|chetta+))?|namaskaar?am|നമസ്കാരം|ഹായ്(?: എല്ലാവർക്കും)?|ഹലോ(?: എല്ലാവർക്കും)?|സുപ്രഭാതം|നല്ലൊരു പ്രഭാതം|സായാഹ്ന വന്ദനം)[.!?\s😊🙂]*", t):
        return "greeting"
    if re.search(r"\b(?:return|refund)\s+(?:window|period|eligibility|time limit)\b|\b(?:how long|until when)\b[^.!?]{0,45}\b(?:return|send back)\b|\bthirichu?\s+(?:kodukkan|tharaan)\w*[^.!?]{0,35}\b(?:rules|time|limit|niyam\w*)\b|തിരികെ\s+നൽകാനുള്ള\s+(?:കാലാവധി|നിബന്ധന)|തിരിച്ചു\s+നൽകാനുള്ള\s+വ്യവസ്ഥ", t):
        return "return_policy_query"
    if re.search(r"\b(?:story|reel|clip|video)(?:il)?\b[^.!?]{0,70}\b(?:what (?:is it|item)|which (?:listing|catalogue|product|item)|item name|peru entha|identify)\b|\bwhich\b[^.!?]{0,60}\b(?:listing|product|item)\b[^.!?]{0,70}\b(?:story|reel|clip|video)\b|(?:സ്റ്റോറിയിൽ|റീലിൽ|വീഡിയോയിൽ)[^.!?]{0,70}(?:ഏത് ഉൽപ്പന്ന|പേര് എന്ത്|ഏത് മോഡൽ)", t):
        return "media_product_identification"
    if re.search(r"\b(?:considering buying|interested in (?:that|this|buying)|keen on (?:buying|taking)|thinking of buying|vangan interest|vaangan thalparyam)\b|വാങ്ങാൻ\s+താൽപ്പര്യമുണ്ട്|എടുക്കാൻ\s+താൽപര്യമുണ്ട്", t) and not re.search(r"\b(?:not interested|no interest|don't want)\b", t):
        return "purchase_interest"
    if re.search(r"\b(?:collection|range|product line)\b|ശേഖര|കളക്ഷൻ", t) and re.search(r"\b(?:know more|discuss|more information|more details|vivaram|kurich|sambandhich\w*)\b|സംബന്ധിച്ച വിവര|നെക്കുറിച്ച് അറിയ", t) and not re.search(r"\b(?:price|size|color|colour|delivery|stock|discount)\b", t):
        return "product_inquiry"
    if re.search(r"\b(?:browse|find something suitable|help me find|help me choose|show (?:me )?(?:some|your) options|options kanich\w*|collection onnu nokk\w*)\b|കണ്ടെത്താമോ|തിരഞ്ഞെടുക്കാൻ സഹായ|മോഡലുകൾ ഒന്ന് നോക്കണം", t):
        return "product_search"
    if re.search(r"\b(?:sold out|restock(?:ed)?|still got|still available|left in stock|kayyil baaki|kayyil indo\w*)\b|സ്റ്റോക്ക് കഴിഞ്ഞോ|ബാക്കിയുണ്ടോ", t):
        return "product_availability"
    # Follow-up pagination is treated as a catalogue continuation request.
    if any(x in t for x in ["show more", "more products", "more designs", "see more", "next page", "vere items", "kurach koodi", "more options"]):
        return "product_search"
    # Human request and high-priority safety/support intents first.
    if any(x in t for x in ["wrong item", "wrong product", "damaged", "defective", "not what i ordered", "bad quality", "complaint", "refund not received"]):
        return "complaint"
    if any(x in t for x in ["delivery late", "order is late", "my order is late", "order late", "not received", "not delivered", "parcel missing", "courier issue", "delivery problem", "delivery delay", "hasn't arrived", "has not arrived", "package is late"]):
        return "delivery_issue"
    if any(x in t for x in ["cancel order", "cancel my order", "order cancel", "cancel cheyy"]):
        return "cancel_order"
    if any(x in t for x in ["where is my order", "order status", "track my order", "tracking", "order evide", "parcel evide"]):
        return "order_status"
    # Manglish spellings of "do you sell ...?" vary widely (e.g.
    # "vilkkunnundo", "vilkkalindo"). When a clothing category and a sell-verb
    # stem occur together, classify it as a product availability question
    # before the ML model can mistake an unfamiliar spelling for a greeting.
    clothing_category = _CATEGORY.search(t)
    manglish_sell_verb = re.search(r"\bvilk\w*\b|\bsell\s+cheyy\w*\b", t)
    if is_catalogue_availability_query(t):
        return "product_availability"
    if clothing_category and (manglish_sell_verb or re.search(r"\bdo you (?:provide|carry|stock)\b", t)):
        return "product_availability"

    if re.fullmatch(r"(?:hi|hello|hey|hai|hii|halo|hlo|good morning|good evening|good afternoon|namaskaram|salam|നമസ്കാരം|ഹായ്|ഹലോ)[!.\s😊🙂]*", t):
        return "greeting"
    if any(x in t for x in ["thank you", "thanks", "thankyou", "nanni", "thx", "നന്ദി"]):
        return "thanks"
    if re.search(r"\b(bye|goodbye|see you|pinne kanam)\b", t):
        return "goodbye"
    if any(x in t for x in ["return policy", "return cheyyan pattumo", "can i return", "return this", "return rules", "തിരിച്ചു കൊടുക്കാമോ", "തിരിച്ച് കൊടുക്കാമോ", "തിരികെ കൊടുക്കാമോ", "റിട്ടേൺ പോളിസി"]):
        return "return_policy_query"
    if any(x in t for x in ["exchange policy", "exchange rules", "can i exchange", "exchange this", "മാറ്റി കിട്ടുമോ", "മാറ്റിത്തരുമോ", "എക്സ്ചേഞ്ച് പോളിസി"]):
        return "exchange_policy_query"
    if any(x in t for x in ["return", "thirich", "return cheyy"]):
        return "return_request"
    if any(x in t for x in ["exchange", "replace", "change cheyy"]):
        return "exchange_request"
    if any(x in t for x in ["discount", "less price", "bulk price", "wholesale rate", "bargain", "ഓഫർ", "ഡിസ്കൗണ്ട്"]):
        return "discount_inquiry"
    if any(x in t for x in ["payment", "pay online", "cash on delivery", "upi", "payment method", "how can i pay", "ഓൺ ഡെലിവറി", "പണമടയ്ക്ക", "പേയ്മെന്റ്", "യുപിഐ"]) or re.search(r"\bcod\b", t):
        return "payment_query"
    if any(x in t for x in ["compare", "difference between", "which is better", "compare these"]):
        return "product_comparison"
    if any(x in t for x in ["what material", "which fabric", "what fabric", "fabric type", "cotton or", "is this cotton", "details of this", "product details", "lining undo", "lining undoo", "has lining", "have lining", "is it lined", "with lining", "ഫാബ്രിക്", "മെറ്റീരിയൽ", "ലൈനിംഗ്", "തുണി ഏതാണ്", "കോട്ടൺ ആണോ", "കോട്ടണാണോ"]):
        return "product_details"
    if any(x in t for x in ["working hours", "business hours", "opening hours", "opening time", "closing time", "what time do you open", "what time do you close", "when do you open", "when do you close", "when are you open", "when are you closed", "are you open today", "shop timing", "store timing", "shop time", "shop timings", "store hours", "open time", "close time", "കട എപ്പോഴാണ് തുറക്കുന്നത്", "കട എപ്പോഴാ തുറക്കുന്നത്", "കട എപ്പോഴാണ് അടയ്ക്കുന്നത്", "shop eppo thurakkum"]) or re.search(r"(?:കട|ഷോപ്പ്)\s+(?:ഇന്ന്\s+)?(?:എപ്പോഴ(?:ാണ്|ാ)?\s+)?(?:തുറക്ക|അടയ്ക്ക)", t):
        return "business_hours_query"
    if any(x in t for x in ["location", "where are you", "evideya", "evide aanu", "shop evide", "കട എവിടെയാണ്", "കട എവിടെയാ", "ഷോപ്പ് എവിടെയാണ്", "കടയുടെ സ്ഥലം", "address"]):
        return "location_query"
    if is_delivery_deadline_query(t):
        return "delivery_time_query"
    if any(x in t for x in ["how many days", "delivery time", "when will it arrive", "when will i receive", "how long for delivery", "ethra days", "എത്ര ദിവസം", "ethra divasam", "etra divasam", "how many working days", "how long does shipping take"]):
        return "delivery_time_query"
    if re.search(r"എത്തിക്കുമോ|(?:ലേക്ക്|ട്ടേക്ക്|ത്തേക്ക്)\s+അയച്ചു\s*തരുമോ|\bvare\s+(?:e(?:th|t){1,2}i\w*|ayakk\w*)\b", t):
        return "delivery_query"
    if any(x in t for x in ["delivery", "deliver", "shipping", "courier", "delivery undo", "delivery ethra", "ഡെലിവറി", "ഷിപ്പിംഗ്", "ship to"]):
        return "delivery_query"
    if re.search(r"\boffers\b|\b(?:an|any|current|special) offer\b|^offer[.? !]*$", t):
        return "discount_inquiry"
    if any(x in t for x in ["other design", "other designs", "vere design", "vere model", "vere item", "matte design", "വേറേ ഡിസൈൻ", "similar products", "another option", "vere colour design", "വേറെ ഡിസൈൻ", "മറ്റൊരു ഡിസൈൻ", "വേറെ മോഡൽ"]):
        return "product_alternatives"
    if any(x in t for x in ["link", "url", "send link", "link ayakk", "link onnu", "ലിങ്ക് അയക്കാമോ", "ലിങ്ക് തരാമോ"]):
        return "product_link"
    if is_broad_catalogue_query(t) or any(x in t for x in ("do you sell", "which products do you sell", "entha products", "products undo")):
        return "product_search"
    if re.fullmatch(r"(?:i(?:['’]ll| will) take it|edutholam|ഇത് എടുക്കാം)", short_query):
        return "order_request"
    if any(x in t for x in ["interested in buying", "i am interested", "i want this", "i will take it", "yes i want", "venam", "vangan thalparyam", "vaangan thalparyam", "buy cheyyan", "edutholam"]):
        return "purchase_interest"
    if any(x in t for x in ["place an order", "place order", "i want to order", "i want to buy", "want to buy", "buy this", "order this", "how do i order", "how can i order", "how to order", "order cheyyanam", "ഓർഡർ ചെയ്യണം", "വാങ്ങണം", "vaangan", "edukkan", "book cheyy"]):
        return "order_request"
    if clothing_category and (
        re.match(r"^(?:i (?:need|want|am looking for)|looking for)\s+", short_query)
        or re.search(r"\sവേണം$", short_query)
        or _MALAYALAM_BUDGET.search(short_query)
    ):
        return "product_search"
    if re.search(r"\b(?:which|what|ethokke|enthokke|ethra) colou?rs?\b|\bcolou?r vere undo\b|\bavailable colou?rs\b", t):
        return "product_color"
    if re.search(r"\b(?:what|which|ethokke|enthokke)\s+sizes?\b|ഏതൊക്കെ സൈസ[്ിു]|സൈസ് ഏതൊക്കെ|അളവുകൾ എന്തൊക്കെ|\bsizes?\s+options\b", t):
        return "product_size"
    if re.search(r"ഏതൊക്കെ (?:നിറം|നിറത്തില|കളർ)|(?:നിറം|കളർ) ഏതൊക്കെ|(?:വേറെ|വേറേ) (?:നിറം|നിറങ്ങൾ|കളർ)", t):
        return "product_color"
    if clothing_category and re.match(r"^(?:hi[,!]?\s+)?do you have\s+", t):
        return "product_availability"
    if _AVAILABILITY.search(t):
        return "product_availability"
    if re.search(r"\b(?:show me|looking for|suggest|recommend|find me)\b", t) and re.search(
        r"\b(?:under|below|within|up to)\s*(?:₹|\brs\.?|\binr\b)?\s*\d", t
    ):
        return "product_search"
    if clothing_category and re.search(r"\b(?:under|below|within|less than)\s*(?:₹|\brs\.?|\binr\b)?\s*\d", t):
        return "product_search"
    if _PRICE_QUERY.search(t):
        return "product_price"
    if any(x in t for x in ["colour", "color", "which colour", "which color", "available colours", "available colors"]):
        return "product_color"
    if any(x in t for x in ["size", "xl undo", "xxl undo", "large undo", "small undo", "medium undo", "size available"]):
        return "product_size"
    if any(x in t for x in ["show me", "looking for", "need something", "suggest", "recommend", "find me", "under ", "below "]):
        return "product_search"
    # Product-image-only marker is handled explicitly by response service.
    if "photo" in t or "picture" in t or "image" in t:
        return "media_product_identification"
    if re.search(r"\b(is this|this one|this product|ee item|ee dress|ee kurti)\b", t):
        return "product_inquiry"
    return "unknown"


def detect(text: str, product: dict | None = None) -> IntentResult:
    normalized = normalize(text)
    entities = _extract_entities(normalized, product)

    rule = _rule_intent(normalized)
    # Explicit rule patterns take precedence for deterministic business flows.
    if rule != "unknown":
        secondary = []
        if re.match(r"^(hi|hello|hey|hai|hii|halo|hlo)\b", normalized) and rule != "greeting":
            secondary.append("greeting")
        if rule == "product_availability" and _PRICE_QUERY.search(normalized):
            secondary.append("product_price")
        # Only explicit clauses are considered. No secondary transactional action is inferred.
        for clause in re.split(r"[,;?]+|\b(?:and|also|pinne|koodathe)\b|കൂടാതെ", normalized):
            clause = clause.strip()
            if not clause:
                continue
            candidate = _rule_intent(clause)
            if candidate != rule and candidate in {"product_price", "product_size", "product_color", "delivery_query", "delivery_time_query", "payment_query", "product_link"} and candidate not in secondary:
                secondary.append(candidate)
        return IntentResult(
            intent=rule,
            confidence=0.99,
            source="rules",
            entities=entities,
            max_price=entities.get("MAX_PRICE", entities.get("PRICE")),
            secondary_intents=secondary,
        )

    prediction = _ml_predict(normalized)
    if prediction:
        label, confidence = prediction
        return IntentResult(
            intent=canonical_intent(label),
            confidence=confidence,
            source="ml",
            entities=entities,
            max_price=entities.get("PRICE"),
        )

    if product:
        product_text = " ".join([product.get("name", ""), product.get("category", ""), product.get("subcategory", ""), product.get("product_type", ""), product.get("department", ""), product.get("brand", "")]).lower()
        if any(token in normalized for token in product_text.split() if len(token) > 2):
            return IntentResult("product_search", 0.60, "context", entities, entities.get("PRICE"))

    return IntentResult("unknown", 0.0, "unknown", entities, entities.get("PRICE"))
