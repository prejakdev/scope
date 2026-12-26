import asyncio
import re
from types import SimpleNamespace

import pytest

from scope.core.engine import Engine
from scope.models import Outcome
from scope.providers.base import random_username
from scope.providers.maigret import MaigretBatch, accepts, describe, interpret, is_eligible, use_system_resolver
from scope.providers.registry import Registry


def site(**overrides):
    values = {"check_type": "message", "presense_strs": ["profile"], "username_claimed": "known"}
    return SimpleNamespace(**(values | overrides))


def reply(state, http_status=200, error=""):
    check = SimpleNamespace(
        status=SimpleNamespace(name=state), error=SimpleNamespace(type=error)
    )
    return {"status": check, "http_status": http_status, "url_user": "https://example.test/u"}


def build(search, sites=None):
    return MaigretBatch(sites or {"Twitch": site()}, search, 5)


async def fake_search(username, site_dict, **_):
    state = "AVAILABLE" if username.startswith("zq") else "CLAIMED"
    return {name: reply(state) for name in site_dict}


def twitch():
    return Registry.load().get("twitch")


def scan(batch, platforms):
    return asyncio.run(Engine({}, None, 2, batch=batch).scan("prejak", platforms))


@pytest.mark.parametrize(
    "entry, expected",
    [
        (reply("CLAIMED"), Outcome.FOUND),
        (reply("CLAIMED", 403), Outcome.INCONCLUSIVE),
        (reply("AVAILABLE", 404), Outcome.NOT_FOUND),
        (reply("AVAILABLE", 429), Outcome.INCONCLUSIVE),
        (reply("AVAILABLE", 401), Outcome.INCONCLUSIVE),
        (reply("AVAILABLE", 302), Outcome.INCONCLUSIVE),
        (reply("AVAILABLE", None), Outcome.INCONCLUSIVE),
        (reply("UNKNOWN", 200, "Captcha"), Outcome.INCONCLUSIVE),
        (reply("UNKNOWN", None, "Request timeout"), Outcome.ERROR),
        (reply("ILLEGAL"), Outcome.SKIPPED),
        (None, Outcome.INCONCLUSIVE),
    ],
)
def test_verdicts(entry, expected):
    assert interpret(entry)[0] is expected


@pytest.mark.parametrize(
    "overrides",
    [
        {"check_type": "status_code"},
        {"presense_strs": []},
        {"protection": ["tls_fingerprint"]},
        {"activation": {"method": "token"}},
        {"disabled": True},
    ],
)
def test_weak_or_protected_sites_are_rejected(overrides):
    assert not is_eligible(site(**overrides))


def test_native_platforms_are_not_delegated_and_social_ones_are():
    batch = build(fake_search, {"GitHub": site(), "Instagram": site()})
    registry = Registry.load()
    assert batch.site_name(registry.get("github")) is None
    assert batch.site_name(registry.get("instagram")) == "Instagram"


def test_only_hits_are_confirmed_with_a_random_name():
    calls = []

    async def search(username, site_dict, **_):
        calls.append(sorted(site_dict))
        states = {"Twitch": "CLAIMED", "Steam": "AVAILABLE"}
        if username.startswith("zq"):
            states["Twitch"] = "AVAILABLE"
        return {name: reply(states[name]) for name in site_dict}

    batch = build(search, {"Twitch": site(), "Steam": site()})
    results = scan(batch, [twitch(), Registry.load().get("steam")])
    assert [item.status for item in results] == [Outcome.FOUND, Outcome.NOT_FOUND]
    assert calls == [["Steam", "Twitch"], ["Twitch"]]


def test_site_that_claims_everyone_is_not_found():
    async def search(username, site_dict, **_):
        return {name: reply("CLAIMED") for name in site_dict}

    assert scan(build(search), [twitch()])[0].status is Outcome.INCONCLUSIVE


def test_batch_failure_is_reported_as_error():
    async def broken(**_):
        raise RuntimeError

    assert scan(build(broken), [twitch()])[0].status is Outcome.ERROR


def test_full_search_includes_less_popular_sites():
    sites = {f"Site {index}": site(alexa_rank=index + 1) for index in range(501)}
    batch = build(fake_search, sites)
    last = batch.extra_platforms(Registry.load())[-1]
    assert not batch.supports(last)
    batch.full = True
    assert batch.supports(last)


def test_failed_checks_can_be_explained():
    assert describe(reply("UNKNOWN", 403, "Captcha")) == "UNKNOWN 403 Captcha"
    assert describe(None) == "no reply"


def test_system_resolver_replaces_the_async_one():
    modules = {
        "aiohttp": SimpleNamespace(AsyncResolver="async", DefaultResolver="async"),
        "aiohttp.resolver": SimpleNamespace(ThreadedResolver="threaded", DefaultResolver="async"),
        "aiohttp.connector": SimpleNamespace(DefaultResolver="async"),
    }
    use_system_resolver(modules.__getitem__)
    assert modules["aiohttp"].AsyncResolver == "threaded"
    assert modules["aiohttp.connector"].DefaultResolver == "threaded"


def test_the_full_database_extends_the_catalog_without_duplicates():
    sites = {
        "GitHub": site(),
        "Chess": site(url_main="https://www.chess.com/"),
        "Some Forum": site(tags=["forum"]),
        "Old": site(disabled=True),
    }
    batch = build(fake_search, sites)
    extra = batch.extra_platforms(Registry.load())
    assert [(item.id, item.category) for item in extra] == [("someforum", "communities")]
    assert batch.site_name(extra[0]) == "Some Forum"


def test_merged_catalog_has_a_single_kind_of_site():
    batch = build(fake_search, {"Twitch": site(), "Open": site(), "Shut": site(protection=["cf"])})
    registry = batch.merge(Registry.load())
    assert registry.get("twitch").status == registry.get("open").status == "IMPLEMENTED"
    assert registry.get("shut").status == "UNAVAILABLE"
    assert registry.get("shut").note == "site blocks automation"
    assert batch.supports(registry.get("open"))


def test_random_name_respects_the_site_rules():
    name = random_username(accepts(site(regex_check="^[a-z]{3,8}$")))
    assert re.fullmatch("[a-z]{3,8}", name)


def test_finished_groups_survive_cancellation():
    received = []

    async def search(username, site_dict, **_):
        if "Site 0" not in site_dict:
            await asyncio.sleep(60)
        return {name: reply("AVAILABLE", 404) for name in site_dict}

    batch = build(search, {f"Site {index}": site() for index in range(30)})
    platforms = batch.extra_platforms(Registry.load())

    async def execute():
        engine = Engine({}, None, 2, batch=batch)
        task = asyncio.create_task(engine.scan("prejak", platforms, received.append))
        await asyncio.sleep(0.2)
        task.cancel()

    asyncio.run(execute())
    assert len(received) == 15
