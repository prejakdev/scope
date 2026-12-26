import sqlite3
import sys
from dataclasses import replace
from pathlib import Path
from typing import Annotated, NoReturn

import typer
from rich.console import Console

from scope import __version__
from scope.cli.banner import print_banner, print_commands
from scope.cli.history import print_history
from scope.cli.panel import print_panel
from scope.cli.render import (
    print_error,
    print_fields,
    print_heading,
    print_platform,
    print_platforms,
    print_results,
)
from scope.cli.scan import run_scan
from scope.cli.theme import build_console
from scope.cli.verify import explain_site, run_verification
from scope.configuration.settings import ConfigError, Settings, config_path, load_settings
from scope.core.engine import validate_username
from scope.http.cache import ResultCache
from scope.models import Result
from scope.providers.maigret import (
    MaigretBatch,
    MaigretUnavailable,
    load_batch,
)
from scope.providers.registry import CatalogError, Category, Registry, Status
from scope.reports.export import FORMATS, Report, default_directory, write_report
from scope.storage.history import History

OPTIONS = {"rich_markup_mode": None, "pretty_exceptions_enable": False}

app = typer.Typer(help="Username discovery.", add_completion=False, **OPTIONS)
platforms_app = typer.Typer(no_args_is_help=True, **OPTIONS)
config_app = typer.Typer(no_args_is_help=True, **OPTIONS)
app.add_typer(platforms_app, name="platforms", hidden=True)
app.add_typer(config_app, name="config", hidden=True)


def fail(message: str, code: int = 1) -> NoReturn:
    print_error(build_console(stderr=True), message)
    raise typer.Exit(code)


def load_registry() -> Registry:
    try:
        return Registry.load()
    except (CatalogError, OSError, ValueError) as error:
        fail(str(error))


def open_batch(settings: Settings) -> MaigretBatch | None:
    try:
        return load_batch(settings.timeout, settings.concurrency)
    except (MaigretUnavailable, OSError, ValueError) as error:
        fail(str(error))


def load_catalog(settings: Settings) -> tuple[Registry, MaigretBatch | None]:
    try:
        with Console(file=sys.stdout).status("Loading sites"):
            registry = load_registry()
            batch = open_batch(settings)
            if batch:
                registry = batch.merge(registry)
    except KeyboardInterrupt:
        raise typer.Exit(130) from None
    return registry, batch


def with_categories(results: list[Result]) -> list[Result]:
    if all(result.category for result in results):
        return results
    categories = {item.id: str(item.category) for item in load_registry().filter()}
    return [
        replace(result, category=result.category or categories.get(result.platform_id, "other"))
        for result in results
    ]


def current_settings() -> Settings:
    try:
        return load_settings()
    except ConfigError as error:
        fail(str(error), 2)


@app.callback(invoke_without_command=True)
def root(context: typer.Context) -> None:
    if context.invoked_subcommand is None:
        console = build_console()
        print_banner(console)
        print_commands(console)


@app.command(help="Show the version.")
def version() -> None:
    build_console().print(f"SCOPE {__version__}")


@app.command("s", help="Search a username.")
@app.command("scan", hidden=True)
def scan(
    username: str,
    category: Annotated[
        Category | None,
        typer.Option("--category", "-c", case_sensitive=False, help="Limit to a category."),
    ] = None,
    platform: Annotated[
        list[str] | None,
        typer.Option("--platform", "-p", help="Limit to a platform. Repeatable."),
    ] = None,
    full: Annotated[bool, typer.Option("--full", "-f", help="Search every site.")] = False,
    details: Annotated[
        bool, typer.Option("--details", "-d", help="Include misses and errors.")
    ] = False,
    no_cache: Annotated[bool, typer.Option("--no-cache", help="Ignore cached results.")] = False,
    no_save: Annotated[bool, typer.Option("--no-save", help="Keep no history.")] = False,
) -> None:
    if category is not None and platform:
        fail("Use only one of --category or --platform.", 2)
    try:
        username = validate_username(username)
    except ValueError as error:
        fail(str(error), 2)
    settings = current_settings()
    registry, batch = load_catalog(settings)
    selected = registry.filter(category)
    if platform:
        selected = []
        for key in platform:
            match = registry.get(key)
            if match is None:
                fail(f"Unknown platform: {key}", 2)
            if match not in selected:
                selected.append(match)
    if batch:
        batch.full = full or category is not None or bool(platform)
    try:
        code = run_scan(
            build_console(),
            username,
            selected,
            settings,
            len(registry),
            not no_cache,
            bool(platform),
            batch,
            details,
            not no_save,
        )
    except (CatalogError, OSError, sqlite3.Error) as error:
        fail(str(error))
    if code:
        raise typer.Exit(code)


def open_history() -> tuple[History, Settings]:
    settings = current_settings()
    try:
        return History(settings.data_path), settings
    except (OSError, sqlite3.Error) as error:
        fail(str(error))


@app.command("h", help="Show saved searches.")
def history_list(
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, max=500)] = 20,
) -> None:
    history, _ = open_history()
    with history:
        print_history(build_console(), history.recent(limit))


@app.command("show", help="Open a saved search.")
def history_open(
    investigation_id: int,
    details: Annotated[
        bool, typer.Option("--details", "-d", help="Include misses and errors.")
    ] = False,
) -> None:
    history, _ = open_history()
    with history:
        item = history.get(investigation_id)
        if item is None:
            fail(f"No saved search #{investigation_id}. Run 'scope h'.", 2)
        results = history.results(investigation_id)
    console = build_console()
    if details:
        print_results(console, results, False)
        return
    print_panel(console, item.username, with_categories(results), item.interrupted, item.id)


