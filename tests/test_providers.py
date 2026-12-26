import json

import httpx
import pytest
from rich.console import Console

from scope.cli.scan import build_providers
from scope.cli.verify import run_verification
from scope.configuration.settings import Settings
from scope.http.client import Reply
from scope.models import Outcome
from scope.providers.registry import Registry

FIXTURES = {
    "github": ({"login": "Prejak"}, 404, {}),
    "gitlab": ([{"username": "prejak"}], 200, []),
    "codeberg": ({"login": "prejak"}, 404, {}),
    "hugging-face": ({"user": "prejak"}, 404, {}),
    "hacker-news": ({"id": "prejak"}, 200, None),
    "bluesky": ({"handle": "prejak.bsky.social"}, 400, {"message": "Profile not found"}),
    "lichess": ({"username": "PreJak"}, 404, {}),
    "chess-com": ({"username": "prejak"}, 404, {}),
    "codeforces": (
        {"status": "OK", "result": [{"handle": "prejak"}]},
        400,
        {"status": "FAILED", "comment": "handles: User with handle prejak not found"},
    ),
}


def candidates():
    return [platform for platform in Registry.load().filter() if platform.rules]


def test_every_candidate_has_fixtures():
    assert {platform.id for platform in candidates()} == set(FIXTURES)


@pytest.mark.parametrize("platform_id", list(FIXTURES))
def test_existing_missing_and_blocked(platform_id):
    provider = build_providers(candidates())[platform_id]
    found, status, missing = FIXTURES[platform_id]

    def outcome(code, body):
        return provider.evaluate("prejak", Reply(code, json.dumps(body), 1)).status

    assert outcome(200, found) is Outcome.FOUND
    assert outcome(status, missing) is Outcome.NOT_FOUND
    assert outcome(403, {}) is Outcome.INCONCLUSIVE
    assert outcome(200, {"message": "sign in"}) is Outcome.INCONCLUSIVE


def test_implemented_integrations_run_by_default():
    assert set(build_providers(candidates())) == set(FIXTURES)


def test_verification_checks_existing_and_absent_accounts():
    def handler(request):
        if request.url.path.endswith("/octocat"):
            return httpx.Response(200, text='{"login": "octocat"}')
        return httpx.Response(404)

    github = [Registry.load().get("github")]
    console = Console(width=60)
    assert run_verification(
        console, github, Settings(retries=0), transport=httpx.MockTransport(handler)
    )
