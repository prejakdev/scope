import re
import secrets
import string
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

from scope.http.client import Reply
from scope.models import Outcome
from scope.providers.registry import Platform


RANDOM_LENGTHS = (14, 12, 10, 8, 7, 6, 5, 4, 3)


def random_username(accepts: Callable[[str], bool]) -> str:
    candidates = [
        "zq"[:length] + "".join(secrets.choice(string.ascii_lowercase) for _ in range(length - 2))
        for length in RANDOM_LENGTHS
    ]
    return next((name for name in candidates if accepts(name)), candidates[0])


def confirms(existing: Outcome, absent: Outcome) -> bool:
    return existing is Outcome.FOUND and absent is Outcome.NOT_FOUND


@dataclass(frozen=True, slots=True)
class Verdict:
    status: Outcome
    detail: str = ""


class Provider(ABC):
    method = "public endpoint"
    username_pattern = r"[A-Za-z0-9._-]{1,64}"

    def __init__(self, platform: Platform) -> None:
        self.platform = platform

    def accepts(self, username: str) -> bool:
        return re.fullmatch(self.username_pattern, username) is not None

    @abstractmethod
    def request_url(self, username: str) -> str: ...

    @abstractmethod
    def profile_url(self, username: str) -> str: ...

    @abstractmethod
    def inspect(self, username: str, reply: Reply) -> Verdict: ...

    def evaluate(self, username: str, reply: Reply) -> Verdict:
        if reply.status in (401, 403):
            return Verdict(Outcome.INCONCLUSIVE, "Access was refused")
        if reply.status == 429:
            return Verdict(Outcome.INCONCLUSIVE, "Rate limit reached")
        if 300 <= reply.status < 400:
            return Verdict(Outcome.INCONCLUSIVE, "Request was redirected")
        if reply.status >= 500:
            return Verdict(Outcome.ERROR, "Platform returned a server error")
        return self.inspect(username, reply)
