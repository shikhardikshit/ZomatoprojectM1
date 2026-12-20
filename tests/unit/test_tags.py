import pytest

from recommender.ingestion.tags import (
    derive_tags,
    is_delivery_only,
    parse_reviews,
    resolve_tags,
    review_tags,
)

FAMILY = ["Came with family", "Kids loved it"]


def test_e2_31_no_reviews():
    assert parse_reviews("[]") == []
    assert derive_tags(["Casual Dining"], ["Delivery"], []) == []


@pytest.mark.parametrize("raw", ["", "[('Rated 4.0', 'broken", "__import__('os')", "5", "[1, 2]"])
def test_e2_32_unreadable_reviews(raw):
    assert parse_reviews(raw) is None


def test_e2_33_repeated_review_counts_once():
    reviews = parse_reviews("[('Rated 4.0', 'With family'), ('Rated 4.0', 'With family')]")
    assert reviews == ["With family"]
    assert review_tags(reviews) == set()


def test_missing_review_rating_is_accepted():
    assert parse_reviews("[(None, 'Fine')]") == ["Fine"]


def test_counts_reviews_not_keyword_hits():
    assert review_tags(["family family kids"]) == set()
    assert review_tags(FAMILY) == {"family_friendly"}


def test_e2_27_whole_words_only():
    assert (
        review_tags(["Please update", "Updated gardening candidate", "kidney beans"] * 2) == set()
    )


@pytest.mark.parametrize(
    "text",
    [
        "a couple of friends",
        "been a couple times",
        "menu is not up to date",
        "past its expiry date",
        "the date rolls",
        "The Garden City Pizza",
        "ordered a family pack",
    ],
)
def test_e2_28_misleading_phrases(text):
    assert review_tags([text + " one", text + " two"]) == set()


def test_keyword_touching_broken_characters():
    assert review_tags(["family\xc3\x83", "\xc3\x83family"]) == {"family_friendly"}


@pytest.mark.parametrize(
    ("types", "listings"),
    [
        (["Microbrewery"], ["Dine-out"]),
        (["Casual Dining"], ["Pubs and bars"]),
        (["Casual Dining", "Bar"], ["Dine-out"]),
    ],
)
def test_e2_25_e2_26_nightlife_is_not_family_friendly(types, listings):
    tags = derive_tags(types, listings, FAMILY)
    assert "nightlife" in tags
    assert "family_friendly" not in tags


def test_type_and_listing_tags():
    assert derive_tags(["Quick Bites"], ["Buffet"], []) == ["buffet", "quick_service"]


def test_resolve_tags_after_merge():
    assert resolve_tags({"family_friendly", "nightlife", "buffet"}) == ["buffet", "nightlife"]


@pytest.mark.parametrize(
    ("types", "expected"),
    [
        (["Takeaway", "Delivery"], True),
        (["Delivery"], True),
        (["Casual Dining"], False),
        (["Quick Bites", "Delivery"], False),
        ([], False),
    ],
)
def test_delivery_only(types, expected):
    assert is_delivery_only(types) is expected
