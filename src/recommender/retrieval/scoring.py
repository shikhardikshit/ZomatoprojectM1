"""Score matches and cut them down to a varied shortlist."""

import pandas as pd

RATING_WEIGHT = 0.75
TAG_WEIGHT = 0.25
# These describe a visit, so they do not count for a place that only delivers.
DINE_IN_TAGS = {"family_friendly", "romantic", "outdoor_seating", "nightlife", "buffet"}


def weighted_rating(
    rating: pd.Series, votes: pd.Series, mean_rating: float, median_votes: float
) -> pd.Series:
    """Pull ratings with few votes towards the average, so 4.9 from 5 votes does not beat
    4.6 from 5,000. Unrated places get the average, whatever their vote count."""
    votes = votes.where(rating.notna(), 0)
    total = votes + median_votes
    share = (votes / total.where(total > 0)).fillna(0)
    return share * rating.fillna(mean_rating) + (1 - share) * mean_rating


def tag_share(frame: pd.DataFrame, tags: list[str]) -> pd.Series:
    """Share of the requested tags that each restaurant has."""
    wanted = set(tags)
    shares = [
        len((wanted - DINE_IN_TAGS if delivery_only else wanted).intersection(has)) / len(wanted)
        for has, delivery_only in zip(frame["tags"], frame["delivery_only"], strict=True)
    ]
    return pd.Series(shares, index=frame.index, dtype=float)


def score(
    frame: pd.DataFrame, tags: list[str], mean_rating: float, median_votes: float
) -> pd.Series:
    """Score from 0 to 1. With no requested tags it is the weighted rating out of 5 alone."""
    rating = weighted_rating(frame["rating"], frame["votes"], mean_rating, median_votes) / 5
    if not tags:
        return rating
    return RATING_WEIGHT * rating + TAG_WEIGHT * tag_share(frame, tags)


def shortlist(frame: pd.DataFrame, limit: int) -> pd.DataFrame:
    """Exact matches first, then by score, with one outlet per chain."""
    ranked = frame.sort_values(
        ["relaxation_step", "score", "votes", "restaurant_id"],
        ascending=[True, False, False, True],
    )
    return ranked.drop_duplicates("chain").head(limit)
