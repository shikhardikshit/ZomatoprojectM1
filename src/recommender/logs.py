"""One JSON log line per search. Never pass notes, keys or LLM text to it."""

import json
import logging
from typing import Any

logger = logging.getLogger("recommender")


def set_up_logging() -> None:
    """Only this logger is switched on: the SDK's debug logs would include user notes."""
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False


def log_search(**fields: Any) -> None:
    level = logging.WARNING if fields.get("reason") not in (None, "session_limit") else logging.INFO
    logger.log(level, "search %s", json.dumps(fields, default=str))
