"""Streamlit page: form in, cards out. All logic lives in recommender.service."""

import re
from pathlib import Path

import streamlit as st
from pydantic import ValidationError

from recommender.explain import cost_text, votes_text
from recommender.models import Recommendation, RecommendationResult, UserPreferences
from recommender.service import RecommendationService, RequestAllowance, RestaurantDataError

STYLES = Path(__file__).with_name("styles.css")
ANYWHERE = (None, "area")
ANY_BUDGET = "any"
RATINGS = [step / 2 for step in range(11)]  # 0.0 to 5.0
TAG_LABELS = {
    "family_friendly": "Family friendly",
    "romantic": "Romantic",
    "outdoor_seating": "Outdoor seating",
    "nightlife": "Nightlife",
    "buffet": "Buffet",
    "quick_service": "Quick service",
}
TAG_ICONS = {
    "family_friendly": "family_restroom",
    "romantic": "favorite",
    "outdoor_seating": "deck",
    "nightlife": "nightlife",
    "buffet": "brunch_dining",
    "quick_service": "bolt",
}


def plain(text: str) -> str:
    """Escape text so Markdown shows it exactly as written. HTML is never enabled."""
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", " ".join(text.split()))


@st.cache_resource(show_spinner="Loading restaurants…")
def load_service() -> RecommendationService:
    return RecommendationService.load()


def start() -> RecommendationService:
    """Load the shared data, or stop the page with a message that says what to fix."""
    try:
        return load_service()
    except RestaurantDataError as error:
        st.error("The restaurant data is not ready.")
        st.text(str(error))
    except ValidationError as error:
        st.error("A setting in .env or the environment is not valid.")
        for problem in error.errors():
            name = ".".join(map(str, problem["loc"])).upper()
            st.text(f"{name}: {problem['msg']}" if name else problem["msg"])
    st.stop()


def area_label(choice: tuple[str | None, str]) -> str:
    area, kind = choice
    if area is None:
        return "Anywhere in Bangalore"
    if kind == "group":
        return f"{area} (all {'blocks' if area == 'Koramangala' else 'areas'})"
    return area


def budget_labels(service: RecommendationService) -> dict[str, str]:
    low, medium = service.settings.budget_low_max, service.settings.budget_medium_max
    return {
        ANY_BUDGET: "Any",
        "low": f"Low (up to ₹{low:,})",
        "medium": f"Medium (₹{low + 1:,} to ₹{medium:,})",
        "high": f"High (above ₹{medium:,})",
    }


def rating_label(rating: float) -> str:
    return f"{rating:.1f}+" if rating else "0 (Any)"


def preference_form(service: RecommendationService) -> UserPreferences | None:
    """Show the form. Returns preferences only on the run where it was submitted."""
    groups = [(group, "group") for group in service.area_groups]
    areas = sorted([*groups, *((area, "area") for area in service.areas)], key=area_label)
    budgets = budget_labels(service)

    with st.form("preferences"):
        area, kind = st.selectbox(
            "Area in Bangalore", [ANYWHERE, *areas], format_func=area_label, key="area"
        )
        budget = st.pills(
            "Budget for two people",
            list(budgets),
            default=ANY_BUDGET,
            required=True,
            format_func=budgets.get,
            key="budget",
        )
        cuisines = st.multiselect(
            "Cuisines", service.cuisines, placeholder="Any cuisine", key="cuisines"
        )
        min_rating = st.select_slider(
            "Minimum rating", RATINGS, value=0.0, format_func=rating_label, key="min_rating"
        )
        st.caption("0 means any rating. Anything higher leaves out places with no rating.")
        tags = st.pills(
            "Nice to have",
            list(TAG_LABELS),
            selection_mode="multi",
            format_func=lambda tag: f":material/{TAG_ICONS[tag]}: {TAG_LABELS[tag]}",
            key="tags",
        )
        notes = st.text_area(
            "Anything else?",
            max_chars=300,
            placeholder="For example: birthday dinner with my parents",
            key="notes",
        )
        st.caption(
            "Notes are sent to an AI service (Groq) to rank and explain results, so leave out "
            "personal details. They do not change the filters above."
        )
        st.info(
            "Allergy or diet needs? This data cannot confirm them, so always check with the "
            "restaurant.",
            icon=":material/info:",
        )
        if not st.form_submit_button("Find restaurants", type="primary", width="stretch"):
            return None
    return UserPreferences(
        area=area,
        area_kind=kind,
        budget=None if budget == ANY_BUDGET else budget,
        cuisines=cuisines,
        min_rating=min_rating,
        tags=tags,
        notes=notes,
    )


