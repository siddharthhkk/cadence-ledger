"""Atomic writes and stats for the focus history SQLite database."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from . import fstat_config

SESSION_TYPES = ("Work", "Short Break", "Long Break")
WORK_TYPES_SQL = "('Work', 'Stopwatch')"

_SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        end_time TEXT NOT NULL,
        planned_duration INTEGER NOT NULL,
        completed_duration INTEGER NOT NULL,
        session_type TEXT NOT NULL,
        is_completed BOOLEAN NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS session_meta (
        history_id INTEGER PRIMARY KEY,
        label TEXT NOT NULL DEFAULT '',
        started_at TEXT,
        source TEXT NOT NULL DEFAULT 'stopwatch'
    )""",
    """CREATE TABLE IF NOT EXISTS day_meta (
        day TEXT PRIMARY KEY,
        goal_minutes INTEGER NOT NULL
    )""",
)


@dataclass(frozen=True)
class FocusStats:
    today_saved_secs: int = 0
    today_sessions: int = 0
    alltime_saved_secs: int = 0
    streak: int = 0


def _resolve_path(db_path: Path | None) -> Path:
    return Path(db_path) if db_path is not None else fstat_config.HISTORY_DB_PATH


def ensure_schema(db_path: Path | None = None) -> Path:
    path = _resolve_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=2.0, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        for statement in _SCHEMA_STATEMENTS:
            conn.execute(statement)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(session_meta)")}
        if "source" not in columns:
            conn.execute(
                "ALTER TABLE session_meta ADD COLUMN source TEXT NOT NULL DEFAULT 'stopwatch'"
            )
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    return path


def _local_ts(epoch: int) -> str:
    return datetime.fromtimestamp(int(epoch)).strftime("%Y-%m-%d %H:%M:%S")


def record_session(
    *,
    session_type: str,
    planned_duration: int,
    completed_duration: int,
    end_epoch: int,
    is_completed: bool = True,
    label: str | None = None,
    started_at_epoch: int | None = None,
    source: str = "stopwatch",
    daily_goal_minutes: int | None = None,
    db_path: Path | None = None,
) -> int:
    """Atomically save a session, its metadata, and goal snapshot."""
    if session_type not in SESSION_TYPES:
        raise ValueError(f"Unsupported session type: {session_type}")
    if source not in ("stopwatch", "pomodoro"):
        raise ValueError(f"Unsupported session source: {source}")
    for name, value in (
        ("planned_duration", planned_duration),
        ("completed_duration", completed_duration),
        ("end_epoch", end_epoch),
    ):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    if started_at_epoch is not None and (
        not isinstance(started_at_epoch, int)
        or isinstance(started_at_epoch, bool)
        or started_at_epoch < 0
    ):
        raise ValueError("started_at_epoch must be a non-negative integer")
    goal_value = None
    if daily_goal_minutes is not None:
        goal_value = fstat_config.validate_daily_goal(daily_goal_minutes)

    path = ensure_schema(db_path)
    end_dt = datetime.fromtimestamp(int(end_epoch))
    end_time = _local_ts(end_epoch)
    today_day = end_dt.strftime("%Y-%m-%d")
    conn = sqlite3.connect(path, timeout=2.0, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.execute(
            "INSERT INTO history "
            "(end_time, planned_duration, completed_duration, session_type, is_completed) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                end_time,
                planned_duration,
                completed_duration,
                session_type,
                1 if is_completed else 0,
            ),
        )
        history_id = int(cursor.lastrowid)
        start_epoch = (
            started_at_epoch
            if started_at_epoch is not None
            else max(0, int(end_epoch) - completed_duration)
        )
        conn.execute(
            "INSERT INTO session_meta (history_id, label, started_at, source) "
            "VALUES (?, ?, ?, ?)",
            (history_id, label or "", _local_ts(start_epoch), source),
        )
        if goal_value is not None:
            conn.execute(
                "INSERT INTO day_meta (day, goal_minutes) VALUES (?, ?) "
                "ON CONFLICT(day) DO UPDATE SET goal_minutes=excluded.goal_minutes",
                (today_day, goal_value),
            )
        conn.execute("COMMIT")
        return history_id
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def load_stats(db_path: Path | None = None, today: date | None = None) -> FocusStats:
    path = _resolve_path(db_path)
    if not path.exists():
        return FocusStats()
    today_date = today or date.today()
    today_text = today_date.isoformat()
    try:
        conn = sqlite3.connect(
            f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0
        )
    except sqlite3.Error:
        return FocusStats()
    try:
        today_secs, today_count = conn.execute(
            "SELECT COALESCE(SUM(completed_duration), 0), COUNT(*) FROM history "
            f"WHERE date(end_time) = ? AND session_type IN {WORK_TYPES_SQL}",
            (today_text,),
        ).fetchone()
        alltime_secs = conn.execute(
            "SELECT COALESCE(SUM(completed_duration), 0) FROM history "
            f"WHERE session_type IN {WORK_TYPES_SQL}"
        ).fetchone()[0]
        distinct_days = {
            row[0]
            for row in conn.execute("SELECT DISTINCT date(end_time) FROM history")
        }
        streak = 0
        expected = today_date
        while expected.isoformat() in distinct_days:
            streak += 1
            expected -= timedelta(days=1)
        return FocusStats(
            today_saved_secs=int(today_secs or 0),
            today_sessions=int(today_count or 0),
            alltime_saved_secs=int(alltime_secs or 0),
            streak=streak,
        )
    except sqlite3.Error:
        return FocusStats()
    finally:
        conn.close()
