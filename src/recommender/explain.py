"""Wording built only from dataset facts. Used on the cards and when there is no LLM."""

from recommender.models import Restaurant, UserPreferences
from recommender.retrieval.scoring import DINE_IN_TAGS

# Tags come from keyword matches and listing types, so say where they come from instead of
# promising anything.
TAG_REASONS = {
    "family_friendly": "reviews mention families or kids",
    "romantic": "reviews mention dates or couples",
    "outdoor_seating": "reviews mention outdoor or rooftop space",
    "nightlife": "listed as a bar, pub or nightlife spot",
    "buffet": "listed under buffets",
    "quick_service": "listed as quick service or takeaway",
}
MAX_CUISINES = 3


def join_words(words: list[str]) -> str:
    return " and ".join(filter(None, [", ".join(words[:-1]), *words[-1:]]))


def votes_text(votes: int) -> str:
    return f"{votes:,} vote{'' if votes == 1 else 's'}"


def cost_text(cost_for_two: int | None) -> str:
    return "Cost not listed" if cost_for_two is None else f"₹{cost_for_two:,} for two"


def template_explanation(restaurant: Restaurant, preferences: UserPreferences) -> str:
    """For example: Rated 4.4 from 1,830 votes, serves Italian, about ₹900 for two."""
    if restaurant.rating is None:
        facts = ["Not rated"]
    else:
        facts = [f"Rated {restaurant.rating:.1f} from {votes_text(restaurant.votes)}"]

    asked_for = [c for c in restaurant.cuisines if c in preferences.cuisines]
    if cuisines := asked_for or restaurant.cuisines[:MAX_CUISINES]:
        facts.append(f"serves {join_words(cuisines)}")

    if restaurant.cost_for_two is None:
        facts.append("cost not listed")
    else:
        facts.append(f"about {cost_text(restaurant.cost_for_two)}")
    text = ", ".join(facts) + "."

    has = set(restaurant.tags) - (DINE_IN_TAGS if restaurant.delivery_only else set())
    if reasons := [TAG_REASONS[t] for t in preferences.tags if t in has and t in TAG_REASONS]:
        reason = join_words(reasons)
        text += f" {reason[0].upper()}{reason[1:]}."
    return text