def search_summary(preferences: UserPreferences) -> str:
    """The search that the results belong to, in case the form has changed since."""
    parts = [area_label((preferences.area, preferences.area_kind))]
    if preferences.budget:
        parts.append(f"{preferences.budget} budget")
    if preferences.cuisines:
        parts.append(" or ".join(preferences.cuisines))
    if preferences.min_rating:
        parts.append(f"rated {preferences.min_rating:g} and above")
    parts += [TAG_LABELS[tag].lower() for tag in preferences.tags]
    return " · ".join(parts)


def show_card(item: Recommendation) -> None:
    place = item.restaurant
    with st.container(key=f"card_{item.rank}"):
        with st.container(horizontal=True, horizontal_alignment="distribute"):
            with st.container(horizontal=True, vertical_alignment="center", width="content"):
                st.subheader(f":gray[\\#{item.rank}] {plain(place.name)}", anchor=False)
                if item.rank == 1:
                    st.badge("Best match", color="gray")
                if place.delivery_only:
                    st.badge("Delivery only", icon=":material/takeout_dining:", color="orange")
            if place.rating is None:
                st.markdown(":gray[☆ Not rated]", width="content")
            else:
                votes = plain(f"({votes_text(place.votes)})")
                st.markdown(f":orange[★] **{place.rating:.1f}** :gray[{votes}]", width="content")
        st.markdown(f":gray[{plain(f'{place.area} · {cost_text(place.cost_for_two)}')}]")
        if place.cuisines:
            st.markdown(" ".join(f":gray-badge[{plain(name)}]" for name in place.cuisines))
        with st.container(key=f"fit_{item.rank}", gap="xsmall"):
            st.caption("Why it fits")
            st.markdown(plain(item.explanation))


def show_result(preferences: UserPreferences, result: RecommendationResult) -> None:
    with st.container(key="results_header", gap="xsmall"):
        st.header("Recommendations", anchor=False)
        st.markdown(f"Results for: {plain(search_summary(preferences))}")

    if not result.recommendations:
        st.warning("No restaurants match, even after widening the search.")
        if result.suggestions:
            st.markdown(f"Try changing: **{plain(' or '.join(result.suggestions))}**.")
        return

    if result.relaxations:
        st.info("\n\n".join(plain(message) for message in result.relaxations))
    if result.source == "fallback":
        reason = (
            "You have reached the limit of personalised searches for this session"
            if result.session_limited
            else "Personalised explanations are unavailable right now"
        )
        message = f"{reason}, so these are ranked by score."
        if preferences.notes:
            message += " Your notes were not used."
        st.info(message)
    if result.dietary_need == "allergy":
        st.warning(
            "**You mentioned an allergy or intolerance.** This data has no ingredient or allergen "
            "information, so none of these places have been checked for it. Ask the restaurant "
            "before you order."
        )
    elif result.dietary_need == "diet":
        st.warning(
            "**You mentioned a diet need.** This data cannot confirm it, so check with the "
            "restaurant before you go. Descriptions below are standard facts, not diet advice."
        )
    if result.summary:
        with st.container(key="overview", gap="xsmall"):
            st.caption(":material/auto_awesome: Shortlist overview")
            st.markdown(plain(result.summary))
    for item in result.recommendations:
        show_card(item)


def main() -> None:
    st.set_page_config(page_title="Bangalore restaurant finder", page_icon="🍽️", layout="wide")
    st.html(STYLES)
    with st.container(key="page_header", gap="xsmall"):
        st.title("Bangalore restaurant finder", anchor=False)
        st.markdown("Tell us what you like and get a short list of places to try. Bangalore only.")
    service = start()
    if "allowance" not in st.session_state:
        st.session_state["allowance"] = RequestAllowance(service.settings.session_request_limit)
    allowance = st.session_state["allowance"]

    with st.container(key="page_body"):
        panel, results = st.columns([3, 7])
    with panel, st.container(key="preferences_panel"):
        preferences = preference_form(service)
    with results:
        if preferences is not None:
            st.session_state.pop("search", None)
            with st.spinner("Comparing restaurants…"):
                result = service.recommend(preferences, allowance)
            st.session_state["search"] = (preferences, result)
        if "search" in st.session_state:
            show_result(*st.session_state["search"])
        else:
            st.markdown(":gray[Choose what you like, then select Find restaurants.]")

    with st.container(key="page_footer"):
        st.markdown(
            "Based on a fixed snapshot of Zomato listings in Bangalore. Ratings, prices and "
            "opening status may be out of date."
        )


main()
