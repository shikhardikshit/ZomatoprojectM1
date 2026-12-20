import pytest

from recommender.dietary import dietary_need


@pytest.mark.parametrize(
    "notes",
    [
        "I have a severe peanut allergy",
        "ALLERGIC to prawns",
        "lactose intolerant",
        "my son is coeliac",
        "needs gluten-free food",
        "I can’t eat nuts",
        "मुझे मूंगफली से एलर्जी है",
    ],
)
def test_allergies(notes):
    assert dietary_need(notes) == "allergy"


@pytest.mark.parametrize("notes", ["only Jain food", "halal please", "pure veg", "no onion"])
def test_diets(notes):
    assert dietary_need(notes) == "diet"


@pytest.mark.parametrize("notes", ["", "birthday with my parents", "great Las Vegas vibe"])
def test_other_notes(notes):
    assert dietary_need(notes) is None
