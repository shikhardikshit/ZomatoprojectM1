import pytest

from recommender.models import UserPreferences
from recommender.retrieval.filters import Criteria, matches
from recommender.retrieval.repository import RestaurantRepository


def ids(result):
    return {c.restaurant.restaurant_id for c in result.candidates}


def steps(result):
    return [c.relaxation_step for c in result.candidates]


@pytest.fixture
def exact(settings):
    """IDs matching the preferences with no relaxation."""

    def run(rows, **preferences):
        frame = RestaurantRepository(rows).frame
        criteria = Criteria.from_preferences(UserPreferences(**preferences))
        return set(frame[matches(frame, criteria, settings)]["restaurant_id"])

    return run


def test_e3_01_no_preferences_matches_all(make, search):
    result = search([make(), make(rating=None, cost_for_two=None, cuisines=[])])
    assert len(result.candidates) == 2
    assert result.relaxations == []


def test_e3_05_plain_area_and_group(make, exact):
    rows = [make(area="Koramangala"), make(area="Koramangala 5th Block"), make(area="BTM")]
    assert exact(rows, area="Koramangala") == {"r_000"}
    assert exact(rows, area="Koramangala", area_kind="group") == {"r_000", "r_001"}


@pytest.mark.parametrize(
    ("budget", "expected"),
    [("low", {"r_000"}), ("medium", {"r_001", "r_002"}), ("high", {"r_003"})],
)
def test_e3_07_budget_limits(make, exact, budget, expected):
    rows = [make(cost_for_two=cost) for cost in (400, 401, 1000, 1001, None)]
    assert exact(rows, budget=budget) == expected


def test_e3_24_any_selected_cuisine(make, exact):
    rows = [make(cuisines=["Thai", "Cafe"]), make(cuisines=["Chinese"]), make(cuisines=[])]
    assert exact(rows, cuisines=["Cafe", "Chinese"]) == {"r_000", "r_001"}


def test_minimum_rating_excludes_unrated(make, exact):
    assert exact([make(rating=4.0), make(rating=3.9), make(rating=None)], min_rating=4) == {"r_000"}


def test_all_filters_together(make, exact):
    rows = [
        make(),
        make(area="HSR"),
        make(cost_for_two=300),
        make(cuisines=["Thai"]),
        make(rating=3.0),
    ]
    wanted = {"area": "BTM", "budget": "medium", "cuisines": ["Italian"], "min_rating": 4}
    assert exact(rows, **wanted) == {"r_000"}


def test_relaxation_order_and_cuisine_is_kept(make, search):
    rows = [
        make(area="Koramangala 1st Block"),
        make(area="Koramangala 1st Block", rating=3.5),
        make(area="Koramangala 1st Block", cost_for_two=300),
        make(area="Koramangala 2nd Block"),
        make(area="BTM"),
        make(area="Koramangala 1st Block", cuisines=["Chinese"]),
        make(area="Koramangala 1st Block", rating=3.4),
    ]
    result = search(
        rows,
        area="Koramangala 1st Block",
        budget="medium",
        cuisines=["Italian"],
        min_rating=4,
    )
    assert [(c.restaurant.restaurant_id, c.relaxation_step) for c in result.candidates] == [
        (f"r_{number:03}", number) for number in range(5)
    ]
    assert result.relaxations == [
        "Few exact matches, so places rated 3.5 and above are included.",
        "Few exact matches, so low budget places are included.",
        "Few exact matches, so places elsewhere in Bangalore are included.",
    ]


def test_relaxation_stops_as_soon_as_there_are_enough(make, search):
    rows = [make() for _ in range(4)] + [make(rating=3.5), make(cost_for_two=300), make(area="HSR")]
    result = search(rows, area="BTM", budget="medium", min_rating=4)
    assert steps(result) == [0, 0, 0, 0, 1]


def test_no_relaxation_with_five_matches(make, search):
    result = search([make() for _ in range(5)] + [make(rating=3.9)], min_rating=4)
    assert steps(result) == [0] * 5 and result.relaxations == []


def test_e3_10_one_chain_counts_once(make, search):
    rows = [make(name="Onesta") for _ in range(5)] + [make(rating=3.5)]
    assert steps(search(rows, min_rating=4)) == [0, 1]


def test_group_message_and_e3_11_skipped_steps(make, search):
    rows = [make(area="Koramangala 1st Block")] + [
        make(area="Koramangala 2nd Block") for _ in range(4)
    ]
    result = search(rows, area="Koramangala 1st Block")
    assert result.relaxations == ["Few exact matches, so other parts of Koramangala are included."]
    result = search([make(area="Peenya"), make()], area="Peenya")
    assert steps(result) == [0, 4]


@pytest.mark.parametrize(
    ("budget", "added"),
    [("low", {"medium"}), ("medium", {"low", "high"}), ("high", {"medium"})],
)
def test_e3_14_neighbouring_budgets(make, search, budget, added):
    costs = {"low": 300, "medium": 800, "high": 2000}
    result = search([make(cost_for_two=cost) for cost in costs.values()], budget=budget)
    found = {c.restaurant.cost_for_two for c in result.candidates}
    assert found == {costs[band] for band in added | {budget}}


def test_both_budgets_message(make, search):
    result = search([make(cost_for_two=300), make(cost_for_two=2000)], budget="medium")
    assert result.relaxations == ["No exact matches, so low and high budget places are included."]


def test_e3_12_lowering_to_zero_still_excludes_unrated(make, search):
    assert ids(search([make(rating=1.0), make(rating=None)], min_rating=0.5)) == {"r_000"}


def test_e3_13_useless_steps_are_not_mentioned(make, search):
    result = search([make(), make(area="HSR")], area="BTM", budget="medium", min_rating=4)
    assert result.relaxations == [
        "Few exact matches, so places elsewhere in Bangalore are included."
    ]


def test_earlier_step_is_mentioned_when_a_later_one_makes_it_matter(make, search):
    """Nothing in BTM is rated 3.5, but the lower minimum lets in a place in HSR."""
    result = search([make(), make(area="HSR", rating=3.5)], area="BTM", min_rating=4)
    assert len(result.relaxations) == 2
    assert "3.5" in result.relaxations[0]


def test_e3_08_highest_minimum(make, search):
    result = search([make(rating=4.9), make(rating=4.4)], min_rating=5)
    assert ids(result) == {"r_000"}
    assert "4.5" in result.relaxations[0]


def test_e3_15_one_result_is_shown(make, search):
    result = search([make(cuisines=["Russian"]), make()], cuisines=["Russian"])
    assert ids(result) == {"r_000"} and result.relaxations == []


def test_e3_02_no_match_names_the_cause(make, search):
    result = search([make(), make()], cuisines=["Thai"], budget="medium", min_rating=4)
    assert result.candidates == [] and result.relaxations == []
    assert result.suggestions == ["cuisine"]


def test_no_match_with_several_causes(make, search):
    result = search([make(rating=2.0)], cuisines=["Thai"], min_rating=4)
    assert result.suggestions == ["cuisine", "minimum rating"]
