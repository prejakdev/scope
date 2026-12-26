from rich.console import Console

from scope.models import Outcome
from scope.providers.registry import Status

NARROW_WIDTH = 60

TITLE = "bold"
SECONDARY = "bright_black"
SUCCESS = "green"
FAILURE = "bold red"

STATUS_STYLES = {status: SECONDARY for status in Status} | {Status.IMPLEMENTED: SUCCESS}

OUTCOME_STYLES = {
    Outcome.FOUND: SUCCESS,
    Outcome.NOT_FOUND: SECONDARY,
    Outcome.INCONCLUSIVE: TITLE,
    Outcome.ERROR: FAILURE,
    Outcome.SKIPPED: SECONDARY,
}


def build_console(stderr: bool = False) -> Console:
    return Console(stderr=stderr, highlight=False)
