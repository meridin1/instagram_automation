"""Select a customer-facing language without requiring an LLM."""
import re

_MALAYALAM = re.compile(r"[\u0d05-\u0d39\u0d54-\u0d56\u0d7a-\u0d7f]")
_MANGLISH = re.compile(
    r"\b(?:chechi(?:yodu?|yod)?|chetta[n]?|ninga(?:l|de)|ith(?:u|inte)?|ee|"
    r"e(?:th|t)ra(?:ya|yanu|aanu)?|entha(?:nu)?|ethokke|enthokke|"
    r"undo|undoo|undu|indo|indoo|pattu(?:mo|o)|kitt(?:umo|uo)|vila|"
    r"venam|evide(?:ya)?|vere|matte|ay(?:ch|ach|kk|ak)\w*|samsari\w*)\b",
    re.IGNORECASE,
)


def customer_language(text: str, preferred: str = "English") -> str:
    if _MALAYALAM.search(text):
        return "Malayalam"
    if _MANGLISH.search(text):
        return "Manglish"
    return preferred if preferred in {"Malayalam", "Manglish"} else "English"


def handoff_notice(language: str, english_notice: str) -> tuple[str, str]:
    if language == "Malayalam":
        return "നിങ്ങളുടെ സന്ദേശം കടയിലെ ടീമിന് കൈമാറി. അവർ ഈ ചാറ്റിൽ തന്നെ മറുപടി നൽകും.", "human"
    if language == "Manglish":
        return "Ningalude message shop teaminu kaimari. Avar ee chatil thanne reply cheyyum.", "human"
    return english_notice, "human"
