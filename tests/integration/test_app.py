"""Drive the real page with Streamlit's test runner and a small made-up dataset."""

import ast

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from recommender.config import PROJECT_ROOT
from recommender.models import RecommendationResult
from recommender.retrieval.repository import RestaurantDataError, RestaurantRepository
from recommender.service import RecommendationService

APP = PROJECT_ROOT / "app" / "streamlit_app.py"


@pytest.fixture
def open_app(monkeypatch, settings):
    def run(rows):
        service = RecommendationService(RestaurantRepository(rows), settings)
        monkeypatch.setattr(RecommendationService, "load", lambda: service)
        st.cache_resource.clear()
        page = AppTest.from_file(str(APP), default_timeout=30).run()
        assert not page.exception
        return page

    yield run
    st.cache_resource.clear()


def submit(page):
    page.button[0].click().run()
    assert not page.exception
    return page


def text(page):
    kinds = ("title", "header", "subheader", "markdown", "caption", "info", "warning", "error")
    parts = [e.value for kind in kinds for e in page.get(kind)] + [e.value for e in page.text]
    return "\n".join(parts).replace("\\", "")


def test_no_search_until_submit(open_app, make):
    page = open_app([make()])
    assert not page.header and "Bangalore only" in text(page)
    assert "Area in Bangalore" in [box.label for box in page.selectbox]


def test_fallback_cards(open_app, make):
    page = submit(open_app([make(rating=4.4, votes=1830) for _ in range(6)]))
    assert len(page.subheader) == 5
    assert ":orange[★] **4.4** :gray[(1,830 votes)]" in text(page)
    assert "BTM · ₹800 for two" in text(page)
    assert text(page).count("Best match") == 1
    assert "unavailable right now" in text(page) and "notes were not used" not in text(page)


def test_e4_08_fallback_says_notes_were_not_used(open_app, make):
    page = open_app([make()])
    page.text_area(key="notes").input("birthday dinner")
    assert "Your notes were not used" in text(submit(page))


def test_relaxed_state(open_app, make):
    page = open_app([make(rating=3.6)])
    page.select_slider(key="min_rating").set_value(4.0)
    assert "No exact matches, so places rated 3.5 and above" in text(submit(page))


def test_no_match_state(open_app, make):
    page = open_app([make(), make(cuisines=["Russian"], rating=3.0)])
    page.multiselect(key="cuisines").select("Russian")
    page.select_slider(key="min_rating").set_value(5.0)
    page = submit(page)
    assert not page.subheader and "unavailable" not in text(page)
    assert "Try changing: **minimum rating**" in text(page)


def test_success_state_shows_the_summary_and_no_fallback_note(open_app, make, monkeypatch):
    original = RecommendationService.recommend

    def llm(self, preferences, allowance):
        result = original(self, preferences, allowance).model_dump() | {
            "source": "llm",
            "summary": "Two.",
        }
        return RecommendationResult(**result)

    monkeypatch.setattr(RecommendationService, "recommend", llm)
    page = submit(open_app([make(), make()]))
    assert "Two." in text(page) and "unavailable" not in text(page)


def test_e4_09_e4_10_names_are_shown_as_written(open_app, make):
    names = ["#refuel", "*Star* _x_ $5$ $6$", "<script>alert(1)</script>"]
    page = submit(open_app([make(name=name) for name in names]))
    shown = "\n".join(heading.value for heading in page.subheader)
    for escaped in (
        r"\#refuel",
        r"\*Star\* \_x\_ \$5\$ \$6\$",
        r"\<script\>alert\(1\)\<\/script\>",
    ):
        assert escaped in shown
    source = APP.read_text(encoding="utf-8")
    assert "unsafe_allow" not in source
    assert source.count("st.html(") == 1 and "st.html(STYLES)" in source  # Only our own CSS


def test_e4_12_missing_values(open_app, make):
    page = submit(open_app([make(rating=None, votes=0, cost_for_two=None, cuisines=[])]))
    assert "Not rated" in text(page) and "BTM · Cost not listed" in text(page)
    assert "None" not in text(page) and "nan" not in text(page)


def test_e4_14_results_name_the_search_they_belong_to(open_app, make):
    page = open_app([make(area="Koramangala"), make(area="Koramangala 5th Block")])
    page.selectbox(key="area").select(("Koramangala", "group"))
    page = submit(page)
    page.selectbox(key="area").select((None, "area")).run()
    assert "Results for: Koramangala (all blocks)" in text(page)


def test_group_and_plain_area_are_both_offered(open_app, make):
    page = open_app([make(area="Koramangala"), make(area="Koramangala 5th Block"), make()])
    assert page.selectbox(key="area").options == [
        "Anywhere in Bangalore",
        "BTM",
        "Koramangala",
        "Koramangala (all blocks)",
        "Koramangala 5th Block",
    ]


def test_delivery_only_label(open_app, make):
    assert "Delivery only" in text(submit(open_app([make(delivery_only=True)])))


def test_e4_01_missing_data_names_the_command(monkeypatch):
    def missing():
        raise RestaurantDataError("Run: python -m recommender.ingestion.pipeline")

    monkeypatch.setattr(RecommendationService, "load", missing)
    st.cache_resource.clear()
    page = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not page.exception and not page.button
    assert "recommender.ingestion.pipeline" in text(page)


def test_e1_08_invalid_setting_is_named(monkeypatch):
    monkeypatch.setenv("CANDIDATE_LIMIT", "twenty")
    st.cache_resource.clear()
    page = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not page.exception and "CANDIDATE_LIMIT" in text(page)


def test_page_imports_neither_pandas_nor_the_sdk():
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert names.isdisjoint({"pandas", "groq"})


def test_e5_31_session_limit_has_its_own_message(open_app, make, monkeypatch):
    original = RecommendationService.recommend

    def limited(self, preferences, allowance):
        assert allowance.remaining == self.settings.session_request_limit
        return original(self, preferences, allowance).model_copy(update={"session_limited": True})

    monkeypatch.setattr(RecommendationService, "recommend", limited)
    assert "limit of personalised searches" in text(submit(open_app([make()])))


def test_e5_24_page_says_notes_are_sent_to_groq(open_app, make):
    assert "Notes are sent to an AI service (Groq)" in text(open_app([make()]))


@pytest.mark.parametrize(
    ("notes", "warning"),
    [("severe nut allergy", "no ingredient or allergen"), ("Jain food", "mentioned a diet need")],
)
def test_e5_21_dietary_warning(open_app, make, notes, warning):
    page = open_app([make()])
    page.text_area(key="notes").input(notes)
    assert warning in text(submit(page))


def test_chips_reach_the_search(open_app, make):
    page = open_app([make(cost_for_two=300, tags=["buffet"]) for _ in range(5)])
    page.session_state["budget"] = "low"
    page.session_state["tags"] = ["buffet", "romantic"]
    shown = text(submit(page))
    assert "Results for: Anywhere in Bangalore · low budget · buffet · romantic" in shown


def test_any_budget_is_no_filter(open_app, make):
    page = submit(open_app([make(cost_for_two=None)]))
    assert len(page.subheader) == 1 and "budget" not in text(page).split("Results for:")[1][:40]
