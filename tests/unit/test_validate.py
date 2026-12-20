import pytest

from recommender.llm.client import LLMUnavailable
from recommender.llm.validate import check_answer
from recommender.models import Candidate, LLMRanking, Restaurant, UserPreferences


@pytest.fixture
def check(make, settings):
    """Check an answer against candidates r_000, r_001 and so on."""

    def run(picks, summary="Both are good.", rows=({}, {}), **preferences):
        candidates = [
            Candidate(
                restaurant=Restaurant(**make(**{"restaurant_id": f"r_{n:03}"} | changes)), score=0.8
            )
            for n, changes in enumerate(rows)
        ]
        ranking = LLMRanking(
            picks=[{"restaurant_id": i, "explanation": text} for i, text in picks], summary=summary
        )
        return check_answer(ranking, candidates, UserPreferences(**preferences), settings)

    return run


def ids(answer):
    return [candidate.restaurant.restaurant_id for candidate, _ in answer.picks]


def kept(check, text, row=None, **preferences):
    facts = {"rating": 4.4, "votes": 1830, "cost_for_two": 900}
    answer = check([("r_000", text)], rows=[facts | (row or {})], **preferences)
    return answer.picks[0][1] == text


def test_keeps_the_llm_order_and_text(check):
    answer = check([("r_001", "Great pasta."), ("r_000", "Cosy.")])
    assert ids(answer) == ["r_001", "r_000"]
    assert [text for _, text in answer.picks] == ["Great pasta.", "Cosy."]
    assert answer.summary == "Both are good."


def test_e5_11_unknown_and_repeated_ids_are_replaced(check):
    picks = [("r_005", "One."), ("r_999", "Made up."), ("r_005", "Again."), ("Place 1", "Name.")]
    answer = check(picks, rows=[{}] * 7)
    assert ids(answer) == ["r_005", "r_000", "r_001", "r_002", "r_003"]
    assert answer.picks[0][1] == "One." and answer.picks[1][1].startswith("Rated 4.0")
    assert answer.summary is None


def test_e5_12_no_valid_picks_is_a_failure(check):
    for picks in ([], [("r_999", "Made up.")]):
        with pytest.raises(LLMUnavailable, match="no_valid_picks"):
            check(picks)


def test_e5_13_only_the_first_five_are_kept(check):
    answer = check([(f"r_00{n}", "Good.") for n in range(7)], rows=[{}] * 7)
    assert ids(answer) == [f"r_00{n}" for n in range(5)] and answer.summary is None


@pytest.mark.parametrize(
    "text",
    [
        "Rated 4.4 from 1,830 votes at ₹900 for two.",
        "A 4.4/5 rating from 1830 votes, about ₹900 for 2.",
        "Scores 4.4 out of 5.",
        "Good for a family birthday.",
    ],
)
def test_true_numbers_are_kept(check, text):
    assert kept(check, text)


@pytest.mark.parametrize(
    "text",
    [
        "Rated 4.8 from 1,830 votes.",
        "Rated 4.4 from 2,000 votes.",
        "About ₹700 for two.",
        "Open 24/7 with parking.",
        "Rated 5 by everyone.",
        "Has 1.8k votes.",
    ],
)
def test_e5_14_wrong_numbers_use_the_template(check, text):
    assert not kept(check, text)


def test_only_the_wrong_card_is_replaced(check):
    answer = check([("r_000", "Rated 4.9."), ("r_001", "Rated 4.0.")])
    assert [text for _, text in answer.picks] == [
        "Rated 4.0 from 100 votes, serves Italian, about ₹800 for two.",
        "Rated 4.0.",
    ]


def test_numbers_from_the_request_are_kept(check):
    assert kept(check, "Above your ₹500 limit for 6 people.", notes="under ₹500, party of 6")
    assert kept(check, "Meets your rating of 4.0 and above.", min_rating=4.0)
    assert kept(check, "Within your ₹401 to ₹1,000 budget.", budget="medium")


def test_a_number_from_the_request_does_not_excuse_a_wrong_fact(check):
    assert not kept(check, "It costs ₹500 for two.", notes="under ₹500")
    assert not kept(check, "Rated 4.5 by diners.", notes="at least 4.5")


def test_numbers_in_names_and_areas_are_kept(check):
    row = {"name": "24@43", "area": "Koramangala 5th Block"}
    assert kept(check, "24@43 is in Koramangala 5th Block.", row)


def test_unrated_place_cannot_be_given_a_rating(check):
    assert not kept(check, "Rated 4.2.", {"rating": None, "votes": 0})


def test_e5_15_text_about_another_candidate_is_replaced(check):
    rows = [{"name": "Toit"}, {"name": "Truffles"}]
    answer = check([("r_000", "Truffles is fun."), ("r_001", "Truffles beats Toit.")], rows=rows)
    assert [text.startswith("Rated") for _, text in answer.picks] == [True, False]


@pytest.mark.parametrize("text", ["", "   ", "x" * 601, "See https://a.test", "r_000 is best"])
def test_e5_16_e5_18_unpresentable_text_is_replaced(check, text):
    assert not kept(check, text)


@pytest.mark.parametrize(
    "summary", ["Rated 4.9 on average.", "r_000 wins.", "Place 5 is close.", "www.a.test", ""]
)
def test_bad_summary_is_hidden(check, summary):
    answer = check([(f"r_00{n}", "Good.") for n in range(5)], summary, rows=[{}] * 6)
    assert answer.summary is None and len(answer.picks) == 5


@pytest.mark.parametrize("notes", ["severe peanut allergy", "Jain food only"])
def test_e5_21_no_llm_text_is_shown_for_dietary_needs(check, notes):
    picks = [("r_001", "No peanuts are listed here.")]
    answer = check(picks, "All avoid peanuts.", notes=notes)
    assert ids(answer) == ["r_001", "r_000"] and answer.summary is None
    assert all("peanut" not in text for _, text in answer.picks)
