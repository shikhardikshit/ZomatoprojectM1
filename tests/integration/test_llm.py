"""The whole path from preferences to result, with the real SDK on a fake network."""

import ast
import json
import logging

import httpx
import pytest
from pydantic import SecretStr

from recommender.config import PROJECT_ROOT
from recommender.limits import RequestAllowance, ResultCache
from recommender.llm.client import LLMClient
from recommender.models import RecommendationResult, UserPreferences
from recommender.retrieval.repository import RestaurantRepository
from recommender.service import RecommendationService

KEY = "test-key-not-real"


def reply(ids, text="Lovely.", summary="All lovely.", finish="stop", content=None):
    if content is None:
        picks = [{"restaurant_id": i, "explanation": text} for i in ids]
        content = json.dumps({"picks": picks, "summary": summary})
    message = {"role": "assistant", "content": content}
    body = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 1,
        "model": "m",
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": 900, "completion_tokens": 90, "total_tokens": 990},
    }
    return httpx.Response(200, json=body, headers={"x-ratelimit-remaining-requests": "99"})


def failure(status, code="some_code"):
    error = {"error": {"message": "secret birthday", "type": "t", "code": code}}
    return httpx.Response(status, json=error, headers={"retry-after": "30"})


@pytest.fixture
def logs(caplog):
    caplog.set_level(logging.INFO, "recommender")
    return lambda: [json.loads(r.getMessage().split(" ", 1)[1]) for r in caplog.records]


@pytest.fixture
def start(make, settings):
    """A service whose network gives these answers in turn, repeating the last one."""

    def run(*answers, rows=None, key=KEY, cache=None, **changes):
        requests = []

        def handle(request):
            requests.append(json.loads(request.content))
            answer = answers[min(len(requests), len(answers)) - 1]
            if isinstance(answer, type):
                raise answer("failed", request=request)
            return answer

        config = settings.model_copy(
            update={"groq_api_key": SecretStr(key) if key is not None else None} | changes
        )
        http = httpx.Client(transport=httpx.MockTransport(handle))
        rows = [make() for _ in range(7)] if rows is None else rows
        service = RecommendationService(
            RestaurantRepository(rows, "v1"), config, LLMClient(config, http), cache
        )
        service.requests = requests
        return service

    return run


def shown(result):
    return [r.restaurant.restaurant_id for r in result.recommendations]


ORDER = ["r_006", "r_002", "r_004", "r_000", "r_001"]


def test_success_uses_the_llm_order_text_and_dataset_facts(start, logs):
    service = start(reply(ORDER))
    result = service.recommend(UserPreferences(notes="secret birthday"))
    assert result.source == "llm" and shown(result) == ORDER
    assert result.summary == "All lovely."
    assert [r.rank for r in result.recommendations] == [1, 2, 3, 4, 5]
    assert all(r.explanation == "Lovely." for r in result.recommendations)
    assert result.recommendations[0].restaurant.cost_for_two == 800
    [line] = logs()
    assert (line["input_tokens"], line["output_tokens"], line["candidates"]) == (900, 90, 7)
    assert line["remaining_requests"] == "99" and line["response_id"] == "chatcmpl-1"


def test_request_uses_strict_output_and_no_streaming(start):
    service = start(reply(ORDER))
    service.recommend(UserPreferences())
    [sent] = service.requests
    schema = sent["response_format"]["json_schema"]
    assert schema["strict"] is True and schema["schema"]["additionalProperties"] is False
    assert schema["schema"]["$defs"]["RankedPick"]["additionalProperties"] is False
    assert sent["max_completion_tokens"] == 4000 and sent["reasoning_effort"] == "low"
    assert "stream" not in sent and "tools" not in sent
    assert [m["role"] for m in sent["messages"]] == ["system", "user"]


@pytest.mark.parametrize(
    ("answer", "reason", "calls"),
    [
        (httpx.ReadTimeout, "timeout", 2),
        (httpx.ConnectError, "connection", 2),
        (failure(503), "api_error", 2),
        (failure(429), "rate_limit", 1),
        (failure(401), "invalid_key", 1),
        (failure(404), "unknown_model", 1),
        (failure(413), "request_too_large", 1),
        (failure(400, "blocked_api_access"), "spend_limit", 1),
        (httpx.Response(502, text="<html>bad gateway"), "api_error", 2),
        (reply(ORDER, finish="length"), "not_finished", 1),
        (reply(ORDER, content=""), "empty", 1),
        (reply(ORDER, content='{"picks": ['), "invalid_json", 1),
        (reply(ORDER, content='{"picks": []}'), "invalid_json", 1),
        (reply([]), "no_valid_picks", 1),
    ],
)
def test_every_failure_shows_the_fallback(start, logs, caplog, answer, reason, calls):
    service = start(answer)
    result = service.recommend(UserPreferences(notes="secret birthday"))
    assert result.source == "fallback" and len(result.recommendations) == 5
    assert not result.session_limited and result.summary is None
    assert len(service.requests) == calls
    assert logs()[0]["reason"] == reason
    assert "birthday" not in caplog.text and KEY not in caplog.text


