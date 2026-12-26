import json
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from importlib import resources


class Category(StrEnum):
    SOCIAL = "social"
    DEVELOPMENT = "development"
    COMMUNITIES = "communities"
    GAMING = "gaming"
    MEDIA = "media"
    PROFESSIONAL = "professional"
    PUBLISHING = "publishing"
    MESSAGING = "messaging"
    CREATIVE = "creative"
    OTHER = "other"


class Status(StrEnum):
    IMPLEMENTED = "IMPLEMENTED"
    API_REQUIRED = "API_REQUIRED"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    MANUAL_ONLY = "MANUAL_ONLY"
    UNAVAILABLE = "UNAVAILABLE"
    PLANNED = "PLANNED"


class CatalogError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Platform:
    id: str
    name: str
    category: Category
    status: Status
    aliases: tuple[str, ...] = ()
    note: str = ""
    rules: dict | None = None


def parse_platform(entry: dict) -> Platform:
    try:
        platform = Platform(
            id=entry["id"],
            name=entry["name"],
            category=Category(entry["category"]),
            status=Status(entry["status"]),
            aliases=tuple(entry.get("aliases", ())),
            note=entry.get("note", ""),
            rules=entry.get("verification"),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise CatalogError(f"Invalid catalog entry {entry!r}: {error}") from error
    if platform.status is Status.IMPLEMENTED and not platform.rules:
        raise CatalogError(f"Implemented platform without rules: {platform.id}")
    return platform


class Registry:
    def __init__(self, platforms: Iterable[Platform]) -> None:
        self._platforms = tuple(platforms)
        self._index: dict[str, Platform] = {}
        for platform in self._platforms:
            for key in (platform.id, *platform.aliases):
                if key in self._index:
                    raise CatalogError(f"Duplicate platform identifier: {key}")
                self._index[key] = platform

    @classmethod
    def load(cls) -> "Registry":
        source = resources.files("scope").joinpath("data", "platforms.json")
        return cls(parse_platform(entry) for entry in json.loads(source.read_text("utf-8")))

    def __len__(self) -> int:
        return len(self._platforms)

    def get(self, key: str) -> Platform | None:
        key = key.strip().lower()
        by_name = (item for item in self._platforms if item.name.lower() == key)
        return self._index.get(key) or next(by_name, None)

    def filter(
        self, category: Category | None = None, status: Status | None = None
    ) -> list[Platform]:
        return [
            platform
            for platform in self._platforms
            if category in (None, platform.category) and status in (None, platform.status)
        ]
