import json
import logging
from pathlib import Path

from scope.models import utc_now


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {"time": utc_now(), "level": record.levelname, "event": record.getMessage()}
        for key in ("platform", "outcome"):
            if hasattr(record, key):
                entry[key] = getattr(record, key)
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def configure_logging(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(directory / "scope.log", encoding="utf-8")
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("scope")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
