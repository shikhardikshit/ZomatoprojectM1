"""Hard filters, and the steps that relax them when too few restaurants match."""

from dataclasses import dataclass, replace

import pandas as pd

from recommender.config import Settings
from recommender.models import UserPreferences
from recommender.retrieval.repository import RestaurantRepository

RATING_STEP = 0.5
NEIGHBOURS = {
    "low": ("low", "medium"),
    "medium": ("low", "medium", "high"),
    "high": ("medium", "high"),
}
# Order matters: it is also the relaxation_step stored on each candidate, counting from 1.
STEPS = ("rating", "budget", "group", "city")


@dataclass(frozen=True)
class Criteria:
    """The filters in force. None means no filter."""

    area: str | None = None
    area_group: str | None = None
    bands: tuple[str, ...] | None = None
    cuisines: tuple[str, ...] = ()
    min_rating: float | None = None

    @classmethod
    def from_preferences(cls, preferences: UserPreferences) -> "Criteria":
        is_group = preferences.area_kind == "group"
        return cls(
            area=None if is_group else preferences.area,
            area_group=preferences.area if is_group else None,
            bands=(preferences.budget,) if preferences.budget else None,
            cuisines=tuple(preferences.cuisines),
            # Once set, a minimum excludes unrated places even if it is later lowered to 0.
            min_rating=preferences.min_rating or None,
        )


def in_bands(cost: pd.Series, bands: tuple[str, ...], settings: Settings) -> pd.Series:
    """True where the cost falls in one of the bands. A missing cost is in none of them."""
    low, medium = settings.budget_low_max, settings.budget_medium_max
    masks = {
        "low": cost <= low,
        "medium": (cost > low) & (cost <= medium),
        "high": cost > medium,
    }
    result = pd.Series(False, index=cost.index)
    for band in bands:
        result |= masks[band]
    return result


def matches(frame: pd.DataFrame, criteria: Criteria, settings: Settings) -> pd.Series:
    mask = pd.Series(True, index=frame.index)
    if criteria.area is not None:
        mask &= frame["area"] == criteria.area
    if criteria.area_group is not None:
        mask &= frame["area_group"] == criteria.area_group
    if criteria.bands is not None:
        mask &= in_bands(frame["cost_for_two"], criteria.bands, settings)
    if criteria.min_rating is not None:
        mask &= frame["rating"] >= criteria.min_rating
    if criteria.cuisines:
        wanted = set(criteria.cuisines)
        mask &= frame["cuisines"].map(lambda cuisines: not wanted.isdisjoint(cuisines))
    return mask


def relax(criteria: Criteria, step: str, repository: RestaurantRepository) -> Criteria | None:
    """Loosen one rule, or return None if the step would change nothing."""
    if step == "rating" and criteria.min_rating is not None:
        return replace(criteria, min_rating=max(0.0, criteria.min_rating - RATING_STEP))
    if step == "budget" and criteria.bands is not None:
        return replace(criteria, bands=NEIGHBOURS[criteria.bands[0]])
    if step == "group" and criteria.area is not None:
        group = repository.group_of(criteria.area)
        return replace(criteria, area=None, area_group=group) if group else None
    if step == "city" and (criteria.area is not None or criteria.area_group is not None):
        return replace(criteria, area=None, area_group=None)
    return None


def find_matches(
    repository: RestaurantRepository, preferences: UserPreferences, settings: Settings
) -> tuple[pd.DataFrame, Criteria]:
    """Return matching rows with a `relaxation_step` column, and the final criteria.

    Relaxations add up, and stop once MIN_MATCHES distinct chains match. Cuisine is never
    relaxed, because someone asking for Italian does not want Chinese.
    """
    frame = repository.frame
    criteria = Criteria.from_preferences(preferences)
    mask = matches(frame, criteria, settings)
    first_step = pd.Series(0, index=frame.index)

    for number, step in enumerate(STEPS, start=1):
        if frame.loc[mask, "chain"].nunique() >= settings.min_matches:
            break
        relaxed = relax(criteria, step, repository)
        if relaxed is None:
            continue
        criteria = relaxed
        wider = matches(frame, criteria, settings)
        first_step[wider & ~mask] = number
        mask = wider

    return frame[mask].assign(relaxation_step=first_step[mask]), criteria


def describe_relaxations(
    repository: RestaurantRepository,
    shown: pd.DataFrame,
    preferences: UserPreferences,
    final: Criteria,
    settings: Settings,
) -> list[str]:
    """One sentence per relaxation that the shortlist really uses.

    Judged on the shortlisted rows, not on the steps run. A step may add nothing itself but
    still let in places found by a later one, and a step that let in nothing is not worth
    telling the user about.
    """
    if shown.empty or not shown["relaxation_step"].any():
        return []
    original = Criteria.from_preferences(preferences)
    lead = "Few exact matches" if (shown["relaxation_step"] == 0).any() else "No exact matches"
    messages = []

    if original.min_rating is not None and (shown["rating"] < original.min_rating).any():
        messages.append(f"{lead}, so places rated {final.min_rating:g} and above are included.")

    if original.bands is not None:
        extra = [
            band
            for band in final.bands
            if band not in original.bands
            and in_bands(shown["cost_for_two"], (band,), settings).any()
        ]
        if extra:
            messages.append(f"{lead}, so {' and '.join(extra)} budget places are included.")

    if preferences.area is not None:
        column = "area_group" if preferences.area_kind == "group" else "area"
        outside = shown[shown[column] != preferences.area]
        if not outside.empty:
            group = repository.group_of(preferences.area) if column == "area" else None
            if group and (outside["area_group"] == group).all():
                messages.append(f"{lead}, so other parts of {group} are included.")
            else:
                messages.append(f"{lead}, so places elsewhere in Bangalore are included.")
    return messages


def suggest_loosening(
    repository: RestaurantRepository, final: Criteria, settings: Settings
) -> list[str]:
    """After an empty search, name the preferences that would give results if removed.

    Area is never the cause, because the last step already covers all of Bangalore.
    """
    removals = {
        "cuisine": replace(final, cuisines=()) if final.cuisines else None,
        "minimum rating": replace(final, min_rating=None) if final.min_rating is not None else None,
        "budget": replace(final, bands=None) if final.bands else None,
    }
    active = {name: criteria for name, criteria in removals.items() if criteria is not None}
    helpful = [
        name
        for name, criteria in active.items()
        if matches(repository.frame, criteria, settings).any()
    ]
    return helpful or list(active)
