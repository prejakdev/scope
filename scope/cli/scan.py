import asyncio
import sqlite3
from collections.abc import Sequence

from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
)

from scope.cli.panel import print_panel
from scope.cli.render import print_heading, print_results, print_summary
from scope.configuration.settings import Settings
from scope.core.engine import Engine
from scope.core.logs import configure_logging
from scope.http.cache import ResultCache
from scope.http.client import HttpClient
from scope.models import Outcome, Result
from scope.providers.declarative import JsonProvider
from scope.providers.maigret import MaigretBatch
from scope.providers.registry import Platform, Status
from scope.storage.history import History


def build_providers(platforms: Sequence[Platform]) -> dict[str, JsonProvider]:
    return {
        platform.id: JsonProvider(platform)
        for platform in platforms
        if platform.status is Status.IMPLEMENTED and platform.rules
    }


def run_scan(
    console: Console,
    username: str,
    platforms: list[Platform],
    settings: Settings,
    registered: int,
    use_cache: bool,
    show_skipped: bool,
    batch: MaigretBatch | None = None,
    details: bool = False,
    save: bool = True,
) -> int:
    providers = build_providers(platforms)
    batched = {p.id for p in platforms if batch and batch.supports(p)}
    queryable = set(providers) | batched
    targets = platforms if show_skipped else [p for p in platforms if p.id in queryable]
    results: list[Result] = []
    interrupted = False
    if details:
        print_heading(console, "USERNAME RECONNAISSANCE")

    if queryable:
        configure_logging(settings.data_path)
    cache = None
    if queryable and use_cache and save and settings.cache_ttl:
        cache = ResultCache(settings.data_path / "cache.db", settings.cache_ttl)

    progress = Progress(
        SpinnerColumn(),
        TextColumn(f"Tracing {username}"),
        BarColumn(bar_width=None),
        MofNCompleteColumn(),
        console=console,
        transient=True,
        disable=not queryable,
    )
    task = progress.add_task("scan", total=len(queryable))

    def collect(result: Result) -> None:
        results.append(result)
        if result.platform_id in queryable:
            progress.advance(task)

    async def execute() -> None:
        async with HttpClient(settings.timeout, settings.retries) as client:
            engine = Engine(providers, client, settings.concurrency, cache, batch)
            await engine.scan(username, targets, collect)

    try:
        with progress:
            asyncio.run(execute())
    except KeyboardInterrupt:
        interrupted = True
    finally:
        if cache:
            cache.close()

    order = {platform.id: index for index, platform in enumerate(platforms)}
    results.sort(key=lambda result: order[result.platform_id])
    queried = [result for result in results if result.status is not Outcome.SKIPPED]
    errors = sum(result.status is Outcome.ERROR for result in queried)
    warning = ""
    if errors * 2 > len(queried):
        warning = "Most sites did not answer. Check your connection."
    saved_id = None
    save_error = ""
    if save and queried:
        try:
            with History(settings.data_path) as history:
                saved_id = history.save(username, queried, interrupted)
        except (OSError, sqlite3.Error) as error:
            save_error = f"History was not saved: {error}"
    if details:
        print_results(console, results, show_skipped)
        print_summary(console, username, results, registered, len(platforms), interrupted)
    else:
        print_panel(console, username, results, interrupted, saved_id, warning)
    if save_error:
        console.print(save_error, markup=False)
    if not queryable:
        console.print("Nothing to search in this selection.")
    elif batch and not batch.full:
        console.print("Popular sites searched. Add --full to search all of them.")
    if interrupted:
        return 130
    return 1 if queried and errors == len(queried) else 0
