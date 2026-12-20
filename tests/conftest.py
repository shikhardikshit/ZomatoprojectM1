import itertools

import pytest

from recommender.config import Settings
from recommender.models import UserPreferences
from recommender.retrieval.repository import RestaurantRepository
from recommender.retrieval.search import find_candidates


@pytest.fixture
def settings():
    return Settings(_env_file=None)


@pytest.fixture
def make():
    """Build a restaurant row. Each gets its own ID and, unless given, its own name."""
    numbers = itertools.count()

    def build(**changes):
        number = next(numbers)
        area = changes.get("area", "BTM")
        return {
            "restaurant_id": f"r_{number:03}",
            "name": f"Place {number}",
            "city": "Bangalore",
            "area": area,
            "area_group": "Koramangala" if area.startswith("Koramangala") else area,
            "address": "",
            "cuisines": ["Italian"],
            "rest_types": ["Casual Dining"],
            "listing_types": [],
            "rating": 4.0,
            "votes": 100,
            "cost_for_two": 800,
            "popular_dishes": [],
            "online_order": False,
            "book_table": False,
            "tags": [],
            "delivery_only": False,
            "url": "",
        } | changes

    return build


@pytest.fixture
def search(settings):
    def run(rows, **preferences):
        return find_candidates(RestaurantRepository(rows), UserPreferences(**preferences), settings)

    return run
