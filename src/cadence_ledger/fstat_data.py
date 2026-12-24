"""Read-only data and metrics for the ledger dashboard."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
import re
import sqlite3

from . import fstat_config

DB_PATH = fstat_config.HISTORY_DB_PATH
CONFIG_PATH = fstat_config.CONFIG_PATH
CADENCE_LIVE_FILE = fstat_config.CADENCE_LIVE_FILE

_TS_FORMAT = "%Y-%m-%d %H:%M:%S"
_LIVE_RE = re.compile(r"^\d{2,}:[0-5]\d(?::[0-5]\d)?$")


@dataclass(frozen=True)
class Session:
    session_id: int
    start: datetime
    end: datetime
    duration_seconds: int
    session_type: str
    completed: bool
    label: str
    source: str


@dataclass
class DataSnapshot:
    sessions: list[Session]
    work_sessions: list[Session]
    daily_focus: dict[date, int]
    daily_count: dict[date, int]
    goal_snapshots: dict[date, int]
    default_goal_minutes: int
    today: date
    label_seconds: dict[str, int]
    untagged_seconds: int

    def goal_minutes_for(self, day: date) -> int:
        # Today/future follow the live ledger daily-goal setting; past days keep
        # their snapshots or inherit the nearest earlier/later one.
        if day >= self.today:
            return self.default_goal_minutes
        if day in self.goal_snapshots:
            return self.goal_snapshots[day]
        if not self.goal_snapshots:
            return self.default_goal_minutes
        prior = [d for d in self.goal_snapshots if d < day]
        if prior:
            return self.goal_snapshots[max(prior)]
        return self.goal_snapshots[min(self.goal_snapshots)]

    def goal_met_days(self) -> set[date]:
        """Days whose completed focus reached that day's goal."""
        return {
            day
            for day, seconds in self.daily_focus.items()
            if seconds > 0 and seconds >= self.goal_minutes_for(day) * 60
        }


def _parse_ts(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value, _TS_FORMAT)
    except ValueError:
        return None


def _default_goal_minutes(config_path: Path) -> int:
    return fstat_config.load_daily_goal_minutes(Path(config_path))


def _open_ro(db_path: Path) -> sqlite3.Connection | None:
    try:
        return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2.0)
    except sqlite3.Error:
        return None


def _fetch_rows(conn: sqlite3.Connection, sql: str) -> list[tuple]:
    try:
        return conn.execute(sql).fetchall()
    except sqlite3.Error:
        return []


def _load_session_meta(
    conn: sqlite3.Connection,
) -> dict[int, tuple[str, str | None, str]]:
    meta: dict[int, tuple[str, str | None, str]] = {}
    columns = {row[1] for row in _fetch_rows(conn, "PRAGMA table_info(session_meta)")}
    has_source = "source" in columns
    select_sql = "SELECT history_id, label, started_at" + (
        ", source" if has_source else ""
    ) + " FROM session_meta"
    for row in _fetch_rows(conn, select_sql):
        try:
            history_id = int(row[0])
        except (TypeError, ValueError):
            continue
        raw_label, raw_started = row[1], row[2]
        label = str(raw_label).strip() if raw_label is not None else ""
        started = raw_started if isinstance(raw_started, str) else None
        source = "stopwatch"
        if has_source and len(row) > 3 and isinstance(row[3], str):
            if row[3].strip().lower() == "pomodoro":
                source = "pomodoro"
        meta[history_id] = (label, started, source)
    return meta


def _load_goal_snapshots(conn: sqlite3.Connection) -> dict[date, int]:
    snapshots: dict[date, int] = {}
    rows = _fetch_rows(conn, "SELECT day, goal_minutes FROM day_meta")
    for raw_day, raw_minutes in rows:
        if not isinstance(raw_day, str):
            continue
        try:
            day = date.fromisoformat(raw_day.strip())
            minutes = int(raw_minutes)
        except (TypeError, ValueError):
            continue
        snapshots[day] = minutes
    return snapshots


