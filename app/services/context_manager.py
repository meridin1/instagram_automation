"""Resolve explicit numbered choices from the most recently presented catalogue list."""
import re

def product_choice(text: str, presented_ids: list[str]) -> tuple[bool, str | None]:
    match = re.fullmatch(
        r"\s*(?:(?:option|number|design|item|no\.?)[ #]*)?(\d{1,2})(?:st|nd|rd|th)?(?:\s+(?:one|design|item|option|mathi|venam))?[.!?\s]*",
        text, re.I,
    )
    if not match or not presented_ids:
        return False, None
    index = int(match[1]) - 1
    return True, str(presented_ids[index]) if 0 <= index < len(presented_ids) else None
