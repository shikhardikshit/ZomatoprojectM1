import pytest

from recommender.ingestion import clean

NAN = float("nan")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("4.1/5", 4.1),
        ("4.1 /5", 4.1),
        (" 5/5 ", 5.0),
        ("NEW", None),
        ("-", None),
        ("", None),
        (None, None),
        (NAN, None),
        ("6.1/5", None),
        ("-1/5", None),
        ("4.1", None),
    ],
)
def test_e2_11_e2_12_parse_rating(raw, expected):
    assert clean.parse_rating(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1,200", 1200),
        ("300", 300),
        ("40", 40),
        ("", None),
        (None, None),
        (NAN, None),
        ("0", None),
        ("-50", None),
        ("free", None),
    ],
)
def test_e2_14_e2_15_parse_cost(raw, expected):
    assert clean.parse_cost(raw) == expected


def test_parse_votes():
    assert clean.parse_votes("775") == 775
    assert clean.parse_votes("") == 0


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Pizza, Cafe,Italian ", ["Pizza", "Cafe", "Italian"]),
        (" Italian, , Italian,Pizza ,", ["Italian", "Pizza"]),
        ("", []),
        (None, []),
        (NAN, []),
    ],
)
def test_e2_16_e2_18_parse_list(raw, expected):
    assert clean.parse_list(raw) == expected


def garble(text: str, times: int) -> str:
    for _ in range(times):
        text = text.encode("utf-8").decode("latin-1")
    return text


@pytest.mark.parametrize("times", range(6))
@pytest.mark.parametrize("text", ["Café Down The Alley", "Yauatcha Pâtisserie", "100°C"])
def test_e2_08_e2_09_repairs_garbled_text(text, times):
    assert clean.fix_text(garble(text, times)) == text


def test_fix_text_maps_windows_punctuation():
    assert clean.fix_text(garble("McDonald\x92s", 3)) == "McDonald’s"


def test_e2_10_keeps_lost_characters():
    assert clean.fix_text("Bella?s Kitchen") == "Bella?s Kitchen"


def test_fix_text_spaces_and_null():
    assert clean.fix_text("  Spice \n Court ") == "Spice Court"
    assert clean.fix_text(None) == ""


def test_strip_query():
    url = "https://www.zomato.com/bangalore/jalsa"
    assert clean.strip_query(url + "?context=abc?def#top") == url
    assert clean.strip_query(url) == url
    assert clean.strip_query(None) == ""


@pytest.mark.parametrize(
    ("area", "group"),
    [
        ("Koramangala 5th Block", "Koramangala"),
        ("Koramangala 1st Block", "Koramangala"),
        ("Koramangala", "Koramangala"),
        ("Varthur Main Road, Whitefield", "Whitefield"),
        ("ITPL Main Road, Whitefield", "Whitefield"),
        ("BTM", "BTM"),
    ],
)
def test_to_area_group(area, group):
    assert clean.to_area_group(area) == group


def test_parse_bool():
    assert clean.parse_bool("Yes") is True
    assert clean.parse_bool("No") is False
    assert clean.parse_bool(None) is False
