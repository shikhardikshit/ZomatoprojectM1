"""Spot allergy and diet needs in the notes. The data cannot confirm any of them.

Kept in code because the LLM, told not to, still offered "no peanuts listed" as a reason to pick a
place, and called a dessert shop "a safer vegetarian choice" for someone who eats Jain food. Word lists miss things, so the form also carries a permanent warning.
"""

import re
from typing import Literal

ALLERGY = re.compile(
    r"allerg|intoleran|an[ao]+phyla|epi-?pen|co?eliac"
    r"|\b(?:nuts?|peanuts?|gluten|dairy|lactose|milk|eggs?|soya?|wheat|shellfish|fish|sesame)"
    r"[\s-]*free\b"
    r"|\b(?:can(?:no|')?t|can not|must not|mustn't|unable to) (?:eat|have|digest|tolerate)\b"
    r"|एलर्जी|अलर्जी|ಅಲರ್ಜಿ",
    re.IGNORECASE,
)
DIET = re.compile(
    r"\b(?:jain|halal|kosher|vegan|veg|veggie|vegetarians?|vegetarianism|satvik|sattvic"
    r"|keto|diabet\w*)\b"
    r"|\bno (?:onions?|garlic|beef|pork|meat|eggs?)\b|जैन|हलाल|शाकाहारी|ಜೈನ|ಹಲಾಲ್|ಸಸ್ಯಾಹಾರಿ",
    re.IGNORECASE,
)


def dietary_need(notes: str) -> Literal["allergy", "diet"] | None:
    notes = notes.replace("’", "'")
    if ALLERGY.search(notes):
        return "allergy"
    return "diet" if DIET.search(notes) else None
