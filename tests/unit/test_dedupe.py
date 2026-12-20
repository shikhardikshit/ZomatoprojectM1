import itertools

import pytest

from recommender.ingestion import dedupe as module
from recommender.ingestion.dedupe import DuplicateIdError, dedupe


def row(**changes):
    base = {
        "name": "Spice Court",
        "address": "1, Sample Road",
        "rating": 4.1,
        "votes": 10,
        "cost_for_two": 500,
        "rest_types": ["Casual Dining"],
        "listing_types": ["Delivery"],
        "tags": [],
        "url": "u",
    }
    return base | changes


def test_e2_19_keeps_highest_votes_and_never_adds():
    [merged] = dedupe([row(votes=9041, rating=4.5), row(votes=9085, rating=4.6, cost_for_two=600)])
    assert (merged["votes"], merged["rating"], merged["cost_for_two"]) == (9085, 4.6, 600)


def test_blank_filled_from_next_best_copy():
    [merged] = dedupe(
        [row(votes=475, rating=None, cost_for_two=None), row(votes=456, rating=4.5), row(votes=1)]
    )
    assert (merged["votes"], merged["rating"], merged["cost_for_two"]) == (475, 4.5, 500)


def test_combines_listings_and_tags():
    [merged] = dedupe(
        [
            row(listing_types=["Delivery"], tags=["family_friendly"]),
            row(listing_types=["Buffet"], tags=["buffet"]),
        ]
    )
    assert merged["listing_types"] == ["Buffet", "Delivery"]
    assert merged["tags"] == ["buffet", "family_friendly"]


def test_spacing_and_case_do_not_change_the_id():
    [one] = dedupe([row(), row(name="SPICE  court ", address="1,  sample road")])
    [other] = dedupe([row(name="spice court")])
    assert one["restaurant_id"] == other["restaurant_id"]
    assert len(one["restaurant_id"]) == 14


def test_e2_21_ties_give_the_same_result_in_any_order():
    copies = [row(rating=4.0), row(rating=4.2), row(rating=None), row(url="a", cost_for_two=None)]
    results = [dedupe(list(order)) for order in itertools.permutations(copies)]
    assert all(result == results[0] for result in results)


def test_outlets_and_e2_23_shared_addresses_stay_separate():
    rows = [row(), row(address="2, Other Road"), row(name="Juice Stall")]
    assert len(dedupe(rows)) == 3


def test_e2_20_id_collision_names_both(monkeypatch):
    monkeypatch.setattr(module, "make_id", lambda key: "r_same")
    with pytest.raises(DuplicateIdError, match="spice court.*juice stall"):
        dedupe([row(), row(name="Juice Stall")])
