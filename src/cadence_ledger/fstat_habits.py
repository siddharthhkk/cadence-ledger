"""Binary habit tracking stored in a dedicated SQLite database."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path

from . import fstat_store as store

MAX_NAME_LENGTH = 40

_CREATE_HABITS = """
CREATE TABLE IF NOT EXISTS habits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  created_on TEXT NOT NULL,
  removed_on TEXT,
  position INTEGER,
  goal_linked INTEGER NOT NULL DEFAULT 0
)
"""
_CREATE_CHECKS = """
CREATE TABLE IF NOT EXISTS habit_checks (
  habit_id INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
  day TEXT NOT NULL,
  PRIMARY KEY (habit_id, day)
)
"""
_CREATE_MAIN_HABITS = """
CREATE TABLE IF NOT EXISTS main_habits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  created_on TEXT NOT NULL,
  position INTEGER
)
"""
_CREATE_MAIN_DAYS = """
CREATE TABLE IF NOT EXISTS main_habit_days (
  main_id INTEGER NOT NULL REFERENCES main_habits(id) ON DELETE CASCADE,
  day TEXT NOT NULL,
  PRIMARY KEY (main_id, day)
)
"""
_CREATE_MONTHLY_TODOS = """
CREATE TABLE IF NOT EXISTS monthly_todos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  month TEXT NOT NULL,
  name TEXT NOT NULL,
  done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)),
  position INTEGER NOT NULL DEFAULT 0
)
"""


class HabitError(Exception):
    """User-facing habit validation or operation error."""


@dataclass(frozen=True)
class Habit:
    id: int
    name: str
    created_on: date
    removed_on: date | None
    position: int = 0
    goal_linked: bool = False


@dataclass(frozen=True)
class MainHabit:
    id: int
    name: str
    created_on: date
    position: int = 0


@dataclass(frozen=True)
class MonthlyTodo:
    id: int
    month: str
    name: str
    done: bool = False
    position: int = 0

    @property
    def level(self) -> int:
        return todo_level(self.name)


@dataclass
class HabitSnapshot:
    habits: list[Habit]
    checks: set[tuple[int, date]]
    main_habits: list[MainHabit] = field(default_factory=list)
    main_checks: set[tuple[int, date]] = field(default_factory=set)
    monthly_todos: list[MonthlyTodo] = field(default_factory=list)
    goal_days: set[date] = field(default_factory=set)

    def monthly_on(self, year: int, month: int) -> list[MonthlyTodo]:
        key = month_key(year, month)
        items = [todo for todo in self.monthly_todos if todo.month == key]
        return sorted(items, key=lambda todo: (-todo.level, todo.position, todo.id))

    def monthly_progress(self, year: int, month: int) -> tuple[int, int]:
        items = self.monthly_on(year, month)
        return sum(1 for todo in items if todo.done), len(items)

    def active_on(self, day: date) -> list[Habit]:
        active = [habit for habit in self.habits if _is_active(habit, day)]
        return sorted(active, key=_habit_order)

    def habit_by_id(self, habit_id: int) -> Habit | None:
        return next((habit for habit in self.habits if habit.id == habit_id), None)

    def is_checked(self, habit_id: int, day: date) -> bool:
        habit = self.habit_by_id(habit_id)
        if habit is not None and habit.goal_linked:
            return day in self.goal_days and _is_active(habit, day)
        return (habit_id, day) in self.checks

    def done_on(self, day: date) -> tuple[int, int]:
        active = self.active_on(day)
        done = sum(1 for habit in active if self.is_checked(habit.id, day))
        return done, len(active)

    def all_done_days(self, today: date) -> set[date]:
        """Days with active regular habits where every active regular habit is done."""
        created = [habit.created_on for habit in self.habits if habit.created_on <= today]
        if not created:
            return set()
        days: set[date] = set()
        day = min(created)
        while day <= today:
            done, total = self.done_on(day)
            if total > 0 and done == total:
                days.add(day)
            day += timedelta(days=1)
        return days

    def all_done_streaks(self, today: date) -> tuple[int, int]:
        """Current and longest all-regular-habits-done streaks."""
        return _streaks(self.all_done_days(today), today)

    def month_all_done_days(self, year: int, month: int, today: date) -> int:
        """Qualifying all-regular-habits-done days in one displayed month."""
        return sum(
            1
            for day in self.all_done_days(today)
            if (day.year, day.month) == (year, month)
        )

    def main_by_id(self, main_id: int) -> MainHabit | None:
        return next((main for main in self.main_habits if main.id == main_id), None)

    def main_active_on(self, day: date) -> list[MainHabit]:
        return [main for main in self.main_habits if day >= main.created_on]

    def is_main_checked(self, main_id: int, day: date) -> bool:
        main = self.main_by_id(main_id)
        if main is None or day < main.created_on:
            return False
        return (main_id, day) in self.main_checks

    def main_month_done(self, main_id: int, year: int, month: int, today: date) -> int:
        main = self.main_by_id(main_id)
        if main is None:
            return 0
        return sum(
            1
            for checked_id, day in self.main_checks
            if checked_id == main_id
            and (day.year, day.month) == (year, month)
            and main.created_on <= day <= today
        )


def validate_name(name: str) -> str:
    if not isinstance(name, str):
        raise HabitError("Habit name must be text.")
    trimmed = name.strip()
    if not trimmed:
        raise HabitError("Habit name cannot be empty.")
    if len(trimmed) > MAX_NAME_LENGTH:
        raise HabitError(f"Habit name must be {MAX_NAME_LENGTH} characters or fewer.")
    return trimmed


def validate_todo_name(name: str) -> str:
    if not isinstance(name, str):
        raise HabitError("Goal name must be text.")
    trimmed = name.strip()
    if not trimmed:
        raise HabitError("Goal name cannot be empty.")
    if len(trimmed) > MAX_NAME_LENGTH:
        raise HabitError(f"Goal name must be {MAX_NAME_LENGTH} characters or fewer.")
    return trimmed


def todo_level(name: str) -> int:
    """Effort level from trailing exclamation marks: 0 none, 1 !, 2 !!, 3 !!!+."""
    if not isinstance(name, str):
        return 0
    trimmed = name.rstrip()
    count = len(trimmed) - len(trimmed.rstrip("!"))
    return min(3, count)


def month_key(year: int, month: int) -> str:
    try:
        first = date(int(year), int(month), 1)
    except (TypeError, ValueError) as exc:
        raise HabitError("Month is invalid.") from exc
    return f"{first.year:04d}-{first.month:02d}"


def month_label(year: int, month: int) -> str:
    first = date(int(year), int(month), 1)
    return first.strftime("%B %Y")


def _parse_month_key(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) != 7 or text[4] != "-":
        return None
    try:
        first = date.fromisoformat(f"{text}-01")
    except ValueError:
        return None
    return f"{first.year:04d}-{first.month:02d}"


def _row_position(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _is_active(habit: Habit, day: date) -> bool:
    return habit.created_on <= day and (
        habit.removed_on is None or day < habit.removed_on
    )


def _same_name(left: str, right: str) -> bool:
    return left.casefold() == right.casefold()


def _habit_order(habit: Habit) -> tuple[int, date, int]:
    return (habit.position, habit.created_on, habit.id)


def _streaks(days: set[date], today: date) -> tuple[int, int]:
    if not days:
        return (0, 0)
    cursor = today if today in days else today - timedelta(days=1)
    current = 0
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)
    longest = run = 0
    previous: date | None = None
    for day in sorted(days):
        consecutive = previous is not None and day - previous == timedelta(days=1)
        run = run + 1 if consecutive else 1
        longest = max(longest, run)
        previous = day
    return (current, longest)


def _habit_from_row(
    row: tuple | sqlite3.Row | None,
    position: int = 0,
    goal_linked: bool = False,
) -> Habit | None:
    if row is None or row[1] is None:
        return None
    try:
        habit_id = int(row[0])
    except (TypeError, ValueError):
        return None
    created_on = store.parse_date(row[2])
    removed_on = None if row[3] is None else store.parse_date(row[3])
    if created_on is None or (row[3] is not None and removed_on is None):
        return None
    return Habit(
        habit_id, str(row[1]), created_on, removed_on, position, bool(goal_linked)
    )


def _main_row(row: tuple | sqlite3.Row | None) -> tuple[int, str, date] | None:
    if row is None or len(row) < 3 or row[1] is None:
        return None
    try:
        main_id = int(row[0])
    except (TypeError, ValueError):
        return None
    try:
        name = validate_name(row[1])
    except HabitError:
        return None
    created_on = store.parse_date(row[2])
    if created_on is None:
        return None
    return main_id, name, created_on


def _main_from_row(row: tuple | sqlite3.Row | None, position: int = 0) -> MainHabit | None:
    parsed = _main_row(row)
    if parsed is None:
        return None
    if len(row) > 3:
        raw_position = _row_position(row[3])
        if raw_position is not None:
            position = raw_position
    main_id, name, created_on = parsed
    return MainHabit(main_id, name, created_on, position)


def _monthly_from_row(row: tuple | sqlite3.Row | None) -> MonthlyTodo | None:
    if row is None or len(row) < 5 or row[2] is None:
        return None
    try:
        todo_id = int(row[0])
    except (TypeError, ValueError):
        return None
    month = _parse_month_key(row[1])
    if month is None:
        return None
    try:
        name = validate_todo_name(str(row[2]))
    except HabitError:
        return None
    try:
        done = bool(int(row[3]))
    except (TypeError, ValueError):
        return None
    raw_position = _row_position(row[4])
    position = -1 if raw_position is None else raw_position
    return MonthlyTodo(todo_id, month, name, done, position)


def _periods_overlap(left: Habit, right: Habit) -> bool:
    if left.removed_on is not None and left.created_on >= left.removed_on:
        return False
    if right.removed_on is not None and right.created_on >= right.removed_on:
        return False
    left_before_right_end = right.removed_on is None or left.created_on < right.removed_on
    right_before_left_end = left.removed_on is None or right.created_on < left.removed_on
    return left_before_right_end and right_before_left_end


def _migrate_legacy_main(conn: sqlite3.Connection) -> None:
    tables = store.table_names(conn)
    if "main_habit" not in tables:
        return
    existing = conn.execute("SELECT COUNT(*) FROM main_habits").fetchone()[0]
    if existing:
        return
    row = conn.execute(
        "SELECT id, name, created_on FROM main_habit WHERE id = 1"
    ).fetchone()
    parsed = _main_row(row)
    if parsed is None:
        return
    _legacy_id, name, created_on = parsed
    position = int(
        conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM main_habits").fetchone()[0]
    )
    cursor = conn.execute(
        "INSERT INTO main_habits (name, created_on, position) VALUES (?, ?, ?)",
        (name, created_on.isoformat(), position),
    )
    new_id = int(cursor.lastrowid)
    if "main_habit_checks" in tables:
        for (raw_day,) in conn.execute("SELECT day FROM main_habit_checks"):
            day = store.parse_date(raw_day)
            if day is not None and day >= created_on:
                conn.execute(
                    "INSERT OR IGNORE INTO main_habit_days (main_id, day) VALUES (?, ?)",
                    (new_id, day.isoformat()),
                )


def _migrate_schema(conn: sqlite3.Connection) -> None:
    columns = {row[1] for row in conn.execute("PRAGMA table_info(habits)")}
    if "position" not in columns:
        conn.execute("ALTER TABLE habits ADD COLUMN position INTEGER")
    if "goal_linked" not in columns:
        conn.execute(
            "ALTER TABLE habits ADD COLUMN goal_linked INTEGER NOT NULL DEFAULT 0"
        )
    next_position = conn.execute(
        "SELECT COALESCE(MAX(position), -1) + 1 FROM habits"
    ).fetchone()[0]
    for (habit_id,) in conn.execute(
        "SELECT id FROM habits WHERE position IS NULL ORDER BY created_on, id"
    ):
        conn.execute(
            "UPDATE habits SET position = ? WHERE id = ?",
            (next_position, habit_id),
        )
        next_position += 1
    linked_rows = conn.execute(
        "SELECT id FROM habits WHERE goal_linked = 1 AND removed_on IS NULL "
        "ORDER BY position, id"
    ).fetchall()
    if len(linked_rows) > 1:
        keep_id = int(linked_rows[0][0])
        conn.execute(
            "UPDATE habits SET goal_linked = 0 WHERE goal_linked = 1 "
            "AND removed_on IS NULL AND id != ?",
            (keep_id,),
        )
    _migrate_legacy_main(conn)


_SCHEMA_STATEMENTS = (
    _CREATE_HABITS,
    _CREATE_CHECKS,
    _CREATE_MAIN_HABITS,
    _CREATE_MAIN_DAYS,
    _CREATE_MONTHLY_TODOS,
)


@contextmanager
def _write_connection(path: Path) -> Iterator[sqlite3.Connection]:
    with store.write_connection(
        path, *_SCHEMA_STATEMENTS, migrate=_migrate_schema
    ) as conn:
        yield conn


def _require_habit(conn: sqlite3.Connection, habit_id: int) -> Habit:
    row = conn.execute(
        "SELECT id, name, created_on, removed_on, position, goal_linked "
        "FROM habits WHERE id = ?",
        (habit_id,),
    ).fetchone()
    if row is None:
        raise HabitError("Habit does not exist.")
    position = _row_position(row[4])
    goal_linked = bool(row[5]) if len(row) > 5 else False
    habit = _habit_from_row(row, 0 if position is None else position, goal_linked)
    if habit is None:
        raise HabitError("Habit data is invalid.")
    return habit


def _snapshot_from_conn(conn: sqlite3.Connection) -> HabitSnapshot:
    tables = store.table_names(conn)
    habits: list[Habit] = []
    if "habits" in tables:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(habits)")}
        has_position = "position" in columns
        has_goal_linked = "goal_linked" in columns
        columns_sql = "id, name, created_on, removed_on"
        if has_position:
            columns_sql += ", position"
        if has_goal_linked:
            columns_sql += ", goal_linked"
        entries: list[tuple[tuple[bool, int, date, int], Habit]] = []
        for row in conn.execute(f"SELECT {columns_sql} FROM habits"):
            raw_position = _row_position(row[4]) if has_position else None
            goal_index = 4 + (1 if has_position else 0)
            goal_linked = bool(row[goal_index]) if has_goal_linked else False
            position = 0 if raw_position is None else raw_position
            habit = _habit_from_row(row, position, goal_linked)
            if habit is not None:
                key = (raw_position is None, position, habit.created_on, habit.id)
                entries.append((key, habit))
        entries.sort(key=lambda entry: entry[0])
        next_position = max(
            (habit.position for key, habit in entries if not key[0]), default=-1
        ) + 1
        for key, habit in entries:
            if key[0]:
                habit = replace(habit, position=next_position)
                next_position += 1
            habits.append(habit)

    checks: set[tuple[int, date]] = set()
    if "habit_checks" in tables:
        known_ids = {habit.id for habit in habits}
        for raw_id, raw_day in conn.execute(
            "SELECT habit_id, day FROM habit_checks"
        ).fetchall():
            try:
                habit_id = int(raw_id)
            except (TypeError, ValueError):
                continue
            day = store.parse_date(raw_day)
            if day is not None and habit_id in known_ids:
                checks.add((habit_id, day))

    main_habits: list[MainHabit] = []
    main_checks: set[tuple[int, date]] = set()
    if "main_habits" in tables:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(main_habits)")}
        select_sql = "id, name, created_on" + (
            ", position" if "position" in columns else ""
        )
        entries: list[tuple[tuple[bool, int, date, int], MainHabit]] = []
        has_position = "position" in columns
        for row in conn.execute(f"SELECT {select_sql} FROM main_habits"):
            raw_position = _row_position(row[3]) if has_position else None
            position_missing = (not has_position) or raw_position is None
            position = 0 if raw_position is None else raw_position
            main = _main_from_row(row, position)
            if main is not None:
                key = (position_missing, position, main.created_on, main.id)
                entries.append((key, main))
        entries.sort(key=lambda entry: entry[0])
        next_position = max(
            (main.position for key, main in entries if not key[0]), default=-1
        ) + 1
        for key, main in entries:
            if key[0]:
                main = replace(main, position=next_position)
                next_position += 1
            main_habits.append(main)
        if "main_habit_days" in tables and main_habits:
            known_main_ids = {main.id for main in main_habits}
            for raw_id, raw_day in conn.execute(
                "SELECT main_id, day FROM main_habit_days"
            ):
                try:
                    main_id = int(raw_id)
                except (TypeError, ValueError):
                    continue
                day = store.parse_date(raw_day)
                if main_id in known_main_ids and day is not None:
                    main_checks.add((main_id, day))
    elif "main_habit" in tables:
        legacy = _main_from_row(
            conn.execute(
                "SELECT id, name, created_on FROM main_habit WHERE id = 1"
            ).fetchone()
        )
        if legacy is not None:
            main_habits.append(legacy)
            if "main_habit_checks" in tables:
                for (raw_day,) in conn.execute("SELECT day FROM main_habit_checks"):
                    day = store.parse_date(raw_day)
                    if day is not None and day >= legacy.created_on:
                        main_checks.add((legacy.id, day))
    monthly_todos: list[MonthlyTodo] = []
    if "monthly_todos" in tables:
        for row in conn.execute(
            "SELECT id, month, name, done, position FROM monthly_todos"
        ):
            todo = _monthly_from_row(row)
            if todo is not None:
                monthly_todos.append(todo)
        monthly_todos.sort(
            key=lambda todo: (todo.month, todo.position, todo.id)
        )
    return HabitSnapshot(
        habits=habits,
        checks=checks,
        main_habits=main_habits,
        main_checks=main_checks,
        monthly_todos=monthly_todos,
    )


def load_snapshot(db_path: Path | None = None) -> HabitSnapshot:
    path = store.resolve_path(db_path)
    with store.read_connection(path) as conn:
        if conn is None:
            return HabitSnapshot(habits=[], checks=set())
        return _snapshot_from_conn(conn)


def add_habit(name: str, today: date, db_path: Path | None = None) -> Habit:
    trimmed = validate_name(name)
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        rows = conn.execute(
            "SELECT id, name FROM habits WHERE created_on <= ? "
            "AND (removed_on IS NULL OR removed_on > ?)",
            (today.isoformat(), today.isoformat()),
        ).fetchall()
        if any(
            other is not None and _same_name(str(other), trimmed)
            for _id, other in rows
        ):
            raise HabitError(f"An active habit named '{trimmed}' already exists.")
        position = int(
            conn.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 FROM habits"
            ).fetchone()[0]
        )
        cursor = conn.execute(
            "INSERT INTO habits (name, created_on, removed_on, position) "
            "VALUES (?, ?, NULL, ?)",
            (trimmed, today.isoformat(), position),
        )
        return Habit(int(cursor.lastrowid), trimmed, today, None, position)


def reorder_habits(ordered_ids: list[int], db_path: Path | None = None) -> None:
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        ordered = list(ordered_ids)
        rows = conn.execute(
            "SELECT id, name, created_on, removed_on FROM habits"
        ).fetchall()
        known = {
            int(row[0])
            for row in rows
            if _habit_from_row(row) is not None
        }
        if not store.is_permutation(ordered, known):
            raise HabitError("Reorder must list every habit exactly once.")
        for position, habit_id in enumerate(ordered):
            conn.execute(
                "UPDATE habits SET position = ? WHERE id = ?",
                (position, habit_id),
            )


def rename_habit(habit_id: int, name: str, db_path: Path | None = None) -> None:
    trimmed = validate_name(name)
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        target = _require_habit(conn, habit_id)
        rows = conn.execute(
            "SELECT id, name, created_on, removed_on FROM habits WHERE id != ?",
            (habit_id,),
        ).fetchall()
        for row in rows:
            other = _habit_from_row(row)
            if (
                other is not None
                and _same_name(other.name, trimmed)
                and _periods_overlap(target, other)
            ):
                raise HabitError(
                    f"A habit named '{trimmed}' already exists during an overlapping period."
                )
        conn.execute("UPDATE habits SET name = ? WHERE id = ?", (trimmed, habit_id))


def remove_habit(habit_id: int, today: date, db_path: Path | None = None) -> None:
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        row = conn.execute(
            "SELECT removed_on FROM habits WHERE id = ?", (habit_id,)
        ).fetchone()
        if row is None:
            raise HabitError("Habit does not exist.")
        if row[0] is None:
            conn.execute(
                "UPDATE habits SET removed_on = ? WHERE id = ?",
                (today.isoformat(), habit_id),
            )
        conn.execute(
            "DELETE FROM habit_checks WHERE habit_id = ? AND day >= ?",
            (habit_id, today.isoformat()),
        )


def set_goal_linked(
    habit_id: int, linked: bool, db_path: Path | None = None
) -> None:
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        _require_habit(conn, habit_id)
        if linked:
            other = conn.execute(
                "SELECT name FROM habits WHERE goal_linked = 1 AND id != ? "
                "AND removed_on IS NULL ORDER BY position, id LIMIT 1",
                (habit_id,),
            ).fetchone()
            if other is not None and other[0] is not None:
                raise HabitError(
                    f"Only one habit can link to the daily goal — unlink '{other[0]}' first (g)."
                )
        conn.execute(
            "UPDATE habits SET goal_linked = ? WHERE id = ?",
            (1 if linked else 0, habit_id),
        )


def set_checked(
    habit_id: int,
    day: date,
    checked: bool,
    today: date,
    db_path: Path | None = None,
) -> None:
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        habit = _require_habit(conn, habit_id)
        if habit.goal_linked:
            raise HabitError(
                "Habit is linked to the daily goal — unlink it before checking manually."
            )
        if not _is_active(habit, day):
            raise HabitError("Habit is not active on that day.")
        if day > today:
            raise HabitError("Cannot change a future day.")
        day_text = day.isoformat()
        if checked:
            conn.execute(
                "INSERT OR IGNORE INTO habit_checks (habit_id, day) VALUES (?, ?)",
                (habit_id, day_text),
            )
        else:
            conn.execute(
                "DELETE FROM habit_checks WHERE habit_id = ? AND day = ?",
                (habit_id, day_text),
            )



def add_main_habit(name: str, today: date, db_path: Path | None = None) -> MainHabit:
    trimmed = validate_name(name)
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        rows = conn.execute("SELECT name FROM main_habits").fetchall()
        if any(
            row[0] is not None and _same_name(str(row[0]), trimmed)
            for row in rows
        ):
            raise HabitError(f"A main habit named '{trimmed}' already exists.")
        position = int(
            conn.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 FROM main_habits"
            ).fetchone()[0]
        )
        cursor = conn.execute(
            "INSERT INTO main_habits (name, created_on, position) VALUES (?, ?, ?)",
            (trimmed, today.isoformat(), position),
        )
        return MainHabit(int(cursor.lastrowid), trimmed, today, position)


def rename_main_habit(
    main_id: int, name: str, db_path: Path | None = None
) -> None:
    trimmed = validate_name(name)
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        row = conn.execute(
            "SELECT id, name, created_on FROM main_habits WHERE id = ?",
            (main_id,),
        ).fetchone()
        if row is None:
            raise HabitError("Main habit does not exist.")
        if _main_row(row) is None:
            raise HabitError("Main habit data is invalid.")
        rows = conn.execute(
            "SELECT name FROM main_habits WHERE id != ?", (main_id,)
        ).fetchall()
        if any(
            other is not None and _same_name(str(other), trimmed)
            for (other,) in rows
        ):
            raise HabitError(f"A main habit named '{trimmed}' already exists.")
        conn.execute(
            "UPDATE main_habits SET name = ? WHERE id = ?", (trimmed, main_id)
        )


def set_main_checked(
    main_id: int,
    day: date,
    checked: bool,
    today: date,
    db_path: Path | None = None,
) -> None:
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        row = conn.execute(
            "SELECT id, name, created_on FROM main_habits WHERE id = ?",
            (main_id,),
        ).fetchone()
        if row is None:
            raise HabitError("Main habit does not exist.")
        parsed = _main_row(row)
        if parsed is None:
            raise HabitError("Main habit data is invalid.")
        created_on = parsed[2]
        if day < created_on:
            raise HabitError("Main habit is not active on that day.")
        if day > today:
            raise HabitError("Cannot change a future day.")
        if checked:
            conn.execute(
                "INSERT OR IGNORE INTO main_habit_days (main_id, day) VALUES (?, ?)",
                (main_id, day.isoformat()),
            )
        else:
            conn.execute(
                "DELETE FROM main_habit_days WHERE main_id = ? AND day = ?",
                (main_id, day.isoformat()),
            )


def _require_monthly_todo(
    conn: sqlite3.Connection, todo_id: int
) -> MonthlyTodo:
    row = conn.execute(
        "SELECT id, month, name, done, position FROM monthly_todos WHERE id = ?",
        (todo_id,),
    ).fetchone()
    if row is None:
        raise HabitError("Goal does not exist.")
    todo = _monthly_from_row(row)
    if todo is None:
        raise HabitError("Goal data is invalid.")
    return todo


def add_monthly_todo(
    year: int,
    month: int,
    name: str,
    db_path: Path | None = None,
) -> MonthlyTodo:
    trimmed = validate_todo_name(name)
    key = month_key(year, month)
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        rows = conn.execute(
            "SELECT name FROM monthly_todos WHERE month = ?", (key,)
        ).fetchall()
        if any(
            row[0] is not None and _same_name(str(row[0]), trimmed)
            for row in rows
        ):
            raise HabitError(
                f"A monthly goal named '{trimmed}' already exists for "
                f"{month_label(year, month)}."
            )
        position = int(
            conn.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 FROM monthly_todos "
                "WHERE month = ?",
                (key,),
            ).fetchone()[0]
        )
        cursor = conn.execute(
            "INSERT INTO monthly_todos (month, name, done, position) "
            "VALUES (?, ?, 0, ?)",
            (key, trimmed, position),
        )
        return MonthlyTodo(int(cursor.lastrowid), key, trimmed, False, position)


def rename_monthly_todo(
    todo_id: int,
    name: str,
    db_path: Path | None = None,
) -> None:
    trimmed = validate_todo_name(name)
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        todo = _require_monthly_todo(conn, todo_id)
        rows = conn.execute(
            "SELECT name FROM monthly_todos WHERE month = ? AND id != ?",
            (todo.month, todo_id),
        ).fetchall()
        if any(
            row[0] is not None and _same_name(str(row[0]), trimmed)
            for row in rows
        ):
            year, month = todo.month.split("-")
            raise HabitError(
                f"A monthly goal named '{trimmed}' already exists for "
                f"{month_label(int(year), int(month))}."
            )
        conn.execute(
            "UPDATE monthly_todos SET name = ? WHERE id = ?",
            (trimmed, todo_id),
        )


def remove_monthly_todo(
    todo_id: int,
    db_path: Path | None = None,
) -> None:
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        _require_monthly_todo(conn, todo_id)
        conn.execute("DELETE FROM monthly_todos WHERE id = ?", (todo_id,))


def set_monthly_todo_done(
    todo_id: int,
    done: bool,
    db_path: Path | None = None,
) -> None:
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        _require_monthly_todo(conn, todo_id)
        conn.execute(
            "UPDATE monthly_todos SET done = ? WHERE id = ?",
            (1 if done else 0, todo_id),
        )


def reorder_monthly_todos(
    year: int,
    month: int,
    ordered_ids: list[int],
    db_path: Path | None = None,
) -> None:
    key = month_key(year, month)
    path = store.resolve_path(db_path)
    with _write_connection(path) as conn:
        known = {
            int(row[0])
            for row in conn.execute(
                "SELECT id FROM monthly_todos WHERE month = ?", (key,)
            )
        }
        ordered = list(ordered_ids)
        if not store.is_permutation(ordered, known):
            raise HabitError("Reorder must list every monthly goal exactly once.")
        for position, todo_id in enumerate(ordered):
            conn.execute(
                "UPDATE monthly_todos SET position = ? WHERE id = ? AND month = ?",
                (position, todo_id, key),
            )
