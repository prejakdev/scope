import pytest

from scope.providers.registry import (
    CatalogError,
    Category,
    Platform,
    Registry,
    Status,
    parse_platform,
)


def test_only_verified_integrations_are_implemented():
    registry = Registry.load()
    assert len(registry) == 191
    implemented = registry.filter(status=Status.IMPLEMENTED)
    assert len(implemented) == 9
    assert all(platform.rules["verified_on"] for platform in implemented)


def test_lookup_accepts_alias_and_case():
    registry = Registry.load()
    assert registry.get(" Twitter ").id == "x"
    assert registry.get("revolt").name == "Stoat"
    assert registry.get("docker hub").id == "docker-hub"
    assert registry.get("missing") is None


def test_filters_combine():
    result = Registry.load().filter(Category.MESSAGING, Status.UNAVAILABLE)
    assert [platform.id for platform in result] == ["guilded"]


def test_duplicate_identifier_is_rejected():
    platform = Platform("a", "A", Category.OTHER, Status.PLANNED)
    with pytest.raises(CatalogError):
        Registry([platform, platform])


def test_invalid_entry_is_rejected():
    with pytest.raises(CatalogError):
        parse_platform({"id": "a", "name": "A", "category": "none", "status": "PLANNED"})
