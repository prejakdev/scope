from rich.console import Console
from rich.table import Table
from rich.text import Text

from scope import __version__
from scope.cli.theme import NARROW_WIDTH, SECONDARY, TITLE

ART = """
███████╗ ██████╗ ██████╗ ██████╗ ███████╗
██╔════╝██╔════╝██╔═══██╗██╔══██╗██╔════╝
███████╗██║     ██║   ██║██████╔╝█████╗
╚════██║██║     ██║   ██║██╔═══╝ ██╔══╝
███████║╚██████╗╚██████╔╝██║     ███████╗
╚══════╝ ╚═════╝ ╚═════╝ ╚═╝     ╚══════╝
""".strip("\n")

TAGLINE = "USERNAME RECONNAISSANCE TOOLKIT"
AUTHOR = "Developed by prejak"

COMMANDS = {
    "SEARCH": (
        ("s NAME", "Search popular sites"),
        ("s NAME --full", "Search every site"),
        ("s NAME -c social", "Search one category"),
        ("s NAME -p github", "Search one site"),
        ("s NAME -d", "Include misses and errors"),
        ("s NAME --no-cache", "Ignore cached results"),
        ("s NAME --no-save", "Keep out of history"),
    ),
    "HISTORY": (
        ("h", "List saved searches"),
        ("h -n 50", "List more of them"),
        ("show ID", "Open a saved search"),
        ("show ID -d", "Open with all results"),
        ("rm ID", "Delete one search"),
        ("rm --all", "Delete all history"),
    ),
    "REPORTS": (
        ("export", "HTML report of the last search"),
        ("export ID", "HTML report of one search"),
        ("export ID -f txt", "Text report"),
        ("export ID -f json", "JSON report"),
        ("export ID -f all", "All three formats"),
    ),
    "SITES": (
        ("test ID", "Test one site"),
        ("ls", "Catalog summary"),
        ("ls TEXT", "Find a site"),
        ("ls -c gaming", "List one category"),
        ("i ID", "Show one site"),
    ),
    "SYSTEM": (
        ("cfg", "Show settings"),
        ("version", "Show the version"),
        ("--help", "Show help"),
    ),
}


def print_banner(console: Console) -> None:
    art = ART if console.width >= 42 else "S C O P E"
    console.print(Text(art, style=TITLE), soft_wrap=True)
    console.print()
    console.print(Text(TAGLINE, style=TITLE))
    console.print(Text(AUTHOR, style=SECONDARY))
    console.print(Text(f"Version {__version__}", style=SECONDARY))


def print_commands(console: Console) -> None:
    narrow = console.width < NARROW_WIDTH
    for title, commands in COMMANDS.items():
        console.print()
        console.print(Text(title, style=TITLE))
        if narrow:
            for command, description in commands:
                console.print(Text(f"  scope {command}"))
                console.print(Text(f"    {description}", style=SECONDARY))
            continue
        grid = Table.grid(padding=(0, 2))
        grid.add_column(no_wrap=True, min_width=27)
        grid.add_column(style=SECONDARY)
        for command, description in commands:
            grid.add_row(f"  scope {command}", description)
        console.print(grid)
