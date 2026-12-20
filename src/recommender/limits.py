"""The result cache, and the number of LLM requests each session may make."""

from collections import OrderedDict
from threading import Lock

from recommender.models import RecommendationResult


class ResultCache:
    """Keeps the most recently used results. Safe to share between users."""

    def __init__(self, max_entries: int = 500):
        self._max_entries = max_entries
        self._entries: OrderedDict[str, RecommendationResult] = OrderedDict()
        self._lock = Lock()

    def get(self, key: str) -> RecommendationResult | None:
        with self._lock:
            if key not in self._entries:
                return None
            self._entries.move_to_end(key)
            return self._entries[key]

    def put(self, key: str, result: RecommendationResult) -> None:
        with self._lock:
            self._entries[key] = result
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)


class RequestAllowance:
    """How many more LLM requests one session may make."""

    def __init__(self, limit: int):
        self.remaining = limit

    def take(self) -> bool:
        if self.remaining <= 0:
            return False
        self.remaining -= 1
        return True
