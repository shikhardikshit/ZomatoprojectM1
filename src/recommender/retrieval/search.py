"""Preferences in, ranked shortlist out."""

from pydantic import BaseModel, Field

from recommender.config import Settings
from recommender.models import Candidate, UserPreferences
from recommender.retrieval import scoring
from recommender.retrieval.filters import (
    Criteria,
    describe_relaxations,
    find_matches,
    suggest_loosening,
)
from recommender.retrieval.repository import RestaurantRepository


class SearchResult(BaseModel):
    candidates: list[Candidate]  # Best first
    relaxations: list[str] = Field(default_factory=list)  # Sentences for the user
    suggestions: list[str] = Field(default_factory=list)  # What to loosen if nothing matched
    final: Criteria  # The filters in force after relaxing


def find_candidates(
    repository: RestaurantRepository, preferences: UserPreferences, settings: Settings
) -> SearchResult:
    found, final = find_matches(repository, preferences, settings)
    if found.empty:
        return SearchResult(
            candidates=[],
            suggestions=suggest_loosening(repository, final, settings),
            final=final,
        )
    found["score"] = scoring.score(
        found, preferences.tags, repository.mean_rating, repository.median_votes
    )
    top = scoring.shortlist(found, settings.candidate_limit)
    return SearchResult(
        candidates=[
            Candidate(
                restaurant=repository.get(row.restaurant_id),
                score=row.score,
                relaxation_step=row.relaxation_step,
            )
            for row in top.itertuples()
        ],
        relaxations=describe_relaxations(repository, top, preferences, final, settings),
        final=final,
    )


def relaxations_for(
    repository: RestaurantRepository,
    shown: list[Candidate],
    preferences: UserPreferences,
    final: Criteria,
    settings: Settings,
) -> list[str]:
    """The relaxation sentences that apply to just these candidates."""
    steps = {c.restaurant.restaurant_id: c.relaxation_step for c in shown}
    rows = repository.frame[repository.frame["restaurant_id"].isin(list(steps))]
    rows = rows.assign(relaxation_step=rows["restaurant_id"].map(steps))
    return describe_relaxations(repository, rows, preferences, final, settings)
