"""Select a customer-facing language without requiring an LLM."""
import re

_MALAYALAM = re.compile(r"[\u0d05-\u0d39\u0d54-\u0d56\u0d7a-\u0d7f]")
_MANGLISH = re.compile(
    r"\b(?:chechi(?:yodu?|yod)?|chetta[n]?|ninga(?:l|de)|ith(?:u|inte)?|ee|"
    r"e(?:th|t)ra(?:ya|yanu|aanu)?|entha(?:nu)?|ethokke|enthokke|"
    r"undo|undoo|undu|indo|indoo|pattu(?:mo|o)|kitt(?:umo|uo)|vila|"
    r"venam|evide(?:ya)?|vere|matte|ay(?:ch|ach|kk|ak)\w*|samsari\w*|"
    r"vilk\w*|aanu|aannu|allenkil|illa|ithaa|njangalude|ningalude|"
    r"nanni|namaskaram|sahaayam|santhosham|nokkaa\w*|nokkatte|"
    r"chodikk\w*|kandilla|kaarayam|divasam|kaana\w*|cheyy\w*|"
    r"peru|vilayum|vivarangal|urappaa\w*|vendathu|undengil|sheriyaaya|enthaanu|ethaanu)\b",
    re.IGNORECASE,
)


_ENGLISH = re.compile(
    r"\b(?:can|could|would|do|does|what|which|where|when|how|please|"
    r"i|we|you|your|my|have|need|want|show|send|thanks|thank)\b",
    re.IGNORECASE,
)
_NEUTRAL = re.compile(
    r"(?:yes(?: please)?|no|ok(?:ay)?|sure|hi|hello|hey|yep|yeah|"
    r"(?:size\s+)?(?:xs|s|m|l|xl|xxl|\d{1,3})|price|size|photo|link|"
    r"\W*)[.!?\s😊🙂]*",
    re.IGNORECASE,
)
_LANGUAGES = {"English", "Malayalam", "Manglish"}
_LANGUAGE_INSTRUCTIONS = {
    "English": "Write the reply in natural English.",
    "Malayalam": "Write all reply prose in natural Malayalam in Malayalam script. Do not use Latin transliteration.",
    "Manglish": "Write the reply in conversational Malayalam transliterated into Latin letters. "
    "Use Malayalam grammar, for example 'Ee item stock-il undu'. Use Latin script throughout.",
}


def customer_language(text: str, preferred: str = "English", previous: str | None = None) -> str:
    if _MALAYALAM.search(text):
        return "Malayalam"
    if _MANGLISH.search(text):
        return "Manglish"
    if previous in _LANGUAGES and (_NEUTRAL.fullmatch(text.strip()) or text.startswith("[instagram_attachment:")):
        return previous
    if _ENGLISH.search(text):
        return "English"
    return preferred if preferred in _LANGUAGES else "English"


def reply_language_instruction(language: str) -> str:
    return _LANGUAGE_INSTRUCTIONS.get(language, _LANGUAGE_INSTRUCTIONS["English"])


def matches_reply_language(text: str | None, language: str) -> bool:
    if not text:
        return False
    # Catalogue names may use either script. Check the prose without list entries.
    prose = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(("•", "-", "https://")))
    if language == "Malayalam":
        return bool(_MALAYALAM.search(prose))
    if language == "Manglish":
        return not _MALAYALAM.search(prose) and bool(_MANGLISH.search(prose))
    return not _MALAYALAM.search(prose) and not _MANGLISH.search(prose)


def handoff_notice(language: str, english_notice: str) -> tuple[str, str]:
    if language == "Malayalam":
        return "നിങ്ങളുടെ സന്ദേശം കടയിലെ ടീമിന് കൈമാറി. അവർ ഈ ചാറ്റിൽ തന്നെ മറുപടി നൽകും.", "human"
    if language == "Manglish":
        return "Ningalude message shop teaminu kaimari. Avar ee chatil thanne reply cheyyum.", "human"
    return english_notice, "human"
