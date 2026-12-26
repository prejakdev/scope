import json

from scope.http.client import Reply
from scope.models import Outcome
from scope.providers.base import Provider, Verdict
from scope.providers.registry import CatalogError, Platform

UNEXPECTED = Verdict(Outcome.INCONCLUSIVE, "Unexpected response")


class JsonProvider(Provider):
    method = "public API identity match"

    def __init__(self, platform: Platform) -> None:
        super().__init__(platform)
        rules = platform.rules or {}
        try:
            self._request = rules["request_url"]
            self._profile = rules["profile_url"]
            self._field = rules["identity_field"].split(".")
        except (KeyError, AttributeError) as error:
            raise CatalogError(f"Incomplete rules for {platform.id}") from error
        self.username_pattern = rules.get("username_pattern", self.username_pattern)
        self._missing_status = set(rules.get("missing_status", ()))
        self._missing_body = rules.get("missing_body")
        self._missing_json = rules.get("missing_json")
        self._identity = rules.get("identity_value", "{username}")
        self.sample_account = rules.get("sample_account", "")

    def request_url(self, username: str) -> str:
        return self._request.format(username=username, username_lower=username.lower())

    def profile_url(self, username: str) -> str:
        return self._profile.format(username=username)

    def inspect(self, username: str, reply: Reply) -> Verdict:
        if reply.status in self._missing_status:
            return Verdict(Outcome.NOT_FOUND)
        rule = self._missing_json
        if rule and reply.status == rule["status"]:
            message = read_path(reply.text, rule["field"].split("."))
            if isinstance(message, str) and rule["contains"] in message:
                return Verdict(Outcome.NOT_FOUND)
        if reply.status != 200:
            return UNEXPECTED
        if self._missing_body is not None and reply.text.strip() == self._missing_body:
            return Verdict(Outcome.NOT_FOUND)
        value = read_path(reply.text, self._field)
        expected = self._identity.format(username=username)
        if isinstance(value, str) and value.casefold() == expected.casefold():
            return Verdict(Outcome.FOUND)
        return UNEXPECTED


def read_path(text: str, path: list[str]) -> object:
    try:
        value = json.loads(text)
        for key in path:
            value = value[int(key)] if isinstance(value, list) else value[key]
    except (ValueError, KeyError, TypeError, IndexError):
        return None
    return value
