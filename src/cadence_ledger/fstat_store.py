"""Shared SQLite storage seam for the habits.db sidecar tables."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

DB_PATH = Path.home() / ".local/share/cadence-ledger/habits.db"
TIMEOUT = 2.0


def resolve_path(db_path: Path | None = None) -> Path:
    return Path(db_path) if db_path is not None else DB_PATH


def parse_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def table_names(conn: sqlite3.Connection) -> set[str]:
    return {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }


@contextmanager
def read_connection(path: Path) -> Iterator[sqlite3.Connection | None]:
    if not path.exists():
        yield None
        return
    conn = sqlite3.connect(
        f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=TIMEOUT
    )
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
    finally:
        conn.close()


@contextmanager
def write_connection(
    path: Path,
    *create_statements: str,
    migrate: Callable[[sqlite3.Connection], None] | None = None,
) -> Iterator[sqlite3.Connection]:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=TIMEOUT, isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN IMMEDIATE")
        for statement in create_statements:
            conn.execute(statement)
        if migrate is not None:
            migrate(conn)
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def is_permutation(ordered_ids: list[int], known: set[int]) -> bool:
    if len(ordered_ids) != len(known):
        return False
    seen: set[int] = set()
    for item_id in ordered_ids:
        if (
            not isinstance(item_id, int)
            or isinstance(item_id, bool)
            or item_id not in known
            or item_id in seen
        ):
            return False
        seen.add(item_id)
    return True
