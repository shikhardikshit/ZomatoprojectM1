"""Call the LLM. The only module that imports the Groq SDK."""

from typing import Any

import groq
import httpx
from pydantic import BaseModel, Field

from recommender.config import Settings
from recommender.models import LLMRanking

# Covers reasoning as well as the answer.
MAX_COMPLETION_TOKENS = 4000
ATTEMPTS = 2
LIMIT_HEADERS = {
    "remaining_requests": "x-ratelimit-remaining-requests",
    "remaining_tokens": "x-ratelimit-remaining-tokens",
    "reset_tokens": "x-ratelimit-reset-tokens",
    "retry_after": "retry-after",
}


class LLMUnavailable(Exception):
    """The LLM gave no usable answer. `details` is safe to log: no keys and no user text."""

    def __init__(self, reason: str, **details: Any):
        super().__init__(reason)
        self.reason = reason
        self.details = details


class LLMReply(BaseModel):
    ranking: LLMRanking
    details: dict[str, Any] = Field(default_factory=dict)  # For the log


def _limits(headers: httpx.Headers) -> dict[str, str]:
    return {name: headers[header] for name, header in LIMIT_HEADERS.items() if header in headers}


def _status_failure(error: groq.APIStatusError, model: str) -> LLMUnavailable:
    """Name the cause. The provider's message is left out because it can quote the request."""
    body = error.body if isinstance(error.body, dict) else {}
    body = body.get("error", body)
    code = body.get("code") if isinstance(body, dict) else None
    kind = body.get("type") if isinstance(body, dict) else None
    if code == "blocked_api_access":
        reason = "spend_limit"
    elif error.status_code == 413:
        reason = "request_too_large"  # Lower CANDIDATE_LIMIT
    else:
        reason = {401: "invalid_key", 403: "no_access", 404: "unknown_model", 429: "rate_limit"}
        reason = reason.get(error.status_code, "api_error")
    return LLMUnavailable(
        reason,
        status=error.status_code,
        code=code,
        type=kind,
        model=model,
        **_limits(error.response.headers),
    )


class LLMClient:
    def __init__(self, settings: Settings, http_client: httpx.Client | None = None):
        self._settings = settings
        key = settings.groq_api_key.get_secret_value().strip() if settings.groq_api_key else ""
        # The SDK would also retry rate limits, which only keeps the user waiting.
        self._sdk = (
            groq.Groq(
                api_key=key,
                timeout=settings.llm_timeout_seconds,
                max_retries=0,
                http_client=http_client,
            )
            if key
            else None
        )

    @property
    def has_key(self) -> bool:
        return self._sdk is not None

    def rank(self, system_prompt: str, user_message: str) -> LLMReply:
        """Return the model's ranking, or raise LLMUnavailable for every kind of failure."""
        if self._sdk is None:
            raise LLMUnavailable("no_key")
        for attempt in range(1, ATTEMPTS + 1):
            try:
                raw = self._request(system_prompt, user_message)
                return self._read(raw, attempt)
            except groq.APIConnectionError as error:  # Includes timeouts
                if attempt == ATTEMPTS:
                    timed_out = isinstance(error, groq.APITimeoutError)
                    reason = "timeout" if timed_out else "connection"
                    raise LLMUnavailable(reason, attempts=attempt) from error
            except groq.APIStatusError as error:
                if error.status_code < 500 or attempt == ATTEMPTS:
                    raise _status_failure(error, self._settings.llm_model) from error
            except (groq.GroqError, ValueError) as error:
                # An unreadable reply, or a key with characters that cannot be sent.
                raise LLMUnavailable("bad_reply", error=type(error).__name__) from error
        raise AssertionError("unreachable")

    def _request(self, system_prompt: str, user_message: str):
        return self._sdk.chat.completions.with_raw_response.create(
            model=self._settings.llm_model,
            max_completion_tokens=MAX_COMPLETION_TOKENS,
            reasoning_effort=self._settings.llm_effort,
            include_reasoning=False,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "ranking",
                    "strict": True,
                    "schema": LLMRanking.model_json_schema(),
                },
            },
        )

    def _read(self, raw: Any, attempt: int) -> LLMReply:
        response = raw.parse()
        usage = response.usage
        cached = usage.prompt_tokens_details if usage else None
        details = {
            "response_id": response.id,
            "attempts": attempt,
            "input_tokens": usage.prompt_tokens if usage else None,
            "cached_tokens": cached.cached_tokens if cached else 0,
            "output_tokens": usage.completion_tokens if usage else None,
            **_limits(raw.headers),
        }
        if not response.choices:
            raise LLMUnavailable("empty", **details)
        choice = response.choices[0]
        # Checked first: truncated text would otherwise look like a JSON error.
        if choice.finish_reason != "stop":
            raise LLMUnavailable("not_finished", finish_reason=choice.finish_reason, **details)
        if not (choice.message.content or "").strip():
            raise LLMUnavailable("empty", **details)
        try:
            ranking = LLMRanking.model_validate_json(choice.message.content)
        except ValueError as error:
            raise LLMUnavailable("invalid_json", **details) from error
        return LLMReply(ranking=ranking, details=details)
