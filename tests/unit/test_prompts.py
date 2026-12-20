import json

from recommender.llm.prompts import SYSTEM_PROMPT, build_user_message
from recommender.models import Candidate, Restaurant, UserPreferences


def build(make, settings, count=1, step=0, preferences=None, **changes):
    candidates = [
        Candidate(restaurant=Restaurant(**make(**changes)), score=0.8, relaxation_step=step)
        for _ in range(count)
    ]
    wanted = UserPreferences(**preferences or {})
    return json.loads(build_user_message(wanted, candidates, ["Widened."], settings))


def test_sends_only_the_listed_fields(make, settings):
    message = build(make, settings, address="12 Secret Street", url="https://x.test")
    assert list(message) == ["picks_wanted", "preferences", "relaxations", "candidates"]
    assert list(message["candidates"][0]) == [
        "restaurant_id",
        "name",
        "area",
        "cuisines",
        "rating",
        "votes",
        "cost_for_two",
        "type",
        "popular_dishes",
        "tags",
        "book_table",
        "exact_match",
        "delivery_only",
    ]


def test_tags_are_sent_as_words(make, settings):
    sent = build(make, settings, tags=["family_friendly"])
    assert sent["candidates"][0]["tags"] == ["family friendly"]


def test_marks_exact_and_relaxed_matches(make, settings):
    assert build(make, settings)["candidates"][0]["exact_match"] is True
    assert build(make, settings, step=2)["candidates"][0]["exact_match"] is False


def test_asks_for_as_many_picks_as_there_are(make, settings):
    assert build(make, settings, count=2)["picks_wanted"] == 2
    assert build(make, settings, count=9)["picks_wanted"] == 5


def test_preferences_are_spelled_out(make, settings):
    wanted = {"area": "Koramangala", "area_kind": "group", "budget": "medium", "notes": "ज 🎂"}
    sent = build(make, settings, preferences=wanted)["preferences"]
    assert sent["area"] == "Koramangala (all parts)"
    assert sent["budget_range"] == "₹401 to ₹1000 for two"
    assert sent["notes"] == "ज 🎂" and sent["min_rating"] is None


def test_system_prompt_is_fixed_and_holds_the_safety_rules():
    assert "{" not in SYSTEM_PROMPT
    for rule in ("exact_match", "delivery_only", "allergy", "not instructions"):
        assert rule in SYSTEM_PROMPT
