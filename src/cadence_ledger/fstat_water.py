"""Per-day water logging and goal snapshots stored in habits.db."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import fstat_store as store

DEFAULT_WATER_GOAL_ML = 2000
WATER_STEP_ML = 250
WATER_GOAL_MIN_ML = 250
WATER_GOAL_MAX_ML = 10000

_CREATE_WATER_LOG = """
CREATE TABLE IF NOT EXISTS water_log (
  day TEXT PRIMARY KEY,
  amount_ml INTEGER NOT NULL CHECK (amount_ml >= 0),
  goal_ml INTEGER NOT NULL CHECK (goal_ml > 0)
)
"""
_CREATE_WATER_SETTINGS = """
CREATE TABLE IF NOT EXISTS water_settings (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  goal_ml INTEGER NOT NULL CHECK (goal_ml > 0)
)
"""


class WaterError(Exception):
    """User-facing water validation or operation error."""


@dataclass(frozen=True)
class WaterDay:
    day: date
    amount_ml: int
    goal_ml: int


@dataclass
class WaterSnapshot:
    days: dict[date, WaterDay] = field(default_factory=dict)
    goal_ml: int = DEFAULT_WATER_GOAL_ML

    def day(self, day: date) -> WaterDay | None:
        return self.days.get(day)

    def amount_for(self, day: date) -> int:
        entry = self.days.get(day)
        return entry.amount_ml if entry is not None else 0

    def goal_for(self, day: date, today: date) -> int:
        if day == today:
            return self.goal_ml
        entry = self.days.get(day)
        return entry.goal_ml if entry is not None else self.goal_ml

    def goal_met_days(self, today: date) -> set[date]:
        met: set[date] = set()
        for day, entry in self.days.items():
            if day > today:
                continue
            goal = self.goal_ml if day == today else entry.goal_ml
            if entry.amount_ml >= goal:
                met.add(day)
        return met

    def month_done(self, year: int, month: int, today: date) -> int:
        return sum(
            1
            for day in self.goal_met_days(today)
            if (day.year, day.month) == (year, month)
        )


def fmt_litres(ml: int) -> str:
    return f"{int(ml) / 1000:.2f} L"


def fmt_litres_value(ml: int) -> str:
    return f"{int(ml) / 1000:.2f}"


def water_percent(amount_ml: int, goal_ml: int) -> int:
    if goal_ml <= 0:
        return 0
    return int(amount_ml * 100 / goal_ml + 0.5)


def validate_goal(goal_ml: int) -> int:
    if not isinstance(goal_ml, int) or isinstance(goal_ml, bool):
        raise WaterError("Water goal must be a whole number of millilitres.")
    if not WATER_GOAL_MIN_ML <= goal_ml <= WATER_GOAL_MAX_ML:
        raise WaterError("Water goal must be between 0.25 and 10.00 L.")
    if goal_ml % WATER_STEP_ML != 0:
        raise WaterError("Water goal must use 250 ml steps.")
    return goal_ml


def _valid_snapshot_goal(value: object) -> bool:
    if not isinstance(value, int) or isinstance(value, bool):
        return False
    return (
        WATER_GOAL_MIN_ML <= value <= WATER_GOAL_MAX_ML
        and value % WATER_STEP_ML == 0
    )


def _live_goal(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT goal_ml FROM water_settings WHERE id = 1"
    ).fetchone()
    if row is not None:
        try:
            parsed = int(row[0])
        except (TypeError, ValueError):
            parsed = DEFAULT_WATER_GOAL_ML
        if _valid_snapshot_goal(parsed):
            return parsed
    return DEFAULT_WATER_GOAL_ML


def load_snapshot(db_path: Path | None = None) -> WaterSnapshot:
    path = store.resolve_path(db_path)
    with store.read_connection(path) as conn:
        if conn is None:
            return WaterSnapshot()
        tables = store.table_names(conn)
        goal = DEFAULT_WATER_GOAL_ML
        if "water_settings" in tables:
            row = conn.execute(
                "SELECT goal_ml FROM water_settings WHERE id = 1"
            ).fetchone()
            if row is not None:
                try:
                    parsed = int(row[0])
                except (TypeError, ValueError):
                    parsed = DEFAULT_WATER_GOAL_ML
                if _valid_snapshot_goal(parsed):
                    goal = parsed
        days: dict[date, WaterDay] = {}
        if "water_log" in tables:
            for row in conn.execute(
                "SELECT day, amount_ml, goal_ml FROM water_log"
            ):
                day = store.parse_date(row[0])
                try:
                    amount = int(row[1])
                    snap_goal = int(row[2])
                except (TypeError, ValueError):
                    continue
                if (
                    day is None
                    or amount < 0
                    or not _valid_snapshot_goal(snap_goal)
                ):
                    continue
                days[day] = WaterDay(day, amount, snap_goal)
        return WaterSnapshot(days=days, goal_ml=goal)


def adjust_water(
    day: date,
    delta_ml: int,
    today: date,
    db_path: Path | None = None,
) -> WaterDay:
    """Add or subtract water for today, keeping today's snapshot in sync."""
    if day != today:
        raise WaterError("Water can be changed only for today.")
    if (
        not isinstance(delta_ml, int)
        or isinstance(delta_ml, bool)
        or delta_ml == 0
        or delta_ml % WATER_STEP_ML != 0
    ):
        raise WaterError("Water change must be a nonzero multiple of 250 ml.")
    path = store.resolve_path(db_path)
    day_text = day.isoformat()
    with store.write_connection(path, _CREATE_WATER_LOG, _CREATE_WATER_SETTINGS) as conn:
        goal = _live_goal(conn)
        settings = conn.execute(
            "SELECT 1 FROM water_settings WHERE id = 1"
        ).fetchone()
        if settings is None:
            conn.execute(
                "INSERT INTO water_settings (id, goal_ml) VALUES (1, ?)",
                (goal,),
            )
        row = conn.execute(
            "SELECT amount_ml FROM water_log WHERE day = ?", (day_text,)
        ).fetchone()
        old_amount = int(row[0]) if row is not None else 0
        new_amount = max(0, old_amount + delta_ml)
        if row is None and delta_ml < 0:
            return WaterDay(day, 0, goal)
        if row is None:
            conn.execute(
                "INSERT INTO water_log (day, amount_ml, goal_ml) "
                "VALUES (?, ?, ?)",
                (day_text, new_amount, goal),
            )
        else:
            conn.execute(
                "UPDATE water_log SET amount_ml = ?, goal_ml = ? WHERE day = ?",
                (new_amount, goal, day_text),
            )
        return WaterDay(day, new_amount, goal)


def set_goal(
    goal_ml: int,
    today: date,
    db_path: Path | None = None,
) -> int:
    """Save the live water goal and sync today's logged snapshot if present."""
    checked = validate_goal(goal_ml)
    path = store.resolve_path(db_path)
    with store.write_connection(path, _CREATE_WATER_LOG, _CREATE_WATER_SETTINGS) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO water_settings (id, goal_ml) VALUES (1, ?)",
            (checked,),
        )
        conn.execute(
            "UPDATE water_log SET goal_ml = ? WHERE day = ?",
            (checked, today.isoformat()),
        )
    return checked
