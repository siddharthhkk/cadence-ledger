"""Pure Calendar domain facts: month summaries and day snapshots without Rich layout."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

from .fstat_ui import MO, chrono_key, goal_seconds

MONTHS_FULL = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    m = month - 1 + delta
    year += m // 12
    m = m % 12 + 1
    return year, m


@dataclass(frozen=True)
class TrackerFact:
    label: str
    icon: str
    suffix: str
    style: str  # "green" | "val" | "muted"


@dataclass(frozen=True)
class MonthFacts:
    year: int
    month: int
    ndays: int
    month_total: int
    n_active: int
    n_met: int
    avg_month: int
    goal_today_seconds: int
    current_streak: int | None
    longest_streak: int | None
    today_done: tuple[int, int] | None
    month_all_done: int | None
    main_rows: tuple[TrackerFact, ...]
    water_row: TrackerFact | None


@dataclass(frozen=True)
class DayFacts:
    day: date
    sessions: tuple
    focus_seconds: int
    goal_seconds: int
    met: bool


def _tracker_style(done: int, total: int) -> str:
    if done == total:
        return "green"
    return "val" if done > 0 else "muted"


def _month_period(year: int, month: int, today: date) -> str:
    if (year, month) == (today.year, today.month):
        return "this month"
    return f"{MO[month - 1]} {year}"


def month_facts(
    snap,
    habits,
    water,
    water_error: str | None,
    year: int,
    month: int,
) -> MonthFacts:
    today = snap.today
    df = snap.daily_focus
    ndays = calendar.monthrange(year, month)[1]
    month_days = [date(year, month, dd) for dd in range(1, ndays + 1)]
    month_total = sum(int(df.get(d, 0) or 0) for d in month_days)
    active_days = [d for d in month_days if int(df.get(d, 0) or 0) > 0]
    n_active = len(active_days)
    n_met = sum(
        1
        for d in month_days
        if int(df.get(d, 0) or 0) > 0
        and goal_seconds(snap, d) > 0
        and int(df.get(d, 0) or 0) >= goal_seconds(snap, d)
    )
    avg_month = (month_total // n_active) if n_active else 0

    current_streak: int | None = None
    longest_streak: int | None = None
    today_done: tuple[int, int] | None = None
    month_all_done: int | None = None
    if habits is not None:
        current_streak, longest_streak = habits.all_done_streaks(today)
        t_done, t_total = habits.done_on(today)
        if t_total > 0:
            today_done = (t_done, t_total)
        if habits.habits:
            month_all_done = habits.month_all_done_days(year, month, today)

    period = _month_period(year, month, today)
    if habits is None or not habits.main_habits:
        main_rows = (TrackerFact("MAIN", "", "—  not set", "muted"),)
    else:
        facts_rows = []
        for main in habits.main_habits:
            done = habits.main_month_done(main.id, year, month, today)
            facts_rows.append(
                TrackerFact(
                    main.name,
                    "",
                    f"{done} / {ndays} {period}",
                    _tracker_style(done, ndays),
                )
            )
        main_rows = tuple(facts_rows)

    if water is None or water_error is not None:
        water_row = TrackerFact("Water", "💧 ", "—", "muted")
    else:
        done = water.month_done(year, month, today)
        water_row = TrackerFact(
            "Water",
            "💧 ",
            f"{done} / {ndays} {period}",
            _tracker_style(done, ndays),
        )

    return MonthFacts(
        year=year,
        month=month,
        ndays=ndays,
        month_total=month_total,
        n_active=n_active,
        n_met=n_met,
        avg_month=avg_month,
        goal_today_seconds=goal_seconds(snap, today),
        current_streak=current_streak,
        longest_streak=longest_streak,
        today_done=today_done,
        month_all_done=month_all_done,
        main_rows=main_rows,
        water_row=water_row,
    )


def day_facts(snap, day: date) -> DayFacts:
    today = snap.today
    if day > today:
        day = today
    sessions = tuple(
        sorted(
            (s for s in snap.sessions if s.end.date() == day),
            key=lambda s: chrono_key(s.end),
        )
    )
    focus = int(snap.daily_focus.get(day, 0) or 0)
    goal = goal_seconds(snap, day)
    return DayFacts(day, sessions, focus, goal, goal > 0 and focus >= goal)
