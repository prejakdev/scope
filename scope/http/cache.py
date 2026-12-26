import json
import logging
import sqlite3
import time
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path

from scope.models import Outcome, Result

CACHEABLE = {Outcome.FOUND, Outcome.NOT_FOUND}
logger = logging.getLogger("scope")


class ResultCache:
    def __init__(self, path: Path, ttl: int, clock: Callable[[], float] = time.time) -> None:
        self._ttl = ttl
        self._clock = clock
        self._database: sqlite3.Connection | None = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._database = sqlite3.connect(path, timeout=5)
            self._database.execute("PRAGMA secure_delete = ON")
            with self._database:
                self._database.execute(
                    "CREATE TABLE IF NOT EXISTS results "
                    "(platform TEXT, username TEXT, stored REAL, payload TEXT, "
                    "PRIMARY KEY (platform, username))"
                )
                self._database.execute("DELETE FROM results WHERE stored <= ?", (clock() - ttl,))
        except (OSError, sqlite3.Error):
            logger.exception("cache unavailable")

    def get(self, platform_id: str, username: str) -> Result | None:
        if self._database is None:
            return None
        try:
            row = self._database.execute(
                "SELECT stored, payload FROM results WHERE platform = ? AND username = ?",
                (platform_id, username),
            ).fetchone()
            if row is None or self._clock() - row[0] >= self._ttl:
                return None
            values = json.loads(row[1])
            values["status"] = Outcome(values["status"])
            return replace(Result(**values), cached=True)
        except (sqlite3.Error, ValueError, TypeError, KeyError):
            logger.exception("cache read failed")
            return None

    def put(self, result: Result) -> None:
        if result.status not in CACHEABLE:
            return
        self._write(
            "INSERT OR REPLACE INTO results VALUES (?, ?, ?, ?)",
            (result.platform_id, result.username, self._clock(), json.dumps(asdict(result))),
        )

    def forget(self, username: str | None = None) -> bool:
        if username is None:
            return self._write("DELETE FROM results", ())
        return self._write("DELETE FROM results WHERE username = ?", (username,))

    def close(self) -> None:
        if self._database is not None:
            self._database.close()

    def _write(self, statement: str, values: tuple) -> bool:
        if self._database is None:
            return False
        try:
            with self._database:
                self._database.execute(statement, values)
        except sqlite3.Error:
            logger.exception("cache write failed")
            return False
        return True