def _session_start(started_at: str | None, end: datetime, duration_seconds: int) -> datetime:
    if started_at is not None:
        parsed = _parse_ts(started_at)
        if parsed is not None and parsed <= end:
            return parsed
    return end - timedelta(seconds=duration_seconds)


def _load_sessions(
    conn: sqlite3.Connection,
    session_meta: dict[int, tuple[str, str | None, str]],
) -> list[Session]:
    sessions: list[Session] = []
    rows = _fetch_rows(
        conn,
        "SELECT id, end_time, planned_duration, completed_duration, session_type, is_completed "
        "FROM history",
    )
    for row in rows:
        session_id, end_text, _planned, completed_text, session_type, is_completed = row
        end = _parse_ts(end_text)
        if end is None:
            continue
        try:
            session_id_int = int(session_id)
            duration_seconds = max(0, int(completed_text))
        except (TypeError, ValueError):
            continue
        meta = session_meta.get(session_id_int)
        label = meta[0] if meta is not None else ""
        started_at = meta[1] if meta is not None else None
        source = meta[2] if meta is not None else "pomodoro"
        type_text = str(session_type) if session_type is not None else ""
        start = _session_start(started_at, end, duration_seconds)
        sessions.append(
            Session(
                session_id=session_id_int,
                start=start,
                end=end,
                duration_seconds=duration_seconds,
                session_type=type_text,
                completed=bool(is_completed),
                label=label,
                source=source,
            )
        )
    sessions.sort(key=lambda session: (session.end, session.session_id))
    return sessions


def load_snapshot(
    db_path: Path = DB_PATH,
    config_path: Path = CONFIG_PATH,
    today: date | None = None,
) -> DataSnapshot:
    today = today or date.today()
    default_goal = _default_goal_minutes(config_path)
    sessions: list[Session] = []
    goal_snapshots: dict[date, int] = {}

    if db_path.exists():
        conn = _open_ro(db_path)
        if conn is not None:
            try:
                session_meta = _load_session_meta(conn)
                goal_snapshots = _load_goal_snapshots(conn)
                sessions = _load_sessions(conn, session_meta)
            finally:
                conn.close()

    work_sessions = [
        session
        for session in sessions
        if session.completed and session.session_type == "Work"
    ]
    daily_focus: dict[date, int] = {}
    daily_count: dict[date, int] = {}
    label_seconds: dict[str, int] = {}
    untagged_seconds = 0

    for session in work_sessions:
        day = session.end.date()
        daily_focus[day] = daily_focus.get(day, 0) + session.duration_seconds
        daily_count[day] = daily_count.get(day, 0) + 1
        if session.label:
            label_seconds[session.label] = (
                label_seconds.get(session.label, 0) + session.duration_seconds
            )
        else:
            untagged_seconds += session.duration_seconds

    daily_focus = {day: seconds for day, seconds in daily_focus.items() if seconds > 0}

    return DataSnapshot(
        sessions=sessions,
        work_sessions=work_sessions,
        daily_focus=daily_focus,
        daily_count=daily_count,
        goal_snapshots=goal_snapshots,
        default_goal_minutes=default_goal,
        today=today,
        label_seconds=label_seconds,
        untagged_seconds=untagged_seconds,
    )


def streaks(days: Iterable[date], today: date) -> tuple[int, int]:
    unique_days = set(days)
    if not unique_days:
        return (0, 0)

    if today in unique_days:
        cursor: date | None = today
    elif today - timedelta(days=1) in unique_days:
        cursor = today - timedelta(days=1)
    else:
        cursor = None

    current = 0
    while cursor is not None and cursor in unique_days:
        current += 1
        cursor -= timedelta(days=1)

    longest = 0
    run = 0
    previous: date | None = None
    for day in sorted(unique_days):
        if previous is not None and day - previous == timedelta(days=1):
            run += 1
        else:
            run = 1
        longest = max(longest, run)
        previous = day

    return (current, longest)


def read_live_stopwatch(path: Path = CADENCE_LIVE_FILE) -> str | None:
    try:
        text = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return text if _LIVE_RE.match(text) else None
