"""Shared review and judge evidence boundary. Return only literal source excerpts."""

import re
from typing import Any, TypeGuard

from .ingest import MASK, SECRET

_FORBIDDEN = re.compile(
    r"(?i)\[(?:redacted|truncated)\]|<think|"
    r"hidden[._ -]?(?:test|check|score|answer|result)|answer[._ -]?key|ground[._ -]?truth|"
    r"(?:expected|correct|reference|gold|test|check)[._ -]?(?:answer|result|output|score|outcome|label)|"
    r'"(?:expected|reference|actual[._ -]?answer|gold|correct|answer|passed)"\s*:|'
    r"outcome|verdict|label|prediction|reviewer|attribution[._ -]?state|"
    r"(?:benchmark|candidate|task|check)[._ -]?id"
)


def safe(text: Any) -> TypeGuard[str]:
    return (
        isinstance(text, str)
        and bool(text.strip())
        and not (
            _FORBIDDEN.search(text)
            or MASK.search(text)
            or SECRET.search(text)
            or "\0" in text
        )
    )


def excerpt(span: dict, field: str) -> str | None:
    text = span.get(field)
    if field in span.get("truncated", []) or not safe(text):
        return None
    # The collector serializes sorted arguments. Withhold the final strategy
    # member, keeping original offsets for citations into query and options.
    if field == "input" and span.get("tool") == "select" and '"strategy"' in text:
        match = re.search(r', "strategy": "(?:first|exact)"}$', text)
        if not match or '"strategy"' in text[: match.start()]:
            return None
        return text[: match.start()]
    return text


def restricted_span(span: dict) -> bool:
    """Hide an entire check, even when only its operation identifies the source."""
    for key in ("stage", "tool", "name"):
        name = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", str(span.get(key, ""))).strip()
        if re.match(
            r"(?i)^(?:checks?|hidden|benchmark|evaluator|judge|guest)(?:[. _:/-]|$)",
            name,
        ) or _FORBIDDEN.search(name):
            return True
    return False
