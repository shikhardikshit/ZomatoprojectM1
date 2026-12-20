"""The app's only way in: preferences in, recommendations out."""

import json
import time
import uuid
from typing import Any

from recommender.config import Settings, get_settings
from recommender.dietary import dietary_need
from recommender.explain import template_explanation
from recommender.limits import RequestAllowance, ResultCache
from recommender.llm.client import LLMClient, LLMUnavailable
from recommender.llm.prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_user_message
from recommender.llm.validate import check_answer
from recommender.logs import log_search, set_up_logging
from recommender.models import Candidate, Recommendation, RecommendationResult, UserPreferences
from recommender.retrieval.repository import RestaurantDataError, RestaurantRepository
from recommender.retrieval.search import SearchResult, find_candidates, relaxations_for

__all__ = ["RecommendationService", "RequestAllowance", "RestaurantDataError"]


def normalise(preferences: UserPreferences) -> UserPreferences:
    """Make searches that mean the same thing identical, so they share a cache entry."""
    return preferences.model_copy(
        update={
            "cuisines": sorted(set(preferences.cuisines)),
            "tags": sorted(set(preferences.tags)),
            "notes": " ".join(preferences.notes.split()),
        }
    )


class RecommendationService:
    """Holds only shared data that is safe for many users, so one instance serves everyone."""

    def __init__(
        self,
        repository: RestaurantRepository,
        settings: Settings,
        llm: LLMClient | None = None,
        cache: ResultCache | None = None,
    ):
        self._repository = repository
        self._llm = llm or LLMClient(settings)
        self._cache = cache or ResultCache()
        self.settings = settings
        self.areas = repository.areas
        self.area_groups = repository.area_groups
        self.cuisines = repository.cuisines

    @classmethod
    def load(cls) -> "RecommendationService":
        settings = get_settings()
        set_up_logging()
        return cls(RestaurantRepository.load(), settings)

    def recommend(
        self, preferences: UserPreferences, allowance: RequestAllowance | None = None
    ) -> RecommendationResult:
        """Rank with the LLM, or by score if it is unavailable or the allowance is used up."""
        started = time.perf_counter()
        preferences = normalise(preferences)
        log: dict[str, Any] = {"request_id": uuid.uuid4().hex[:12]}

        key = self._cache_key(preferences)
        if result := self._cache.get(key):
            log["cached"] = True
        else:
            found = find_candidates(self._repository, preferences, self.settings)
            log["candidates"] = len(found.candidates)
            result = self._rank(preferences, found, allowance, log)
            if result.source == "llm":
                self._cache.put(key, result)

        log_search(
            **log,
            source=result.source,
            relaxations=result.relaxations,
            seconds=round(time.perf_counter() - started, 2),
        )
        return result

    def _rank(
        self,
        preferences: UserPreferences,
        found: SearchResult,
        allowance: RequestAllowance | None,
        log: dict[str, Any],
    ) -> RecommendationResult:
        if not found.candidates:
            return RecommendationResult(
                recommendations=[], suggestions=found.suggestions, source="fallback"
            )
        try:
            if not self._llm.has_key:
                raise LLMUnavailable("no_key")
            if allowance is not None and not allowance.take():
                raise LLMUnavailable("session_limit")
            reply = self._llm.rank(
                SYSTEM_PROMPT,
                build_user_message(preferences, found.candidates, found.relaxations, self.settings),
            )
            log.update(reply.details)
            answer = check_answer(reply.ranking, found.candidates, preferences, self.settings)
            log.update(answer.details)
            return self._result(preferences, found, answer.picks, "llm", summary=answer.summary)
        except LLMUnavailable as error:
            log.update(error.details, reason=error.reason)
            top = found.candidates[: self.settings.result_count]
            picks = [(c, template_explanation(c.restaurant, preferences)) for c in top]
            limited = error.reason == "session_limit"
            return self._result(preferences, found, picks, "fallback", session_limited=limited)

    def _result(
        self,
        preferences: UserPreferences,
        found: SearchResult,
        picks: list[tuple[Candidate, str]],
        source: str,
        **extra: Any,
    ) -> RecommendationResult:
        return RecommendationResult(
            recommendations=[
                Recommendation(rank=rank, restaurant=candidate.restaurant, explanation=text)
                for rank, (candidate, text) in enumerate(picks, start=1)
            ],
            # Describe what is on screen, not the longer shortlist.
            relaxations=relaxations_for(
                self._repository,
                [candidate for candidate, _ in picks],
                preferences,
                found.final,
                self.settings,
            ),
            source=source,
            dietary_need=dietary_need(preferences.notes),
            **extra,
        )

    def _cache_key(self, preferences: UserPreferences) -> str:
        """Everything that can change the answer."""
        settings = self.settings.model_dump(
            mode="json", exclude={"groq_api_key", "llm_timeout_seconds", "session_request_limit"}
        )
        parts = [
            preferences.model_dump(mode="json"),
            settings,
            PROMPT_VERSION,
            self._repository.version,
        ]
        return json.dumps(parts, sort_keys=True)