@app.command("export", help="Export a saved search.")
def history_export(
    investigation_id: Annotated[
        int | None, typer.Argument(help="Defaults to the latest search.")
    ] = None,
    file_format: Annotated[
        str, typer.Option("--format", "-f", help="html, txt, json or all.")
    ] = "html",
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Folder.")] = None,
) -> None:
    file_format = file_format.lower()
    if file_format not in (*FORMATS, "all"):
        fail("Format must be html, txt, json or all.", 2)
    history, settings = open_history()
    with history:
        if investigation_id is None:
            latest = history.recent(1)
            item = latest[0] if latest else None
        else:
            item = history.get(investigation_id)
        if item is None:
            fail("No saved search to export. Run 'scope h'.", 2)
        results = history.results(item.id)
    report = Report(item, with_categories(results))
    directory = output or default_directory(settings.data_path)
    console = build_console()
    print_heading(console, "REPORT")
    try:
        for name in FORMATS if file_format == "all" else (file_format,):
            console.print(str(write_report(report, name, directory)), markup=False, soft_wrap=True)
    except OSError as error:
        fail(str(error))


@app.command("rm", help="Delete saved searches.")
def history_delete(
    investigation_id: Annotated[int | None, typer.Argument()] = None,
    every: Annotated[bool, typer.Option("--all", help="Delete everything.")] = False,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask.")] = False,
) -> None:
    if (investigation_id is None) != every:
        fail("Give one ID or --all.", 2)
    history, settings = open_history()
    with history:
        item = None if every else history.get(investigation_id)
        if not every and item is None:
            fail(f"No saved search #{investigation_id}.", 2)
        label = "all saved searches" if every else f"#{item.id} ({item.username})"
        if not yes:
            typer.confirm(f"Delete {label}?", abort=True)
        if every:
            history.clear()
        else:
            history.delete(item.id)
        username = None if every else item.username
        if every or not history.has_username(username):
            forget_cached(settings, username)
    build_console().print(f"Deleted {label}", markup=False)


def forget_cached(settings: Settings, username: str | None) -> None:
    path = settings.data_path / "cache.db"
    if path.exists():
        cache = ResultCache(path, settings.cache_ttl)
        cleared = cache.forget(username)
        cache.close()
        if not cleared:
            fail(f"The cache could not be cleared. Delete this file: {path}")


@app.command("test", help="Test one site.")
def test_site(
    platform_id: Annotated[str, typer.Argument(help="Site to test.")],
) -> None:
    settings = current_settings()
    registry, batch = load_catalog(settings)
    platform = registry.get(platform_id)
    if platform is None:
        fail(f"Unknown platform: {platform_id}. Run 'scope ls NAME'.", 2)
    console = build_console()
    passed = False
    try:
        if platform.rules:
            passed = run_verification(console, [platform], settings)
        elif batch:
            passed = explain_site(console, platform, batch)
    except KeyboardInterrupt:
        raise typer.Exit(130) from None
    except Exception as error:
        fail(f"Test failed: {type(error).__name__}")
    if not passed:
        raise typer.Exit(1)


def print_summary_by_category(console: Console, registry: Registry) -> None:
    print_heading(console, "PLATFORM CATALOG")
    rows = [
        (category.value, str(len(registry.filter(category))))
        for category in Category
        if registry.filter(category)
    ]
    print_fields(console, rows)
    console.print()
    searchable = len(registry.filter(status=Status.IMPLEMENTED))
    console.print(f"{len(registry)} sites, {searchable} searchable")
    console.print("Find one with: scope ls NAME")


@app.command("ls", help="Summarize or search the catalog.")
def catalog(
    term: Annotated[str | None, typer.Argument(help="Part of a site name.")] = None,
    category: Annotated[
        Category | None,
        typer.Option("--category", "-c", case_sensitive=False, help="Filter by category."),
    ] = None,
) -> None:
    registry, _ = load_catalog(current_settings())
    console = build_console()
    if term is None and category is None:
        print_summary_by_category(console, registry)
        return
    matches = [
        platform
        for platform in registry.filter(category)
        if term is None or term.lower() in platform.name.lower()
    ]
    print_platforms(console, matches, len(registry))


@platforms_app.command("list")
def list_platforms(
    category: Annotated[
        Category | None,
        typer.Option("--category", "-c", case_sensitive=False, help="Filter by category."),
    ] = None,
    status: Annotated[
        Status | None, typer.Option(case_sensitive=False, help="Filter by status.")
    ] = None,
) -> None:
    registry = load_registry()
    print_platforms(build_console(), registry.filter(category, status), len(registry))


@app.command("i", help="Show one platform.")
@platforms_app.command("info")
def platform_info(platform_id: str) -> None:
    registry, _ = load_catalog(current_settings())
    platform = registry.get(platform_id)
    if platform is None:
        fail(f"Unknown platform: {platform_id}. Run 'scope ls NAME'.", 2)
    print_platform(build_console(), platform)


@app.command("cfg", help="Show the configuration.")
@config_app.command("show")
def show_config() -> None:
    path = config_path()
    settings = current_settings()
    console = build_console()
    print_heading(console, "CONFIGURATION")
    source = str(path) if path.exists() else "built-in defaults"
    print_fields(
        console,
        [
            ("Source", source),
            ("Concurrency", str(settings.concurrency)),
            ("Timeout", f"{settings.timeout} s"),
            ("Retries", str(settings.retries)),
            ("Cache lifetime", f"{settings.cache_ttl} s"),
            ("Data directory", str(settings.data_path)),
        ],
    )


def configure_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    configure_streams()
    app(prog_name="scope")
