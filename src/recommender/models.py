"""Pydantic models shared by all modules."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class UserPreferences(BaseModel):
    area: str | None = None  # None means anywhere in Bangalore
    area_kind: Literal["area", "group"] = "area"  # "group" = all areas in an area group
    budget: Literal["low", "medium", "high"] | None = None
    cuisines: list[str] = Field(default_factory=list)  # Matches any selected cuisine
    min_rating: float = Field(0, ge=0, le=5)
    tags: list[str] = Field(default_factory=list)  # e.g. ["family_friendly"]
    # Free text, sent to the LLM only. Blank notes count as none.
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class Restaurant(BaseModel):
    restaurant_id: str
    name: str
    city: str = "Bangalore"
    area: str
    area_group: str
    address: str = ""
    cuisines: list[str] = Field(default_factory=list)
    rest_types: list[str] = Field(default_factory=list)
    listing_types: list[str] = Field(default_factory=list)
    rating: float | None = Field(None, ge=0, le=5)
    votes: int = 0
    cost_for_two: int | None = Field(None, gt=0)
    popular_dishes: list[str] = Field(default_factory=list)
    online_order: bool = False
    book_table: bool = False
    tags: list[str] = Field(default_factory=list)
    delivery_only: bool = False
    url: str = ""


class Candidate(BaseModel):
    restaurant: Restaurant
    score: float
    relaxation_step: int = 0  # 0 = exact match; otherwise the step at which it first matched


class RankedPick(BaseModel):
    model_config = ConfigDict(extra="forbid")  # Needed for strict output

    restaurant_id: str
    explanation: str


class LLMRanking(BaseModel):
    model_config = ConfigDict(extra="forbid")

    picks: list[RankedPick]  # Best first
    summary: str  # 1 to 2 sentences comparing the options


class Recommendation(BaseModel):
    rank: int
    restaurant: Restaurant  # Facts from the dataset
    explanation: str


class RecommendationResult(BaseModel):
    recommendations: list[Recommendation]
    summary: str | None = None
    relaxations: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)  # What to loosen if nothing matched
    source: Literal["llm", "fallback"]
    dietary_need: Literal["allergy", "diet"] | None = None  # Found in the notes
    session_limited: bool = False  # The fallback was used because the session limit was reached
