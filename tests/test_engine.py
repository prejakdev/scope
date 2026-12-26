import asyncio

import httpx
import pytest

from scope.core.engine import Engine, validate_username
from scope.http.cache import ResultCache
from scope.http.client import HttpClient
from scope.http.limiter import HostLimiter
from scope.models import Outcome
from scope.providers.declarative import JsonProvider
from scope.providers.registry import Category, Platform, Status

RULES = {
    "request_url": "https://api.example.test/users/{username}",
    "profile_url": "https://example.test/{username}",
    "identity_field": "login",
    "missing_status": [404],
}
PLATFORM = Platform("sim", "Simulated", Category.OTHER, Status.IMPLEMENTED, rules=RULES)


async def no_sleep(_):
    return None


def scan(handler, cache=None, platform=PLATFORM, providers=None):
    async def execute():
        async with HttpClient(
            5, 2, HostLimiter(0), httpx.MockTransport(handler), no_sleep
        ) as client:
            chosen = {"sim": JsonProvider(PLATFORM)} if providers is None else providers
            return await Engine(chosen, client, 2, cache).scan("Prejak", [platform])

    return asyncio.run(execute())[0]


@pytest.mark.parametrize(
    "status, body, expected",
    [
        (200, '{"login": "prejak"}', Outcome.FOUND),
        (200, '{"login": "someone"}', Outcome.INCONCLUSIVE),
        (200, "<html>Sign in</html>", Outcome.INCONCLUSIVE),
        (301, "", Outcome.INCONCLUSIVE),
        (302, "", Outcome.INCONCLUSIVE),
        (403, "", Outcome.INCONCLUSIVE),
        (404, "", Outcome.NOT_FOUND),
        (429, "", Outcome.INCONCLUSIVE),
        (500, "", Outcome.ERROR),
    ],
)
def test_http_statuses(status, body, expected):
    assert scan(lambda request: httpx.Response(status, text=body)).status is expected


@pytest.mark.parametrize("error", [httpx.ConnectError, httpx.ReadTimeout])
def test_network_errors_are_retried_then_reported(error):
    calls = []

    def handler(request):
        calls.append(request)
        raise error("failure")

    assert scan(handler).status is Outcome.ERROR
    assert len(calls) == 3


def test_server_error_recovers_on_retry():
    replies = iter([httpx.Response(503), httpx.Response(200, text='{"login": "Prejak"}')])
    assert scan(lambda request: next(replies)).status is Outcome.FOUND


def test_long_retry_after_is_not_waited():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"Retry-After": "600"})

    assert scan(handler).status is Outcome.INCONCLUSIVE
    assert len(calls) == 1


def test_missing_provider_is_skipped():
    result = scan(lambda request: httpx.Response(200), providers={})
    assert result.status is Outcome.SKIPPED


def test_cache_avoids_second_request_and_expires(tmp_path):
    now = [0.0]
    calls = []
    cache = ResultCache(tmp_path / "cache.db", 60, lambda: now[0])

    def handler(request):
        calls.append(request)
        return httpx.Response(404)

    assert not scan(handler, cache).cached
    assert scan(handler, cache).cached
    now[0] = 61
    assert not scan(handler, cache).cached
    assert len(calls) == 2
    cache.close()


def test_limiter_spaces_requests_per_host():
    waits = []

    async def record(seconds):
        waits.append(seconds)

    async def execute():
        limiter = HostLimiter(1.0, lambda: 0.0, record)
        for host in ("a", "a", "b", "a"):
            await limiter.wait(host)

    asyncio.run(execute())
    assert waits == [1.0, 2.0]


@pytest.mark.parametrize("username", ["", "..", "a b", "a/b", "x" * 65])
def test_invalid_usernames(username):
    with pytest.raises(ValueError):
        validate_username(username)
