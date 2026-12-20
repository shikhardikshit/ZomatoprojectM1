"""Merge repeated listings of the same outlet into one row."""

import hashlib
import unicodedata
from collections import defaultdict
from typing import Any

from recommender.ingestion.tags import is_delivery_only, resolve_tags

Row = dict[str, Any]
Key = tuple[str, str]


class DuplicateIdError(ValueError):
    """Two different restaurants were given the same ID."""


def normalise(text: str) -> str:
    """Ignore case, spacing and Unicode form."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def row_key(row: Row) -> Key:
    return normalise(row["name"]), normalise(row["address"])


def make_id(key: Key) -> str:
    return "r_" + hashlib.sha256("\n".join(key).encode("utf-8")).hexdigest()[:12]


def _preference(row: Row) -> tuple:
    """Sort key putting the best copy first. The later parts only break ties, so that
    every run keeps the same copy."""
    return (
        -row["votes"],
        row["rating"] is None,
        row["cost_for_two"] is None,
        -(row["rating"] or 0),
        row["url"],
        repr(sorted(row.items())),
    )


def _merge(copies: list[Row]) -> Row:
    ranked = sorted(copies, key=_preference)
    merged = dict(ranked[0])
    # The copy with the most votes sometimes has a blank that the others do not.
    for field in ("rating", "cost_for_two"):
        merged[field] = next((r[field] for r in ranked if r[field] is not None), None)
    merged["listing_types"] = sorted({x for row in copies for x in row["listing_types"]})
    merged["tags"] = resolve_tags({x for row in copies for x in row["tags"]})
    merged["delivery_only"] = is_delivery_only(merged["rest_types"])
    return merged


def dedupe(rows: list[Row]) -> list[Row]:
    """Return one row per name and address, with a `restaurant_id`, sorted by ID.

    Text must already be repaired, or copies garbled in different ways would not match.
    """
    groups: dict[Key, list[Row]] = defaultdict(list)
    for row in rows:
        groups[row_key(row)].append(row)

    seen: dict[str, Key] = {}
    merged = []
    for key, copies in groups.items():
        restaurant_id = make_id(key)
        if restaurant_id in seen:
            raise DuplicateIdError(
                f"{restaurant_id} belongs to both {seen[restaurant_id]} and {key}"
            )
        seen[restaurant_id] = key
        merged.append({"restaurant_id": restaurant_id, **_merge(copies)})
    return sorted(merged, key=lambda row: row["restaurant_id"])
