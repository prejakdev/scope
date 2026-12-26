from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from scope.cli.theme import NARROW_WIDTH, SECONDARY, SUCCESS, TITLE
from scope.storage.history import Investigation


def print_history(console: Console, investigations: list[Investigation]) -> None:
    if not investigations:
        console.print("No saved searches.")
        return
    narrow = console.width < NARROW_WIDTH
    table = Table(box=box.SIMPLE_HEAD, pad_edge=False, header_style=TITLE)
    table.add_column("ID", justify="right", no_wrap=True)
    table.add_column("Target", overflow="fold")
    table.add_column("Found", justify="right", no_wrap=True)
    table.add_column("Date (UTC)", no_wrap=True)
    for item in investigations:
        moment = item.created_at[5:10] if narrow else item.created_at[:16].replace("T", " ")
        table.add_row(
            str(item.id),
            Text(item.username),
            Text(str(item.found), style=SUCCESS if item.found else SECONDARY),
            Text(moment, style=SECONDARY),
        )
    console.print(table)
    console.print(Text("scope show ID to open, scope rm ID to delete", style=SECONDARY))
