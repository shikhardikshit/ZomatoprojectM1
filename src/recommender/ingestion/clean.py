"""Parsing functions: one small function per raw field."""

import math
import re
from typing import Any

_RATING = re.compile(r"(\d+(?:\.\d+)?)\s*/\s*5")
_COST = re.compile(r"\d+")
_BLOCK = re.compile(r"\s+\d+(?:st|nd|rd|th)\s+Block$", re.IGNORECASE)
_CONTROL = re.compile(r"[\x80-\x9f]")


def _text(value: Any) -> str:
    """Return a stripped string, with None and NaN as an empty string."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value).strip()


def fix_text(value: Any) -> str:
    """Repair broken characters and collapse spaces. Correct text is left unchanged.

    The raw text was saved as UTF-8 and misread as Latin-1 up to five times over, so the
    repair repeats until it no longer applies.
    """
    text = _text(value)
    while not text.isascii():
        try:
            repaired = text.encode("latin-1").decode("utf-8")
        except UnicodeError:
            break
        text = repaired
    # What remains in this range is Windows-1252 punctuation, such as a curly apostrophe.
    text = _CONTROL.sub(lambda m: m.group().encode("latin-1").decode("cp1252", "ignore"), text)
    return " ".join(text.split())


def parse_rating(value: Any) -> float | None:
    """`4.1/5` and `4.1 /5` become 4.1. `NEW`, `-`, null and out-of-range become None."""
    match = _RATING.fullmatch(_text(value))
    if not match:
        return None
    rating = float(match.group(1))
    return rating if rating <= 5 else None


def parse_cost(value: Any) -> int | None:
    """`1,200` becomes 1200. Null, zero, negative and text become None."""
    text = _text(value).replace(",", "")
    if not _COST.fullmatch(text):
        return None
    return int(text) or None


def parse_votes(value: Any) -> int:
    """Votes as a whole number, or 0 when missing."""
    return parse_cost(value) or 0


def parse_list(value: Any) -> list[str]:
    """Split on commas, dropping empty and repeated items but keeping the order."""
    items = (fix_text(item) for item in _text(value).split(","))
    return list(dict.fromkeys(item for item in items if item))


def parse_bool(value: Any) -> bool:
    return _text(value).lower() == "yes"


def strip_query(value: Any) -> str:
    """Remove the query string and fragment from a URL."""
    return re.split(r"[?#]", _text(value), maxsplit=1)[0]


def to_area_group(area: str) -> str:
    """`Koramangala 5th Block` becomes `Koramangala`, and `ITPL Main Road, Whitefield`
    becomes `Whitefield`. Other areas are unchanged."""
    return _BLOCK.sub("", area.rsplit(",", 1)[-1].strip())
