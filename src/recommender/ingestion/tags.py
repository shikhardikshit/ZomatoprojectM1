"""Derive tags from restaurant types, listings and reviews.

Tags are approximate ("not good for families" still counts as a mention), so they only
ever raise a score and are never used as hard filters.
"""

import ast
import re

MIN_MENTIONS = 2

QUICK_TYPES = {"Quick Bites", "Takeaway", "Food Court", "Kiosk"}
NIGHTLIFE_TYPES = {"Bar", "Pub", "Lounge", "Club", "Microbrewery"}
NIGHTLIFE_LISTINGS = {"Drinks & nightlife", "Pubs and bars"}
DELIVERY_TYPES = {"Delivery", "Takeaway"}

# Whole words only, so "update" is not a date. ASCII mode stops broken characters that
# touch a word from counting as part of it.
_FLAGS = re.IGNORECASE | re.ASCII
REVIEW_PATTERNS = {
    "family_friendly": re.compile(r"\b(?:family|families|kids?|children)\b", _FLAGS),
    "romantic": re.compile(r"\b(?:date|couples?|romantic)\b", _FLAGS),
    "outdoor_seating": re.compile(r"\b(?:roof\s?top|outdoors?|garden)\b", _FLAGS),
}
# Phrases seen in the data that say nothing about the tag, such as "a couple of friends",
# "date rolls", "garden fresh" and "family pack".
_MISLEADING = re.compile(
    r"\bcouple\s+(?:of|more|times|minutes|hours|days|weeks|months|dishes)\b"
    r"|\bdate\s+(?:rolls?|cakes?|pudding|shakes?|shakerato|shekerato|syrup|almond)\b"
    r"|\bgarden\s+(?:city|fresh|pizzas?|salad|omelette|chicken|veg|bus|signal|police)\b"
    r"|\bfamily\s+(?:packs?|meals?|size)\b"
    r"|\b(?:up|out)[\s-]+(?:to|of)[\s-]+date\b"
    r"|\b(?:to|till|until|expiry|expiration|manufacturing|best\s+before)\s+date\b",
    _FLAGS,
)


def parse_reviews(raw: str) -> list[str] | None:
    """Return the distinct review texts, or None if the value cannot be parsed.

    The value is a Python list of `(rating, text)` tuples stored as text.
    """
    try:
        reviews = ast.literal_eval(raw)
        return list(dict.fromkeys(text for _, text in reviews))
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return None


def review_tags(reviews: list[str]) -> set[str]:
    """Tags mentioned in at least MIN_MENTIONS reviews, counting each review once."""
    texts = [_MISLEADING.sub(" ", text) for text in reviews]
    return {
        tag
        for tag, pattern in REVIEW_PATTERNS.items()
        if sum(1 for text in texts if pattern.search(text)) >= MIN_MENTIONS
    }


def derive_tags(rest_types: list[str], listing_types: list[str], reviews: list[str]) -> list[str]:
    types, listings = set(rest_types), set(listing_types)
    tags = review_tags(reviews)
    if types & QUICK_TYPES:
        tags.add("quick_service")
    if types & NIGHTLIFE_TYPES or listings & NIGHTLIFE_LISTINGS:
        tags.add("nightlife")
    if "Buffet" in listings:
        tags.add("buffet")
    return resolve_tags(tags)


def resolve_tags(tags: set[str]) -> list[str]:
    """Sort tags, dropping `family_friendly` from nightlife venues.

    Also applied after merging duplicates, because one copy may be listed under pubs and
    another may not.
    """
    return sorted(tags - {"family_friendly"} if "nightlife" in tags else tags)


def is_delivery_only(rest_types: list[str]) -> bool:
    """True when every type is Delivery or Takeaway. An unknown type is not delivery only."""
    return bool(rest_types) and set(rest_types) <= DELIVERY_TYPES
