import pytest

from recommender.models import UserPreferences
from recommender.retrieval.repository import RestaurantRepository
from recommender.service import RecommendationService


@pytest.fixture
def recommend(settings):
    def run(rows, **preferences):
        service = RecommendationService(RestaurantRepository(rows), settings)
        return service.recommend(UserPreferences(**preferences))

    return run


def test_returns_the_top_five_in_order(make, recommend):
    result = recommend([make(rating=r, votes=1000) for r in (3.0, 3.5, 4.0, 4.2, 4.5, 4.8)])
    assert [r.rank for r in result.recommendations] == [1, 2, 3, 4, 5]
    assert [r.restaurant.rating for r in result.recommendations] == [4.8, 4.5, 4.2, 4.0, 3.5]
    assert result.source == "fallback" and result.relaxations == []
    assert all(r.explanation for r in result.recommendations)


def test_e4_17_fewer_than_five(make, recommend):
    assert len(recommend([make(), make()]).recommendations) == 2


def test_no_match_says_what_to_loosen(make, recommend):
    result = recommend([make()], cuisines=["Russian"])
    assert result.recommendations == [] and result.suggestions == ["cuisine"]


def test_relaxations_describe_only_the_places_shown(make, recommend):
    """The shortlist also holds a low budget place, but it ranks below the five shown."""
    rows = [make(cost_for_two=800, rating=4.5)]
    rows += [make(cost_for_two=2000, rating=4.5, votes=900) for _ in range(5)]
    rows += [make(cost_for_two=200, rating=2.0, votes=900)]
    result = recommend(rows, budget="medium")
    assert result.relaxations == ["Few exact matches, so high budget places are included."]


def test_e4_05_blank_notes_count_as_none():
    assert UserPreferences(notes=" \n ").notes == ""
    assert UserPreferences(notes=" जन्मदिन 🎂 ").notes == "जन्मदिन 🎂"
