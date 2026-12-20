from recommender.explain import template_explanation
from recommender.models import Restaurant, UserPreferences


def explain(make, preferences=None, **changes):
    return template_explanation(Restaurant(**make(**changes)), UserPreferences(**preferences or {}))


def test_states_the_facts(make):
    text = explain(make, rating=4.4, votes=1830, cost_for_two=900)
    assert text == "Rated 4.4 from 1,830 votes, serves Italian, about ₹900 for two."


def test_e4_12_missing_values_are_worded(make):
    text = explain(make, rating=None, votes=0, cost_for_two=None, cuisines=[])
    assert text == "Not rated, cost not listed."


def test_requested_cuisines_come_before_others(make):
    cuisines = ["Cafe", "Pizza", "Desserts", "Italian"]
    assert "serves Italian," in explain(make, {"cuisines": ["Italian"]}, cuisines=cuisines)
    assert "serves Cafe, Pizza and Desserts," in explain(make, cuisines=cuisines)


def test_only_requested_tags_are_mentioned(make):
    text = explain(make, {"tags": ["family_friendly"]}, tags=["family_friendly", "romantic"])
    assert text.endswith("for two. Reviews mention families or kids.")
    assert "Reviews" not in explain(make, tags=["romantic"])


def test_e3_17_delivery_only_place_gets_no_dine_in_reason(make):
    wanted = {"tags": ["romantic", "quick_service"]}
    text = explain(make, wanted, tags=["romantic", "quick_service"], delivery_only=True)
    assert "couples" not in text and "quick service" in text
