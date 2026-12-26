from collections import Counter

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from scope.cli.theme import (
    FAILURE,
    NARROW_WIDTH,
    OUTCOME_STYLES,
    SECONDARY,
    STATUS_STYLES,
    SUCCESS,
    TITLE,
)
from scope.models import Outcome, Result
from scope.providers.registry import Platform, Status


def print_heading(console: Console, title: str) -> None:
    console.print(Text(f"SCOPE / {title}", style=TITLE))
    console.print()


def print_fields(console: Console, rows: list[tuple[str, str | Text]]) -> None:
    grid = Table.grid(padding=(0, 3))
    grid.add_column(style=SECONDARY, no_wrap=True)
    grid.add_column(overflow="fold")
    for label, value in rows:
        grid.add_row(label, Text(value) if isinstance(value, str) else value)
    console.print(grid)


def status_text(status: Status) -> Text:
    return Text(status, style=STATUS_STYLES[status])


def scanning_text(status: Status) -> Text:
    if status is Status.IMPLEMENTED:
        return Text("Yes", style=SUCCESS)
    return Text("No", style=SECONDARY)


def print_platforms(console: Console, platforms: list[Platform], registered: int) -> None:
    print_heading(console, "PLATFORM CATALOG")
    if console.width < NARROW_WIDTH:
        for platform in platforms:
            console.print(Text(platform.name, style=TITLE), overflow="fold")
            print_fields(
                console,
                [
                    ("  Category", platform.category),
                    ("  Status", status_text(platform.status)),
                    ("  Scan", scanning_text(platform.status)),
                ],
            )
    else:
        table = Table(box=box.SIMPLE_HEAD, pad_edge=False, expand=True, header_style=TITLE)
        table.add_column("Name", ratio=1, overflow="fold")
        table.add_column("Category", width=13)
        table.add_column("Status", width=13)
        table.add_column("Scan", width=4)
        for platform in platforms:
            table.add_row(
                Text(platform.name),
                platform.category,
                status_text(platform.status),
                scanning_text(platform.status),
            )
        console.print(table)
    console.print()
    console.print(Text(f"Listed {len(platforms)} of {registered} registered", style=SECONDARY))


def print_platform(console: Console, platform: Platform) -> None:
    print_heading(console, "PLATFORM")
    rows = [
        ("Name", platform.name),
        ("ID", platform.id),
        ("Category", platform.category),
        ("Status", status_text(platform.status)),
        ("Scanning", scanning_text(platform.status)),
    ]
    if platform.aliases:
        rows.append(("Aliases", ", ".join(platform.aliases)))
    if platform.note:
        rows.append(("Note", platform.note))
    print_fields(console, rows)


def print_error(console: Console, message: str) -> None:
    console.print(Text(f"Error: {message}", style=FAILURE), overflow="fold")


def outcome_text(status: Outcome) -> Text:
    return Text(status.replace("_", " "), style=OUTCOME_STYLES[status])


def print_results(
    console: Console,
    results: list[Result],
    show_skipped: bool,
) -> None:
    checked = [r for r in results if r.status not in (Outcome.SKIPPED, Outcome.ERROR)]
    errors = [r for r in results if r.status is Outcome.ERROR]
    skipped = [r for r in results if r.status is Outcome.SKIPPED] if show_skipped else []
    for title, group in (("RESULTS", checked), ("ERRORS", errors), ("SKIPPED", skipped)):
        if not group:
            continue
        console.print(Text(title, style=TITLE))
        console.print()
        for result in group:
            line = Text(f"{result.platform_name}  ")
            line.append_text(outcome_text(result.status))
            if result.cached:
                line.append("  cached", style=SECONDARY)
            console.print(line, overflow="fold")
            url = result.profile_url if result.status is Outcome.FOUND else ""
            for extra in (url, result.detail):
                if extra:
                    console.print(Text(f"  {extra}", style=SECONDARY), overflow="fold")
        console.print()


def print_summary(
    console: Console,
    username: str,
    results: list[Result],
    registered: int,
    selected: int,
    interrupted: bool,
) -> None:
    counts = Counter(result.status for result in results)
    console.print(Text("SCAN INTERRUPTED" if interrupted else "SCAN SUMMARY", style=TITLE))
    console.print()
    rows = [
        ("Target", username),
        ("Registered", str(registered)),
        ("Selected", str(selected)),
        ("Queried", str(len(results) - counts[Outcome.SKIPPED])),
        ("Found", str(counts[Outcome.FOUND])),
        ("Not found", str(counts[Outcome.NOT_FOUND])),
        ("Inconclusive", str(counts[Outcome.INCONCLUSIVE])),
        ("Errors", str(counts[Outcome.ERROR])),
        ("Skipped", str(counts[Outcome.SKIPPED])),
    ]
    print_fields(console, rows)
