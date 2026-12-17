"""Numeric and URL output checks, not semantic fact verification."""
import re
import json


def validates_generated_reply(reply: str, facts: list[dict]) -> bool:
    if not isinstance(reply, str) or not reply.strip() or not facts:
        return False
    pattern = r"https?://[^\s<>\"']+|\d+(?:[.,]\d+)*"
    tokens = re.findall(pattern, reply)
    allowed = {item.rstrip(".,") for item in re.findall(pattern, json.dumps(facts, ensure_ascii=False))}
    return all(token.rstrip(".,") in allowed for token in tokens)
