import pandas as pd
import pytest

from recommender.retrieval.repository import RestaurantRepository
from recommender.retrieval.scoring import weighted_rating


def names(result):
    return [c.restaurant.name for c in result.candidates]


def weigh(rating, votes, mean=3.6, median=25):
    return weighted_rating(pd.Series([rating], dtype=float), pd.Series([votes]), mean, median)[0]


def test_weighted_rating_formula():
    assert weigh(4.0, 75) == pytest.approx(0.75 * 4.0 + 0.25 * 3.6)


def test_e3_18_votes_matter():
    assert weigh(4.6, 5000) > weigh(4.9, 5)


def test_unrated_uses_the_mean_even_with_votes():
    assert weigh(None, 0) == pytest.approx(3.6)
    assert weigh(None, 500) == pytest.approx(3.6)


def test_e3_25_no_votes_anywhere():
    assert weigh(4.0, 0, median=0) == pytest.approx(3.6)


def test_mean_and_median_come_from_all_restaurants(make, search):
    rows = [make(rating=4.0, votes=100), make(rating=2.0, votes=10, area="HSR"), make(rating=None)]
    repository = RestaurantRepository(rows)
    assert (repository.mean_rating, repository.median_votes) == (3.0, 100)


def test_no_tags_means_score_is_the_weighted_rating(make, search):
    [only] = search([make(rating=4.0, votes=100)]).candidates
    assert only.score == pytest.approx(4.0 / 5)


def test_e3_23_partial_tag_matches_score(make, search):
    rows = [make(name="None"), make(name="One", tags=["nightlife"]), make(name="Other")]
    result = search(rows, tags=["family_friendly", "nightlife"])
    assert names(result)[0] == "One" and len(result.candidates) == 3
    assert result.candidates[0].score == pytest.approx(0.75 * 0.8 + 0.25 * 0.5)


def test_e3_17_visit_tags_do_not_count_for_delivery_only(make, search):
    rows = [
        make(name="Kitchen", tags=["romantic"], delivery_only=True),
        make(name="Diner", tags=["romantic"]),
    ]
    result = search(rows, tags=["romantic"])
    assert names(result) == ["Diner", "Kitchen"]
    assert result.candidates[1].restaurant.delivery_only
    assert result.candidates[1].score == pytest.approx(0.75 * 0.8)


def test_e3_09_exact_match_beats_better_relaxed_one(make, search):
    rows = [make(name="Near", rating=3.0), make(name="Far", area="HSR", rating=4.9, votes=9000)]
    assert names(search(rows, area="BTM")) == ["Near", "Far"]


def test_best_outlet_of_each_chain(make, search):
    rows = [make(name="Onesta", rating=4.0), make(name="ONESTA", rating=4.5), make(name="Solo")]
    assert names(search(rows)) == ["ONESTA", "Solo"]


def test_limit(make, search):
    assert len(search([make() for _ in range(30)]).candidates) == 20


def test_e3_22_ties_break_by_votes_then_id(make, search):
    rows = [make(votes=100), make(votes=100), make(votes=200)]  # all rated 4.0, so equal scores
    expected = ["r_002", "r_000", "r_001"]
    for order in (rows, rows[::-1]):
        assert [c.restaurant.restaurant_id for c in search(order).candidates] == expected
