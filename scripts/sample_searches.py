"""Print the shortlist for 10 sample searches, to review by eye.

Run with: python scripts/sample_searches.py
"""

import sys
import time

from recommender.config import get_settings
from recommender.models import UserPreferences
from recommender.retrieval.repository import RestaurantRepository
from recommender.retrieval.search import find_candidates

SEARCHES = {
    "No preferences": {},
    "Family Italian, Indiranagar": {
        "area": "Indiranagar",
        "budget": "medium",
        "cuisines": ["Italian"],
        "min_rating": 4.0,
        "tags": ["family_friendly"],
    },
    "Cheap South Indian, Jayanagar": {
        "area": "Jayanagar",
        "budget": "low",
        "cuisines": ["South Indian"],
        "min_rating": 4.0,
    },
    "Romantic and expensive": {"budget": "high", "min_rating": 4.0, "tags": ["romantic"]},
    "Koramangala, all blocks, nightlife": {
        "area": "Koramangala",
        "area_kind": "group",
        "tags": ["nightlife"],
    },
    "Koramangala, plain area only": {"area": "Koramangala"},
    "Tiny area: Peenya": {"area": "Peenya", "cuisines": ["North Indian"], "min_rating": 3.5},
    "Rare cuisine: Japanese, Jayanagar": {
        "area": "Jayanagar",
        "budget": "medium",
        "cuisines": ["Japanese"],
        "min_rating": 4.0,
    },
    "Maximum rating": {"min_rating": 5.0, "cuisines": ["Desserts", "Cafe"]},
    "Nothing matches": {"budget": "low", "cuisines": ["Russian"], "min_rating": 4.5},
}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    repository, settings = RestaurantRepository.load(), get_settings()
    for title, fields in SEARCHES.items():
        started = time.perf_counter()
        result = find_candidates(repository, UserPreferences(**fields), settings)
        elapsed = (time.perf_counter() - started) * 1000
        print(f"\n=== {title}  {fields}  [{elapsed:.0f} ms]")
        for message in result.relaxations:
            print(f"  ! {message}")
        if not result.candidates:
            print(f"  No match. Try loosening: {', '.join(result.suggestions)}")
        for rank, candidate in enumerate(result.candidates, start=1):
            r = candidate.restaurant
            print(
                f"  {rank:2} step {candidate.relaxation_step} {candidate.score:.3f}  "
                f"{r.name[:34]:34} {r.area[:22]:22} {r.rating or '-':>4} ({r.votes}) "
                f"₹{r.cost_for_two or '-'}  {', '.join(r.cuisines)[:40]}  {r.tags}"
                f"{'  DELIVERY ONLY' if r.delivery_only else ''}"
            )


if __name__ == "__main__":
    main()
