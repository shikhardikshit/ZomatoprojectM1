"""Check the LLM's answer against the dataset before anyone sees it."""

import re

from pydantic import BaseModel

from recommender.config import Settings
from recommender.dietary import dietary_need
from recommender.explain import template_explanation
from recommender.llm.client import LLMUnavailable
from recommender.models import Candidate, LLMRanking, Restaurant, UserPreferences

MAX_TEXT = 600
NUMBER = r"\d+(?:\.\d+)?"
# Ways of writing the scale or the party size, which are not claims about the restaurant.
NOT_CLAIMS = re.compile(
    r"(?:\s*/\s*|\s+out of\s+)5(?:\.0)?(?![\d.]*\d)|\bfor 2\b(?![.,]\d)", re.IGNORECASE
)
# These are always about the restaurant, so a number from the request does not excuse them.
RATING_CLAIM = re.compile(
    rf"(?:\brated|\brating of|\brating is|★)\s*(?:at\s+)?({NUMBER})"
    r"(?!\.?\d)(?!\s*(?:\+|and above|or (?:above|higher|more|better)))",
    re.IGNORECASE,
)
VOTES_CLAIM = re.compile(rf"({NUMBER})\+?\s+(?:votes?|reviews?|ratings)\b", re.IGNORECASE)
COST_CLAIM = re.compile(
    rf"\b(?:costs?|costing|priced at|about|around|at)\s+(?:₹|Rs\.?|INR)\s*({NUMBER})", re.IGNORECASE
)
# Streamlit would make these clickable even when escaped.
LINK = re.compile(r"https?:|www\.|\S@\S+\.\w", re.IGNORECASE)
RESTAURANT_ID = re.compile(r"\br_\w+")


class CheckedAnswer(BaseModel):
    picks: list[tuple[Candidate, str]]  # Best first, with the explanation to show
    summary: str | None
    details: dict[str, int | bool]  # For the log


def _clean(text: str) -> str:
    """Drop thousands separators, so 1,830 and 1830 are the same number."""
    return re.sub(r"(?<=\d),(?=\d)", "", text)


def _numbers(text: str) -> set[float]:
    return {float(n) for n in re.findall(NUMBER, _clean(text))}


def _request_numbers(preferences: UserPreferences, settings: Settings) -> set[float]:
    low, medium = settings.budget_low_max, settings.budget_medium_max
    limits = {"low": {low}, "medium": {low + 1, low, medium}, "high": {medium}}
    numbers = _numbers(" ".join([preferences.notes, preferences.area or ""]))
    return numbers | limits.get(preferences.budget, set()) | {preferences.min_rating}


def _numbers_agree(text: str, places: list[Restaurant], extra: set[float]) -> bool:
    """True if every number is a fact about one of the places or is in `extra`."""
    text = NOT_CLAIMS.sub(" ", _clean(text))
    ratings = {p.rating for p in places}
    votes = {p.votes for p in places}
    costs = {p.cost_for_two for p in places}
    for pattern, facts in ((RATING_CLAIM, ratings), (VOTES_CLAIM, votes), (COST_CLAIM, costs)):
        if any(float(number) not in facts for number in pattern.findall(text)):
            return False
    # Names, areas and dishes can hold numbers too, such as "5th Block".
    words = " ".join(w for p in places for w in (p.name, p.area, *p.cuisines, *p.popular_dishes))
    return _numbers(text) <= ratings | votes | costs | _numbers(words) | extra


def _mentions(text: str, name: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) is not None


def _presentable(text: str) -> bool:
    return 0 < len(text) <= MAX_TEXT and not LINK.search(text) and not RESTAURANT_ID.search(text)


def check_answer(
    ranking: LLMRanking,
    candidates: list[Candidate],
    preferences: UserPreferences,
    settings: Settings,
) -> CheckedAnswer:
    """Keep valid picks, fill gaps from the score order, and replace text that is wrong.

    The summary check accepts a number that is true of any pick shown, so it cannot catch two
    restaurants' ratings being swapped.
    """
    by_id = {c.restaurant.restaurant_id: c for c in candidates}
    wanted = min(settings.result_count, len(candidates))
    request_numbers = _request_numbers(preferences, settings)

    # The LLM guesses at what food contains, so none of its text is shown for these searches.
    dietary = dietary_need(preferences.notes) is not None

    chosen: dict[str, str] = {}
    for pick in ranking.picks:
        if pick.restaurant_id in by_id and len(chosen) < wanted:
            chosen.setdefault(pick.restaurant_id, pick.explanation.strip())
    if not chosen:
        raise LLMUnavailable("no_valid_picks", picks=len(ranking.picks))
    dropped = len(ranking.picks) - len(chosen)

    picks: list[tuple[Candidate, str]] = []
    replaced = 0
    for restaurant_id, text in chosen.items():
        candidate = by_id[restaurant_id]
        place = candidate.restaurant
        others = [c.restaurant.name for c in candidates if c is not candidate]
        about_another = not _mentions(text, place.name) and any(
            _mentions(text, name) for name in others
        )
        if (
            dietary
            or not _presentable(text)
            or about_another
            or not _numbers_agree(text, [place], request_numbers)
        ):
            text = template_explanation(place, preferences)
            replaced += 1
        picks.append((candidate, text))

    spare = [c for c in candidates if c.restaurant.restaurant_id not in chosen]
    filled = spare[: wanted - len(picks)]
    picks += [(c, template_explanation(c.restaurant, preferences)) for c in filled]

    shown = [candidate.restaurant for candidate, _ in picks]
    shown_ids = {place.restaurant_id for place in shown}
    hidden_names = [
        c.restaurant.name for c in candidates if c.restaurant.restaurant_id not in shown_ids
    ]
    summary = ranking.summary.strip()
    summary_ok = (
        not dietary
        and not dropped
        and _presentable(summary)
        and not any(_mentions(summary, name) for name in hidden_names)
        and _numbers_agree(summary, shown, request_numbers | {len(shown)})
    )
    return CheckedAnswer(
        picks=picks,
        summary=summary if summary_ok else None,
        details={
            "dropped_picks": dropped,
            "filled_picks": len(filled),
            "replaced_explanations": replaced,
            "summary_hidden": not summary_ok,
        },
    )