def test_one_retry_can_succeed(start, logs):
    assert start(httpx.ConnectError, reply(ORDER)).recommend(UserPreferences()).source == "llm"
    assert logs()[0]["attempts"] == 2


@pytest.mark.parametrize("key", [None, "", "  "])
def test_e5_01_no_key_makes_no_call(start, logs, key):
    service = start(reply(ORDER), key=key)
    assert service.recommend(UserPreferences()).source == "fallback"
    assert service.requests == [] and logs()[0]["reason"] == "no_key"


def test_key_that_cannot_be_sent_shows_the_fallback(start):
    assert start(reply(ORDER), key="clé").recommend(UserPreferences()).source == "fallback"


def test_e5_09_no_candidates_makes_no_call(start):
    service = start(reply(ORDER))
    result = service.recommend(UserPreferences(cuisines=["Russian"]))
    assert result.recommendations == [] and service.requests == []


def test_bad_ids_are_removed_and_filled(start):
    result = start(reply(["r_003", "r_999", "r_003"])).recommend(UserPreferences())
    assert shown(result) == ["r_003", "r_000", "r_001", "r_002", "r_004"]
    assert result.source == "llm" and result.summary is None


def test_fewer_than_five_candidates(start, make):
    result = start(reply(["r_001", "r_000"]), rows=[make(), make()]).recommend(UserPreferences())
    assert shown(result) == ["r_001", "r_000"]


def test_repeat_search_makes_no_second_call(start, logs):
    service = start(reply(ORDER))
    first = service.recommend(
        UserPreferences(cuisines=["Italian", "Cafe"], tags=["buffet"], notes="a  b")
    )
    second = service.recommend(
        UserPreferences(cuisines=["Cafe", "Italian"], tags=["buffet"], notes=" a b ")
    )
    assert first == second and len(service.requests) == 1
    assert logs()[1]["cached"] is True


def test_e5_29_fallback_is_not_cached(start):
    service = start(failure(429), reply(ORDER))
    assert service.recommend(UserPreferences()).source == "fallback"
    assert service.recommend(UserPreferences()).source == "llm"


@pytest.mark.parametrize(
    "change",
    [{"llm_model": "x"}, {"llm_effort": "high"}, {"result_count": 4}, {"budget_low_max": 300}],
)
def test_e5_28_changed_settings_make_a_new_cache_entry(start, make, change):
    cache, rows = ResultCache(), [make() for _ in range(7)]
    start(reply(ORDER), rows=rows, cache=cache).recommend(UserPreferences())
    changed = start(reply(ORDER), rows=rows, cache=cache, **change)
    changed.recommend(UserPreferences())
    assert len(changed.requests) == 1


def test_e5_30_cache_drops_the_least_recently_used():
    cache, result = ResultCache(2), RecommendationResult(recommendations=[], source="llm")
    for key in ("a", "b"):
        cache.put(key, result)
    cache.get("a")
    cache.put("c", result)
    assert cache.get("a") and cache.get("c") and cache.get("b") is None


def test_e5_31_session_limit(start):
    service, allowance = start(reply(ORDER)), RequestAllowance(1)
    assert service.recommend(UserPreferences(), allowance).source == "llm"
    limited = service.recommend(UserPreferences(min_rating=1), allowance)
    assert limited.source == "fallback" and limited.session_limited
    assert service.recommend(UserPreferences(), allowance).source == "llm"
    assert len(service.requests) == 1


def test_only_the_client_imports_the_sdk():
    users = []
    for path in [*PROJECT_ROOT.glob("src/**/*.py"), *PROJECT_ROOT.glob("app/*.py")]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            names += [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert "anthropic" not in names
            if any(name.split(".")[0] == "groq" for name in names):
                users.append(path.name)
    assert users == ["client.py"]
