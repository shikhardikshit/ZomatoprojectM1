import pytest
from pydantic import ValidationError

from recommender.models import UserPreferences


def test_defaults():
    p = UserPreferences()
    assert p.area is None and p.area_kind == "area"
    assert p.min_rating == 0 and p.cuisines == [] and p.tags == []


@pytest.mark.parametrize("rating", [0, 2.5, 5])
def test_rating_in_range(rating):
    assert UserPreferences(min_rating=rating).min_rating == rating


@pytest.mark.parametrize("rating", [-0.1, 5.1])
def test_rating_out_of_range(rating):
    with pytest.raises(ValidationError):
        UserPreferences(min_rating=rating)


def test_notes_limit():
    assert len(UserPreferences(notes="x" * 300).notes) == 300
    with pytest.raises(ValidationError):
        UserPreferences(notes="x" * 301)


def test_invalid_budget_and_area_kind():
    with pytest.raises(ValidationError):
        UserPreferences(budget="cheap")
    with pytest.raises(ValidationError):
        UserPreferences(area_kind="city")


def test_list_defaults_not_shared():
    a, b = UserPreferences(), UserPreferences()
    a.cuisines.append("Italian")
    assert b.cuisines == []
