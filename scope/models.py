from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum


class Outcome(StrEnum):
    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"
    INCONCLUSIVE = "INCONCLUSIVE"
    ERROR = "ERROR"
    SKIPPED = "SKIPPED"


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True, slots=True)
class Result:
    platform_id: str
    platform_name: str
    username: str
    status: Outcome
    profile_url: str = ""
    method: str = ""
    http_status: int | None = None
    response_ms: int | None = None
    timestamp: str = ""
    detail: str = ""
    cached: bool = False
    category: str = ""
