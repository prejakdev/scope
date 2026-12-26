import re
from itertools import groupby

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from scope.cli.theme import FAILURE, SECONDARY, SUCCESS, TITLE
from scope.models import Outcome, Result

STACKED_WIDTH = 50
NAME_WIDTH = 16


def short_url(url: str) -> str:
    return url.removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")


def family(name: str) -> str:
    return re.split(r"\s*[\[(]", name, maxsplit=1)[0] or name


def variant(name: str) -> str:
    rest = re.sub(r"[\[\]()]", "", name[len(family(name)) :]).strip()
    return rest.removeprefix("LeagueOfLegends ") or name


def profile_rows(results: list[Result], stacked: bool, width: int) -> Table:
    grid = Table.grid(padding=(0, 1))
    grid.add_column(width=None if stacked else width, overflow="fold")
    if not stacked:
        grid.add_column(overflow="fold")
    for name, group in groupby(results, lambda result: family(result.platform_name)):
        items = list(group)
        url = Text(short_url(items[0].profile_url), style=SECONDARY)
        url.stylize(f"link {items[0].profile_url}")
        if len(items) > 1:
            url.append("\nalso: ", style=SECONDARY)
            for index, item in enumerate(items[1:]):
                if index:
                    url.append(", ", style=SECONDARY)
                url.append(variant(item.platform_name), style=f"link {item.profile_url}")
        label = Text(name, style=TITLE)
        if stacked:
            grid.add_row(label)
            grid.add_row(url)
        else:
            grid.add_row(label, url)
    return grid


def print_panel(
    console: Console,
    username: str,
    results: list[Result],
    interrupted: bool,
    saved_id: int | None = None,
    warning: str = "",
) -> None:
    def category(result: Result) -> str:
        return result.category or "other"

    found = sorted(
        (result for result in results if result.status is Outcome.FOUND),
        key=lambda result: (category(result), result.platform_name.lower()),
    )
    header = Table.grid(padding=(0, 2))
    header.add_column(style=SECONDARY)
    header.add_column(overflow="fold")
    header.add_row("TARGET", Text(username, style=TITLE))
    header.add_row("PROFILES", Text(str(len(found)), style=f"{TITLE} {SUCCESS}"))
    if saved_id is not None:
        header.add_row("CASE", Text(f"#{saved_id}"))
        header.add_row("REPORT", Text(f"scope export {saved_id}"))
    if interrupted:
        header.add_row("STATE", Text("Interrupted, partial results"))
    if warning:
        header.add_row("WARNING", Text(warning, style=FAILURE))

    blocks = [header]
    longest = max((len(family(item.platform_name)) for item in found), default=0)
    width = min(longest, NAME_WIDTH)
    for name, group in groupby(found, category):
        items = list(group)
        title = Text(name.upper(), style=TITLE)
        title.append(f"  {len(items)}", style=SECONDARY)
        blocks.append(Rule(title, align="left", style=SECONDARY))
        blocks.append(profile_rows(items, console.width < STACKED_WIDTH, width))
    if not found:
        blocks.append(Rule(style=SECONDARY))
        blocks.append(Text("No profiles confirmed.", style=SECONDARY))
    console.print(
        Panel(
            Group(*blocks),
            title=Text("SCOPE", style=TITLE),
            title_align="left",
            box=box.ROUNDED,
            padding=(0, 1),
        )
    )
