"""Per-day one-off tasks stored in habits.db; unfinished tasks move to today."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import fstat_store as store

MAX_NAME_LENGTH = 40

_CREATE_DAILY_TODOS = """
CREATE TABLE IF NOT EXISTS daily_todos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL,
  name TEXT NOT NULL,
  done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)),
  position INTEGER NOT NULL DEFAULT 0,
  carried INTEGER NOT NULL DEFAULT 0 CHECK (carried IN (0, 1))
)
"""


class DailyError(Exception):
    """User-facing daily-task validation or operation error."""


@dataclass(frozen=True)
class DailyTask:
    id: int
    day: date
    name: str
    done: bool = False
    position: int = 0
    carried: bool = False


@dataclass
class DailySnapshot:
    tasks: list[DailyTask] = field(default_factory=list)

    def on(self, day: date) -> list[DailyTask]:
        items = [task for task in self.tasks if task.day == day]
        items.sort(key=lambda task: (task.position, task.id))
        return items


def validate_name(name: str) -> str:
    if not isinstance(name, str):
        raise DailyError("Task name must be text.")
    trimmed = name.strip()
    if not trimmed:
        raise DailyError("Task name cannot be empty.")
    if len(trimmed) > MAX_NAME_LENGTH:
        raise DailyError(
            f"Task name must be {MAX_NAME_LENGTH} characters or fewer."
        )
    return trimmed


def _task_from_row(row: tuple | sqlite3.Row | None) -> DailyTask | None:
    if row is None or len(row) < 6:
        return None
    try:
        task_id = int(row[0])
    except (TypeError, ValueError):
        return None
    day = store.parse_date(row[1])
    if day is None:
        return None
    try:
        name = validate_name(str(row[2]))
    except DailyError:
        return None
    try:
        done = bool(int(row[3]))
        position = int(row[4])
        carried = bool(int(row[5]))
    except (TypeError, ValueError):
        return None
    return DailyTask(task_id, day, name, done, position, carried)


def _require_task(conn: sqlite3.Connection, task_id: int) -> DailyTask:
    row = conn.execute(
        "SELECT id, day, name, done, position, carried FROM daily_todos WHERE id = ?",
        (task_id,),
    ).fetchone()
    if row is None:
        raise DailyError("Task does not exist.")
    task = _task_from_row(row)
    if task is None:
        raise DailyError("Task data is invalid.")
    return task


def load_snapshot(db_path: Path | None = None) -> DailySnapshot:
    path = store.resolve_path(db_path)
    with store.read_connection(path) as conn:
        if conn is None or "daily_todos" not in store.table_names(conn):
            return DailySnapshot()
        tasks: list[DailyTask] = []
        for row in conn.execute(
            "SELECT id, day, name, done, position, carried FROM daily_todos "
            "ORDER BY day, position, id"
        ):
            task = _task_from_row(row)
            if task is not None:
                tasks.append(task)
        return DailySnapshot(tasks=tasks)


def add_task(day: date, name: str, db_path: Path | None = None) -> DailyTask:
    trimmed = validate_name(name)
    path = store.resolve_path(db_path)
    with store.write_connection(path, _CREATE_DAILY_TODOS) as conn:
        position = int(
            conn.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 FROM daily_todos WHERE day = ?",
                (day.isoformat(),),
            ).fetchone()[0]
        )
        cursor = conn.execute(
            "INSERT INTO daily_todos (day, name, done, position, carried) "
            "VALUES (?, ?, 0, ?, 0)",
            (day.isoformat(), trimmed, position),
        )
        return DailyTask(int(cursor.lastrowid), day, trimmed, False, position, False)


def rename_task(task_id: int, name: str, db_path: Path | None = None) -> None:
    trimmed = validate_name(name)
    path = store.resolve_path(db_path)
    with store.write_connection(path, _CREATE_DAILY_TODOS) as conn:
        _require_task(conn, task_id)
        conn.execute(
            "UPDATE daily_todos SET name = ? WHERE id = ?", (trimmed, task_id)
        )


def remove_task(task_id: int, db_path: Path | None = None) -> None:
    path = store.resolve_path(db_path)
    with store.write_connection(path, _CREATE_DAILY_TODOS) as conn:
        _require_task(conn, task_id)
        conn.execute("DELETE FROM daily_todos WHERE id = ?", (task_id,))


def set_done(task_id: int, done: bool, db_path: Path | None = None) -> None:
    path = store.resolve_path(db_path)
    with store.write_connection(path, _CREATE_DAILY_TODOS) as conn:
        _require_task(conn, task_id)
        conn.execute(
            "UPDATE daily_todos SET done = ? WHERE id = ?",
            (1 if done else 0, task_id),
        )


def reorder_tasks(
    day: date, ordered_ids: list[int], db_path: Path | None = None
) -> None:
    path = store.resolve_path(db_path)
    with store.write_connection(path, _CREATE_DAILY_TODOS) as conn:
        known = {
            int(row[0])
            for row in conn.execute(
                "SELECT id FROM daily_todos WHERE day = ?", (day.isoformat(),)
            )
        }
        ordered = list(ordered_ids)
        if not store.is_permutation(ordered, known):
            raise DailyError("Reorder must list every task exactly once.")
        for position, task_id in enumerate(ordered):
            conn.execute(
                "UPDATE daily_todos SET position = ? WHERE id = ? AND day = ?",
                (position, task_id, day.isoformat()),
            )


def rollover(today: date, db_path: Path | None = None) -> int:
    """Move unfinished tasks from earlier days to today, marking them carried.

    Tasks from skipped days land directly on today with no intermediate copies;
    completed tasks stay on the day they were completed. Moved tasks append
    after today's existing tasks in (day, position, id) order.
    """
    path = store.resolve_path(db_path)
    today_text = today.isoformat()
    with store.read_connection(path) as ro:
        if ro is None or "daily_todos" not in store.table_names(ro):
            return 0
        pending = ro.execute(
            "SELECT 1 FROM daily_todos WHERE done = 0 AND day < ? LIMIT 1",
            (today_text,),
        ).fetchone()
    if pending is None:
        return 0
    with store.write_connection(path, _CREATE_DAILY_TODOS) as conn:
        rows = conn.execute(
            "SELECT id FROM daily_todos WHERE done = 0 AND day < ? "
            "ORDER BY day, position, id",
            (today_text,),
        ).fetchall()
        if not rows:
            return 0
        next_position = int(
            conn.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 FROM daily_todos WHERE day = ?",
                (today_text,),
            ).fetchone()[0]
        )
        for offset, (task_id,) in enumerate(rows):
            conn.execute(
                "UPDATE daily_todos SET day = ?, carried = 1, position = ? WHERE id = ?",
                (today_text, next_position + offset, int(task_id)),
            )
        return len(rows)
