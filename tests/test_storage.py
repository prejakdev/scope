from rich.console import Console

from scope.cli.panel import print_panel, short_url
from scope.http.cache import ResultCache
from scope.models import Outcome, Result
from scope.storage.history import History

FOUND = Result("github", "GitHub", "prejak", Outcome.FOUND, "https://github.com/prejak")
MISSING = Result("gitlab", "GitLab", "prejak", Outcome.NOT_FOUND)


def test_searches_are_saved_and_restored(tmp_path):
    with History(tmp_path) as history:
        identifier = history.save("prejak", [FOUND, MISSING], True)
    with History(tmp_path) as history:
        item = history.get(identifier)
        assert (item.found, item.queried, item.interrupted) == (1, 2, True)
        assert history.results(identifier) == [FOUND, MISSING]
        assert history.recent()[0] == item


def test_delete_removes_results(tmp_path):
    with History(tmp_path) as history:
        first = history.save("a", [FOUND])
        history.save("b", [FOUND])
        assert history.delete(first)
        assert not history.delete(first)
        assert history.results(first) == []
        assert not history.has_username("a")
        assert history.clear() == 1
        assert history.recent() == []


def test_cache_can_forget_a_username(tmp_path):
    cache = ResultCache(tmp_path / "cache.db", 60)
    cache.put(FOUND)
    cache.forget("prejak")
    assert cache.get("github", "prejak") is None
    cache.close()


def test_panel_fits_narrow_and_wide_terminals():
    assert short_url("https://www.pinterest.com/a/") == "pinterest.com/a"
    for width in (40, 67):
        console = Console(width=width, record=True)
        print_panel(console, "prejak", [FOUND, MISSING], False, 3)
        text = console.export_text()
        assert "github.com/prejak" in text and "GitLab" not in text
        assert "scope export 3" in text
        assert max(map(len, text.splitlines())) <= width


def test_regional_variants_share_one_row():
    items = [
        Result(f"op{region}", f"OP.GG [LeagueOfLegends] {region}", "a", Outcome.FOUND,
               f"https://op.gg/{region}/a")
        for region in ("Brazil", "Korea", "Japan")
    ]
    console = Console(width=67, record=True)
    print_panel(console, "a", items, False)
    text = console.export_text()
    assert text.count("OP.GG") == 1 and "also: Japan, Korea" in text


def test_unreadable_cache_never_stops_a_search(tmp_path):
    path = tmp_path / "cache.db"
    path.write_bytes(b"not a database" * 100)
    cache = ResultCache(path, 60)
    cache.put(FOUND)
    assert cache.get("github", "prejak") is None
    assert not cache.forget("prejak")
    cache.close()


def test_panel_warns_when_sites_do_not_answer():
    console = Console(width=70, record=True)
    print_panel(console, "a", [], False, None, "Most sites did not answer.")
    assert "Most sites did not answer." in console.export_text()
