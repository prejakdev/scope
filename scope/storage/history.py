import json
import sqlite3
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from importlib import resources
from pathlib import Path

from scope.models import Outcome, Result, utc_now

DATABASE = "scope.db"


@dataclass(frozen=True, slots=True)
class Investigation:
    id: int
    username: str
    created_at: str
    interrupted: bool
    found: int
    queried: int


SELECT = """
SELECT i.id, i.username, i.created_at, i.interrupted,
       COALESCE(SUM(r.status = 'FOUND'), 0), COUNT(r.platform_id)
FROM investigations i LEFT JOIN results r ON r.investigation_id = i.id
"""


class History:
    def __init__(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self._database = sqlite3.connect(directory / DATABASE)
        self._database.execute("PRAGMA foreign_keys = ON")
        self._database.execute("PRAGMA secure_delete = ON")
        schema = resources.files("scope").joinpath("storage", "schema.sql")
        self._database.executescript(schema.read_text("utf-8"))

    def __enter__(self) -> "History":
        return self

    def __exit__(self, *_: object) -> None:
        self._database.close()

    def save(self, username: str, results: Sequence[Result], interrupted: bool = False) -> int:
        with self._database:
            cursor = self._database.execute(
                "INSERT INTO investigations (username, created_at, interrupted) VALUES (?, ?, ?)",
                (username, utc_now(), interrupted),
            )
            self._database.executemany(
                "INSERT INTO results VALUES (?, ?, ?, ?)",
                [
                    (cursor.lastrowid, item.platform_id, item.status, json.dumps(asdict(item)))
                    for item in results
                ],
            )
        return cursor.lastrowid

    def recent(self, limit: int = 20) -> list[Investigation]:
        rows = self._database.execute(
            f"{SELECT} GROUP BY i.id ORDER BY i.id DESC LIMIT ?", (limit,)
        )
        return [self._investigation(row) for row in rows]

    def get(self, investigation_id: int) -> Investigation | None:
        row = self._database.execute(
            f"{SELECT} WHERE i.id = ? GROUP BY i.id", (investigation_id,)
        ).fetchone()
        return self._investigation(row) if row else None

    def results(self, investigation_id: int) -> list[Result]:
        rows = self._database.execute(
            "SELECT payload FROM results WHERE investigation_id = ?", (investigation_id,)
        )
        items = []
        for (payload,) in rows:
            values = json.loads(payload)
            values["status"] = Outcome(values["status"])
            items.append(Result(**values))
        return items

    def has_username(self, username: str) -> bool:
        query = "SELECT 1 FROM investigations WHERE username = ? LIMIT 1"
        return self._database.execute(query, (username,)).fetchone() is not None

    def delete(self, investigation_id: int) -> bool:
        with self._database:
            cursor = self._database.execute(
                "DELETE FROM investigations WHERE id = ?", (investigation_id,)
            )
        return cursor.rowcount > 0

    def clear(self) -> int:
        with self._database:
            return self._database.execute("DELETE FROM investigations").rowcount

    @staticmethod
    def _investigation(row: tuple) -> Investigation:
        identifier, username, created_at, interrupted, found, queried = row
        return Investigation(identifier, username, created_at, bool(interrupted), found, queried)
